"""Turn a free-text meal description into structured food items using an LLM."""

import json
import logging
import math
from dataclasses import dataclass

from openai import OpenAI

from . import config

logger = logging.getLogger(__name__)

JSON_FORMAT = """
Return ONLY JSON:
{
  "foods": [
    {
      "food": "clean food name",
      "usda_name": "plain USDA name, main food first",
      "quantity": number,
      "unit": "slice/cup/ml/g/piece/can/bottle/unit"
    }
  ]
}

Rules:
- one entry per food
- convert words to numbers
- remove adjectives, but keep cooking method, size and anything that changes the
  sugar (baked, boiled, fried, mini, diet, unsweetened, dried)
- usda_name examples: coke = "soft drink, cola", diet coke = "soft drink, cola, diet",
  rice = "rice, white, cooked", banana = "banana, raw", toast = "bread, white, toasted"
- default quantity = 1
"""

TEXT_PROMPT = """
Extract every food and drink from this input:

"{text}"
"""

PHOTO_PROMPT = """
List every food and drink you can see in this photo, with your best estimate of
the amount. Use units people can count, such as slices, pieces, cups and cans.
If you see a whole package or loaf, list one typical serving of it (for a loaf of
bread, 1 slice), not everything in it. If there is no food, return an empty list.
Also give each food a "grams_each" number: the weight in grams of one unit.
"""


class MealParseError(Exception):
    """The meal could not be read. The message is safe to show customers."""


@dataclass(frozen=True)
class FoodItem:
    name: str
    quantity: float = 1
    unit: str = "unit"
    usda_name: str = ""
    grams_each: float | None = None  # weight of one unit, if better than typical is known


def parse_meal(text: str, model: str) -> list[FoodItem]:
    """Ask the model for the foods in `text`. Raises MealParseError on failure."""
    return _ask(
        model,
        TEXT_PROMPT.format(text=text) + JSON_FORMAT,
        "We couldn't read that meal. Try wording it differently, "
        "or try again in a few minutes.",
    )


def parse_photo(image_url: str) -> list[FoodItem]:
    """Ask the vision model for the foods in a photo, given as a data URL."""
    return _ask(
        config.VISION_MODEL,
        [
            {"type": "text", "text": PHOTO_PROMPT + JSON_FORMAT},
            {"type": "image_url", "image_url": {"url": image_url}},
        ],
        "We couldn't find any food in that photo. Try a clearer photo, "
        "or type your meal instead.",
    )


def _ask(model: str, content: str | list, failure_message: str) -> list[FoodItem]:
    try:
        response = _client_for(model).chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": content}],
            temperature=0,
            response_format={"type": "json_object"},
        )
        return _to_food_items(response.choices[0].message.content)
    except Exception as error:  # any provider or format failure ends the same way
        logger.error(
            "%s could not read a meal. Check OPENAI_API_KEY in .env, "
            "or that Ollama is running. Cause: %r", model, error,
        )
        raise MealParseError(failure_message) from error


def _client_for(model: str) -> OpenAI:
    # Ollama speaks the OpenAI protocol, so one client covers both.
    if model == config.OLLAMA_MODEL:
        return OpenAI(base_url=config.OLLAMA_URL, api_key="ollama", timeout=120)
    return OpenAI(api_key=config.OPENAI_API_KEY, timeout=30)


def _to_food_items(content: str) -> list[FoodItem]:
    data = json.loads(content)
    entries = data.get("foods") or [data]
    return [
        FoodItem(
            name=str(entry["food"]),
            quantity=_to_quantity(entry.get("quantity")),
            unit=str(entry.get("unit") or "unit").lower(),
            usda_name=str(entry.get("usda_name") or ""),
            grams_each=_to_quantity(entry.get("grams_each"), default=None),
        )
        for entry in entries
    ]


def _to_quantity(value, default: float | None = 1) -> float | None:
    try:
        quantity = float(value)
    except (TypeError, ValueError):
        return default
    return quantity if math.isfinite(quantity) and quantity > 0 else default

"""Turn a free-text meal description into structured food items using an LLM."""

import json
import math
from dataclasses import dataclass

from openai import OpenAI

from . import config

PROMPT = """
Extract every food and drink from this input:

"{text}"

Return ONLY JSON:
{{
  "foods": [
    {{
      "food": "clean food name",
      "quantity": number,
      "unit": "slice/cup/ml/piece/can/bottle/unit"
    }}
  ]
}}

Rules:
- one entry per food
- convert words to numbers
- remove adjectives, but keep cooking method and size (baked, boiled, fried, mini)
- default quantity = 1
"""


@dataclass(frozen=True)
class FoodItem:
    name: str
    quantity: float = 1
    unit: str = "unit"


def parse_meal(text: str, model: str) -> list[FoodItem]:
    """Ask the model for the foods in `text`. Raises if it cannot be read."""
    response = _client_for(model).chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": PROMPT.format(text=text)}],
        temperature=0,
        response_format={"type": "json_object"},
    )
    return _to_food_items(response.choices[0].message.content)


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
        )
        for entry in entries
    ]


def _to_quantity(value) -> float:
    try:
        quantity = float(value)
    except (TypeError, ValueError):
        return 1
    return quantity if math.isfinite(quantity) and quantity > 0 else 1

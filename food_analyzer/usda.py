"""Food lookup against the USDA FoodData Central API."""

from dataclasses import dataclass

import requests

from . import config


class UsdaError(Exception):
    """The USDA service could not be used. The message is safe to show."""


@dataclass(frozen=True)
class FoodRecord:
    description: str
    carbs_per_100g: float
    sugar_per_100g: float


def find_food(name: str) -> FoodRecord | None:
    """Return the best USDA match for `name`, or None if there is none."""
    try:
        response = requests.get(
            config.USDA_SEARCH_URL,
            params={"query": name, "pageSize": 1},
            # A header keeps the key out of URLs, and so out of error messages.
            headers={"X-Api-Key": config.USDA_API_KEY},
            timeout=15,
        )
        if response.status_code == 429:
            raise UsdaError(
                "The USDA request limit was reached. Try again later, "
                "or set your own USDA_API_KEY in .env."
            )
        if response.status_code in (401, 403):
            raise UsdaError("USDA rejected the API key. Check USDA_API_KEY in .env.")
        response.raise_for_status()
        foods = response.json().get("foods")
    except requests.RequestException as error:
        raise UsdaError("Could not reach the USDA food database. Try again.") from error

    return _to_record(foods[0]) if foods else None


def _to_record(food: dict) -> FoodRecord:
    carbs = sugar = 0
    for nutrient in food.get("foodNutrients", []):
        name = nutrient.get("nutrientName", "").lower()
        value = nutrient.get("value") or 0
        if "carbohydrate" in name:
            carbs = value
        if "sugar" in name:
            sugar = max(sugar, value)
    return FoodRecord(food.get("description", ""), carbs, sugar)

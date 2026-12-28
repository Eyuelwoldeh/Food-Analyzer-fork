"""Food lookup against the USDA FoodData Central API."""

import logging
from dataclasses import dataclass, replace

import requests

from . import config

logger = logging.getLogger(__name__)


class UsdaError(Exception):
    """The USDA service could not be used. The message is safe to show customers."""


@dataclass(frozen=True)
class FoodRecord:
    description: str
    carbs_per_100g: float
    sugar_per_100g: float
    serving_size: float = 100
    serving_unit: str = "g"


def find_food(name: str) -> FoodRecord | None:
    """Return the best USDA match for `name`, or None if there is none."""
    foods = _search({"query": name, "pageSize": 1})
    return _to_record(foods[0]) if foods else None


def find_barcode(barcode: str) -> FoodRecord | None:
    """Return the product with exactly this barcode, or None."""
    foods = _search({"query": barcode, "dataType": "Branded", "pageSize": 25})
    for food in foods:
        # Leading zeros differ between 12, 13 and 14 digit versions of a code.
        if str(food.get("gtinUpc", "")).lstrip("0") == barcode.lstrip("0"):
            return _to_record(food)
    return None


def _search(params: dict) -> list[dict]:
    try:
        response = requests.get(
            config.USDA_SEARCH_URL,
            params=params,
            # A header keeps the key out of URLs, and so out of error messages.
            headers={"X-Api-Key": config.USDA_API_KEY},
            timeout=15,
        )
        response.raise_for_status()
        return response.json().get("foods") or []
    except requests.RequestException as error:
        logger.error(
            "USDA lookup failed. Check USDA_API_KEY in .env (429 means its "
            "request limit was reached). Cause: %s", error,
        )
        raise UsdaError(
            "We can't look up foods right now. Please try again later."
        ) from error


def _to_record(food: dict) -> FoodRecord:
    carbs = sugar = 0
    for nutrient in food.get("foodNutrients", []):
        name = nutrient.get("nutrientName", "").lower()
        value = nutrient.get("value") or 0
        if "carbohydrate" in name:
            carbs = value
        if "sugar" in name:
            sugar = max(sugar, value)
    record = FoodRecord(food.get("description", ""), carbs, sugar)

    size = food.get("servingSize")
    # USDA writes units as g, GRM, ml or MLT.
    unit = {"g": "g", "m": "ml"}.get(str(food.get("servingSizeUnit"))[:1].lower())
    if size and unit:
        record = replace(record, serving_size=size, serving_unit=unit)
    return record

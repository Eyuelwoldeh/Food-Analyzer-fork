"""Food lookup against the USDA FoodData Central API."""

import logging
import re
from dataclasses import dataclass, replace

import requests

from . import config

logger = logging.getLogger(__name__)

GENERIC, BRANDED = "Survey (FNDDS)", "Branded"


class UsdaError(Exception):
    """The USDA service could not be used. The message is safe to show customers."""


@dataclass(frozen=True)
class FoodRecord:
    description: str
    carbs_per_100g: float
    sugar_per_100g: float
    serving_size: float = 100
    serving_unit: str = "g"
    serving_text: str = ""  # as printed on the package, such as "2 slices"


def find_food(name: str) -> FoodRecord | None:
    """Return the USDA food closest to `name`, or None if there is none.

    USDA's own order puts "Vodka and cola" first for "coke", so results are
    ranked here. Branded products are used only when no generic food fits.
    """
    wanted = _words(name)

    def distance(food: dict) -> tuple[int, int]:
        description = _words(food.get("description", ""))
        # Includes everyday names, such as "Coke" for "Soft drink, cola".
        known_as = description | _words(food.get("additionalDescriptions") or "")
        return len(wanted - known_as), len(description - wanted)

    foods = []
    for data_type in (GENERIC, BRANDED):
        foods += _search({"query": name, "dataType": [data_type], "pageSize": 50})
        best = min(foods, key=distance, default=None)
        if best and distance(best)[0] == 0:
            break
    return _to_record(best) if best else None


def find_barcode(barcode: str) -> FoodRecord | None:
    """Return the product with exactly this barcode, or None."""
    foods = _search({"query": barcode, "dataType": [BRANDED], "pageSize": 25})
    for food in foods:
        # Leading zeros differ between 12, 13 and 14 digit versions of a code.
        if str(food.get("gtinUpc", "")).lstrip("0") == barcode.lstrip("0"):
            return _to_record(food)
    return None


def _words(text: str) -> set[str]:
    """Words for comparing names, ignoring case, plurals and USDA's filler words."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    # NFS means "not further specified": the plain version of a food.
    return {word.removesuffix("s") for word in words} - {"nf", "and", "with", "a", "of"}


def _search(query: dict) -> list[dict]:
    try:
        response = requests.post(
            config.USDA_SEARCH_URL,
            json=query,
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
        record = replace(record, serving_text=food.get("householdServingFullText") or "")
    return record

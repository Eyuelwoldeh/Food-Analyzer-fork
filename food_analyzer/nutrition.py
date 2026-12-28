"""Portion sizes, glycemic index, glycemic load and risk rules.

Pure functions only: no network, no UI.
"""

import re
from dataclasses import dataclass

DEFAULT_GLYCEMIC_INDEX = 50
GLYCEMIC_INDEX = {
    "rice": 72,
    "white rice": 73,
    "bread": 75,
    "potato_baked": 85,
    "potato_boiled": 70,
    "potato_fried": 75,
    "apple": 36,
    "banana": 51,
    "milk": 31,
    "oats": 55,
}

DRINK_WORDS = ("soda", "cola", "coke", "juice", "drink", "pepsi")
DEFAULT_WEIGHT_G = 100

MINI_CAN_ML = 222
CAN_ML = 355
BOTTLE_ML = 500
DEFAULT_DRINK_ML = 330

LOW, MEDIUM, HIGH, VERY_HIGH = "Low", "Medium", "High", "Very high"

# Glycemic load at which each level starts.
MEDIUM_GL, HIGH_GL, VERY_HIGH_GL = 10, 20, 30


@dataclass(frozen=True)
class Risk:
    level: str
    reason: str = ""


def is_drink(food: str) -> bool:
    return any(word in food.lower() for word in DRINK_WORDS)


def portion_size(food: str, quantity: float, unit: str) -> float:
    """Portion in grams, or in millilitres for drinks (treated as 1 g each)."""
    if unit in ("g", "ml"):
        return quantity
    unit_size = _drink_ml(food, unit) if is_drink(food) else _solid_grams(food, unit)
    return quantity * unit_size


def _solid_grams(food: str, unit: str) -> float:
    food = food.lower()
    if "potato" in food:
        return 170 if unit in ("piece", "unit") else DEFAULT_WEIGHT_G
    if "bread" in food:
        return 30 if unit in ("slice", "unit") else DEFAULT_WEIGHT_G
    if "rice" in food:
        return 150 if unit == "cup" else DEFAULT_WEIGHT_G
    return DEFAULT_WEIGHT_G


def _drink_ml(food: str, unit: str) -> float:
    words = set(re.findall(r"[a-z]+", f"{food} {unit}".lower()))
    if "mini" in words:
        return MINI_CAN_ML
    if words & {"can", "cans"}:
        return CAN_ML
    if words & {"bottle", "bottles"}:
        return BOTTLE_ML
    return DEFAULT_DRINK_ML


def glycemic_index(food: str) -> int:
    """Look up the GI, falling back to a neutral default for unknown foods."""
    food = food.lower()
    if "potato" in food:
        for method in ("baked", "boiled", "fried"):
            if method in food:
                food = f"potato_{method}"
                break
    return GLYCEMIC_INDEX.get(food, DEFAULT_GLYCEMIC_INDEX)


def glycemic_load(gi: float, carbs: float) -> float:
    return round(gi * carbs / 100, 2)


def assess_food(food: str, gl: float, sugar: float) -> Risk:
    """Drinks are judged on sugar alone, because it is absorbed quickly."""
    if not is_drink(food):
        return assess_load(gl, sugar, large_carb_portion="potato" in food.lower())
    if sugar >= 30:
        return Risk(VERY_HIGH, "liquid sugar spike")
    if sugar >= 15:
        return Risk(HIGH, "liquid sugar")
    return Risk(MEDIUM)


def assess_load(gl: float, sugar: float, large_carb_portion: bool = False) -> Risk:
    """Judge a solid food, or a whole meal, on glycemic load and sugar."""
    reasons = []
    if gl >= HIGH_GL:
        reasons.append("high glycemic load")
        if large_carb_portion:
            reasons.append("large carb portion")
    if sugar >= 25:
        reasons.append("high sugar content")

    if gl >= VERY_HIGH_GL or sugar >= 30:
        level = VERY_HIGH
    elif gl >= HIGH_GL:
        level = HIGH
    elif gl >= MEDIUM_GL:
        level = MEDIUM
    else:
        level = LOW
    return Risk(level, ", ".join(reasons))

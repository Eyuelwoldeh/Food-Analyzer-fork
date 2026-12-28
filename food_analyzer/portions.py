"""Everyday amounts: reading them, wording them, and making them larger or smaller."""

import math
import re
from fractions import Fraction

from .meal_parser import FoodItem

# Package units people can count. Anything else is shown as servings.
COUNTABLE = {
    "bagel", "bar", "biscuit", "bottle", "bun", "can", "cookie", "container", "cracker",
    "cup", "egg", "muffin", "pancake", "piece", "roll", "slice", "tortilla", "waffle",
}  # fmt: skip
MOST = 20


def read_serving(text: str) -> tuple[float, str]:
    """Read a package's serving, such as "2 SLICES" as (2, "slice")."""
    match = re.match(r"\s*(\d+(?:[./]\d+)?)\s+([a-z]+)", text.lower())
    if match:
        unit = match[2].removesuffix("s")
        try:
            quantity = float(Fraction(match[1]))
        except ZeroDivisionError:
            quantity = 0
        if unit in COUNTABLE and 0 < quantity <= 6:
            return quantity, unit
    return 1, "serving"


def step(quantity: float, unit: str, more: bool) -> float:
    """The next amount up or down. Never reaches zero: removing a food is separate."""
    if unit in ("g", "ml"):
        size = 50 if quantity > 100 or (more and quantity == 100) else 10
        return max(quantity + (size if more else -size), min(quantity, 10))
    if quantity < 1 or (unit != "cup" and quantity == 1 and not more):
        # Below one, the only choice is a half.
        return 1 if more and quantity >= 0.5 else 0.5 if more else min(quantity, 0.5)
    if unit == "cup":
        amount = math.floor(quantity * 2 + 1) / 2 if more else math.ceil(quantity * 2 - 1) / 2
    else:
        amount = math.floor(quantity + 1) if more else math.ceil(quantity - 1)
    return min(amount, max(quantity, MOST)) if more else amount


def describe(item: FoodItem) -> str:
    """The amount in words, such as "2 slices" or "½ cup"."""
    if item.unit in ("g", "ml"):
        return f"{item.quantity:g} {item.unit}"
    noun = item.name if item.unit == "unit" else item.unit  # "2 bananas"
    return f"{_number(item.quantity)} {noun if item.quantity <= 1 else _plural(noun)}"


def _number(quantity: float) -> str:
    whole, part = divmod(quantity, 1)
    fraction = {0.25: "¼", 0.5: "½", 0.75: "¾"}.get(part)
    if part and not fraction:
        return f"{quantity:.2g}"
    return f"{int(whole) or ''}{fraction or ''}" or "0"


def _plural(noun: str) -> str:
    if noun.endswith("s"):
        return noun
    if re.search(r"[^aeiou]y$", noun):
        return noun[:-1] + "ies"
    return noun + ("es" if noun.endswith(("o", "x", "ch", "sh")) else "s")

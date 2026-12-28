"""Run a meal through the pipeline: parse, look up, calculate, assess."""

from dataclasses import dataclass, field, replace

from PIL.Image import Image

from . import nutrition, portions
from .meal_parser import FoodItem, parse_meal, parse_photo
from .scanner import read_barcode, to_data_url
from .usda import FoodRecord, find_barcode, find_food


@dataclass(frozen=True)
class FoodResult:
    item: FoodItem
    record: FoodRecord
    grams: float
    carbs: float
    sugar: float
    gi: int
    gl: float
    risk: nutrition.Risk


@dataclass
class MealResult:
    foods: list[FoodResult] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def carbs(self) -> float:
        return sum(food.carbs for food in self.foods)

    @property
    def sugar(self) -> float:
        return sum(food.sugar for food in self.foods)

    @property
    def gl(self) -> float:
        return sum(food.gl for food in self.foods)

    @property
    def risk(self) -> nutrition.Risk:
        return nutrition.assess_load(self.gl, self.sugar)


def analyze_meal(text: str, model: str) -> MealResult:
    """Analyze a meal description. Raises MealParseError or UsdaError."""
    return _analyze_items(parse_meal(text, model))


def analyze_photo(photo: Image) -> MealResult:
    """Analyze a product barcode if the photo has one, otherwise the food in it.

    Raises MealParseError or UsdaError.
    """
    barcode = read_barcode(photo)
    if barcode:
        return analyze_barcode(barcode)
    return _analyze_items(parse_photo(to_data_url(photo)))


def change_amount(food: FoodResult, more: bool) -> FoodResult:
    """The same food with the next larger or smaller amount."""
    quantity = portions.step(food.item.quantity, food.item.unit, more)
    return _analyze_food(replace(food.item, quantity=quantity), food.record)


def analyze_barcode(barcode: str) -> MealResult:
    """Look up a package. Starts at one serving, not the whole package."""
    record = find_barcode(barcode)
    if record is None:
        return MealResult(
            warnings=[
                f"We don't have a product with barcode {barcode}. "
                "Type its name instead."
            ]
        )
    quantity, unit = portions.read_serving(record.serving_text)
    name = record.description
    item = FoodItem(
        name.capitalize() if name.isupper() else name, quantity, unit, grams_each=record.serving_size / quantity
    )
    return MealResult(foods=[_analyze_food(item, record)])


def _analyze_items(items: list[FoodItem]) -> MealResult:
    meal = MealResult()
    for item in items:
        record = find_food(item.usda_name or item.name)
        if record:
            meal.foods.append(_analyze_food(item, record))
        else:
            meal.warnings.append(
                f"We couldn't find “{item.name}”, so it is not in the totals."
            )
    return meal


def _analyze_food(item: FoodItem, record: FoodRecord) -> FoodResult:
    if item.grams_each and item.unit not in ("g", "ml"):
        grams = item.quantity * item.grams_each
    else:
        grams = nutrition.portion_size(item.name, item.quantity, item.unit)
    factor = grams / 100
    carbs = record.carbs_per_100g * factor
    sugar = record.sugar_per_100g * factor
    gi = nutrition.glycemic_index(item.name)
    gl = nutrition.glycemic_load(gi, carbs)
    risk = nutrition.assess_food(item.name, gl, sugar)
    return FoodResult(item, record, grams, carbs, sugar, gi, gl, risk)

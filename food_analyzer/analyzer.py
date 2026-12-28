"""Run a meal through the pipeline: parse, look up, calculate, assess."""

from dataclasses import dataclass, field

from PIL.Image import Image

from . import nutrition
from .meal_parser import FoodItem, parse_meal, parse_photo
from .scanner import read_barcode, to_data_url
from .usda import FoodRecord, find_barcode, find_food


@dataclass(frozen=True)
class FoodResult:
    item: FoodItem
    usda_match: str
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


@dataclass(frozen=True)
class SmallerPortion:
    food: FoodResult
    gl: float
    level: str


def halve_biggest_food(meal: MealResult) -> SmallerPortion:
    """What the meal would score with half of its largest glycemic load source."""
    biggest = max(meal.foods, key=lambda food: food.gl)
    gl = meal.gl - biggest.gl / 2
    sugar = meal.sugar - biggest.sugar / 2
    return SmallerPortion(biggest, gl, nutrition.assess_load(gl, sugar).level)


def analyze_meal(text: str, model: str) -> MealResult:
    """Analyze a meal description. Raises MealParseError or UsdaError."""
    return _analyze_items(parse_meal(text, model))


def analyze_photo(photo: Image) -> MealResult:
    """Analyze a product barcode if the photo has one, otherwise the food in it.

    Raises MealParseError or UsdaError.
    """
    barcode = read_barcode(photo)
    if barcode:
        return _analyze_barcode(barcode)
    meal = _analyze_items(parse_photo(to_data_url(photo)))
    meal.warnings.append(
        "Foods and amounts are estimated from your photo. If something is off, "
        "correct it in the box above and check again."
    )
    return meal


def _analyze_barcode(barcode: str) -> MealResult:
    record = find_barcode(barcode)
    if record is None:
        return MealResult(
            warnings=[
                f"We don't have a product with barcode {barcode}. "
                "Type its name instead."
            ]
        )
    item = FoodItem(record.description, record.serving_size, record.serving_unit)
    serving = f"{record.serving_size:g} {record.serving_unit}"
    return MealResult(
        foods=[_analyze_food(item, record)],
        warnings=[f"This is for one serving ({serving}). The package may hold more."],
    )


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
    factor = nutrition.portion_size(item.name, item.quantity, item.unit) / 100
    carbs = record.carbs_per_100g * factor
    sugar = record.sugar_per_100g * factor
    gi = nutrition.glycemic_index(item.name)
    gl = nutrition.glycemic_load(gi, carbs)
    risk = nutrition.assess_food(item.name, gl, sugar)
    return FoodResult(item, record.description, carbs, sugar, gi, gl, risk)

"""Run a meal through the pipeline: parse, look up, calculate, assess."""

import logging
from dataclasses import dataclass, field

from . import nutrition
from .meal_parser import FoodItem, parse_meal
from .usda import find_food

logger = logging.getLogger(__name__)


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
    """Analyze a meal description. Raises UsdaError if USDA is unavailable."""
    meal = MealResult()
    for item in _read_items(text, model, meal.warnings):
        result = _analyze_food(item)
        if result:
            meal.foods.append(result)
        else:
            meal.warnings.append(
                f"No USDA data for “{item.name}”, so it is not in the totals."
            )
    return meal


def _read_items(text: str, model: str, warnings: list[str]) -> list[FoodItem]:
    try:
        return parse_meal(text, model)
    except Exception as error:  # any provider or format failure gets the same fallback
        logger.warning("Could not parse meal with %s: %s", model, error)
        warnings.append(
            f"{model} could not read this meal, so it was looked up as one serving "
            "of a single food. Quantities and extra foods were ignored. Check "
            "OPENAI_API_KEY in .env, or that Ollama is running."
        )
        return [FoodItem(text)]


def _analyze_food(item: FoodItem) -> FoodResult | None:
    record = find_food(item.name)
    if record is None:
        return None
    factor = nutrition.portion_size(item.name, item.quantity, item.unit) / 100
    carbs = record.carbs_per_100g * factor
    sugar = record.sugar_per_100g * factor
    gi = nutrition.glycemic_index(item.name)
    gl = nutrition.glycemic_load(gi, carbs)
    risk = nutrition.assess_food(item.name, gl, sugar)
    return FoodResult(item, record.description, carbs, sugar, gi, gl, risk)

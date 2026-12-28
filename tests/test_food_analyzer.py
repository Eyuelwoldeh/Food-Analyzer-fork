"""Run with: python -m unittest"""

import unittest
from unittest.mock import patch

from food_analyzer import analyzer, nutrition, report
from food_analyzer.meal_parser import FoodItem, _to_food_items
from food_analyzer.usda import FoodRecord


class MealParserTest(unittest.TestCase):
    def test_reads_every_food(self):
        items = _to_food_items(
            '{"foods": [{"food": "bread", "quantity": 2, "unit": "slice"},'
            ' {"food": "coke", "quantity": "lots", "unit": null}]}'
        )
        self.assertEqual(items, [FoodItem("bread", 2, "slice"), FoodItem("coke")])


class NutritionTest(unittest.TestCase):
    def test_portions(self):
        self.assertEqual(nutrition.portion_size("bread", 2, "slice"), 60)
        self.assertEqual(nutrition.portion_size("coke", 2, "can"), 710)
        self.assertEqual(nutrition.portion_size("milk", 250, "ml"), 250)

    def test_risk_thresholds(self):
        for gl, level in [(9.9, "Low"), (10, "Medium"), (20, "High"), (30, "Very high")]:
            self.assertEqual(nutrition.assess_load(gl, 0).level, level)
        self.assertEqual(nutrition.assess_food("coke", 0, 35).level, "Very high")


class AnalyzerTest(unittest.TestCase):
    @patch.object(analyzer, "find_food")
    @patch.object(analyzer, "parse_meal")
    def test_totals_and_missing_food(self, parse_meal, find_food):
        parse_meal.return_value = [FoodItem("baked potato"), FoodItem("<b>zzz</b>")]
        find_food.side_effect = [FoodRecord("Potato", 20, 1), None]
        meal = analyzer.analyze_meal("any", "any")
        self.assertAlmostEqual(meal.carbs, 34)
        self.assertAlmostEqual(meal.gl, 28.9)
        self.assertEqual(len(meal.warnings), 1)
        smaller = analyzer.halve_biggest_food(meal)
        self.assertAlmostEqual(smaller.gl, 14.45)
        self.assertEqual(smaller.level, "Medium")
        self.assertNotIn("<b>", report.render_meal(meal))

    @patch.object(analyzer, "find_food", return_value=None)
    @patch.object(analyzer, "parse_meal", side_effect=ValueError)
    def test_unknown_meal_gets_no_risk_level(self, *_):
        html = report.render_meal(analyzer.analyze_meal("zzz", "any"))
        self.assertNotIn("verdict", html)


if __name__ == "__main__":
    unittest.main()

"""Run with: python -m unittest"""

import unittest

import zxingcpp
from PIL import Image
from unittest.mock import patch

from food_analyzer import analyzer, meal_parser, nutrition, report, scanner, ui, usda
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


def usda_food(description, also="", sugar=0):
    nutrients = [{"nutrientName": "Total Sugars", "value": sugar}]
    return {"description": description, "additionalDescriptions": also, "foodNutrients": nutrients}


class UsdaTest(unittest.TestCase):
    @patch.object(usda, "_search")
    def test_picks_closest_generic_food(self, search):
        # The order USDA really returns for these foods.
        search.return_value = [
            usda_food("Vodka and cola", "vodka and Coke", 7.5),
            usda_food("Soft drink, cola, diet", "Diet Coke"),
            usda_food("Soft drink, cola", "Coke;Pepsi", 9.9),
        ]
        self.assertEqual(usda.find_food("soft drink, cola").sugar_per_100g, 9.9)
        self.assertEqual(usda.find_food("soft drink, cola, diet").sugar_per_100g, 0)
        search.return_value = [usda_food("Dirty rice"), usda_food("Rice, cooked, NFS")]
        self.assertEqual(usda.find_food("rice, cooked").description, "Rice, cooked, NFS")

    @patch.object(usda, "_search")
    def test_uses_brands_only_when_no_generic_food_fits(self, search):
        search.side_effect = [[usda_food("Candy bar")], [usda_food("ACME CANDY BAR")]]
        self.assertEqual(usda.find_food("acme candy bar").description, "ACME CANDY BAR")
        search.side_effect = [[], []]
        self.assertIsNone(usda.find_food("zzz"))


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
    @patch.object(analyzer, "parse_meal", return_value=[FoodItem("zzz")])
    def test_unknown_meal_gets_no_risk_level(self, *_):
        html = report.render_meal(analyzer.analyze_meal("zzz", "any"))
        self.assertNotIn("verdict", html)

    @patch.object(analyzer, "find_food")
    @patch.object(meal_parser, "_client_for", side_effect=ValueError("OPENAI_API_KEY"))
    def test_ai_failure_shows_no_score_or_internals(self, _, find_food):
        with self.assertLogs(meal_parser.logger, "ERROR"):
            html = list(ui.analyze("rice", "gpt-4o-mini"))[-1]
        self.assertIn("couldn", html)
        for hidden in ("verdict", "API_KEY", ".env", "Ollama", "gpt"):
            self.assertNotIn(hidden, html)
        find_food.assert_not_called()


def barcode_photo(digits, kind):
    """A barcode pasted at an angle onto a larger picture, as a phone sees it."""
    code = zxingcpp.create_barcode(digits, kind)
    label = Image.fromarray(zxingcpp.write_barcode_to_image(code, scale=4)).convert("RGB")
    photo = Image.new("RGB", (1200, 900), "white")
    photo.paste(label.rotate(12, expand=True, fillcolor="white"), (300, 250))
    return photo


class ScannerTest(unittest.TestCase):
    def test_reads_barcodes(self):
        formats = zxingcpp.BarcodeFormat
        for digits, kind, full in [
            ("049000006346", formats.UPCA, "49000006346"),
            ("04963406", formats.UPCE, "49000006346"),
        ]:
            text = scanner.read_barcode(barcode_photo(digits, kind))
            self.assertEqual(text.lstrip("0"), full)
        self.assertIsNone(scanner.read_barcode(Image.new("RGB", (300, 300), "green")))

    @patch.object(analyzer, "parse_photo")
    @patch.object(usda, "_search")
    def test_barcode_uses_exact_product_and_serving(self, search, parse_photo):
        wrong = {"description": "WRONG", "gtinUpc": "111"}
        right = {
            "description": "COLA", "gtinUpc": "00049000006346",
            "servingSize": 355, "servingSizeUnit": "MLT",
            "foodNutrients": [
                {"nutrientName": "Carbohydrate, by difference", "value": 11},
                {"nutrientName": "Total Sugars", "value": 11},
            ],
        }  # fmt: skip
        search.return_value = [wrong, right]
        photo = barcode_photo("049000006346", zxingcpp.BarcodeFormat.UPCA)
        meal = analyzer.analyze_photo(photo)
        self.assertAlmostEqual(meal.sugar, 39.05)
        self.assertEqual(meal.foods[0].risk.level, "Very high")
        parse_photo.assert_not_called()

        search.return_value = [wrong]
        self.assertEqual(analyzer.analyze_photo(photo).foods, [])

    @patch.object(analyzer, "find_food", return_value=FoodRecord("Rice", 28, 0))
    @patch.object(analyzer, "parse_photo", return_value=[FoodItem("rice", 200, "g")])
    def test_photo_without_barcode_goes_to_ai(self, *_):
        meal = analyzer.analyze_photo(Image.new("RGB", (300, 300), "green"))
        self.assertAlmostEqual(meal.carbs, 56)
        self.assertEqual(report.describe(meal), "200 g rice")


if __name__ == "__main__":
    unittest.main()

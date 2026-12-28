"""Run with: python -m unittest"""

import unittest

import zxingcpp
from PIL import Image
from unittest.mock import patch

from food_analyzer import analyzer, meal_parser, nutrition, portions, report, scanner, ui, usda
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
        half = analyzer.change_amount(meal.foods[0], more=False)
        self.assertAlmostEqual(half.gl, 14.45)
        self.assertEqual(half.risk.level, "Medium")
        unsafe = analyzer._analyze_food(FoodItem("<i>zzz</i>", 1, "<i>"), FoodRecord("<i>", 1, 1))
        page = report.render_foods([unsafe]) + report.render_plate([unsafe])
        self.assertNotIn("<i>zzz", page)
        self.assertNotIn("<i></", page)

    @patch.object(analyzer, "find_food", return_value=None)
    @patch.object(analyzer, "parse_meal", return_value=[FoodItem("zzz")])
    def test_unknown_meal_gets_no_risk_level(self, *_):
        message, foods = list(ui.look_up(lambda: analyzer.analyze_meal("zzz", "any")))[-1]
        self.assertIn("zzz", message)
        self.assertNotIn("verdict", report.render_foods(foods))

    @patch.object(analyzer, "find_food")
    @patch.object(meal_parser, "_client_for", side_effect=ValueError("OPENAI_API_KEY"))
    def test_ai_failure_shows_no_score_or_internals(self, _, find_food):
        with self.assertLogs(meal_parser.logger, "ERROR"):
            find = lambda: analyzer.analyze_meal("rice", "gpt-4o-mini")
            html, foods = list(ui.look_up(find))[-1]
        self.assertEqual(foods, [])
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

    @patch.object(analyzer, "find_food", return_value=FoodRecord("Bread", 50, 5))
    @patch.object(analyzer, "parse_photo", return_value=[FoodItem("bread", 1, "slice", grams_each=40)])
    def test_photo_without_barcode_goes_to_ai(self, *_):
        meal = analyzer.analyze_photo(Image.new("RGB", (300, 300), "green"))
        self.assertAlmostEqual(meal.carbs, 20)  # 40 g, not the usual 30 g slice
        two = analyzer.change_amount(meal.foods[0], more=True)
        self.assertAlmostEqual(two.carbs, 40)

    @patch.object(analyzer, "find_barcode")
    def test_a_scanned_loaf_starts_at_one_serving(self, find_barcode):
        find_barcode.return_value = FoodRecord("BREAD", 50, 5, 56, "g", "2 SLICES")
        food = analyzer.analyze_barcode("1").foods[0]
        self.assertEqual((portions.describe(food.item), food.grams), ("2 slices", 56))
        food = analyzer.change_amount(food, more=False)
        self.assertEqual((portions.describe(food.item), food.grams), ("1 slice", 28))


class PortionsTest(unittest.TestCase):
    def test_reads_package_servings(self):
        for text, expected in [
            ("2 SLICES", (2, "slice")), ("1/2 CUP", (0.5, "cup")),
            ("15 chips", (1, "serving")), ("1/0 cup", (1, "serving")), ("", (1, "serving")),
        ]:  # fmt: skip
            self.assertEqual(portions.read_serving(text), expected)

    def test_steps_stay_simple_and_never_reach_zero(self):
        for quantity, unit, less, more in [
            (1, "slice", 0.5, 2), (0.5, "slice", 0.5, 1), (1, "cup", 0.5, 1.5),
            (20, "can", 19, 20), (100, "g", 90, 150), (10, "g", 10, 20),
        ]:  # fmt: skip
            self.assertEqual(portions.step(quantity, unit, more=False), less)
            self.assertEqual(portions.step(quantity, unit, more=True), more)


class PlateTest(unittest.TestCase):
    def test_new_foods_join_the_plate_and_can_be_changed(self):
        def food(name):
            return analyzer._analyze_food(FoodItem(name, 1, "slice"), FoodRecord(name, 50, 5))

        def tap(foods, action, index):
            event = unittest.mock.Mock(_data={"action": action, "food": index})
            return ui.change_plate(foods, event)[0]

        plate = ui.add_to_plate([food("bread")], [food("cake")], "")[0]
        self.assertEqual([f.item.name for f in plate], ["bread", "cake"])
        self.assertEqual([f.item.quantity for f in tap(plate, "more", 1)], [1, 2])
        self.assertEqual([f.item.name for f in tap(plate, "remove", 0)], ["cake"])
        for index in (-1, 2, "0", None):  # comes from the browser
            self.assertEqual(tap(plate, "remove", index), plate)
        full = [food("bread")] * ui.MAX_FOODS
        self.assertEqual(ui.add_to_plate(full, [food("cake")], "")[0], full)


if __name__ == "__main__":
    unittest.main()

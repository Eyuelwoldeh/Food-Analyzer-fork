"""Render a MealResult as HTML. All outside text is escaped."""

import math
from html import escape

from .analyzer import FoodResult, MealResult, halve_biggest_food
from .nutrition import HIGH, HIGH_GL, LOW, MEDIUM, MEDIUM_GL, VERY_HIGH, VERY_HIGH_GL

# Describes what the meal may do, without judging the person eating it.
HEADLINES = {
    LOW: "Gentle on blood sugar",
    MEDIUM: "Expect a moderate rise",
    HIGH: "Likely to raise blood sugar a lot",
    VERY_HIGH: "Likely to raise blood sugar sharply",
}
SCALE_MAX_GL = 40

SHARE_COLORS = 6  # .share-0 to .share-5 in style.css

CUTLERY = """
<g class="cutlery"><path d="M22 62v32a11 11 0 0 0 22 0V62M33 62v116"/>
<path d="M291 178V62c-13 8-17 30-17 56h17"/></g>"""


def render_empty() -> str:
    return _message_card(
        "Your plate is empty",
        "Describe a meal, scan a barcode, or take a photo of your food.",
    )


def render_loading() -> str:
    return _message_card("Looking up your foods…", "This takes a few seconds.")


def render_message(text: str) -> str:
    return f'<p class="notice" role="alert">{escape(text)}</p>'


def describe(meal: MealResult) -> str:
    """The meal as text, so people can correct what a photo got wrong."""
    return ", ".join(
        f"{food.item.quantity:g} {food.item.unit} {food.item.name}" for food in meal.foods
    )


def render_meal(meal: MealResult) -> str:
    notices = "".join(render_message(warning) for warning in meal.warnings)
    if not meal.foods:  # never show a verdict for a meal we know nothing about
        return notices
    return f"""{notices}
<section class="result">
  <div class="cloth">{_plate(meal)}</div>
  <div class="words">{_verdict(meal)}{_scale(meal)}{_suggestion(meal)}</div>
</section>
{_food_table(meal)}{_EXPLAINER}"""


_EXPLAINER = """
<details class="explainer"><summary>What is glycemic load?</summary>
<p>It estimates how much a portion of food raises blood sugar. It combines how fast
the food's carbs are absorbed (its glycemic index, or GI) with how many grams of carbs
are on your plate. A small portion of a fast carb can still have a low load.</p></details>"""


def _message_card(title: str, text: str) -> str:
    return f"""
<section class="result">
  <div class="cloth">{_plate_svg("", "An empty plate")}</div>
  <div class="words"><h2>{title}</h2><p>{text}</p></div>
</section>"""


def _css_class(level: str) -> str:
    return "level-" + level.lower().replace(" ", "-")


def _plate(meal: MealResult) -> str:
    """The plate is a ring chart: each food's share of the glycemic load."""
    wedges = labels = ""
    start = 0.0
    for index, food in enumerate(meal.foods):
        share = food.gl / meal.gl * 100 if meal.gl else 0
        if share:
            wedges += (
                f'<circle class="wedge share-{index % SHARE_COLORS}" cx="160" cy="120" '
                f'r="62" pathLength="100" stroke-dasharray="{share:.2f} 100" '
                f'stroke-dashoffset="{-start:.2f}" transform="rotate(-90 160 120)"/>'
            )
        if share >= 8:  # narrower wedges cannot hold a number
            angle = math.radians((start + share / 2) * 3.6 - 90)
            x, y = 160 + 62 * math.cos(angle), 120 + 62 * math.sin(angle)
            labels += f'<text class="share-load" x="{x:.1f}" y="{y:.1f}">{food.gl:.0f}</text>'
        start += share
    center = f"""
<text class="load" x="160" y="118">{meal.gl:.0f}</text>
<text class="load-label" x="160" y="138">load</text>"""
    label = f"Glycemic load {meal.gl:.0f}. " + ", ".join(
        f"{food.item.name} {food.gl:.0f}" for food in meal.foods
    )
    return _plate_svg(wedges + labels + center, label)


def _plate_svg(contents: str, label: str) -> str:
    return f"""
<svg class="plate" viewBox="0 0 320 240" role="img" aria-label="{escape(label)}">
{CUTLERY}<circle class="rim" cx="160" cy="120" r="104"/>
<circle class="well" cx="160" cy="120" r="84"/>{contents}</svg>"""


def _verdict(meal: MealResult) -> str:
    level = meal.risk.level
    reason = f" Mainly: {escape(meal.risk.reason)}." if meal.risk.reason else ""
    return f"""
<h2 class="verdict">{HEADLINES[level]}</h2>
<p><strong class="{_css_class(level)}">{level} impact.</strong>{reason}
This meal has about {meal.carbs:.0f} g of carbs, including {meal.sugar:.0f} g of sugar.</p>"""


def _scale(meal: MealResult) -> str:
    position = min(meal.gl / SCALE_MAX_GL, 1) * 100
    starts = {LOW: 0, MEDIUM: MEDIUM_GL, HIGH: HIGH_GL, VERY_HIGH: VERY_HIGH_GL}
    zones = "".join(
        f'<span class="{_css_class(level)}">{level}<small>{start}+</small></span>'
        for level, start in starts.items()
    )
    return f"""
<div class="scale" role="img" aria-label="Glycemic load {meal.gl:.1f} on a scale where 10 is medium, 20 is high and 30 is very high">
  <i style="left:{position:.1f}%"></i><div class="zones">{zones}</div>
</div>"""


def _suggestion(meal: MealResult) -> str:
    if meal.gl < MEDIUM_GL:
        return ""
    smaller = halve_biggest_food(meal)
    return f"""
<p>With half the {escape(smaller.food.item.name)}, the load would be
{smaller.gl:.1f} ({smaller.level.lower()}).</p>"""


def _food_table(meal: MealResult) -> str:
    rows = "".join(_food_row(food, i) for i, food in enumerate(meal.foods))
    return f"""
<div class="table-wrap"><table>
<thead><tr><th>Food</th><th>Carbs</th><th>Sugar</th>
<th><abbr title="Glycemic index">GI</abbr></th><th>Load</th><th>Impact</th></tr></thead>
<tbody>{rows}</tbody>
<tfoot><tr><th>Whole meal</th><td>{meal.carbs:.1f} g</td><td>{meal.sugar:.1f} g</td>
<td></td><td>{meal.gl:.1f}</td><td>{meal.risk.level}</td></tr></tfoot></table></div>"""


def _food_row(food: FoodResult, index: int) -> str:
    item = food.item
    return f"""<tr>
<th><span class="swatch share-{index % SHARE_COLORS}"></span><span class="name">{escape(item.name)}</span>, {item.quantity:g} {escape(item.unit)}
<small>USDA entry: {escape(food.usda_match)}</small></th>
<td>{food.carbs:.1f} g</td><td>{food.sugar:.1f} g</td><td>{food.gi}</td><td>{food.gl:.1f}</td>
<td title="{escape(food.risk.reason)}">{food.risk.level}</td></tr>"""

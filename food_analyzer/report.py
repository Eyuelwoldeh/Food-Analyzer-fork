"""Render the page's content as HTML. All outside text is escaped."""

import math
from html import escape

from . import portions
from .analyzer import FoodResult, MealResult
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

DRAWINGS = {
    "rice": """<ellipse cx="60" cy="55" rx="50" ry="34" fill="#c9b98f"/>
<ellipse cx="60" cy="47" rx="50" ry="34" fill="#f7f0df" stroke="#c9b98f" stroke-width="2"/>
<path d="M34 40l8 3M52 30l3 7M70 36l8-3M84 48l-7 4M62 48l8 2M44 54l7-4M56 63l8 2M74 62l5-6M32 52l3 6M60 40l-7 2"
stroke="#c9b98f" stroke-width="4" stroke-linecap="round"/>""",
    "banana": """<path d="M14 72c36 14 72-6 86-50 2-8 10-8 11 2 1 46-46 78-92 62-10-4-12-16-5-14z" fill="#d79a12"/>
<path d="M16 71c36 11 72-8 87-49 3-6 8-5 8 3-6 40-46 68-90 57-8-3-10-13-5-11z" fill="#ffd23f"/>
<path d="M100 24l3-13 8 1-1 13z" fill="#6b4a12"/>""",
    "coke": """<circle cx="60" cy="50" r="41" fill="#d8c8c2"/><circle cx="60" cy="50" r="34" fill="#3b140c"/>
<path d="M36 40a27 27 0 0 1 25-17" fill="none" stroke="#8a4a35" stroke-width="4" stroke-linecap="round"/>
<rect x="42" y="42" width="20" height="20" rx="4" transform="rotate(18 52 52)" fill="#a8705c"/>
<rect x="63" y="34" width="17" height="17" rx="4" transform="rotate(-24 71 42)" fill="#94604d"/>""",
}


def render_status(text: str, problem: bool = False) -> str:
    """A short message next to the buttons, also read out by screen readers."""
    kind = "problem" if problem else "note"
    return f'<p class="{kind}" role="{"alert" if problem else "status"}">{escape(text)}</p>'


def render_loading() -> str:
    """Covers the page while food is looked up. Shown by LOADING_JS in ui.py."""
    return """<div role="status"><svg viewBox="0 0 160 160" aria-hidden="true">
<circle class="rim" cx="80" cy="80" r="76"/><circle class="track" cx="80" cy="80" r="50"/>
<circle class="turning" cx="80" cy="80" r="50" pathLength="100" stroke-dasharray="28 100"/></svg>
<p>Working on your meal numbers…</p><small>This can take a few seconds.</small></div>"""


def render_examples(examples: dict[str, str]) -> str:
    tiles = "".join(
        f'<button data-do="example" data-food="{index}">'
        f'<svg viewBox="0 0 120 100" aria-hidden="true">{DRAWINGS[name]}</svg>{escape(name.title())}</button>'
        for index, name in enumerate(examples)
    )
    return f'<h2>Or try one of these</h2><div class="tiles">{tiles}</div>'


def render_plate(foods: list[FoodResult]) -> str:
    if foods:
        return _plate(MealResult(foods))
    words = """<text class="empty" x="160" y="116">Your plate</text>
<text class="empty" x="160" y="138">is empty</text>"""
    return _plate_svg(words, "An empty plate")


def render_prompt(foods: list[FoodResult]) -> str:
    """The heading above the ways to add food."""
    return "<h2>Did you have anything else?</h2>" if foods else "<h1>What are you eating?</h1>"


def render_foods(foods: list[FoodResult], new_from: int | None = None) -> str:
    """The verdict, the numbers and each food's portion. Foods from `new_from` on were just added."""
    if not foods:  # never show a verdict for a meal we know nothing about
        return ""
    meal = MealResult(foods)
    rows = "".join(
        _portion_row(food, index, new=index == new_from) for index, food in enumerate(foods)
    )
    return f"""{_verdict(meal)}{_scale(meal)}{_food_table(meal)}
<ul class="foods">{rows}</ul>{_EXPLAINER}"""


def _portion_row(food: FoodResult, index: int, new: bool) -> str:
    name = escape(food.item.name)
    amount = escape(portions.describe(food.item))
    weight = "" if food.item.unit in ("g", "ml") else f"<small>about {food.grams:.0f} g</small>"
    serving = food.record.serving_text
    hint = ""
    if food.item.unit == "serving" and serving:
        hint = f" One serving is {escape(serving.lower())}."
    smallest = "disabled" if food.item.quantity <= _least(food.item.unit) else ""
    return f"""<li{' class="new"' if new else ""}>
<div class="about"><span class="swatch share-{index % SHARE_COLORS}"></span><b class="name">{name}</b>
<button class="remove" data-do="remove" data-food="{index}" aria-label="Remove {name}">Remove</button></div>
<p>How much did you eat?{hint}</p>
<div class="amount" role="group" aria-label="Amount of {name}">
<button data-do="less" data-food="{index}" aria-label="Less {name}, now {amount}" {smallest}><i>&minus;</i> Less</button>
<div class="now"><b>{amount}</b>{weight}</div>
<button data-do="more" data-food="{index}" aria-label="More {name}, now {amount}"><i>+</i> More</button></div></li>"""


def _least(unit: str) -> float:
    return 10 if unit in ("g", "ml") else 0.5


_EXPLAINER = """
<p class="explainer"><b>Glycemic load</b> estimates how much a portion of food raises blood sugar. It combines how fast
the food's carbs are absorbed (its glycemic index, or GI) with how many grams of carbs
are on your plate. A small portion of a fast carb can still have a low load.</p>"""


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
<h1 class="verdict">{HEADLINES[level]}</h1>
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
<th><span class="swatch share-{index % SHARE_COLORS}"></span><span class="name">{escape(item.name)}</span>, {escape(portions.describe(item))}
<small>USDA entry: {escape(food.record.description)}</small></th>
<td>{food.carbs:.1f} g</td><td>{food.sugar:.1f} g</td><td>{food.gi}</td><td>{food.gl:.1f}</td>
<td title="{escape(food.risk.reason)}">{food.risk.level}</td></tr>"""

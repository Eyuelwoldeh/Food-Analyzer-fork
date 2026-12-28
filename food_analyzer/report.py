"""Render a MealResult as HTML. All outside text is escaped."""

from html import escape

from .analyzer import FoodResult, MealResult
from .nutrition import HIGH_GL, MEDIUM_GL, VERY_HIGH_GL, Risk

EMPTY = '<p class="empty">Describe a meal to see its glycemic load and sugar.</p>'
SCALE_MAX_GL = 40


def render_message(text: str) -> str:
    return f'<p class="notice" role="alert">{escape(text)}</p>'


def render_meal(meal: MealResult) -> str:
    notices = "".join(render_message(warning) for warning in meal.warnings)
    if not meal.foods:  # never show "low risk" for a meal we know nothing about
        return notices
    return notices + _verdict(meal) + _scale(meal) + _table(meal)


def _css_class(risk: Risk) -> str:
    return "risk-" + risk.level.lower().replace(" ", "-")


def _verdict(meal: MealResult) -> str:
    reason = f" Main reason: {escape(meal.risk.reason)}." if meal.risk.reason else ""
    return f"""
<h2 class="verdict {_css_class(meal.risk)}">{meal.risk.level} risk</h2>
<p class="summary">Glycemic load {meal.gl:.1f}, {meal.carbs:.1f} g carbs, {meal.sugar:.1f} g sugar.{reason}</p>"""


def _scale(meal: MealResult) -> str:
    """Each food's share of the load, laid along the risk scale."""
    top = max(SCALE_MAX_GL, meal.gl)
    segments = "".join(
        f'<span style="width:{food.gl / top * 100:.2f}%" '
        f'title="{escape(food.item.name)}: {food.gl:.1f}"></span>'
        for food in meal.foods
    )
    starts = [0, MEDIUM_GL, HIGH_GL, VERY_HIGH_GL, top]
    names = ["Low", "Medium", "High", "Very high"]
    zones = "".join(
        f'<span class="{_css_class(Risk(name))}" '
        f'style="width:{(end - start) / top * 100:.2f}%">{name}<br>{start:g}+</span>'
        for name, start, end in zip(names, starts, starts[1:])
    )
    return f"""
<div class="scale" role="img" aria-label="Glycemic load {meal.gl:.1f}, {meal.risk.level} risk">
  <div class="scale-foods">{segments}</div>
  <div class="scale-zones">{zones}</div>
</div>"""


def _table(meal: MealResult) -> str:
    rows = "".join(_row(food) for food in meal.foods)
    return f"""
<div class="table-wrap"><table>
<thead><tr><th>Food</th><th>Amount</th><th>Carbs</th><th>Sugar</th>
<th>GI</th><th>GL</th><th>Risk</th></tr></thead>
<tbody>{rows}</tbody></table></div>"""


def _row(food: FoodResult) -> str:
    return f"""<tr>
<td>{escape(food.item.name)}<small>USDA: {escape(food.usda_match)}</small></td>
<td>{food.item.quantity:g} {escape(food.item.unit)}</td>
<td>{food.carbs:.1f} g</td><td>{food.sugar:.1f} g</td>
<td>{food.gi}</td><td>{food.gl:.1f}</td>
<td class="{_css_class(food.risk)}">{food.risk.level}<small>{escape(food.risk.reason)}</small></td>
</tr>"""

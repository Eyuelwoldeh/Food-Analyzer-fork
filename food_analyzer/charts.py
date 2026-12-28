"""Matplotlib chart of the meal totals."""

from matplotlib.figure import Figure

INK = "#17383D"
BAR = "#2C6E9B"


def nutrition_chart(carbs: float, sugar: float, gl: float) -> Figure:
    # Figure, not pyplot: pyplot keeps global state shared between requests.
    figure = Figure(figsize=(7, 2.4), layout="constrained")
    axes = figure.subplots()
    bars = axes.barh(
        ["Carbs (g)", "Sugar (g)", "Glycemic load"], [carbs, sugar, gl],
        color=BAR, height=0.55,
    )
    axes.bar_label(bars, fmt="%.1f", padding=5, color=INK)
    axes.set_title("Meal totals", loc="left", color=INK)
    axes.invert_yaxis()
    axes.margins(x=0.12)
    axes.xaxis.set_visible(False)
    axes.tick_params(left=False, labelcolor=INK)
    axes.spines[["top", "right", "bottom"]].set_visible(False)
    axes.spines["left"].set_color("#B8C7C9")
    return figure

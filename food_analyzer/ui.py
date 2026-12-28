"""Gradio web page."""

from pathlib import Path

import gradio as gr

from . import config, report
from .analyzer import analyze_meal
from .charts import nutrition_chart
from .usda import UsdaError

INTRO = """
# Diabetes food analyzer
Type what you're eating. Each food is matched to USDA nutrition data to estimate
the meal's glycemic load and sugar.
"""
DISCLAIMER = "These are estimates based on typical portions, not medical advice."
EXAMPLES = ["1 slice bread and 1 baked potato and 1 coke", "1 cup rice", "banana"]
THEME = gr.themes.Soft(
    primary_hue="sky",
    neutral_hue="slate",
    # Atkinson Hyperlegible was drawn for low-vision readers.
    font=[gr.themes.GoogleFont("Atkinson Hyperlegible"), "system-ui", "sans-serif"],
).set(
    button_primary_background_fill="*primary_700",
    button_primary_background_fill_hover="*primary_800",
)


def analyze(text: str, model: str):
    """Return the report HTML and an update for the chart."""
    no_chart = gr.update(value=None, visible=False)
    if not text or not text.strip():
        return report.render_message("Enter at least one food."), no_chart
    try:
        meal = analyze_meal(text.strip(), model)
    except UsdaError as error:
        return report.render_message(str(error)), no_chart
    if not meal.foods:
        return report.render_meal(meal), no_chart
    chart = nutrition_chart(meal.carbs, meal.sugar, meal.gl)
    return report.render_meal(meal), gr.update(value=chart, visible=True)


def build_app() -> gr.Blocks:
    with gr.Blocks(title="Diabetes food analyzer") as app:
        gr.Markdown(INTRO, elem_classes="intro")
        with gr.Row():
            with gr.Column(scale=2):
                meal = gr.Textbox(label="Your meal", placeholder=EXAMPLES[0])
                model = gr.Dropdown(
                    config.MODEL_OPTIONS, value=config.OPENAI_MODEL, label="AI model"
                )
                button = gr.Button("Analyze meal", variant="primary")
                gr.Examples(EXAMPLES, inputs=meal, label="Try one")
            with gr.Column(scale=4):
                result = gr.HTML(report.EMPTY, elem_classes="report")
                chart = gr.Plot(show_label=False, visible=False)
        gr.Markdown(DISCLAIMER)
        gr.on([button.click, meal.submit], analyze, [meal, model], [result, chart])
    return app


def launch() -> None:
    build_app().launch(
        inbrowser=True,
        server_name="127.0.0.1",
        theme=THEME,
        css_paths=Path(__file__).with_name("style.css"),
    )

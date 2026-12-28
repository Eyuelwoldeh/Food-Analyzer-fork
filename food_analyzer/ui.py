"""Gradio web page."""

from pathlib import Path

import gradio as gr

from . import config, report
from .analyzer import analyze_meal
from .usda import UsdaError

INTRO = """
<h1>What are you eating?</h1>
<p>Describe a meal to see how it may affect your blood sugar.</p>
"""
DISCLAIMER = (
    "<p>Estimates from USDA nutrition data and typical portions. "
    "This is not medical advice, so please don't use it to dose insulin.</p>"
)
EXAMPLES = {
    "Bread, potato and a coke": "1 slice bread and 1 baked potato and 1 coke",
    "A cup of rice": "1 cup rice",
    "A banana": "1 banana",
}
THEME = gr.themes.Base(
    # Atkinson Hyperlegible was drawn for low-vision readers.
    font=[
        gr.themes.GoogleFont("Atkinson Hyperlegible", weights=(400, 700)),
        "system-ui",
        "sans-serif",
    ],
)


def analyze(text: str, model: str):
    """Yield a loading state, then the report HTML."""
    if not text or not text.strip():
        yield report.render_message("Type at least one food, such as “1 banana”.")
        return
    yield report.render_loading()
    try:
        yield report.render_meal(analyze_meal(text.strip(), model))
    except UsdaError as error:
        yield report.render_message(str(error))


def build_app() -> gr.Blocks:
    with gr.Blocks(title="Diabetes food analyzer") as app:
        gr.HTML(INTRO, elem_id="intro")
        with gr.Row(elem_id="ask"):
            meal = gr.Textbox(
                label="Your meal",
                show_label=False,
                container=False,
                placeholder="2 slices of toast and an orange juice",
                scale=5,
                max_lines=1,
            )
            button = gr.Button("Check meal", variant="primary", scale=1)
        with gr.Row(elem_id="examples"):
            gr.HTML("Examples:", elem_id="examples-label")
            examples = [(gr.Button(label, size="sm"), text) for label, text in EXAMPLES.items()]
        result = gr.HTML(report.render_empty(), elem_id="report")
        with gr.Accordion("Settings", open=False, elem_id="settings"):
            model = gr.Dropdown(
                config.MODEL_OPTIONS,
                value=config.OPENAI_MODEL,
                label="AI model that reads your meal",
            )
        gr.HTML(DISCLAIMER, elem_id="disclaimer")

        run = {"fn": analyze, "inputs": [meal, model], "outputs": result, "show_progress": "hidden"}
        gr.on([button.click, meal.submit], **run)
        for example, text in examples:
            example.click(lambda text=text: text, outputs=meal, show_progress="hidden").then(**run)
    return app


def launch() -> None:
    build_app().launch(
        inbrowser=True,
        server_name="127.0.0.1",
        theme=THEME,
        css_paths=Path(__file__).with_name("style.css"),
    )

"""Gradio web page."""

from collections.abc import Callable
from pathlib import Path

import gradio as gr
from PIL import Image, UnidentifiedImageError

from . import config, report
from .analyzer import analyze_meal, analyze_photo
from .meal_parser import MealParseError
from .usda import UsdaError

INTRO = """
<h1>What are you eating?</h1>
<p>Describe or scan a meal to see how it may affect your blood sugar.</p>
"""
DISCLAIMER = (
    "<p>Estimates from USDA nutrition data and typical portions. "
    "This is not medical advice, so please don't use it to dose insulin.</p>"
)
PHOTO_NOTE = (
    "<p>Scan a barcode or photograph your meal. Meal photos are sent to OpenAI to identify the food. "
    "Photos with a barcode are not.</p>"
)
# Makes phones open the back camera directly instead of the photo library.
OPEN_CAMERA_JS = """() => {
  // Gradio puts the file input just before its button.
  document.querySelector("input:has(+ #take-photo)").setAttribute("capture", "environment");
}"""
EXAMPLES = {
    "Bread, potato and a coke": "1 slice bread and 1 baked potato and 1 coke",
    "A cup of rice": "1 cup rice",
    "A banana": "1 banana",
}
STYLE_FILE = Path(__file__).with_name("style.css")
MAX_MEAL_LENGTH = 500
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
    if len(text) > MAX_MEAL_LENGTH:
        yield report.render_message("That's too long. Try one meal at a time.")
        return
    yield report.render_loading()
    try:
        yield report.render_meal(analyze_meal(text.strip(), model))
    except (MealParseError, UsdaError) as error:
        yield report.render_message(str(error))


def scan(path: str):
    """Yield updates for the meal box and the report as a photo is read."""
    yield gr.skip(), report.render_loading()
    try:
        with Image.open(path) as photo:
            photo.draft("RGB", (3000, 3000))  # decode huge JPEGs smaller, to save memory
            meal = analyze_photo(photo)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        message = "We couldn't open that photo. Try another one, or type your meal instead."
        yield gr.skip(), report.render_message(message)
        return
    except (MealParseError, UsdaError) as error:
        yield gr.skip(), report.render_message(str(error))
        return
    yield report.describe(meal), report.render_meal(meal)


def build_app(
    refusal: Callable[[str], str | None] | None = None, header: str = ""
) -> gr.Blocks:
    """Build the page.

    The hosted version passes `refusal`, which gets the user's ID before each
    check and returns a message if it is not allowed, and account links to show.
    """
    hosted = refusal is not None

    def check_text(text: str, model: str, request: gr.Request):
        # An empty box costs nothing, so it should not use up a check.
        reason = refusal(request.username) if hosted and text.strip() else None
        if reason:
            yield report.render_message(reason)
        else:
            yield from analyze(text, model)

    def check_photo(path: str, request: gr.Request):
        try:
            reason = refusal(request.username) if hosted else None
            if reason:
                yield gr.skip(), report.render_message(reason)
            else:
                yield from scan(path)
        finally:
            Path(path).unlink(missing_ok=True)  # Gradio's copy, not the original

    with gr.Blocks(title="Diabetes food analyzer", analytics_enabled=not hosted) as app:
        if header:
            gr.HTML(header, elem_id="account")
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
        with gr.Row(elem_id="scan"):
            take = gr.UploadButton("Take a photo", file_types=["image"], elem_id="take-photo")
            choose = gr.UploadButton("Choose a photo", file_types=["image"])
        gr.HTML(PHOTO_NOTE, elem_id="photo-note")
        result = gr.HTML(report.render_empty(), elem_id="report")
        with gr.Accordion("Settings", open=False, elem_id="settings", visible=not hosted):
            model = gr.Dropdown(
                [config.OPENAI_MODEL] if hosted else config.MODEL_OPTIONS,
                value=config.OPENAI_MODEL,
                label="AI model that reads your meal",
            )
        gr.HTML(DISCLAIMER, elem_id="disclaimer")

        run = {"fn": check_text, "inputs": [meal, model], "outputs": result, "show_progress": "hidden"}
        gr.on([button.click, meal.submit], **run)
        for photo in (take, choose):
            photo.upload(check_photo, photo, [meal, result], show_progress="hidden")
        app.load(js=OPEN_CAMERA_JS)
        for example, text in examples:
            example.click(lambda text=text: text, outputs=meal, show_progress="hidden").then(**run)
    # Gradio's default handles one meal at a time for everybody.
    app.queue(default_concurrency_limit=4)
    return app


def launch() -> None:
    build_app().launch(
        inbrowser=True,
        theme=THEME,
        css_paths=STYLE_FILE,
    )

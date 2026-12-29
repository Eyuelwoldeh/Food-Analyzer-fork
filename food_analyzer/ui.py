"""Gradio web page."""

from collections.abc import Callable
from pathlib import Path

import gradio as gr
from PIL import Image, UnidentifiedImageError

from . import config, report
from .analyzer import (
    FoodResult,
    MealResult,
    analyze_barcode,
    analyze_meal,
    analyze_photo,
    change_amount,
)
from .meal_parser import MealParseError
from .scanner import read_barcode
from .usda import UsdaError

DISCLAIMER = (
    "<p>Estimates from USDA nutrition data and typical portions. "
    "This is not medical advice, so please don't use it to dose insulin.</p>"
)
PHOTO_NOTE = (
    "<p>We use your photos to identify the food, then delete our copy. "
    '<a href="/privacy" target="_blank">Privacy</a></p>'
)
NO_BARCODE = (
    "We couldn't see a barcode in that photo. Hold the phone steady, "
    "about a hand's width from the barcode, and try again."
)
# Makes phones open the back camera directly instead of the photo library.
OPEN_CAMERA_JS = """() => {
  // Gradio puts the file input just before its button.
  for (const id of ["photo", "barcode"])
    document.querySelector(`input:has(+ #${id})`).setAttribute("capture", "environment");
  // Sending a photo can be slow, so say so before it reaches the server.
  for (const input of document.querySelectorAll("#side input[type=file]"))
    input.addEventListener("change", () => {
      if (input.files[0]?.type.startsWith("image/"))
        document.getElementById("loading").classList.add("shown");
    });
}"""
LOADING_JS = "() => { document.getElementById('loading').classList.add('shown'); }"
LOADED_JS = "() => { document.getElementById('loading').classList.remove('shown'); }"
# Sends taps on the buttons inside our own HTML to Python.
TAPS_JS = """
let tapped = null;
element.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-do]");
  if (!button) return;
  tapped = button.dataset;
  trigger("click", { action: tapped.do, food: Number(tapped.food) });
});
watch("value", () => {
  // The buttons were just redrawn, so put the keyboard and screen reader back.
  if (tapped) {
    const same = (action) => `button[data-do="${action}"][data-food="${tapped.food}"]:enabled`;
    const button = element.querySelector(same(tapped.do)) || element.querySelector(same("more"));
    button?.focus({ preventScroll: true });
    tapped = null;
  }
  // After adding food, show the ways to add more with the result right below.
  if (element.querySelector(".new")) document.getElementById("prompt").scrollIntoView();
});
"""
# Drawing in report.py, and what it stands for.
EXAMPLES = {"rice": "1 cup rice", "banana": "1 banana", "coke": "1 can coke"}
HEAD = """<link rel="stylesheet"
href="https://fonts.googleapis.com/css2?family=Archivo:wght@900&display=swap">"""
STYLE_FILE = Path(__file__).with_name("style.css")
MAX_MEAL_LENGTH = 500
MAX_FOODS = 20
THEME = gr.themes.Base(
    # Atkinson Hyperlegible was drawn for low-vision readers.
    font=[
        gr.themes.GoogleFont("Atkinson Hyperlegible", weights=(400, 700)),
        "system-ui",
        "sans-serif",
    ],
)


def look_up(find: Callable[[], MealResult]):
    """Yield (message, foods found) while `find` runs."""
    yield report.render_status("Looking up your food…"), []
    try:
        meal = find()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        message = "We couldn't open that photo. Try another one, or type your food instead."
        yield report.render_status(message, problem=True), []
    except (MealParseError, UsdaError) as error:
        yield report.render_status(str(error), problem=True), []
    else:
        problems = "".join(report.render_status(text, problem=True) for text in meal.warnings)
        yield problems, meal.foods


def open_photo(path: str) -> Image.Image:
    photo = Image.open(path)
    photo.draft("RGB", (3000, 3000))  # decode huge JPEGs smaller, to save memory
    photo.load()
    return photo


def add_to_plate(foods: list[FoodResult], found: list[FoodResult], message: str):
    if found:
        names = ", ".join(food.item.name for food in found)
        message += report.render_status(f"Added {names}. Check how much you ate.")
        if len(foods) + len(found) > MAX_FOODS:
            message = report.render_status("Your plate is full. Remove a food first.", True)
            found = []
    return show(foods + found, message, new_from=len(foods) if found else None)


def change_plate(foods: list[FoodResult], event: gr.EventData):
    """Handle Less, More and Remove."""
    action, index = event._data.get("action"), event._data.get("food")
    if isinstance(index, int) and 0 <= index < len(foods):
        if action == "remove":
            foods = foods[:index] + foods[index + 1 :]
        elif action in ("less", "more"):
            changed = change_amount(foods[index], more=action == "more")
            foods = [*foods[:index], changed, *foods[index + 1 :]]
    return show(foods)


def show(foods: list[FoodResult], message: str = "", new_from: int | None = None):
    """Values for everything on the page that depends on the plate."""
    return (
        foods,
        report.render_plate(foods),
        report.render_prompt(foods),
        report.render_foods(foods, new_from),
        message,
        gr.update(visible=not foods),
        gr.update(visible=bool(foods)),
    )


def build_app(
    refusal: Callable[[str], str | None] | None = None, header: str = ""
) -> gr.Blocks:
    """Build the page.

    The hosted version passes `refusal`, which gets the user's ID before each
    check and returns a message if it is not allowed, and account links to show.
    """
    hosted = refusal is not None

    def allowed(find: Callable[[], MealResult], request: gr.Request):
        reason = refusal(request.username) if hosted else None
        if reason:
            yield report.render_status(reason, problem=True), []
        else:
            yield from look_up(find)

    def check_text(text: str, model: str, request: gr.Request):
        # These cost nothing, so they should not use up a check.
        if not text or not text.strip():
            message = "Type at least one food, such as “1 banana”."
            yield report.render_status(message, problem=True), []
        elif len(text) > MAX_MEAL_LENGTH:
            message = "That's too long. Try one meal at a time."
            yield report.render_status(message, problem=True), []
        else:
            yield from allowed(lambda: analyze_meal(text.strip(), model), request)

    def check_example(model: str, request: gr.Request, event: gr.EventData):
        index = event._data.get("food")
        if index in range(len(EXAMPLES)):
            yield from check_text(list(EXAMPLES.values())[index], model, request)

    def check_photo(path: str, request: gr.Request):
        try:
            yield from allowed(lambda: analyze_photo(open_photo(path)), request)
        finally:
            Path(path).unlink(missing_ok=True)  # Gradio's copy, not the original

    def check_barcode(path: str, request: gr.Request):
        try:
            barcode = read_barcode(open_photo(path))
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
            barcode = None
        finally:
            Path(path).unlink(missing_ok=True)
        if barcode:
            yield from allowed(lambda: analyze_barcode(barcode), request)
        else:  # free, and never falls back to the AI: they asked for a barcode
            yield report.render_status(NO_BARCODE, problem=True), []

    with gr.Blocks(title="Diabetes food analyzer", analytics_enabled=not hosted) as app:
        plate, found = gr.State([]), gr.State([])
        if header:
            gr.HTML(header, elem_id="account")
        with gr.Row(elem_id="table"):
            with gr.Column(elem_id="cloth"):
                drawing = gr.HTML(report.render_plate([]), elem_id="plate")
            with gr.Column(elem_id="side"):
                prompt = gr.HTML(report.render_prompt([]), elem_id="prompt")
                with gr.Row(elem_id="scan"):
                    images = {"file_types": ["image"], "min_width": 0}
                    photo = gr.UploadButton("Photo of food", elem_id="photo", **images)
                    barcode = gr.UploadButton("Barcode", elem_id="barcode", **images)
                with gr.Row(elem_id="ask"):
                    meal = gr.Textbox(
                        label="Type a food",
                        show_label=False,
                        container=False,
                        placeholder="Or type it: 1 banana",
                        scale=5,
                        max_lines=1,
                    )
                    button = gr.Button("Add food", variant="primary", scale=1)
                status = gr.HTML(elem_id="status")
                saved = gr.UploadButton("Use a photo you already have", elem_id="saved", **images)
                examples = gr.HTML(
                    report.render_examples(EXAMPLES), elem_id="examples", js_on_load=TAPS_JS
                )
                details = gr.HTML(elem_id="report", js_on_load=TAPS_JS)
                restart = gr.Button("Start a new meal", elem_id="restart", visible=False)
                gr.HTML(PHOTO_NOTE, elem_id="photo-note")
        if hosted:  # kept on the server, so customers can't see or change it
            model = gr.State(config.OPENAI_MODEL)
        else:
            with gr.Accordion("Settings", open=False, elem_id="settings"):
                model = gr.Dropdown(
                    config.MODEL_OPTIONS,
                    value=config.OPENAI_MODEL,
                    label="AI model that reads your meal",
                )
        gr.HTML(DISCLAIMER, elem_id="disclaimer")
        gr.HTML(report.render_loading(), elem_id="loading")

        page = [plate, drawing, prompt, details, status, examples, restart]
        quiet = {"show_progress": "hidden"}
        # One at a time, so that quick taps on Less and More are all counted.
        in_turn = {**quiet, "concurrency_limit": 1, "concurrency_id": "plate"}
        started = [button.click, meal.submit, examples.click]
        gr.on([*started, photo.upload, saved.upload, barcode.upload], js=LOADING_JS, **quiet)
        lookups = [
            gr.on([button.click, meal.submit], check_text, [meal, model], [status, found], **quiet),
            examples.click(check_example, model, [status, found], **quiet),
            photo.upload(check_photo, photo, [status, found], **quiet),
            saved.upload(check_photo, saved, [status, found], **quiet),
            barcode.upload(check_barcode, barcode, [status, found], **quiet),
        ]
        for lookup in lookups:
            # A separate step, so that portions changed during a slow lookup are kept.
            lookup.then(add_to_plate, [plate, found, status], page, **in_turn).then(
                lambda text, foods: "" if foods else text, [meal, found], meal, **quiet
            ).then(js=LOADED_JS, **quiet)
        details.click(change_plate, plate, page, trigger_mode="multiple", **in_turn)
        restart.click(lambda: show([]), None, page, **in_turn)
        app.load(js=OPEN_CAMERA_JS)
    # Gradio's default handles one meal at a time for everybody.
    app.queue(default_concurrency_limit=4)
    return app


def launch() -> None:
    build_app().launch(
        inbrowser=True,
        theme=THEME,
        css_paths=STYLE_FILE,
        head=HEAD,
    )

# Food Analyzer

A web app that estimates the glycemic load and sugar content of a meal. Type
"1 slice bread and 1 baked potato and 1 coke" and it reads the foods with an
LLM, looks each one up in USDA FoodData Central, and rates the meal.

Results are estimates, not medical advice.

## Run it

```bash
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env           # then add your keys
python app.py
```

It opens at http://127.0.0.1:7860. Python 3.10 or newer is required.

`USDA_API_KEY` is [free](https://fdc.nal.usda.gov/api-key-signup). Left blank, the
app uses USDA's shared demo key, which allows only about 10 lookups a day.

`OPENAI_API_KEY` is needed for `gpt-4o-mini`. To run without it, install
[Ollama](https://ollama.com), run `ollama pull deepseek-coder-v2`, and pick that
model on the page. Without either, the whole input is looked up as one food.

## Layout

| File | Job |
|------|-----|
| `app.py` | Starts the app |
| `food_analyzer/config.py` | Keys, URLs, model names |
| `food_analyzer/meal_parser.py` | Text to food items, via the LLM |
| `food_analyzer/usda.py` | USDA lookup |
| `food_analyzer/nutrition.py` | Portions, glycemic index and load, risk rules |
| `food_analyzer/analyzer.py` | Runs the steps in order |
| `food_analyzer/report.py`, `charts.py`, `style.css` | How results look |
| `food_analyzer/ui.py` | The web page |
| `notebooks/Food_Analyzer.ipynb` | The original notebook, for reference |

## How it is calculated

Glycemic load = glycemic index × carbs (g) / 100. Under 10 is low, 10 medium,
20 high and 30 very high. 30 g of sugar or more is always very high. Drinks are
rated on sugar alone. Foods missing from the glycemic index table use 50.

## Tests

```bash
python -m unittest
```

# Food Analyzer

A web app that estimates the glycemic load and sugar content of a meal. Type
"1 slice bread and 1 baked potato and 1 coke" and it reads the foods with an
LLM, looks each one up in USDA FoodData Central, and rates the meal.

You can also scan a product barcode or photograph the meal, add more foods the same
way, and tap Less or More to match how much you ate. Barcodes are read by
the app itself. Meal photos are sent to OpenAI, so they need `OPENAI_API_KEY`.

Results are estimates, not medical advice.

## Run it

```bash
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env           # then add your keys
python app.py
```

It opens at http://127.0.0.1:7860. Python 3.11 or newer is required.

`USDA_API_KEY` is [free](https://fdc.nal.usda.gov/api-key-signup). Left blank, the
app uses USDA's shared demo key, which allows only about 10 lookups a day.

`OPENAI_API_KEY` is needed for `gpt-4o-mini`. To run without it, install
[Ollama](https://ollama.com), run `ollama pull deepseek-coder-v2`, and pick that
model on the page. One of the two is required.

If something is misconfigured, visitors see a short, plain message. The technical
cause is printed in the terminal running the app.

### Use it on a phone

By default only the computer running the app can open it. To allow phones on the
same Wi-Fi, start it with `GRADIO_SERVER_NAME` set to `0.0.0.0`:

```bash
GRADIO_SERVER_NAME=0.0.0.0 python app.py                  # Mac, Linux
$env:GRADIO_SERVER_NAME="0.0.0.0"; python app.py          # Windows PowerShell
```

Then open `http://<computer's IP address>:7860` on the phone. There is no login,
so anyone on that network can use the app and your API keys' quota.

## Put it online with subscriptions

`app.py` has no login and is for your own computer. `web.py` is the version for
customers: Google or email sign-in, a 30-day free trial, monthly payment and 30 meal checks a
day. **[docs/deploy.md](docs/deploy.md)** has the setup steps. Everything happens in a
browser, so it can be done from any computer.

## Layout

| File | Job |
|------|-----|
| `app.py` | Starts the app on your own computer |
| `web.py` | Starts the hosted version, with sign-in and subscriptions |
| `food_analyzer/accounts.py` | Google and email sign-in, and the subscriber table (Supabase) |
| `food_analyzer/billing.py` | Trials, payments and cancelling (Stripe) |
| `food_analyzer/pages.py`, `pages.css` | Home and privacy pages |
| `database/schema.sql` | Creates the subscriber table |
| `render.yaml` | Tells Render how to run `web.py` |
| `food_analyzer/config.py` | Keys, URLs, model names |
| `food_analyzer/meal_parser.py` | Text to food items, via the LLM |
| `food_analyzer/portions.py` | Words everyday amounts and makes them larger or smaller |
| `food_analyzer/scanner.py` | Reads barcodes and prepares photos |
| `food_analyzer/usda.py` | USDA lookup |
| `food_analyzer/nutrition.py` | Portions, glycemic index and load, risk rules |
| `food_analyzer/analyzer.py` | Runs the steps in order |
| `food_analyzer/report.py`, `style.css` | How results look |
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

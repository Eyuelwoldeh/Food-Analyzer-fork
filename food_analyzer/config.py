"""Settings and API keys, read from the environment or a .env file."""

import os

from dotenv import load_dotenv

load_dotenv(override=True)

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
USDA_API_KEY = os.getenv("USDA_API_KEY") or "DEMO_KEY"

USDA_SEARCH_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
OLLAMA_URL = "http://localhost:11434/v1"

OPENAI_MODEL = "gpt-4o-mini"
OLLAMA_MODEL = "deepseek-coder-v2"
VISION_MODEL = OPENAI_MODEL  # the Ollama model cannot read photos
MODEL_OPTIONS = [OPENAI_MODEL, OLLAMA_MODEL]

# Used only by the hosted version, web.py.
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_PUBLISHABLE_KEY = os.getenv("SUPABASE_PUBLISHABLE_KEY")
SUPABASE_SECRET_KEY = os.getenv("SUPABASE_SECRET_KEY")
STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY")
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET")
STRIPE_PRICE_ID = os.getenv("STRIPE_PRICE_ID")
SESSION_SECRET = os.getenv("SESSION_SECRET")
CONTACT_EMAIL = os.getenv("CONTACT_EMAIL")

PORT = int(os.getenv("PORT") or 8000)
# Render sets RENDER_EXTERNAL_URL itself. PUBLIC_URL is for a custom address.
PUBLIC_URL = (
    os.getenv("PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL") or f"http://localhost:{PORT}"
).rstrip("/")
TRIAL_DAYS = 30
DAILY_CHECKS = 30
MIN_PASSWORD_LENGTH = 8


def missing_for_web() -> list[str]:
    """Settings the hosted version cannot run safely without."""
    needed = [
        "OPENAI_API_KEY", "USDA_API_KEY",
        "SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "SUPABASE_SECRET_KEY",
        "STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET", "STRIPE_PRICE_ID",
        "SESSION_SECRET", "CONTACT_EMAIL",
    ]  # fmt: skip
    return [name for name in needed if not os.getenv(name)]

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

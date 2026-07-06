import os
from pathlib import Path
from dotenv import load_dotenv

# Base directories
BASE_DIR = Path(__file__).resolve().parent
WORKSPACE_DIR = BASE_DIR.parent
PROJECTS_DIR = WORKSPACE_DIR / "projects"

# Load .env file
load_dotenv(BASE_DIR / ".env")
PROJECTS_DIR.mkdir(parents=True, exist_ok=True)

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = str(DATA_DIR / "pipeline.db")
QUOTAS_YAML_PATH = str(BASE_DIR / "quotas.yaml")

# API Keys & Flags
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
REPLICATE_API_TOKEN = os.getenv("REPLICATE_API_TOKEN", "")
VEO_ENABLED = os.getenv("VEO_ENABLED", "false").lower() == "true"
USE_AI_VIDEO = os.getenv("USE_AI_VIDEO", "false").lower() == "true"

DEFAULT_LANGUAGE = os.getenv("DEFAULT_LANGUAGE", "en")
DEFAULT_VOICE = os.getenv("DEFAULT_VOICE", "en-US-ChristopherNeural")
SCENE_COUNT = int(os.getenv("SCENE_COUNT", "5"))

PORT = int(os.getenv("PORT", "8000"))

# Stage routing tables.
# Gemini models are only attempted when GOOGLE_API_KEY is set; the last entry of
# each text chain (pollinations-text) and the image overflow (pollinations) are
# free and keyless, so the pipeline works end-to-end with no API keys at all.
STAGE_ROUTING = {
    "research": [
        "gemini-2.5-flash",       # search-grounded, free tier
        "gemini-2.5-flash-lite",
        "gemini-2.0-flash",
        "pollinations-text"       # free, no key required
    ],
    "script": [
        # note: claude-sonnet-5 added dynamically at runtime if key present
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
        "gemma-3-27b-it",
        "pollinations-text"
    ],
    "image": [
        "gemini-2.5-flash-image"  # pollinations overflow handled in router
    ],
    "motion": [
        "ffmpeg-zoompan"
    ],
    "tts": [
        "edge-tts",
        "gemini-2.5-flash-preview-tts"
    ]
}

# Daily cap for Google image generations before overflowing to Pollinations
IMAGEN_POOL_LIMIT = 100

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

# Stage routing tables
STAGE_ROUTING = {
    "research": [
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
        "gemini-3.1-flash-lite"
    ],
    "script": [
        # note: claude-sonnet-4-6 added dynamically at runtime if key present
        "gemini-3-flash",
        "gemini-3.5-flash",
        "gemini-3.1-flash-lite",
        "gemma-4-31b"
    ],
    "image": [
        "imagen-4-ultra-generate",
        "imagen-4-generate",
        "imagen-4-fast-generate"
    ],
    "motion": [
        "ffmpeg-zoompan" # veo-3-generate added if enabled
    ],
    "tts": [
        "edge-tts",
        "gemini-3.1-flash-tts-preview",
        "gemini-2.5-flash-preview-tts"
    ]
}

# Image overflow limit pooled
IMAGEN_POOL_LIMIT = 75

"""Configuration lue depuis le fichier .env (jamais de clé dans le code)."""
import os
from pathlib import Path

from dotenv import load_dotenv

RACINE = Path(__file__).resolve().parent.parent
load_dotenv(RACINE / ".env")

DATA_DIR = RACINE / "data"
PROMPTS_DIR = RACINE / "app" / "prompts"


class Settings:
    def __init__(self) -> None:
        self.mode = os.getenv("LLM_MODE", "mock").strip().lower()
        self.api_key = os.getenv("LLM_API_KEY", "").strip()
        self.base_url = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
        self.model = os.getenv("LLM_MODEL", "openai/gpt-oss-20b")
        self.timeout_s = float(os.getenv("LLM_TIMEOUT_S", "20"))
        self.seuil_confiance = float(os.getenv("SEUIL_CONFIANCE", "0.6"))
        self.max_tours = int(os.getenv("MAX_TOURS", "4"))
        self.max_image_octets = int(os.getenv("MAX_IMAGE_OCTETS", str(2 * 1024 * 1024)))


settings = Settings()

import os
from pathlib import Path

# В Docker база и вложения лежат в одном томе, локально — рядом с приложением.
DATA_DIR = Path(os.getenv("DEAL_DATA_DIR") or Path(__file__).resolve().parents[2]).resolve()
UPLOAD_DIR = DATA_DIR / "uploads"

GATEWAY_URL = os.getenv("GATEWAY_URL", "http://127.0.0.1:8080").rstrip("/")
GATEWAY_TOKEN = os.getenv("GATEWAY_TOKEN", "local-publisher")

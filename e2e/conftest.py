import os

BASE_URL = os.environ.get("E2E_BASE_URL", "http://localhost:8000").rstrip("/")

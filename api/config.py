import os
try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - exercised only in minimal test environments
    def load_dotenv():
        return False

load_dotenv()

API_KEY = os.getenv("TWELVE_LABS_API_KEY")
BASE_URL = "https://api.twelvelabs.io/v1.3" 

HEADERS = {"x-api-key": API_KEY} if API_KEY else {}

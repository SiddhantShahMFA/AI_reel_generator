import os
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("TWELVE_LABS_API_KEY")
BASE_URL = "https://api.twelvelabs.io/v1.3" 


if not API_KEY:
    raise ValueError("TWELVE_LABS_API_KEY not found in environment variables.")

HEADERS = {
    "x-api-key": API_KEY
}

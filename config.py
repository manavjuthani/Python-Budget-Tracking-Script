import os
from pathlib import Path
from dotenv import load_dotenv

# Anchor everything to this file's folder so the app works from any directory
BASE_DIR = Path(__file__).resolve().parent

# Load .env by absolute path (not from the current working directory)
load_dotenv(BASE_DIR / ".env")

# Plaid values
PLAID_CLIENT_ID = os.getenv("PLAID_CLIENT_ID")
PLAID_SECRET = os.getenv("PLAID_SECRET")
PLAID_PRODUCTION_SECRET = os.getenv("PLAID_PRODUCTION_SECRET")
PLAID_ENV = os.getenv("PLAID_ENV", "sandbox")
PLAID_ACCESS_TOKEN = os.getenv("PLAID_ACCESS_TOKEN")

# Absolute file paths (so db/report don't depend on the working directory)
DB_PATH = str(BASE_DIR / "budget.db")
REPORT_PATH = str(BASE_DIR / "report.html")

MONTHLY_BUDGET = float(os.getenv("MONTHLY_BUDGET", "5000"))


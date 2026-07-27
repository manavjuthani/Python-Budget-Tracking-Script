import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

# Plaid values
PLAID_CLIENT_ID = os.getenv("PLAID_CLIENT_ID")
PLAID_SECRET = os.getenv("PLAID_SECRET")
PLAID_PRODUCTION_SECRET = os.getenv("PLAID_PRODUCTION_SECRET")
PLAID_ENV = os.getenv("PLAID_ENV", "sandbox")
PLAID_ACCESS_TOKEN = os.getenv("PLAID_ACCESS_TOKEN")

DB_PATH = str(BASE_DIR / "budget.db")
REPORT_PATH = str(BASE_DIR / "report.html")

MONTHLY_BUDGET = float(os.getenv("MONTHLY_BUDGET", "5000"))


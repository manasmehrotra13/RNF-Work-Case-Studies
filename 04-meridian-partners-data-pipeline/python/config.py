"""
config.py — all settings for the Meridian Partners data pipeline in one place.
The other files read their settings from here.
"""
import os
from datetime import date
from pathlib import Path

# ------------------------------------------------------------------
# Folders
# ------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent       # Python_Data_Pipeline/
MOCK_DATA_DIR = BASE_DIR / "mock_data"                    # sample raw files
OUTPUT_DIR = BASE_DIR / "output"                          # everything the pipeline makes
CLEAN_DATA_DIR = OUTPUT_DIR / "clean_data"                # clean CSV copies (easy to open in Excel)
REPORTS_DIR = OUTPUT_DIR / "reports"                      # charts + summary tables

# ------------------------------------------------------------------
# Where the raw data comes from
#   True  -> read the sample files in mock_data/ (no Google login needed)
#   False -> call the real GA4 and Search Console APIs
# ------------------------------------------------------------------
USE_MOCK_DATA = True

# ------------------------------------------------------------------
# Google Analytics 4 + Google Search Console
# ------------------------------------------------------------------
GA4_PROPERTY_ID = "YOUR_GA4_PROPERTY_ID"
GSC_SITE_URL = "https://example.com/"
START_DATE = "2026-03-01"
END_DATE = date.today().isoformat()

# Service account key from Google Cloud.
# The service account email must be added as a user in GA4 and in Search Console.
SERVICE_ACCOUNT_FILE = BASE_DIR / "service_account.json"

# ------------------------------------------------------------------
# Database
#   Local run : a SQLite file in output/ (no setup needed)
#   Live run  : Google Cloud SQL (MySQL) — the Apps Script web app reads this one.
#               Set it with an environment variable, for example:
#               PIPELINE_DB_URL=mysql+pymysql://pipeline_user:PASSWORD@<cloud-sql-ip>:3306/meridian_analytics
# ------------------------------------------------------------------
DB_URL = os.getenv("PIPELINE_DB_URL", f"sqlite:///{OUTPUT_DIR / 'meridian_analytics.db'}")

"""
Meridian Partners — GA4 + Search Console data pipeline

Run it:
    python main.py

    STEP 1  step1_fetch_data.py    get raw data from GA4 + Search Console
    STEP 2  step2_clean_data.py    clean it (pandas + NumPy)
    STEP 3  step3_load_to_db.py    save the clean tables to the database
    STEP 4  step4_analyze_data.py  monthly summary, trends, charts

After this, the Apps Script web app (../apps_script) reads the database
and shows the dashboard.
"""
import time

from step1_fetch_data import fetch_all_data
from step2_clean_data import clean_all_data
from step3_load_to_db import save_to_database
from step4_analyze_data import analyze


def main():
    started = time.time()

    raw_data = fetch_all_data()          # STEP 1
    clean_data = clean_all_data(raw_data)  # STEP 2
    save_to_database(clean_data)         # STEP 3
    analyze()                            # STEP 4

    print(f"\nPipeline finished in {time.time() - started:.1f} seconds.")


if __name__ == "__main__":
    main()

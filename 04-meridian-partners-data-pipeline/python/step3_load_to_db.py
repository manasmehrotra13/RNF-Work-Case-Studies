"""
STEP 3 — LOAD
Saves the clean tables into the database (pandas + SQLAlchemy).
The Apps Script web app reads these tables to build the dashboard.

Tables:
  ga4_traffic    one row per day x source x country x device
  ga4_pages      one row per day x page
  gsc_queries    one row per day x search term x page x device x country
  gsc_daily      one row per day (Search Console totals)
  pipeline_runs  one row per pipeline run (the dashboard shows "Last updated" from it)
"""
from datetime import datetime

import pandas as pd
from sqlalchemy import create_engine, text

import config


def save_clean_csv_files(tables):
    """Also keep a CSV copy of each clean table — handy for a quick look in Excel."""
    config.CLEAN_DATA_DIR.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(config.CLEAN_DATA_DIR / f"{name}.csv", index=False)


def save_to_database(tables):
    print("\nSTEP 3: Saving to database")
    config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    engine = create_engine(config.DB_URL)

    # One transaction: either every table is saved, or none is
    with engine.begin() as conn:
        for name, df in tables.items():
            df.to_sql(name, conn, if_exists="replace", index=False, chunksize=1000)
            conn.execute(text(f"CREATE INDEX idx_{name}_date ON {name} (date)"))  # fast date filters

        run_log = pd.DataFrame([{
            "run_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "data_source": "mock" if config.USE_MOCK_DATA else "live",
            "rows_loaded": sum(len(df) for df in tables.values()),
        }])
        run_log.to_sql("pipeline_runs", conn, if_exists="append", index=False)

    # Read back from the database to prove every row arrived
    for name, df in tables.items():
        rows_in_db = pd.read_sql(f"SELECT COUNT(*) AS n FROM {name}", engine)["n"].iloc[0]
        status = "OK" if rows_in_db == len(df) else "ROW COUNT DOES NOT MATCH"
        print(f"  {name:<12} {rows_in_db:>7,} rows in database   {status}")

    save_clean_csv_files(tables)
    print(f"  database : {engine.url.render_as_string(hide_password=True)}")
    print(f"  CSV copy : {config.CLEAN_DATA_DIR}")

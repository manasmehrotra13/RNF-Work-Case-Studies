"""
STEP 1 — FETCH
Gets the raw data from Google Analytics 4 (GA4) and Google Search Console (GSC).

Each function returns a pandas DataFrame with the raw API columns.
Nothing is cleaned here — that happens in step 2.
"""
import pandas as pd

import config

# ------------------------------------------------------------------
# What we ask each API for
# ------------------------------------------------------------------
GA4_TRAFFIC_DIMENSIONS = ["date", "sessionSource", "sessionMedium", "sessionDefaultChannelGroup",
                          "country", "deviceCategory"]
GA4_TRAFFIC_METRICS = ["sessions", "activeUsers", "newUsers", "screenPageViews", "engagedSessions",
                       "engagementRate", "averageSessionDuration", "bounceRate"]

GA4_PAGES_DIMENSIONS = ["date", "pagePath"]
GA4_PAGES_METRICS = ["sessions", "activeUsers", "screenPageViews", "engagedSessions",
                     "engagementRate", "averageSessionDuration", "bounceRate"]

GSC_QUERIES_DIMENSIONS = ["date", "query", "page", "device", "country"]
GSC_DAILY_DIMENSIONS = ["date"]
GSC_METRICS = ["clicks", "impressions", "ctr", "position"]


# ------------------------------------------------------------------
# GA4 — Analytics Data API
# ------------------------------------------------------------------
def run_ga4_report(dimensions, metrics):
    """Runs one GA4 report and returns every row (reads page by page)."""
    # Imported here so the mock run works without the Google libraries installed
    from google.analytics.data_v1beta import BetaAnalyticsDataClient
    from google.analytics.data_v1beta.types import DateRange, Dimension, Metric, RunReportRequest

    client = BetaAnalyticsDataClient.from_service_account_file(str(config.SERVICE_ACCOUNT_FILE))
    page_size = 100_000
    offset = 0
    rows = []

    while True:
        request = RunReportRequest(
            property=f"properties/{config.GA4_PROPERTY_ID}",
            dimensions=[Dimension(name=d) for d in dimensions],
            metrics=[Metric(name=m) for m in metrics],
            date_ranges=[DateRange(start_date=config.START_DATE, end_date=config.END_DATE)],
            limit=page_size,
            offset=offset,
        )
        response = client.run_report(request)

        for row in response.rows:
            dimension_values = [v.value for v in row.dimension_values]
            metric_values = [v.value for v in row.metric_values]
            rows.append(dimension_values + metric_values)

        offset += len(response.rows)
        if len(response.rows) == 0 or offset >= response.row_count:
            break

    return pd.DataFrame(rows, columns=dimensions + metrics)


# ------------------------------------------------------------------
# GSC — Search Console API
# ------------------------------------------------------------------
def run_gsc_query(dimensions):
    """Runs one Search Console query and returns every row (reads page by page)."""
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    credentials = service_account.Credentials.from_service_account_file(
        str(config.SERVICE_ACCOUNT_FILE),
        scopes=["https://www.googleapis.com/auth/webmasters.readonly"],
    )
    service = build("searchconsole", "v1", credentials=credentials)

    page_size = 25_000
    start_row = 0
    rows = []

    while True:
        body = {
            "startDate": config.START_DATE,
            "endDate": config.END_DATE,
            "dimensions": dimensions,
            "rowLimit": page_size,
            "startRow": start_row,
        }
        response = service.searchanalytics().query(siteUrl=config.GSC_SITE_URL, body=body).execute()
        batch = response.get("rows", [])

        for r in batch:
            rows.append(r["keys"] + [r["clicks"], r["impressions"], r["ctr"], r["position"]])

        start_row += len(batch)
        if len(batch) < page_size:
            break

    return pd.DataFrame(rows, columns=dimensions + GSC_METRICS)


# ------------------------------------------------------------------
# Mock data — same columns as the APIs, read from mock_data/
# ------------------------------------------------------------------
def read_mock_file(file_name):
    # dtype=str + keep_default_na=False -> every value arrives as text, like the GA4 API sends it
    return pd.read_csv(config.MOCK_DATA_DIR / file_name, dtype=str, keep_default_na=False)


# ------------------------------------------------------------------
# One function per table
# ------------------------------------------------------------------
def fetch_ga4_traffic():
    if config.USE_MOCK_DATA:
        return read_mock_file("ga4_traffic_raw.csv")
    return run_ga4_report(GA4_TRAFFIC_DIMENSIONS, GA4_TRAFFIC_METRICS)


def fetch_ga4_pages():
    if config.USE_MOCK_DATA:
        return read_mock_file("ga4_pages_raw.csv")
    return run_ga4_report(GA4_PAGES_DIMENSIONS, GA4_PAGES_METRICS)


def fetch_gsc_queries():
    if config.USE_MOCK_DATA:
        return read_mock_file("gsc_queries_raw.csv")
    return run_gsc_query(GSC_QUERIES_DIMENSIONS)


def fetch_gsc_daily():
    if config.USE_MOCK_DATA:
        return read_mock_file("gsc_daily_raw.csv")
    return run_gsc_query(GSC_DAILY_DIMENSIONS)


def fetch_all_data():
    source = "mock files" if config.USE_MOCK_DATA else "live Google APIs"
    print(f"\nSTEP 1: Fetching raw data ({source})")

    raw = {
        "ga4_traffic": fetch_ga4_traffic(),
        "ga4_pages": fetch_ga4_pages(),
        "gsc_queries": fetch_gsc_queries(),
        "gsc_daily": fetch_gsc_daily(),
    }
    for name, df in raw.items():
        print(f"  {name:<12} {len(df):>7,} rows")
    return raw


if __name__ == "__main__":
    fetch_all_data()

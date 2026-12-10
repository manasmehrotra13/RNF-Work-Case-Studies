"""
STEP 2 — CLEAN
Turns the raw API data into clean, analysis-ready tables (pandas + NumPy).

What gets fixed:
  - dates      "20261130" -> 2026-11-30
  - numbers    text -> numbers, rates 0.6153 -> 61.53 (%)
  - duplicates the same day pulled twice is removed
  - empty rows rows with 0 sessions, or GSC days Google has not finished yet
  - pages      "/Services/?utm_source=linkedin" -> "/services/" -> "Services"
  - countries  GSC codes "usa" -> "United States"
  - devices    "DESKTOP" / "desktop" -> "Desktop"

New columns added for analysis:
  - returning_users, pages_per_session (GA4)
  - query_type "Brand" / "Non-brand", position_group "1-3", "4-10", ... (GSC)
"""
import numpy as np
import pandas as pd

# GA4 API names -> simple column names
GA4_COLUMNS = {
    "sessionSource": "source",
    "sessionMedium": "medium",
    "sessionDefaultChannelGroup": "channel_group",
    "deviceCategory": "device",
    "pagePath": "page_path_raw",
    "activeUsers": "active_users",
    "newUsers": "new_users",
    "screenPageViews": "page_views",
    "engagedSessions": "engaged_sessions",
    "engagementRate": "engagement_rate",
    "averageSessionDuration": "avg_session_duration",
    "bounceRate": "bounce_rate",
}
GA4_COUNT_COLUMNS = ["sessions", "active_users", "new_users", "page_views", "engaged_sessions"]
GA4_RATE_COLUMNS = ["engagement_rate", "bounce_rate"]

# GSC sends 3-letter country codes
COUNTRY_CODES = {
    "usa": "United States", "gbr": "United Kingdom", "ind": "India", "can": "Canada",
    "aus": "Australia", "deu": "Germany", "irl": "Ireland", "fra": "France",
    "nld": "Netherlands", "sgp": "Singapore", "are": "United Arab Emirates", "nzl": "New Zealand",
    "esp": "Spain", "ita": "Italy", "che": "Switzerland", "swe": "Sweden", "bra": "Brazil",
    "mex": "Mexico", "zaf": "South Africa", "phl": "Philippines", "pak": "Pakistan",
}

# Friendly names for the main pages (other pages get a name built from the URL)
PAGE_NAMES = {
    "/": "Homepage",
    "/about-us/": "About Us",
    "/services/": "Services",
    "/officer-bio/": "Officer Bio",
    "/contact-us/": "Contact Us",
    "/case-studies/": "Case Studies",
    "/industries/": "Industries",
    "/insights/": "Insights",
    "/careers/": "Careers",
    "/privacy-policy/": "Privacy Policy",
}

# Search terms that contain the company name
BRAND_PATTERN = r"meridian ?partner"


# ------------------------------------------------------------------
# Small helpers
# ------------------------------------------------------------------
def to_numbers(df, columns):
    """Text -> numbers. Anything that is not a number becomes 0."""
    for col in columns:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    return df


def clean_page_paths(urls):
    """'https://www.example.com/Services/?utm_source=x' -> '/services/'"""
    paths = (
        urls.str.strip()
        .str.lower()
        .str.replace(r"^https?://[^/]+", "", regex=True)   # drop the domain (GSC sends full URLs)
        .str.replace(r"[?#].*$", "", regex=True)           # drop ?utm_source=... and #section
        .replace({"": "/", "/home.html": "/", "/index.html": "/"})
    )
    # every path ends with "/" so "/contact-us" and "/contact-us/" become one page
    return pd.Series(np.where(paths.str.endswith("/"), paths, paths + "/"), index=urls.index)


def page_names(paths):
    """'/officer-bio/' -> 'Officer Bio',  '/insights/growth-strategy-2026/' -> 'Growth Strategy 2026'"""
    name_from_url = paths.str.strip("/").str.split("/").str[-1].str.replace("-", " ").str.title()
    return paths.map(PAGE_NAMES).fillna(name_from_url)


# ------------------------------------------------------------------
# GA4
# ------------------------------------------------------------------
def clean_ga4_common(raw):
    """Steps both GA4 tables share."""
    df = raw.drop_duplicates().rename(columns=GA4_COLUMNS)

    df["date"] = pd.to_datetime(df["date"], format="%Y%m%d").dt.date

    count_cols = [c for c in GA4_COUNT_COLUMNS if c in df.columns]   # the pages table has no new_users
    df = to_numbers(df, count_cols + GA4_RATE_COLUMNS + ["avg_session_duration"])
    df[count_cols] = df[count_cols].astype("int64")

    # GA4 sends rates as 0-1 -> store as 0-100 (%), like the dashboard shows them
    df[GA4_RATE_COLUMNS] = (df[GA4_RATE_COLUMNS] * 100).round(2)
    df["avg_session_duration"] = df["avg_session_duration"].round(2)

    # Rows with 0 sessions are events without a real visit
    df = df[df["sessions"] > 0]
    return df


def clean_ga4_traffic(raw):
    df = clean_ga4_common(raw)

    df["channel_group"] = df["channel_group"].replace({"": "Unassigned", "(not set)": "Unassigned"})
    df["country"] = df["country"].replace({"": "Unknown Region", "(not set)": "Unknown Region"})
    df["device"] = df["device"].str.title()

    df["returning_users"] = (df["active_users"] - df["new_users"]).clip(lower=0)
    df["pages_per_session"] = np.round(df["page_views"] / df["sessions"], 2)

    return df.sort_values(["date", "sessions"], ascending=[True, False]).reset_index(drop=True)


def clean_ga4_pages(raw):
    df = clean_ga4_common(raw)

    df["page_path"] = clean_page_paths(df["page_path_raw"])
    df["page_name"] = page_names(df["page_path"])

    return df.sort_values(["date", "sessions"], ascending=[True, False]).reset_index(drop=True)


# ------------------------------------------------------------------
# GSC
# ------------------------------------------------------------------
def clean_gsc_common(raw):
    """Steps both GSC tables share."""
    df = raw.drop_duplicates().copy()

    df["date"] = pd.to_datetime(df["date"]).dt.date
    df = to_numbers(df, ["clicks", "impressions", "ctr", "position"])
    df[["clicks", "impressions"]] = df[["clicks", "impressions"]].astype("int64")

    # 0 clicks AND 0 impressions = a day Google has not finished yet
    df = df[(df["clicks"] > 0) | (df["impressions"] > 0)]

    # CTR from the totals (not the API's rounded value), as a % -> 0-100
    df["ctr"] = np.round(np.where(df["impressions"] > 0, df["clicks"] / df["impressions"] * 100, 0), 2)
    df["avg_position"] = df["position"].round(1)
    return df.drop(columns="position")


def clean_gsc_queries(raw):
    df = clean_gsc_common(raw).rename(columns={"page": "page_url"})

    df["query"] = df["query"].str.strip().str.lower()
    df["page_path"] = clean_page_paths(df["page_url"])
    df["page_name"] = page_names(df["page_path"])
    df["device"] = df["device"].str.title()
    df["country"] = df["country"].str.lower().map(COUNTRY_CODES).fillna(df["country"].str.upper())

    df["query_type"] = np.where(df["query"].str.contains(BRAND_PATTERN, regex=True), "Brand", "Non-brand")
    df["position_group"] = pd.cut(
        df["avg_position"],
        bins=[0, 3, 10, 20, 50, np.inf],
        labels=["1-3", "4-10", "11-20", "21-50", "51+"],
    ).astype(str)

    return df.sort_values(["date", "impressions"], ascending=[True, False]).reset_index(drop=True)


def clean_gsc_daily(raw):
    df = clean_gsc_common(raw)
    return df.sort_values("date").reset_index(drop=True)


# ------------------------------------------------------------------
# Quality checks — warn if something looks wrong
# ------------------------------------------------------------------
def check_quality(name, df):
    problems = []

    if df.isna().any().any():
        problems.append(f"{int(df.isna().sum().sum())} empty values")

    numbers = df.select_dtypes(include="number")
    if (numbers < 0).any().any():
        problems.append("negative numbers")

    rate_cols = [c for c in ["engagement_rate", "bounce_rate", "ctr"] if c in df.columns]
    if ((df[rate_cols] < 0) | (df[rate_cols] > 100)).any().any():
        problems.append("a rate outside 0-100%")

    if "engaged_sessions" in df.columns and (df["engaged_sessions"] > df["sessions"]).any():
        problems.append("engaged sessions higher than sessions")

    all_days = pd.date_range(df["date"].min(), df["date"].max())
    missing_days = all_days.difference(pd.to_datetime(df["date"]))
    if len(missing_days) > 0:
        problems.append(f"{len(missing_days)} missing days")

    return "OK" if not problems else "CHECK: " + ", ".join(problems)


# ------------------------------------------------------------------
# Run all
# ------------------------------------------------------------------
def clean_all_data(raw):
    print("\nSTEP 2: Cleaning data")

    clean = {
        "ga4_traffic": clean_ga4_traffic(raw["ga4_traffic"]),
        "ga4_pages": clean_ga4_pages(raw["ga4_pages"]),
        "gsc_queries": clean_gsc_queries(raw["gsc_queries"]),
        "gsc_daily": clean_gsc_daily(raw["gsc_daily"]),
    }

    for name, df in clean.items():
        removed = len(raw[name]) - len(df)
        print(f"  {name:<12} {len(raw[name]):>7,} raw -> {len(df):>7,} clean "
              f"({removed:>4} removed)   quality: {check_quality(name, df)}")
    return clean


if __name__ == "__main__":
    from step1_fetch_data import fetch_all_data
    clean_all_data(fetch_all_data())

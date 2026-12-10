# 4b. Client Analytics Dashboard: Python version ("Meridian Partners")

**Python version of [case study 4a](04a-client-analytics-dashboard.md) · Dec 2026 · made-up sample data · built with AI coding tools**

## Why
At work, this dashboard got its GA4 and Search Console data through Apps Script into Google Sheets. To learn the
stronger setup for this kind of dashboard, I built the same data flow in Python with a SQL database. It runs on made-up
sample data with the same columns the two APIs send, so every number below is made up.

## How it works
- **Flow:** fetch (GA4 Data API and Search Console API) → clean (pandas and NumPy) → save to a SQL database, with a
  check that every row arrived → analyze and draw charts (pandas and matplotlib).
- **What the cleaning fixes:** the same day pulled twice, days Google hasn't finished yet, messy page links (tracking
  codes, mixed case, missing slashes), numbers stored as text, and country and device names. It also tags brand vs
  non-brand search terms.
- **What the analysis gives:** the same views as the dashboard pages (KPI cards with the change from the previous
  period, and daily trends), plus month-over-month change on daily averages, channel mix, top pages, and search terms
  on Google page 2 that could move to page 1.

## Charts (drawn in Python, sample data)
![Website Analytics, drawn in Python](images/meridian-python-website-analytics.png)

![Website trend, drawn in Python](images/meridian-python-website-trend.png)

![Search Performance, drawn in Python](images/meridian-python-search-performance.png)

![Search trend, drawn in Python](images/meridian-python-search-trend.png)

## Tools
Python (pandas, NumPy, SQLAlchemy, matplotlib) · SQL · GA4 Data API · Search Console API

[Back to case study 4a](04a-client-analytics-dashboard.md)

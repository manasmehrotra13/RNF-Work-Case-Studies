# Meridian Partners: GA4 + Search Console data pipeline in Python

A Python rebuild of the data flow behind the [Meridian Partners client dashboard](../04-client-analytics-dashboard.md).

At work, Apps Script pulled the GA4 and Search Console data into Google Sheets, and the dashboard read it from there.
This version does the same job in Python and keeps the data in a SQL database.

> **Sample data only.** The files in `mock_data/` are made up, with the same columns the GA4 and Search Console APIs
> send, so every number here is made up too. The client's name is changed. This is not the company's code. Built with
> AI coding tools.

## The original dashboard

Screens from the dashboard built at work (Apps Script and Google Sheets), shared before with the client's name changed.

![Overview](../images/meridian-overview.png)

![Website analytics](../images/meridian-website-analytics.png)

![Search performance](../images/meridian-search-performance.png)

## How it works

```
 Google Analytics 4 ─┐
                     ├─►  PYTHON  ──────────────────────►  SQL DATABASE  ──►  APPS SCRIPT WEB APP
 Search Console ─────┘    fetch → clean → save → analyze
```

| Step | File | What it does |
|---|---|---|
| 1. Fetch | `python/step1_fetch_data.py` | Gets the raw data from the GA4 Data API and the Search Console API, page by page. With sample data switched on, it reads `mock_data/` instead. |
| 2. Clean | `python/step2_clean_data.py` | Cleans the data with pandas and NumPy (list below) and checks the quality of each table. |
| 3. Save | `python/step3_load_to_db.py` | Saves the 4 clean tables to the database in one go, then counts the rows back to prove every row arrived. |
| 4. Analyze | `python/step4_analyze_data.py` | Monthly summary, channel mix, top pages, SEO quick wins, unusual days and charts. |

`python/main.py` runs the 4 steps in order. All settings are in `python/config.py`.

## What the cleaning fixes

- **Dates:** "20261130" becomes 2026-11-30.
- **Numbers:** text becomes numbers, and rates become percentages (0.6153 becomes 61.53%).
- **Duplicates:** the same day pulled twice is removed.
- **Empty rows:** rows with 0 sessions, and Search Console days Google hasn't finished yet.
- **Page links:** "/Services/?utm_source=linkedin", "/contact-us" and "/home.html" become clean page names
  ("Services", "Contact Us", "Homepage").
- **Countries and devices:** "usa" becomes "United States", and "DESKTOP" or "desktop" becomes "Desktop".
- **New columns:** returning users, pages per session, brand vs non-brand search terms, and Google position groups
  (1-3, 4-10, ...).

## What the analysis gives

1. **Monthly summary:** KPIs per month, and the change from last month on daily averages (months have different
   lengths).
2. **Channel mix:** each channel's share of sessions, per month.
3. **Top pages:** sessions, engagement and bounce rate per page.
4. **SEO quick wins:** non-brand search terms on Google page 2 (position 11-20) that could move to page 1.
5. **Unusual days:** days far above or below normal for that weekday.
6. **Search vs website:** how closely Google clicks move with organic sessions.

A run on the sample data (made-up numbers):

```
STEP 2: Cleaning data
  ga4_traffic    5,974 raw ->   5,882 clean (  92 removed)   quality: OK
  ga4_pages      1,417 raw ->   1,417 clean (   0 removed)   quality: OK
  gsc_queries   13,998 raw ->  13,826 clean ( 172 removed)   quality: OK
  gsc_daily         91 raw ->      89 clean (   2 removed)   quality: OK

STEP 4: Analyzing data
  MERIDIAN PARTNERS - ANALYSIS SUMMARY (2026-09 to 2026-11)
  Sessions per day         261.2   (+10.0% vs 2026-10)
  Engagement rate         59.50%   (2026-10: 58.47%)
  Search clicks per day     70.2   (+10.6% vs 2026-10)
  Search CTR               3.30%   (2026-10: 3.31%)
  Avg Google position       28.7   (2026-10: 30.0, lower is better)
  Biggest channel in 2026-11: Organic Search (53.8% of sessions)
  Top page: Homepage (30.2% of page sessions)
  SEO quick wins (non-brand terms on Google page 2): 2 - biggest: 'succession planning guide' at position 17.5
  Unusual days (more than 2 std. dev. from the weekday normal): 3
  Google clicks vs organic sessions, correlation r = 0.79
```

## Charts made by the pipeline (sample data)

Step 4 draws the same views as the dashboard's Website Analytics and Search Performance pages: the latest period,
compared with the same number of days just before it.

![Website Analytics: KPI cards](output/reports/chart_1_website_analytics.png)

![Website: sessions, engaged sessions and bounced sessions per day](output/reports/chart_2_website_trend.png)

![Search Performance: KPI cards](output/reports/chart_3_search_performance.png)

![Google search: impressions, clicks and click-through rate per day](output/reports/chart_4_search_trend.png)

Two extra charts from the analysis:

![Share of sessions by channel](output/reports/chart_5_channel_mix.png)

![Top 10 pages by sessions](output/reports/chart_6_top_pages.png)

## Database tables

| Table | One row per | Used for |
|---|---|---|
| `ga4_traffic` | day × source × country × device | KPI cards, trend, channels, countries |
| `ga4_pages` | day × page | Top pages |
| `gsc_queries` | day × search term × page × device × country | Search terms, pages, devices, countries |
| `gsc_daily` | day | Search Console cards and trend |
| `pipeline_runs` | pipeline run | "Data last updated" on the dashboard |

## Run it

```bash
cd python
pip install -r requirements.txt
python main.py
```

With `USE_MOCK_DATA = True` (in `config.py`) it reads `mock_data/` and saves to a local SQLite file, so it runs with
no setup. Everything it makes goes into `output/`.

**For live data:**
1. In Google Cloud, make a service account key and save it as `service_account.json` in this folder. Add the service
   account's email as a user in GA4 and in Search Console.
2. In `config.py`, set `USE_MOCK_DATA = False` and fill in your GA4 property ID and Search Console site.
3. Point the pipeline at a MySQL database:
   `PIPELINE_DB_URL=mysql+pymysql://pipeline_user:PASSWORD@<database-ip>:3306/meridian_analytics`
4. To run it every day: Windows Task Scheduler, or cron on a server.

## The Apps Script web app

`apps_script/Code.gs` and `apps_script/Index.html` read the tables from the MySQL database with SQL: KPI cards, change
vs the previous period, trends, top pages and search terms. It needs the live MySQL database. The local run uses a
SQLite file, which Apps Script can't read, so the web app isn't part of the local run.

Setup: make an Apps Script project with these 2 files, add `DB_URL`, `DB_USER` and `DB_PASSWORD` under Project
Settings → Script Properties (use a read-only database user), then deploy it as a web app.

## Tools

Python (pandas, NumPy, SQLAlchemy, matplotlib) · SQL · Google Apps Script · GA4 Data API · Search Console API

---

[Back to all case studies](../README.md)

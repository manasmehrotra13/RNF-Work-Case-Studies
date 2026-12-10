# 4. Client Analytics Dashboard ("Meridian Partners")

**RNF Technologies · 2026 · built for a client; the client's name has been changed**

## The problem
A client wanted to see its website traffic, its Google search performance and its LinkedIn outreach in one place, instead of in three separate tools.

## What I built
A web dashboard with **43 KPIs** across:
- **Google Analytics 4:** visits, users, devices, engagement and daily, weekly and monthly trends
- **Google Search Console:** clicks, impressions and search positions
- **LinkedIn outreach:** activity from the LinkedIn outreach tool

Every KPI can be compared with the previous period.

## How I got there
- GA4, Search Console and the LinkedIn outreach tool were all new to me, so I learned them quickly with help from our account-management and LinkedIn teams.
- Nobody had decided which numbers mattered, so I pulled all the raw data into a sheet and explored every column before choosing the 43 KPIs.
- We first planned it in Looker Studio, but it could not give the clean, animated look a client dashboard needed. I proposed a web app instead, and my manager agreed.

## Screens
![Overview](images/meridian-overview.png)

![LinkedIn outreach](images/meridian-linkedin-outreach.png)

![Reply rates by location](images/meridian-locations.png)

![Website analytics](images/meridian-website-analytics.png)

![Search performance](images/meridian-search-performance.png)

## Tools
Google Analytics 4 · Google Search Console · Google Sheets · Google Apps Script (web app) · SQL

## What I learned
Explore the data before deciding what to show, and pick the tool that fits the audience.

## Python rebuild (sample data)
Later I rebuilt the data flow behind this dashboard as a Python pipeline. At work, Apps Script pulled the GA4 and
Search Console data into Google Sheets. This version does the same job in Python and keeps the data in a SQL database.
It runs on made-up sample data with the same columns the two APIs send, so every number below is made up. Built with
AI coding tools.

- **How it works:** fetch (GA4 Data API and Search Console API) → clean (pandas and NumPy) → save to a SQL database,
  with a check that every row arrived → analyze and draw charts (pandas and matplotlib).
- **What the cleaning fixes:** the same day pulled twice, days Google hasn't finished yet, messy page links (tracking
  codes, mixed case, missing slashes), numbers stored as text, and country and device names. It also tags brand vs
  non-brand search terms.
- **What the analysis gives:** the same views as the dashboard pages (KPI cards with the change from the previous
  period, and daily trends), plus month-over-month change on daily averages, channel mix, top pages, and search terms
  on Google page 2 that could move to page 1.

![Website Analytics, drawn in Python](images/meridian-python-website-analytics.png)

![Website trend, drawn in Python](images/meridian-python-website-trend.png)

![Search Performance, drawn in Python](images/meridian-python-search-performance.png)

![Search trend, drawn in Python](images/meridian-python-search-trend.png)

**Tools:** Python (pandas, NumPy, SQLAlchemy, matplotlib) · SQL · GA4 Data API · Search Console API

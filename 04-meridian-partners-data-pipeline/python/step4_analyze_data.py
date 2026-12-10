"""
STEP 4 — ANALYZE
Reads the clean tables back from the database and builds a short analysis
(pandas + NumPy + matplotlib):

  1. Monthly summary      KPIs per month + month-over-month change
  2. Channel mix          share of sessions per channel, per month (pivot table)
  3. Top pages            sessions, engagement and bounce rate per page
  4. SEO quick wins       non-brand search terms sitting on Google page 2 (position 11-20)
  5. Unusual days         days far above / below normal for that weekday (z-score)
  6. Search vs. website   how closely Google clicks move with organic sessions (correlation)

Everything is saved in output/reports/ (CSV tables, PNG charts, summary.txt).
"""
import matplotlib

matplotlib.use("Agg")  # draw charts straight to files (no pop-up window)
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from matplotlib.ticker import FuncFormatter, StrMethodFormatter
import numpy as np
import pandas as pd
from sqlalchemy import create_engine

import config

MAIN_CHANNELS = ["Organic Search", "Direct", "Organic Social", "Referral"]   # the rest -> "Other"

# Chart colors (fixed order, colorblind-checked)
COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
LIGHT_BLUE = "#9dc8f7"
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
CARD_EDGE = "#dcdcdc"
GOOD, BAD = "#006c10", "#dc3c3d"   # change arrows: better / worse than the previous period


# ------------------------------------------------------------------
# Load
# ------------------------------------------------------------------
def load_tables():
    engine = create_engine(config.DB_URL)

    def sql(query):
        return pd.read_sql(query, engine, parse_dates=["date"])

    return {
        "traffic": sql("SELECT * FROM ga4_traffic"),
        "pages": sql("SELECT date, page_name, sessions, engaged_sessions, bounce_rate FROM ga4_pages"),
        "queries": sql("SELECT * FROM gsc_queries"),
        "gsc_daily": sql("SELECT * FROM gsc_daily"),
    }


# ------------------------------------------------------------------
# 1. Monthly summary
# ------------------------------------------------------------------
def monthly_summary(traffic, gsc_daily):
    # Rates are averaged weighted by volume: a day with 500 sessions counts more than a day with 5.
    t = traffic.assign(
        month=traffic["date"].dt.to_period("M"),
        eng_x_sessions=traffic["engagement_rate"] * traffic["sessions"],
        dur_x_sessions=traffic["avg_session_duration"] * traffic["sessions"],
    )
    ga4 = t.groupby("month").agg(
        ga4_days=("date", "nunique"),
        sessions=("sessions", "sum"),
        users=("active_users", "sum"),          # summed per day, same as the dashboard
        new_users=("new_users", "sum"),
        eng_x_sessions=("eng_x_sessions", "sum"),
        dur_x_sessions=("dur_x_sessions", "sum"),
    )
    ga4["engagement_rate_%"] = (ga4["eng_x_sessions"] / ga4["sessions"]).round(2)
    ga4["avg_session_sec"] = (ga4["dur_x_sessions"] / ga4["sessions"]).round(1)

    g = gsc_daily.assign(
        month=gsc_daily["date"].dt.to_period("M"),
        pos_x_impr=gsc_daily["avg_position"] * gsc_daily["impressions"],
    )
    gsc = g.groupby("month").agg(
        gsc_days=("date", "nunique"),
        clicks=("clicks", "sum"),
        impressions=("impressions", "sum"),
        pos_x_impr=("pos_x_impr", "sum"),
    )
    gsc["ctr_%"] = (gsc["clicks"] / gsc["impressions"] * 100).round(2)
    gsc["avg_position"] = (gsc["pos_x_impr"] / gsc["impressions"]).round(1)

    summary = ga4.join(gsc).drop(columns=["eng_x_sessions", "dur_x_sessions", "pos_x_impr"])

    # Months have different lengths (and Google's last days may be missing),
    # so month-over-month change is measured on the daily average.
    summary["sessions_per_day"] = (summary["sessions"] / summary["ga4_days"]).round(1)
    summary["clicks_per_day"] = (summary["clicks"] / summary["gsc_days"]).round(1)
    summary["sessions_per_day_mom_%"] = (summary["sessions_per_day"].pct_change() * 100).round(1)
    summary["clicks_per_day_mom_%"] = (summary["clicks_per_day"].pct_change() * 100).round(1)

    summary.index = summary.index.astype(str)
    return summary


# ------------------------------------------------------------------
# 2. Channel mix
# ------------------------------------------------------------------
def channel_mix(traffic):
    t = traffic.assign(month=traffic["date"].dt.to_period("M").astype(str))
    t["channel"] = t["channel_group"].where(t["channel_group"].isin(MAIN_CHANNELS), "Other")

    sessions = t.pivot_table(index="month", columns="channel", values="sessions", aggfunc="sum", fill_value=0)
    share = sessions.div(sessions.sum(axis=1), axis=0).mul(100).round(1)
    return share[MAIN_CHANNELS + ["Other"]]


# ------------------------------------------------------------------
# 3. Top pages
# ------------------------------------------------------------------
def top_pages(pages, n=10):
    p = pages.assign(bounce_x_sessions=pages["bounce_rate"] * pages["sessions"])
    top = p.groupby("page_name").agg(
        sessions=("sessions", "sum"),
        engaged_sessions=("engaged_sessions", "sum"),
        bounce_x_sessions=("bounce_x_sessions", "sum"),
    )
    top["engagement_rate_%"] = (top["engaged_sessions"] / top["sessions"] * 100).round(2)
    top["bounce_rate_%"] = (top["bounce_x_sessions"] / top["sessions"]).round(2)
    top["share_of_sessions_%"] = (top["sessions"] / top["sessions"].sum() * 100).round(1)

    top = top.drop(columns="bounce_x_sessions").sort_values("sessions", ascending=False)
    return top.head(n)


# ------------------------------------------------------------------
# 4. SEO quick wins
# ------------------------------------------------------------------
def seo_quick_wins(queries, n=10):
    """Non-brand search terms on Google page 2. A small push can move them to page 1."""
    q = queries[queries["query_type"] == "Non-brand"]
    q = q.assign(pos_x_impr=q["avg_position"] * q["impressions"])

    by_query = q.groupby("query").agg(
        top_page=("page_name", lambda s: s.mode().iloc[0]),
        impressions=("impressions", "sum"),
        clicks=("clicks", "sum"),
        pos_x_impr=("pos_x_impr", "sum"),
    )
    by_query["avg_position"] = (by_query["pos_x_impr"] / by_query["impressions"]).round(1)
    by_query["ctr_%"] = (by_query["clicks"] / by_query["impressions"] * 100).round(2)

    wins = by_query[by_query["avg_position"].between(11, 20)]
    return wins.drop(columns="pos_x_impr").sort_values("impressions", ascending=False).head(n)


# ------------------------------------------------------------------
# 5. Unusual days
# ------------------------------------------------------------------
def unusual_days(traffic, limit=2.0):
    """Days with sessions far from normal. Each day is compared with the same weekday,
    because weekends are always lower."""
    daily = traffic.groupby("date", as_index=False)["sessions"].sum()
    daily["weekday"] = daily["date"].dt.day_name()

    weekday_mean = daily.groupby("weekday")["sessions"].transform("mean")
    weekday_std = daily.groupby("weekday")["sessions"].transform("std")
    daily["z_score"] = ((daily["sessions"] - weekday_mean) / weekday_std).round(2)
    daily["vs_normal"] = np.where(daily["z_score"] > 0, "higher", "lower")

    return daily[np.abs(daily["z_score"]) > limit].sort_values("date")


# ------------------------------------------------------------------
# 6. Search vs. website
# ------------------------------------------------------------------
def clicks_vs_organic_sessions(traffic, gsc_daily):
    organic = traffic[traffic["channel_group"] == "Organic Search"].groupby("date")["sessions"].sum()
    clicks = gsc_daily.set_index("date")["clicks"]
    both = pd.concat([organic.rename("organic_sessions"), clicks], axis=1, join="inner")
    return np.corrcoef(both["organic_sessions"], both["clicks"])[0, 1]


# ------------------------------------------------------------------
# Charts
# ------------------------------------------------------------------
def style(ax, title, numbers_on="y"):
    ax.set_title(title, loc="left", fontsize=12, color=TEXT, pad=12)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors=MUTED, length=0)
    number_axis = ax.yaxis if numbers_on == "y" else ax.xaxis
    number_axis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))   # 2000 -> 2,000


def save(fig, file_name):
    fig.tight_layout()
    fig.savefig(config.REPORTS_DIR / file_name, dpi=150)
    plt.close(fig)


# ------------------------------------------------------------------
# Dashboard views: the same KPIs as the dashboard's "Website Analytics"
# and "Search Performance" pages, for the latest period vs the period before
# ------------------------------------------------------------------
def periods(dates):
    """Latest period = 1st of the latest month to the last day with data.
    Previous period = the same number of days just before it."""
    end = dates.max()
    start = end.replace(day=1)
    days = (end - start).days + 1
    prev_end = start - pd.Timedelta(days=1)
    prev_start = prev_end - pd.Timedelta(days=days - 1)
    return (start, end), (prev_start, prev_end)


def period_label(window):
    start, end = window
    return f"{start.day}-{end.day} {end:%b %Y}" if start.month == end.month else f"{start:%d %b} - {end:%d %b %Y}"


def daily_website(traffic, window):
    t = traffic[traffic["date"].between(*window)].assign(
        duration_x_sessions=lambda d: d["avg_session_duration"] * d["sessions"])
    d = t.groupby("date")[["sessions", "engaged_sessions", "active_users", "new_users", "returning_users",
                           "page_views", "duration_x_sessions"]].sum()
    d["bounced_sessions"] = d["sessions"] - d["engaged_sessions"]
    d["engagement_rate"] = d["engaged_sessions"] / d["sessions"] * 100
    d["bounce_rate"] = d["bounced_sessions"] / d["sessions"] * 100
    return d


def website_kpis(traffic, window):
    d = daily_website(traffic, window)
    total = d.sum()
    return {
        "sessions": total["sessions"],
        "engaged_sessions": total["engaged_sessions"],
        "engagement_rate": total["engaged_sessions"] / total["sessions"] * 100,   # ratio of sums
        "bounced_sessions": total["bounced_sessions"],
        "bounce_rate": total["bounced_sessions"] / total["sessions"] * 100,
        "users": total["active_users"],
        "new_users": total["new_users"],
        "returning_users": total["returning_users"],
        "page_views": total["page_views"],
        "avg_duration": total["duration_x_sessions"] / total["sessions"],         # weighted by sessions
        "pages_per_session": total["page_views"] / total["sessions"],
    }, d


def search_kpis(gsc_daily, window):
    d = gsc_daily[gsc_daily["date"].between(*window)].set_index("date")
    impressions, clicks = d["impressions"].sum(), d["clicks"].sum()
    return {
        "impressions": impressions,
        "clicks": clicks,
        "ctr": clicks / impressions * 100,
        "avg_position": (d["avg_position"] * d["impressions"]).sum() / impressions,  # weighted by impressions
    }, d


def change(now, before, higher_is_better=True):
    """'▲ 10.0%' and its color (green = better, red = worse than the previous period)."""
    pct = (now - before) / before * 100
    if round(pct, 1) == 0:
        return "■ 0.0%", MUTED
    better = (pct > 0) == higher_is_better
    return f"{'▲' if pct > 0 else '▼'} {abs(pct):.1f}%", GOOD if better else BAD


def mm_ss(seconds):
    s = int(round(seconds))
    return f"{s // 60:02d}:{s % 60:02d}"


def draw_card(fig, x, y, w, h):
    fig.patches.append(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.01",
                                      transform=fig.transFigure, facecolor="white",
                                      edgecolor=CARD_EDGE, linewidth=1))


def draw_kpi_row(fig, cards, y, h):
    """One row of big KPI cards: name, value, change vs previous period, sparkline, one-line meaning."""
    gap, left, right = 0.012, 0.02, 0.98
    w = (right - left - gap * (len(cards) - 1)) / len(cards)
    for i, c in enumerate(cards):
        x = left + i * (w + gap)
        cx = x + w / 2
        draw_card(fig, x, y, w, h)
        fig.text(cx, y + h * 0.88, c["name"].upper(), ha="center", fontsize=8.5, color=MUTED, weight="bold")
        fig.text(cx, y + h * 0.63, c["value"], ha="center", fontsize=24, color=TEXT, weight="bold")
        text, color = c["change"]
        fig.text(cx, y + h * 0.48, text, ha="center", fontsize=9.5, color=color, weight="bold")
        spark = fig.add_axes([x + w * 0.08, y + h * 0.19, w * 0.84, h * 0.2])
        spark.plot(c["daily"].index, c["daily"].values, color=COLORS[0], linewidth=1.5)
        spark.axis("off")
        spark.set_zorder(5)   # draw the line on top of the white card
        fig.text(cx, y + h * 0.06, c["meaning"], ha="center", fontsize=8.5, color=MUTED)


def draw_header(fig, title, window, prev_window):
    fig.text(0.02, 0.95, "MERIDIAN PARTNERS", fontsize=8.5, color=COLORS[0], weight="bold", va="top")
    fig.text(0.02, 0.905, title, fontsize=17, color=TEXT, weight="bold", va="top")
    fig.text(0.98, 0.905, f"{period_label(window)} · compared with the previous period "
             f"({period_label(prev_window)}) · sample data", fontsize=9, color=MUTED, ha="right", va="top")


def chart_website_analytics(traffic):
    window, prev_window = periods(traffic["date"])
    now, daily = website_kpis(traffic, window)
    before, _ = website_kpis(traffic, prev_window)

    fig = plt.figure(figsize=(13, 6.2))
    draw_header(fig, "Website Analytics", window, prev_window)
    draw_kpi_row(fig, [
        {"name": "Total sessions", "value": f"{now['sessions']:,.0f}", "daily": daily["sessions"],
         "change": change(now["sessions"], before["sessions"]), "meaning": "Total visits to the site"},
        {"name": "Engaged sessions", "value": f"{now['engaged_sessions']:,.0f}", "daily": daily["engaged_sessions"],
         "change": change(now["engaged_sessions"], before["engaged_sessions"]), "meaning": "Visits that interacted"},
        {"name": "Engagement rate", "value": f"{now['engagement_rate']:.2f}%", "daily": daily["engagement_rate"],
         "change": change(now["engagement_rate"], before["engagement_rate"]), "meaning": "Share of meaningful visits"},
        {"name": "Bounced sessions", "value": f"{now['bounced_sessions']:,.0f}", "daily": daily["bounced_sessions"],
         "change": change(now["bounced_sessions"], before["bounced_sessions"], higher_is_better=False),
         "meaning": "Visits that left immediately"},
        {"name": "Bounce rate", "value": f"{now['bounce_rate']:.2f}%", "daily": daily["bounce_rate"],
         "change": change(now["bounce_rate"], before["bounce_rate"], higher_is_better=False),
         "meaning": "Share of quick exits"},
    ], y=0.45, h=0.38)

    # "Other metrics": smaller cards, value only
    fig.text(0.02, 0.37, "OTHER METRICS", fontsize=8.5, color=TEXT, weight="bold")
    small = [("Users*", f"{now['users']:,.0f}"), ("New users*", f"{now['new_users']:,.0f}"),
             ("Returning users*", f"{now['returning_users']:,.0f}"), ("Page views", f"{now['page_views']:,.0f}"),
             ("Avg session duration", mm_ss(now["avg_duration"])),
             ("Pages per session", f"{now['pages_per_session']:.2f}")]
    gap, w = 0.012, (0.96 - 0.012 * 5) / 6
    for i, (name, value) in enumerate(small):
        x = 0.02 + i * (w + gap)
        draw_card(fig, x, 0.12, w, 0.21)
        fig.text(x + w / 2, 0.265, name, ha="center", fontsize=9, color=MUTED)
        fig.text(x + w / 2, 0.165, value, ha="center", fontsize=16, color=TEXT, weight="bold")
    fig.text(0.02, 0.04, "Sample data (made up). *Users, new users and returning users are added up from daily "
             "rows, so a person who visits on two days counts twice.", fontsize=8.5, color=MUTED)
    fig.savefig(config.REPORTS_DIR / "chart_1_website_analytics.png", dpi=150)
    plt.close(fig)


def day_axis(ax):
    ax.xaxis.set_major_locator(mdates.DayLocator(bymonthday=[1, 8, 15, 22, 29]))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{mdates.num2date(x):%b} {mdates.num2date(x).day}"))


def chart_website_trend(traffic):
    window, _ = periods(traffic["date"])
    d = daily_website(traffic, window)
    fig, ax = plt.subplots(figsize=(13, 4.6))
    series = [("sessions", "Sessions"), ("engaged_sessions", "Engaged sessions"), ("bounced_sessions", "Bounced sessions")]
    for color, (col, label) in zip(COLORS, series):
        ax.plot(d.index, d[col], color=color, linewidth=2, label=label)
        ax.text(d.index[-1] + pd.Timedelta(hours=10), d[col].iloc[-1], label, color=TEXT, fontsize=9, va="center")
    style(ax, f"Trend over time: sessions, engaged sessions and bounced sessions per day, "
              f"{period_label(window)} (sample data)")
    ax.set_xlim(d.index[0] - pd.Timedelta(hours=12), d.index[-1] + pd.Timedelta(days=3.5))
    ax.set_ylim(bottom=0)
    day_axis(ax)
    ax.legend(frameon=False, loc="upper left", ncols=3, labelcolor=TEXT, bbox_to_anchor=(0, 1.02))
    save(fig, "chart_2_website_trend.png")


def chart_search_performance(gsc_daily):
    window, prev_window = periods(gsc_daily["date"])
    now, daily = search_kpis(gsc_daily, window)
    before, _ = search_kpis(gsc_daily, prev_window)

    fig = plt.figure(figsize=(13, 4.2))
    draw_header(fig, "Search Performance", window, prev_window)
    draw_kpi_row(fig, [
        {"name": "Total impressions", "value": f"{now['impressions']:,.0f}", "daily": daily["impressions"],
         "change": change(now["impressions"], before["impressions"]), "meaning": "Times your site appeared in search"},
        {"name": "Total clicks", "value": f"{now['clicks']:,.0f}", "daily": daily["clicks"],
         "change": change(now["clicks"], before["clicks"]), "meaning": "Visitors who clicked through"},
        {"name": "Click-through rate", "value": f"{now['ctr']:.2f}%", "daily": daily["ctr"],
         "change": change(now["ctr"], before["ctr"]), "meaning": "Clicks per impression"},
        {"name": "Avg page position", "value": f"{now['avg_position']:.1f}", "daily": daily["avg_position"],
         "change": change(now["avg_position"], before["avg_position"], higher_is_better=False),
         "meaning": "Average ranking (lower is better)"},
    ], y=0.12, h=0.62)
    fig.text(0.02, 0.03, "Sample data (made up). Google's newest days are not finished yet, so the period ends "
             f"on {window[1].day} {window[1]:%b}.", fontsize=8.5, color=MUTED)
    fig.savefig(config.REPORTS_DIR / "chart_3_search_performance.png", dpi=150)
    plt.close(fig)


def chart_search_trend(gsc_daily):
    window, _ = periods(gsc_daily["date"])
    d = gsc_daily[gsc_daily["date"].between(*window)].set_index("date")
    # Three measures on three different scales -> three small charts, one scale each
    fig, axes = plt.subplots(3, 1, figsize=(13, 7.2), sharex=True)
    panels = [("impressions", "Impressions per day", "{x:,.0f}"),
              ("clicks", "Clicks per day", "{x:,.0f}"),
              ("ctr", "Click-through rate per day (%)", "{x:.1f}%")]
    for ax, (col, title, fmt) in zip(axes, panels):
        ax.plot(d.index, d[col], color=COLORS[0], linewidth=2)
        style(ax, title)
        ax.yaxis.set_major_formatter(StrMethodFormatter(fmt))
        ax.set_ylim(bottom=0)
    day_axis(axes[-1])
    fig.suptitle(f"Trend over time: Google search, {period_label(window)} (sample data)",
                 x=0.01, ha="left", fontsize=13, color=TEXT)
    save(fig, "chart_4_search_trend.png")


def chart_channel_mix(share):
    fig, ax = plt.subplots(figsize=(9, 4))
    bottom = np.zeros(len(share))
    for color, channel in zip(COLORS, share.columns):
        ax.bar(share.index, share[channel], bottom=bottom, color=color, label=channel,
               width=0.55, edgecolor="white", linewidth=2)
        bottom += share[channel].to_numpy()
    style(ax, "Share of sessions by channel, per month (%)")
    ax.set_ylim(0, 100)
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(1, 1), labelcolor=TEXT, reverse=True)
    save(fig, "chart_5_channel_mix.png")


def chart_top_pages(top):
    data = top.sort_values("sessions")
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.barh(data.index, data["sessions"], color=COLORS[0], height=0.6)
    for y, value in enumerate(data["sessions"]):
        ax.text(value, y, f" {value:,}", va="center", color=TEXT, fontsize=9)
    style(ax, "Top 10 pages by sessions (GA4)", numbers_on="x")
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    save(fig, "chart_6_top_pages.png")


# ------------------------------------------------------------------
# Run all
# ------------------------------------------------------------------
def analyze():
    print("\nSTEP 4: Analyzing data")
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    t = load_tables()

    summary = monthly_summary(t["traffic"], t["gsc_daily"])
    share = channel_mix(t["traffic"])
    pages = top_pages(t["pages"])
    wins = seo_quick_wins(t["queries"])
    unusual = unusual_days(t["traffic"])
    r = clicks_vs_organic_sessions(t["traffic"], t["gsc_daily"])

    summary.to_csv(config.REPORTS_DIR / "monthly_summary.csv")
    share.to_csv(config.REPORTS_DIR / "channel_mix_by_month.csv")
    pages.to_csv(config.REPORTS_DIR / "top_pages.csv")
    wins.to_csv(config.REPORTS_DIR / "seo_quick_wins.csv")
    unusual.to_csv(config.REPORTS_DIR / "unusual_days.csv", index=False)

    # The same views as the dashboard pages, then two extra charts
    chart_website_analytics(t["traffic"])
    chart_website_trend(t["traffic"])
    chart_search_performance(t["gsc_daily"])
    chart_search_trend(t["gsc_daily"])
    chart_channel_mix(share)
    chart_top_pages(pages)

    # Short written summary: latest month vs the month before
    last, prev = summary.index[-1], summary.index[-2]
    s = summary.loc[last]
    lines = [
        f"MERIDIAN PARTNERS - ANALYSIS SUMMARY ({summary.index[0]} to {last})",
        "",
        f"Sessions per day      {s['sessions_per_day']:>8,.1f}   ({s['sessions_per_day_mom_%']:+.1f}% vs {prev})",
        f"Engagement rate       {s['engagement_rate_%']:>7.2f}%   ({prev}: {summary.loc[prev, 'engagement_rate_%']:.2f}%)",
        f"Search clicks per day {s['clicks_per_day']:>8,.1f}   ({s['clicks_per_day_mom_%']:+.1f}% vs {prev})",
        f"Search CTR            {s['ctr_%']:>7.2f}%   ({prev}: {summary.loc[prev, 'ctr_%']:.2f}%)",
        f"Avg Google position   {s['avg_position']:>8.1f}   ({prev}: {summary.loc[prev, 'avg_position']:.1f}, lower is better)",
        "",
        f"Biggest channel in {last}: {share.loc[last].idxmax()} ({share.loc[last].max():.1f}% of sessions)",
        f"Top page: {pages.index[0]} ({pages['share_of_sessions_%'].iloc[0]:.1f}% of page sessions)",
        f"SEO quick wins (non-brand terms on Google page 2): {len(wins)}"
        + (f" - biggest: '{wins.index[0]}' at position {wins['avg_position'].iloc[0]}" if len(wins) else ""),
        f"Unusual days (more than 2 std. dev. from the weekday normal): {len(unusual)}",
        f"Google clicks vs organic sessions, correlation r = {r:.2f}",
    ]
    (config.REPORTS_DIR / "summary.txt").write_text("\n".join(lines), encoding="utf-8")

    for line in lines:
        print("  " + line)
    print(f"\n  reports  : {config.REPORTS_DIR}")


if __name__ == "__main__":
    analyze()

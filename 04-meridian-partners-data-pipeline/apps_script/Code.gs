// ============================================
// MERIDIAN PARTNERS — ANALYTICS DASHBOARD (web app)
//
// How the data gets here:
//   1. Python pipeline (../python) fetches GA4 + Search Console data,
//      cleans it with pandas, and saves it to the database (Cloud SQL, MySQL).
//   2. This script reads the database with SQL and sends the numbers
//      to Index.html, the dashboard page.
//
// One-time setup:
//   Project Settings -> Script Properties:
//     DB_URL       jdbc:mysql://<cloud-sql-ip>:3306/meridian_analytics
//     DB_USER      dashboard_reader        (a read-only database user)
//     DB_PASSWORD  ********
//   Deploy -> New deployment -> Web app
// ============================================


// ============================================
// WEB APP ENTRY POINT
// ============================================
function doGet() {
  return HtmlService.createHtmlOutputFromFile('Index')
    .setTitle('Meridian Partners Analytics Dashboard')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}


// ============================================
// DATABASE HELPERS
// ============================================
function openDb() {
  var props = PropertiesService.getScriptProperties();
  return Jdbc.getConnection(
    props.getProperty('DB_URL'),
    props.getProperty('DB_USER'),
    props.getProperty('DB_PASSWORD')
  );
}

// Runs one SQL query and returns the rows as objects:
//   [{ date: '2026-11-01', sessions: 245 }, ...]
// "?" in the SQL is filled with the params, in order (safe from SQL injection).
// Values that look like numbers come back as numbers.
function runQuery(conn, sql, params) {
  var stmt = conn.prepareStatement(sql);
  (params || []).forEach(function(value, i) {
    stmt.setString(i + 1, value);
  });

  var rs = stmt.executeQuery();
  var meta = rs.getMetaData();
  var columnCount = meta.getColumnCount();
  var rows = [];

  while (rs.next()) {
    var row = {};
    for (var c = 1; c <= columnCount; c++) {
      var value = rs.getString(c);
      var isNumber = value !== null && value !== '' && !isNaN(value);
      row[meta.getColumnLabel(c)] = isNumber ? Number(value) : value;
    }
    rows.push(row);
  }

  rs.close();
  stmt.close();
  return rows;
}


// ============================================
// DATE RANGE — first and last day in the database,
// so the date picker opens with real dates
// ============================================
function getDataDateRange() {
  var conn;
  try {
    conn = openDb();
    var r = runQuery(conn, 'SELECT MIN(date) AS minDate, MAX(date) AS maxDate FROM ga4_traffic')[0];
    return { min: r.minDate, max: r.maxDate, lastUpdated: getLastUpdated(conn) };
  } catch (err) {
    return { error: err.message };
  } finally {
    if (conn) conn.close();
  }
}

// When the Python pipeline last ran
function getLastUpdated(conn) {
  var r = runQuery(conn, 'SELECT MAX(run_at) AS lastRun FROM pipeline_runs')[0];
  return r ? r.lastRun : '';
}


// ============================================
// WEBSITE (GA4) — reads ga4_traffic + ga4_pages
// startDate / endDate are 'YYYY-MM-DD' (both days included)
// ============================================
function getDashboardData(startDate, endDate) {
  var conn;
  try {
    conn = openDb();
    var range = [startDate, endDate];
    var prev = shiftPeriodBack(startDate, endDate);

    // Rates are weighted by sessions: a day with 500 sessions counts more than a day with 5.
    var dailyTrend = runQuery(conn,
      'SELECT date, SUM(sessions) AS sessions, SUM(engaged_sessions) AS engagedSessions, ' +
      '       SUM(engagement_rate * sessions) / SUM(sessions) AS engagementRate ' +
      'FROM ga4_traffic WHERE date BETWEEN ? AND ? ' +
      'GROUP BY date ORDER BY date', range);

    var channels = runQuery(conn,
      'SELECT channel_group AS channel, SUM(sessions) AS sessions ' +
      'FROM ga4_traffic WHERE date BETWEEN ? AND ? ' +
      'GROUP BY channel_group ORDER BY SUM(sessions) DESC', range);

    var countries = runQuery(conn,
      'SELECT country, SUM(sessions) AS sessions, ' +
      '       SUM(engagement_rate * sessions) / SUM(sessions) AS engagementRate, ' +
      '       SUM(avg_session_duration * sessions) / SUM(sessions) AS avgSessionDuration ' +
      'FROM ga4_traffic WHERE date BETWEEN ? AND ? ' +
      'GROUP BY country ORDER BY SUM(sessions) DESC LIMIT 10', range);

    var pages = runQuery(conn,
      'SELECT page_name AS page, SUM(sessions) AS sessions, ' +
      '       SUM(engagement_rate * sessions) / SUM(sessions) AS engagementRate, ' +
      '       SUM(bounce_rate * sessions) / SUM(sessions) AS bounceRate ' +
      'FROM ga4_pages WHERE date BETWEEN ? AND ? ' +
      'GROUP BY page_name ORDER BY SUM(sessions) DESC LIMIT 10', range);

    return {
      kpis:           ga4Kpis(conn, startDate, endDate),
      previousPeriod: ga4Kpis(conn, prev.start, prev.end),
      dailyTrend:     dailyTrend,
      channels:       channels,
      countries:      countries,
      pages:          pages,
      lastUpdated:    getLastUpdated(conn)
    };
  } catch (err) {
    return { error: err.message };
  } finally {
    if (conn) conn.close();
  }
}

// Top-line GA4 numbers for one date range
function ga4Kpis(conn, startDate, endDate) {
  var r = runQuery(conn,
    'SELECT SUM(sessions) AS sessions, SUM(engaged_sessions) AS engaged, ' +
    '       SUM(active_users) AS users, SUM(new_users) AS newUsers, SUM(page_views) AS pageViews, ' +
    '       SUM(engagement_rate * sessions) / SUM(sessions) AS engagementRate, ' +
    '       SUM(bounce_rate * sessions) / SUM(sessions) AS bounceRate, ' +
    '       SUM(avg_session_duration * sessions) / SUM(sessions) AS avgDuration ' +
    'FROM ga4_traffic WHERE date BETWEEN ? AND ?', [startDate, endDate])[0] || {};

  var sessions = r.sessions || 0;
  return {
    sessions:           sessions,
    engagedSessions:    r.engaged || 0,
    users:              r.users || 0,
    newUsers:           r.newUsers || 0,
    pageViews:          r.pageViews || 0,
    engagementRate:     r.engagementRate || 0,
    bounceRate:         r.bounceRate || 0,
    avgSessionDuration: r.avgDuration || 0,
    pagesPerSession:    sessions > 0 ? (r.pageViews || 0) / sessions : 0
  };
}


// ============================================
// GOOGLE SEARCH (GSC) — reads gsc_daily + gsc_queries
//
// KPI cards use gsc_daily (full totals). The breakdowns use gsc_queries,
// which is a bit smaller: Google hides rare search terms for privacy.
// ============================================
function getGscDashboardData(startDate, endDate) {
  var conn;
  try {
    conn = openDb();
    var range = [startDate, endDate];
    var prev = shiftPeriodBack(startDate, endDate);

    var dailyTrend = runQuery(conn,
      'SELECT date, clicks, impressions, ctr, avg_position AS avgPosition ' +
      'FROM gsc_daily WHERE date BETWEEN ? AND ? ORDER BY date', range);

    return {
      kpis:           gscKpis(conn, startDate, endDate),
      previousPeriod: gscKpis(conn, prev.start, prev.end),
      dailyTrend:     dailyTrend,
      queries:        gscBreakdown(conn, 'query',      range, 15),
      pages:          gscBreakdown(conn, 'page_name',  range, 10),
      devices:        gscBreakdown(conn, 'device',     range, 5),
      countries:      gscBreakdown(conn, 'country',    range, 10),
      queryTypes:     gscBreakdown(conn, 'query_type', range, 2),   // Brand vs Non-brand
      lastUpdated:    getLastUpdated(conn)
    };
  } catch (err) {
    return { error: err.message };
  } finally {
    if (conn) conn.close();
  }
}

// Top-line Search Console numbers for one date range.
// CTR = total clicks / total impressions. Position is weighted by impressions.
function gscKpis(conn, startDate, endDate) {
  var r = runQuery(conn,
    'SELECT SUM(clicks) AS clicks, SUM(impressions) AS impressions, ' +
    '       SUM(clicks) * 100.0 / SUM(impressions) AS ctr, ' +
    '       SUM(avg_position * impressions) / SUM(impressions) AS avgPosition ' +
    'FROM gsc_daily WHERE date BETWEEN ? AND ?', [startDate, endDate])[0] || {};

  return {
    clicks:      r.clicks || 0,
    impressions: r.impressions || 0,
    ctr:         r.ctr || 0,
    avgPosition: r.avgPosition || 0
  };
}

// Clicks, impressions, CTR and position grouped by one column of gsc_queries.
// "column" always comes from the code above, never from the user.
function gscBreakdown(conn, column, range, limit) {
  return runQuery(conn,
    'SELECT ' + column + ' AS name, SUM(clicks) AS clicks, SUM(impressions) AS impressions, ' +
    '       SUM(clicks) * 100.0 / SUM(impressions) AS ctr, ' +
    '       SUM(avg_position * impressions) / SUM(impressions) AS avgPosition ' +
    'FROM gsc_queries WHERE date BETWEEN ? AND ? ' +
    'GROUP BY ' + column + ' ORDER BY SUM(impressions) DESC LIMIT ' + Number(limit), range);
}


// ============================================
// DATE HELPERS
// ============================================

// The same number of days just before the chosen range, for "vs previous period".
// 2026-11-01..2026-11-30  ->  2026-10-02..2026-10-31
function shiftPeriodBack(startDate, endDate) {
  var oneDay = 86400000;
  var start = parseYmd(startDate);
  var end = parseYmd(endDate);
  var prevEnd = new Date(start.getTime() - oneDay);
  var prevStart = new Date(prevEnd.getTime() - (end.getTime() - start.getTime()));
  return { start: toYmd(prevStart), end: toYmd(prevEnd) };
}

function parseYmd(ymd) {
  var p = String(ymd).substring(0, 10).split('-');
  return new Date(Date.UTC(Number(p[0]), Number(p[1]) - 1, Number(p[2])));
}

function toYmd(d) {
  return d.toISOString().substring(0, 10);
}

"""Standalone interactive HTML dashboard: site filter, KPI tiles, charts and drill-down tables.

The page is one file with Plotly.js and the data embedded, so it opens offline and can be emailed.
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
from plotly.offline import get_plotlyjs

from dealer_group_performance_bi import kpis


def dashboard_data(con: duckdb.DuckDBPyConnection) -> dict:
    """Everything the page needs, pre-aggregated by site so the browser only filters and sums."""
    sales = con.execute(
        """SELECT site_name, strftime(month_start, '%Y-%m') AS month, stock_type, units, unit_target,
                  total_gross::DOUBLE AS total_gross, finance_units FROM v_site_month_sales"""
    ).df()
    after = con.execute(
        """SELECT site_name, strftime(month_start, '%Y-%m') AS month, hours_sold::DOUBLE AS hours_sold,
                  hours_clocked::DOUBLE AS hours_clocked, hours_attended::DOUBLE AS hours_attended,
                  aftersales_gross::DOUBLE AS aftersales_gross, overheads::DOUBLE AS overheads
           FROM v_site_month_aftersales"""
    ).df()
    ageing = con.execute(
        """SELECT site_name, strftime(week_end, '%Y-%m-%d') AS week_end, age_band, count(*) AS vehicles
           FROM v_used_stock_weekly GROUP BY ALL ORDER BY week_end"""
    ).df()
    sites = [s for s in kpis.scorecard(con).site_name if s != "Group"]
    aged = {s: kpis.aged_stock_list(con, s, 60).to_dict("records") for s in sites}
    techs = {s: kpis.technician_league(con, s).to_dict("records") for s in sites}
    return {
        "sites": sites,
        "sales": sales.to_dict("records"),
        "aftersales": after.to_dict("records"),
        "ageing": ageing.to_dict("records"),
        "aged": aged,
        "techs": techs,
    }


TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Northvale Motor Group: Performance 2026</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{font-family:system-ui,-apple-system,Segoe UI,sans-serif;margin:0;background:#f5f7fa;color:#1f2933}
header{background:#102a43;color:#fff;padding:16px 28px;display:flex;justify-content:space-between;align-items:center}
header h1{font-size:20px;margin:0} select{font-size:14px;padding:4px 8px}
main{padding:20px 28px;max-width:1280px;margin:auto}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}
.tile{background:#fff;border-radius:8px;padding:12px 14px;box-shadow:0 1px 2px #0002}
.tile .v{font-size:24px;font-weight:600}.tile .l{font-size:12px;color:#52606d}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:14px}
.card{background:#fff;border-radius:8px;padding:10px;box-shadow:0 1px 2px #0002}
table{border-collapse:collapse;width:100%;font-size:13px} th,td{padding:4px 8px;border-bottom:1px solid #e4e7eb;text-align:left}
.wide{grid-column:1/-1}.drill{display:grid;grid-template-columns:1fr 1fr;gap:0 24px}
.note{font-size:12px;color:#52606d} @media(max-width:900px){.grid,.drill{grid-template-columns:1fr}}
</style><script>__PLOTLY__</script></head>
<body><header><h1>Northvale Motor Group &middot; Performance 2026 <span class="note" style="color:#bcccdc">
(fictional data)</span></h1>
<label>Site <select id="site"><option value="">All sites</option></select></label></header>
<main><div class="tiles" id="tiles"></div>
<div class="grid"><div class="card" id="units"></div><div class="card" id="ageing"></div>
<div class="card wide" id="workshop"></div><div class="card wide"><h3 id="drillTitle">Drill-down</h3>
<p class="note">Pick a site to see its used cars at 60+ days and its technician league.</p>
<div id="drill" class="drill"></div></div></div></main>
<script>
const D = __DATA__;
const sel = document.getElementById('site');
D.sites.forEach(s => sel.add(new Option(s, s)));
const sum = (rows, k) => rows.reduce((a, r) => a + r[k], 0);
const gbp = v => '£' + Math.round(v).toLocaleString('en-GB');
const day = d => d ? new Date(d + 'T00:00:00Z').toLocaleDateString('en-GB',
  {day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'}) : 'n/a';
const pct = v => (100 * v).toFixed(1) + '%';
function table(rows, cols) {
  if (!rows.length) return '<p class="note">None.</p>';
  return '<table><tr>' + cols.map(c => '<th>' + c + '</th>').join('') + '</tr>' + rows.map(r =>
    '<tr>' + cols.map(c => '<td>' + (typeof r[c] === 'number' && r[c] < 2 && c !== 'productivity_rank'
      ? pct(r[c]) : r[c]) + '</td>').join('') + '</tr>').join('') + '</table>';
}
function render() {
  const site = sel.value;
  const f = rows => rows.filter(r => !site || r.site_name === site);
  const sales = f(D.sales), aft = f(D.aftersales), age = f(D.ageing);
  const units = sum(sales, 'units');
  const lastWeek = age.length ? age[age.length - 1].week_end : null;
  const now = age.filter(r => r.week_end === lastWeek);
  const tiles = [
    ['Cars sold', units.toLocaleString('en-GB')],
    ['Target attainment', pct(units / sum(sales, 'unit_target'))],
    ['Vehicle gross', gbp(sum(sales, 'total_gross'))],
    ['Finance penetration', pct(sum(sales, 'finance_units') / units)],
    ['Used stock 90+ days (at ' + day(lastWeek) + ')', now.filter(r => r.age_band === '90+').reduce((a, r) => a + r.vehicles, 0)],
    ['Workshop efficiency', pct(sum(aft, 'hours_sold') / sum(aft, 'hours_clocked'))],
    ['Overhead absorption', pct(sum(aft, 'aftersales_gross') / sum(aft, 'overheads'))],
  ];
  document.getElementById('tiles').innerHTML = tiles.map(t =>
    '<div class="tile"><div class="v">' + t[1] + '</div><div class="l">' + t[0] + '</div></div>').join('');
  const months = [...new Set(sales.map(r => r.month))].sort();
  const byMonth = (k, type) => months.map(m => sum(sales.filter(r => r.month === m && r.stock_type === type), k));
  Plotly.react('units', [
    {type: 'bar', name: 'New', x: months, y: byMonth('units', 'new'), marker: {color: '#2a6fdb'}},
    {type: 'bar', name: 'Used', x: months, y: byMonth('units', 'used'), marker: {color: '#7fa7ea'}},
    {type: 'scatter', name: 'Target', x: months,
     y: months.map(m => sum(sales.filter(r => r.month === m), 'unit_target')), line: {color: '#e8833a'}}],
    {title: {text: 'Units sold vs target'}, barmode: 'stack', height: 330, margin: {t: 40, r: 10}});
  const weeks = [...new Set(age.map(r => r.week_end))].sort();
  const colours = {'0-29': '#2a6fdb', '30-59': '#7fa7ea', '60-89': '#e8833a', '90+': '#c0392b'};
  Plotly.react('ageing', Object.keys(colours).map(b => ({type: 'scatter', stackgroup: 'a', name: b + ' days',
    x: weeks, y: weeks.map(w => age.filter(r => r.week_end === w && r.age_band === b)
      .reduce((a, r) => a + r.vehicles, 0)), line: {color: colours[b]}})),
    {title: {text: 'Used stock by age, weekly'}, height: 330, margin: {t: 40, r: 10}});
  const sites = D.sites.filter(s => !site || s === site);
  const ratio = (s, a, b) => { const r = D.aftersales.filter(x => x.site_name === s); return sum(r, a) / sum(r, b); };
  Plotly.react('workshop', [
    {type: 'bar', name: 'Efficiency', x: sites, y: sites.map(s => ratio(s, 'hours_sold', 'hours_clocked'))},
    {type: 'bar', name: 'Absorption', x: sites, y: sites.map(s => ratio(s, 'aftersales_gross', 'overheads'))}],
    {title: {text: 'Workshop efficiency and absorption (click a site)'}, yaxis: {tickformat: '.0%'}, height: 330,
     margin: {t: 40, r: 10}});
  drill(site, lastWeek);
}
function drill(site, lastWeek) {
  const t = document.getElementById('drillTitle'), d = document.getElementById('drill');
  if (!site) { t.textContent = 'Drill-down'; d.innerHTML = ''; return; }
  t.textContent = site + ': drill-down';
  d.innerHTML = '<div><h4>Used cars at 60+ days on ' + day(lastWeek) + '</h4>' +
    table(D.aged[site], ['registration_ref', 'make', 'segment', 'days_in_stock', 'stock_value']) +
    '</div><div><h4>Technician league</h4>' +
    table(D.techs[site], ['tech_code', 'grade', 'efficiency', 'utilisation', 'productivity', 'productivity_rank']) + '</div>';
}
sel.addEventListener('change', render);
render();
document.getElementById('workshop').on('plotly_click', e => { sel.value = e.points[0].x; render(); });
</script></body></html>
"""


def build_dashboard(con: duckdb.DuckDBPyConnection, path: Path, embed_plotly: bool = True) -> Path:
    """Write the dashboard HTML to ``path``. ``embed_plotly=False`` leaves the library out (for tests)."""
    data = json.dumps(dashboard_data(con), default=str)
    html = TEMPLATE.replace("__DATA__", data).replace("__PLOTLY__", get_plotlyjs() if embed_plotly else "")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path

"""Self-contained Flask dashboard for the news-driven paper-trading test.

Reads the paper portfolio, equity curve, and alert feed (all JSON on disk,
written by run_stock_alerts.py) and renders:
  * equity curve over time (Chart.js)
  * open positions + live unrealized P&L
  * trade history + summary stats
  * recent alerts feed (Claude's direction/reason/confidence)

It is read-only — the alerter process does the trading; this just visualizes the
state files. Run both at once: the alerter in one terminal, this in another.
The page auto-refreshes its data every 20s via a small fetch poll.
"""

import os

from flask import Flask, jsonify, render_template_string

from config import PaperConfig
from dashboard.alert_feed import AlertFeed
from dashboard.stock_paper_engine import StockPaperEngine


def _noop_price(_ticker):
    # The dashboard never opens trades; it loads persisted state and reads
    # last_price from it. A no-op price fn avoids hitting the network on render.
    return None


def create_stock_app(paper_cfg: PaperConfig | None = None) -> Flask:
    paper_cfg = paper_cfg or PaperConfig()
    app = Flask(__name__)

    def _engine() -> StockPaperEngine:
        # Reload from disk each request so we reflect the alerter's latest writes.
        return StockPaperEngine(paper_cfg, price_fn=_noop_price)

    feed = AlertFeed()

    @app.get("/")
    def index():
        return render_template_string(_PAGE)

    @app.get("/api/data")
    def api_data():
        eng = _engine()
        return jsonify({
            "status": eng.status(),
            "positions": eng.positions_view(),
            "trades": eng.trades_view(limit=100),
            "equity": eng.equity_view(),
            "alerts": feed.recent(limit=40),
        })

    return app


_PAGE = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>News Paper-Trading Dashboard</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4"></script>
<style>
  :root { --bg:#0e1117; --card:#161b22; --line:#30363d; --green:#3fb950;
          --red:#f85149; --txt:#e6edf3; --muted:#8b949e; --accent:#58a6ff; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--txt);
         font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif; }
  header { padding:16px 22px; border-bottom:1px solid var(--line);
           display:flex; align-items:baseline; gap:14px; flex-wrap:wrap; }
  h1 { font-size:18px; margin:0; font-weight:600; }
  .muted { color:var(--muted); font-size:13px; }
  .wrap { padding:18px 22px; max-width:1200px; margin:0 auto; }
  .cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr));
           gap:12px; margin-bottom:18px; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:10px;
          padding:14px 16px; }
  .card .k { font-size:12px; color:var(--muted); text-transform:uppercase;
             letter-spacing:.04em; }
  .card .v { font-size:22px; font-weight:600; margin-top:4px; }
  .green { color:var(--green); } .red { color:var(--red); }
  .panel { background:var(--card); border:1px solid var(--line); border-radius:10px;
           padding:16px; margin-bottom:18px; }
  .panel h2 { font-size:14px; margin:0 0 12px; color:var(--muted);
              text-transform:uppercase; letter-spacing:.04em; }
  table { width:100%; border-collapse:collapse; font-size:13px; }
  th,td { text-align:right; padding:7px 10px; border-bottom:1px solid var(--line); }
  th:first-child, td:first-child { text-align:left; }
  th { color:var(--muted); font-weight:500; }
  .tag { display:inline-block; padding:1px 7px; border-radius:6px; font-size:11px;
         font-weight:600; }
  .bull { background:rgba(63,185,80,.15); color:var(--green); }
  .bear { background:rgba(248,81,73,.15); color:var(--red); }
  .feed-item { padding:10px 0; border-bottom:1px solid var(--line); }
  .feed-item .h { font-weight:600; margin:2px 0; }
  .feed-item a { color:var(--accent); text-decoration:none; }
  .empty { color:var(--muted); padding:14px 0; font-style:italic; }
  canvas { max-height:280px; }
</style>
</head>
<body>
<header>
  <h1>📈 News Paper-Trading</h1>
  <span class="muted">hypothetical money — updates every 20s</span>
  <span class="muted" id="updated"></span>
</header>
<div class="wrap">
  <div class="cards" id="cards"></div>

  <div class="panel">
    <h2>Equity curve</h2>
    <canvas id="equityChart"></canvas>
    <div class="empty" id="equityEmpty" style="display:none">
      No equity history yet — start the alerter and let a scan or two run.
    </div>
  </div>

  <div class="panel">
    <h2>Open positions</h2>
    <div id="positions"></div>
  </div>

  <div class="panel">
    <h2>Recent alerts</h2>
    <div id="alerts"></div>
  </div>

  <div class="panel">
    <h2>Closed trades</h2>
    <div id="trades"></div>
  </div>
</div>

<script>
let chart;
const money = n => (n==null?'—':'$'+Number(n).toLocaleString(undefined,{maximumFractionDigits:0}));
const pct = n => (n==null?'—':(n>=0?'+':'')+Number(n).toFixed(2)+'%');
const cls = n => n>0?'green':(n<0?'red':'');

async function refresh(){
  let d;
  try { d = await (await fetch('/api/data')).json(); }
  catch(e){ return; }
  const s = d.status;

  // cards
  document.getElementById('cards').innerHTML = [
    ['Equity', money(s.equity), cls(s.equity - s.starting_capital)],
    ['Total return', pct(s.total_return_pct), cls(s.total_return_pct)],
    ['Realized P&L', money(s.realized_pnl), cls(s.realized_pnl)],
    ['Unrealized P&L', money(s.unrealized_pnl), cls(s.unrealized_pnl)],
    ['Cash', money(s.cash), ''],
    ['Open / Closed', s.open_positions+' / '+s.closed_trades, ''],
    ['Win rate', s.win_rate==null?'—':s.win_rate+'%', ''],
  ].map(([k,v,c])=>`<div class="card"><div class="k">${k}</div><div class="v ${c}">${v}</div></div>`).join('');

  // equity chart
  const eq = d.equity || [];
  document.getElementById('equityEmpty').style.display = eq.length<2?'block':'none';
  if(eq.length>=2){
    const labels = eq.map(p=>new Date(p.t).toLocaleString([], {month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'}));
    const vals = eq.map(p=>p.equity);
    if(!chart){
      chart = new Chart(document.getElementById('equityChart'), {
        type:'line',
        data:{labels, datasets:[{data:vals, borderColor:'#58a6ff', backgroundColor:'rgba(88,166,255,.1)',
              fill:true, tension:.2, pointRadius:0, borderWidth:2}]},
        options:{plugins:{legend:{display:false}}, scales:{
          x:{ticks:{color:'#8b949e',maxTicksLimit:8},grid:{color:'#21262d'}},
          y:{ticks:{color:'#8b949e'},grid:{color:'#21262d'}}}}
      });
    } else { chart.data.labels=labels; chart.data.datasets[0].data=vals; chart.update('none'); }
  }

  // positions
  const pos = d.positions||[];
  document.getElementById('positions').innerHTML = pos.length? `<table>
    <tr><th>Ticker</th><th>Shares</th><th>Entry</th><th>Last</th><th>Value</th><th>Unreal. P&L</th><th>%</th></tr>
    ${pos.map(p=>`<tr><td>${p.ticker}</td><td>${p.shares}</td><td>${p.entry_price}</td>
      <td>${p.last_price}</td><td>${money(p.market_value)}</td>
      <td class="${cls(p.unrealized_pnl)}">${money(p.unrealized_pnl)}</td>
      <td class="${cls(p.unrealized_pct)}">${pct(p.unrealized_pct)}</td></tr>`).join('')}
    </table>` : '<div class="empty">No open positions.</div>';

  // alerts
  const al = d.alerts||[];
  document.getElementById('alerts').innerHTML = al.length? al.map(a=>{
    const dirCls = a.direction==='bullish'?'bull':(a.direction==='bearish'?'bear':'');
    return `<div class="feed-item">
      <span class="tag ${dirCls}">${(a.direction||'').toUpperCase()}</span>
      <b>${(a.tickers||[]).join(', ')}</b>
      <span class="muted">· ${a.magnitude}/${a.time_horizon} · conf ${Math.round((a.confidence||0)*100)}%</span>
      ${a.paper_action?`<span class="muted">· ${a.paper_action}</span>`:''}
      <div class="h">${a.title||''}</div>
      <div class="muted">🧠 ${a.reason||''}</div>
      <div class="muted">${a.publisher||''} · ${new Date(a.t).toLocaleString()} · <a href="${a.url}" target="_blank">link</a></div>
    </div>`;
  }).join('') : '<div class="empty">No alerts yet.</div>';

  // trades
  const tr = d.trades||[];
  document.getElementById('trades').innerHTML = tr.length? `<table>
    <tr><th>Ticker</th><th>Entry</th><th>Exit</th><th>P&L</th><th>%</th><th>Why closed</th><th>Closed</th></tr>
    ${tr.map(t=>`<tr><td>${t.ticker}</td><td>${t.entry_price}</td><td>${t.exit_price}</td>
      <td class="${cls(t.pnl)}">${money(t.pnl)}</td>
      <td class="${cls(t.pnl_pct)}">${pct(t.pnl_pct)}</td>
      <td>${t.close_reason}</td>
      <td class="muted">${new Date(t.exit_time).toLocaleString([], {month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})}</td></tr>`).join('')}
    </table>` : '<div class="empty">No closed trades yet.</div>';

  document.getElementById('updated').textContent = 'updated '+new Date().toLocaleTimeString();
}
refresh();
setInterval(refresh, 20000);
</script>
</body>
</html>
"""

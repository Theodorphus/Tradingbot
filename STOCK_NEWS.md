# News-Driven Stock Alerting

A slice that turns the crypto news dashboard into a **news-driven stock**
tool: fetch recent news for a watchlist, judge each item's likely near-term
price impact with Claude, and surface the actionable ones. The crypto
dashboard is untouched and still works.

## What it does today (Phase 1 + Claude)

1. **Fetch** recent news per ticker from yfinance (`dashboard/stock_news_fetcher.py`).
2. **Tag** each item with the watchlist tickers it mentions — including via
   aliases, so a "Musk" headline tags TSLA even without the word "Tesla".
3. **Interpret** each item with Claude (`dashboard/claude_scorer.py`):
   direction, magnitude, time horizon, confidence, and a one-line reason —
   returned as guaranteed-valid JSON via structured outputs.
4. **Rank** actionable items (bullish/bearish + medium/large move) first.

> ⚠️ **Reality check.** A phone alert is already too late for the first-second
> algorithmic spike on a Musk/Trump headline. This targets news whose move
> plays out over **minutes-to-hours** — and `time_horizon` flags "minutes"
> items you realistically can't catch. Treat it as a *"why is TSLA moving and
> what's the read"* tool, not a guaranteed entry. You place trades manually.

## Setup

Python is installed at `.venv` in this project. From the project root:

```powershell
# Activate the venv (PowerShell)
.\.venv\Scripts\Activate.ps1

# Or just call the venv python directly without activating:
#   .\.venv\Scripts\python.exe run_stock_news.py ...
```

Add your Anthropic API key to a `.env` file in the project root (gitignored):

```
ANTHROPIC_API_KEY=sk-ant-...
```

## Usage

```powershell
# Score TSLA news (needs the API key):
python run_stock_news.py --ticker TSLA

# Whole watchlist:
python run_stock_news.py --all

# Just fetch + tag, no Claude (free, no key needed):
python run_stock_news.py --ticker TSLA --no-score

# Also show the current price per ticker:
python run_stock_news.py --ticker TSLA --price
```

Sample scored line:

```
[▲ BULL] TSLA           Tesla China sales jump 22% in May  ⚡ACTIONABLE
          large/days conf=0.70 — Strong China demand rebound beats expectations.
          Motley Fool · 0.8h ago · https://...
```

## Configuration

Everything lives in `config.py`:

- **`STOCK_WATCHLIST`** — tickers → alias lists. Add the names, products, and
  people that move each stock. This is the highest-leverage thing to tune.
- **`StockNewsConfig.claude_model`** — `claude-haiku-4-5` by default (cheap,
  fast). Bump to `claude-opus-4-8` for higher-stakes interpretation once the
  loop is proven.
- **`score_max_age_hours`** — only score news newer than this (saves tokens).
- **`alert_min_confidence`** — threshold the notification phase will use.

## Cost

Haiku 4.5 is ~$1 / 5$ per million input/output tokens. Each headline is a few
hundred tokens, and the (large) system prompt is **prompt-cached** so repeat
calls cost ~0.1× on that portion. Scoring a full watchlist refresh is well
under a cent. Keep `--no-score` for free fetching while developing.

## Telegram alerts (Phase: notifications)

Push actionable items to your phone. The scanner fetches + scores the watchlist
on an interval and sends a Telegram message only for items Claude flags as
actionable (bullish/bearish + medium/large move), fresh, confident enough, and
not already alerted.

### One-time setup

1. **Create a bot.** In Telegram, message **@BotFather**, send `/newbot`,
   follow the prompts, and copy the **bot token** it gives you.
2. Put the token in `.env`:
   ```
   TELEGRAM_BOT_TOKEN=123456:ABC-your-token
   ```
3. **Get your chat id.** Open your new bot in Telegram and send it any message
   (e.g. "hi"). Then run:
   ```powershell
   .\.venv\Scripts\python.exe get_telegram_chat_id.py
   ```
   Paste the printed id into `.env`:
   ```
   TELEGRAM_CHAT_ID=987654321
   ```
4. **Test the connection:**
   ```powershell
   .\.venv\Scripts\python.exe run_stock_alerts.py --test
   ```
   You should get a "✅ Trading2 alerts connected" message on your phone.

### Running the alerter

```powershell
# Preview what WOULD be sent, send nothing (no Telegram needed):
.\.venv\Scripts\python.exe run_stock_alerts.py --once --dry-run

# One real scan (sends to Telegram):
.\.venv\Scripts\python.exe run_stock_alerts.py --once

# Run continuously, scanning every 5 min (Ctrl+C to stop):
.\.venv\Scripts\python.exe run_stock_alerts.py

# Faster scans (e.g. every 60s):
.\.venv\Scripts\python.exe run_stock_alerts.py --interval 60
```

### Tuning alerts

In `config.py` → `TelegramConfig`:
- **`scan_interval`** — how often to scan (default 300s). Don't go too low;
  yfinance and your token budget both prefer a few minutes.
- **`min_confidence`** — raise to get fewer, higher-conviction alerts (default 0.55).
- **`max_alert_age_hours`** — ignore news older than this (default 6h), so a
  cold start doesn't dump stale items on your phone.

Dedupe state lives in `data/stock_news/alerted.json` (item IDs expire after 72h).

## Outcome tracking — does the edge actually exist?

This is the most important phase: it tells you whether the alerts predict moves
**before** you risk real money. Every time an alert fires, it logs Claude's
prediction plus the price at that moment. Then, at 15 min / 1 hr / 1 day later,
it looks up what the price actually did and records whether the move went the
predicted way.

**It runs automatically** — no extra step. Whenever you run `run_stock_alerts.py`
(`--once` or continuously), it both fires new alerts and resolves any past
alerts whose checkpoints have come due. (Dry-run mode skips tracking, since no
real alerts fire.)

Data lives in `data/stock_news/outcomes.json`.

### Reading the report

```powershell
# Resolve any due checkpoints from price history, then show the report:
.\.venv\Scripts\python.exe report_outcomes.py --resolve
```

Example:

```
                                           15m                  1h                  1d
ALL alerts                    60%  +0.40% (n=5)    80%  +0.96% (n=5)    80%  +0.92% (n=5)
  magnitude=large            100%  +1.35% (n=2)   100%  +2.10% (n=2)   100%  +1.80% (n=2)
  confidence >=0.70          100%  +1.35% (n=2)   100%  +2.10% (n=2)   ...
```

- **hit rate** = % of alerts where price moved the predicted direction.
- **avg move** = average move *in the predicted direction* (your edge size).

**How to read it:** ~50% hit rate = no edge (coin flip). Meaningfully above 50%
*with a positive avg move* = a real signal. Watch especially whether
`magnitude=large` / `confidence>=0.70` beat the marginal alerts — if only the
high-conviction ones have edge, raise `min_confidence` and only trade those.

⚠️ **You need a sample before this means anything** — a few dozen resolved
alerts minimum. A 100% hit rate on n=2 is noise. Let it run for a couple of
weeks, then look.

⚠️ **Intraday history is only retained ~7 days by Yahoo.** The 15m/1h checkpoints
must be resolved within that window, so run `report_outcomes.py --resolve` (or
the scanner) at least every few days. The 1d checkpoint uses daily bars and is
fine long-term.

Note: this measures *prediction quality*, not trading P&L — it ignores
commissions, slippage, and the PDT rule on purpose. The question here is only
"does the signal have directional edge."

## Avanza / Sweden — markets & trading hours

You trade on Avanza from Sweden. A few practical notes baked into the tool:

- **The watchlist has both US and Nordic stocks.** US names (TSLA, NVDA, …) and
  OMX Stockholm names (Volvo `VOLV-B.ST`, Ericsson `ERIC-B.ST`, Investor
  `INVE-B.ST`, SEB `SEB-A.ST`, Atlas Copco `ATCO-A.ST`, H&M `HM-B.ST`). Nordic
  tickers use Yahoo's `.ST` suffix. Edit `STOCK_WATCHLIST` in `config.py` to add
  your own — any `.ST` ticker is auto-classified as Nordic.
- **No US PDT rule for you.** The "3 day-trades / 5 days" limit is a US
  regulation and doesn't apply to a Swedish resident on Avanza. You can trade as
  often as you like (Avanza courtage still makes over-trading costly, so stay
  selective).
- **Trading hours (Swedish time):** Stockholm stocks ~09:00–17:30; US stocks
  ~15:30–22:00. So Nordic names are tradeable during your workday; US names in
  the afternoon/evening.
- **Avanza has no usable order API** — placing trades is manual in the Avanza
  app. That's the intended flow: the tool alerts you, you decide and buy. (Don't
  use unofficial Avanza API libraries — they breach Avanza's terms.)
- **Honest caveat on Nordic news:** Swedish stocks generate far less
  English-language news than US megacaps, so you'll get fewer Nordic alerts and
  more of the raw items are generic listicles (which Claude correctly scores as
  neutral). The signal is real but thinner than for TSLA/NVDA.

### Market-hours alerts

By default the alerter **only notifies you when the stock's market is open**, so
you're not pinged at 03:00 about US news you can't trade until 15:30. A story
tagged with multiple tickers alerts if *any* of its markets is open.

Controlled in `config.py` → `TelegramConfig`:
- **`respect_market_hours`** — set `False` to alert anytime regardless of hours.
- **`premarket_minutes`** — how many minutes before the open to start alerting
  (default 30; news right before the bell is the most tradeable).

The startup log shows current market status, e.g.:
```
Market hours: US OPEN (local 11:09 Wed) | Nordic closed (local 17:09 Wed) (pre-market +30m)
```

Note: regular session hours only — exchange holidays aren't modeled, so on a US
holiday the gate will look "open" (worst case: an alert you can't immediately
trade).

## Paper trading + dashboard (watch it before risking real money)

The whole point: run this for a few days, let it paper-trade the alerts
automatically, and **watch the equity curve** to see if the strategy would have
made money — all hypothetical, no real capital.

### How the paper trading works

- A **bullish** actionable alert opens a hypothetical long in that ticker.
- A **bearish** alert on a held ticker closes it.
- Position size **scales with Claude's confidence** (5% of equity at the low end,
  up to 15% at top confidence — configurable).
- Everything is marked-to-market against live prices each scan, and equity is
  snapshotted so the dashboard can draw the curve.
- It runs automatically inside `run_stock_alerts.py` — no extra step. Turn it off
  with `--no-paper`.

State persists in `data/stock_news/paper_portfolio.json` and `equity_curve.json`,
so it survives restarts across the multi-day test.

> **Exit rule note:** by default positions close **only on a bearish alert**
> (your choice). Since an opposite alert may take a while, expect most positions
> to stay **open** during a short test — so watch **total equity** (realized +
> unrealized), not just closed-trade profit. To make trades resolve faster, set
> `use_time_exit=True` and/or `use_stop_target=True` in `config.py` → `PaperConfig`.

### Running it (two terminals)

**Terminal 1 — the alerter (does the trading):**
```powershell
.\.venv\Scripts\python.exe run_stock_alerts.py
```

**Terminal 2 — the dashboard (watches it):**
```powershell
.\.venv\Scripts\python.exe run_stock_dashboard.py
```
Then open **http://127.0.0.1:5001** in your browser.

The dashboard shows, auto-refreshing every 20s:
- **Equity curve** over time (the headline "are we making money" chart)
- **Open positions** with live unrealized P&L
- **Recent alerts** feed (Claude's direction / reason / confidence)
- **Closed trades** + stats (realized P&L, win rate)

### Tuning the paper trader

In `config.py` → `PaperConfig`:
- `starting_capital` — the hypothetical pot (default 100,000).
- `min_position_pct` / `max_position_pct` — confidence-scaled sizing band.
- `max_open_positions` — cap simultaneous holdings (default 8).
- `commission_pct` — set e.g. `0.0025` to model Avanza courtage.
- `use_time_exit` / `max_hold_hours` — auto-close after a hold period.
- `use_stop_target` / `stop_loss_pct` / `profit_target_pct` — stop/target exits.

> ⚠️ **This is a hypothetical simulation, not a promise.** Paper trading omits
> real-world frictions (you won't get the exact price shown, slippage on fills,
> news you can't act on instantly). A good paper equity curve is encouraging but
> not proof — treat it as a reason to start *small* with real money, not as a
> guarantee. Cross-check it against `report_outcomes.py` (raw prediction edge).

## Not done yet (next phases)

- **Exchange-holiday calendar** — so holidays don't count as "open".
- **Live cloud hosting** — so it runs 24/7 without your PC being on.
```

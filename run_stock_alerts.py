#!/usr/bin/env python
"""Background news-alert scanner — pushes actionable stock news to Telegram.

The loop, every ``scan_interval`` seconds:
  1. Fetch recent news for the watchlist (yfinance).
  2. Score fresh items with Claude (direction / magnitude / horizon / confidence).
  3. Keep items that are actionable (bullish/bearish + medium/large), fresh
     (within max_alert_age_hours), confident enough, and not already alerted.
  4. Push each to Telegram and record it so it won't re-alert.

Usage:
    # One scan, print what WOULD be sent, send nothing (safe to run anytime):
    python run_stock_alerts.py --once --dry-run

    # One real scan (sends to Telegram):
    python run_stock_alerts.py --once

    # Run continuously (Ctrl+C to stop):
    python run_stock_alerts.py

    # Send a connectivity test message and exit:
    python run_stock_alerts.py --test

Requires in .env: ANTHROPIC_API_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID.
"""

import argparse
import sys
import time
from datetime import datetime, timezone

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

from config import PaperConfig, StockNewsConfig, TelegramConfig, TICKER_MARKET
from dashboard.alert_feed import AlertFeed
from dashboard.alert_state import AlertState
from dashboard.claude_scorer import ClaudeScorer
from dashboard.market_hours import is_market_open, market_status
from dashboard.outcome_tracker import OutcomeTracker, make_price_at
from dashboard.stock_news_fetcher import StockNewsFetcher
from dashboard.stock_paper_engine import StockPaperEngine
from dashboard.telegram_notifier import TelegramNotifier


def _log(msg: str) -> None:
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def _age_hours(published_at: str) -> float:
    try:
        published = datetime.fromisoformat(published_at)
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        return (datetime.now(tz=timezone.utc) - published).total_seconds() / 3600
    except (ValueError, TypeError):
        return 999.0


def _current_price(ticker: str):
    """Best-effort current price, with a fallback for when fast_info is empty.

    fast_info.last_price is often None outside market hours, so fall back to the
    most recent intraday close. This is the "entry price" outcome tracking
    records, so it needs to return *something* whenever possible.
    """
    try:
        import yfinance as yf

        t = yf.Ticker(ticker)
        info = t.fast_info
        px = info.get("last_price") or info.get("lastPrice")
        if px:
            return float(px)
        hist = t.history(period="1d", interval="1m")
        if hist is not None and not hist.empty:
            return float(hist["Close"].iloc[-1])
    except Exception:
        pass
    return None


def _tradeable_now(item, tg_cfg) -> bool:
    """True if at least one of the item's tickers is in a market open right now.

    Multi-market items (e.g. a story tagged both a US and a Nordic ticker) alert
    if *any* of their markets is open — you can trade whichever is live.
    """
    if not tg_cfg.respect_market_hours:
        return True
    for ticker in item.tickers:
        market = TICKER_MARKET.get(ticker, "US")
        if is_market_open(market, premarket_minutes=tg_cfg.premarket_minutes):
            return True
    return False


def run_scan(news_cfg, tg_cfg, fetcher, scorer, notifier, state, tracker=None,
             price_at=None, paper=None, feed=None, dry_run=False):
    """Run a single fetch -> score -> filter -> notify pass. Returns alert count."""
    state.prune()

    # Mark the paper portfolio to market each scan (updates equity curve and
    # applies any time/stop exits), even when there's no new news.
    if paper is not None:
        paper.mark_to_market()

    # Resolve any outcome checkpoints that have come due since the last scan.
    if tracker is not None and price_at is not None:
        n = tracker.resolve_due(price_at)
        if n:
            _log(f"Resolved {n} outcome checkpoint(s). {tracker.pending_count()} record(s) still pending.")

    items = fetcher.fetch_all()
    _log(f"Fetched {len(items)} news items.")

    # Only score fresh, not-yet-alerted items — saves tokens.
    fresh = [
        i for i in items
        if _age_hours(i.published_at) <= news_cfg.score_max_age_hours
        and not state.already_alerted(i.id)
    ]
    if scorer.enabled and fresh:
        scored = scorer.score_items(fresh)
        _log(f"Scored {scored}/{len(fresh)} fresh items with {news_cfg.claude_model}.")
    elif not scorer.enabled:
        _log("Claude scorer disabled (no ANTHROPIC_API_KEY) — nothing to alert.")
        return 0

    # Filter to alert-worthy items.
    worthy = [
        i for i in fresh
        if i.is_actionable
        and i.confidence >= tg_cfg.min_confidence
        and _age_hours(i.published_at) <= tg_cfg.max_alert_age_hours
    ]
    # Market-hours gate: don't alert about stocks you can't trade right now.
    alerts = [i for i in worthy if _tradeable_now(i, tg_cfg)]
    held = len(worthy) - len(alerts)
    alerts.sort(key=lambda x: x.confidence, reverse=True)
    msg = f"{len(alerts)} actionable alert(s) after filtering."
    if held:
        msg += f" ({held} held — market closed.)"
    _log(msg)

    sent = 0
    for item in alerts:
        price = _current_price(item.tickers[0]) if item.tickers else None
        if dry_run:
            _log("DRY-RUN would send:")
            print(notifier.format_alert(item, price))
            print("-" * 60)
            sent += 1
            continue
        if notifier.send_alert(item, price):
            state.mark_alerted(item.id)
            if tracker is not None:
                tracker.record_alert(item, price)  # start tracking the outcome
            action = None
            if paper is not None:
                action = paper.on_alert(item)  # apply as a hypothetical trade
                if action:
                    _log(f"  paper: {action}")
            if feed is not None:
                feed.add(item, price=price, paper_action=action)
            _log(f"Sent alert: {','.join(item.tickers)} — {item.title[:60]}")
            sent += 1
        else:
            _log(f"FAILED to send alert for {item.id} (left unmarked, will retry).")

    return sent


def parse_args():
    p = argparse.ArgumentParser(description="Stock news Telegram alerter")
    p.add_argument("--once", action="store_true", help="Run a single scan and exit")
    p.add_argument("--dry-run", action="store_true", help="Print alerts instead of sending")
    p.add_argument("--test", action="store_true", help="Send a Telegram test message and exit")
    p.add_argument("--interval", type=int, default=None, help="Override scan interval (seconds)")
    p.add_argument("--no-paper", action="store_true", help="Disable hypothetical paper trading")
    return p.parse_args()


def main():
    args = parse_args()
    news_cfg = StockNewsConfig()
    tg_cfg = TelegramConfig.from_env(scan_interval=args.interval)

    notifier = TelegramNotifier(tg_cfg.bot_token, tg_cfg.chat_id)

    if args.test:
        if not notifier.enabled:
            _log("Telegram not configured. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env.")
            sys.exit(1)
        ok = notifier.send_test()
        _log("Test message sent ✅" if ok else "Test message FAILED — check token/chat id.")
        sys.exit(0 if ok else 1)

    # In dry-run we don't need Telegram configured; otherwise we do.
    if not args.dry_run and not notifier.enabled:
        _log("Telegram not configured. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env,")
        _log("or use --dry-run to preview alerts without sending.")
        sys.exit(1)

    fetcher = StockNewsFetcher(news_cfg.watchlist, news_cfg.max_news_per_ticker)
    scorer = ClaudeScorer(model=news_cfg.claude_model)
    state = AlertState(tg_cfg.state_file)
    # Outcome tracking is skipped in dry-run (no real alerts to track).
    tracker = None if args.dry_run else OutcomeTracker()
    price_at = make_price_at() if tracker is not None else None
    # Paper trading: also skipped in dry-run (no real alerts) or with --no-paper.
    paper = None
    if not args.dry_run and not args.no_paper:
        paper = StockPaperEngine(PaperConfig(), price_fn=_current_price)
    # Alert feed for the dashboard (only when we actually send alerts).
    feed = None if args.dry_run else AlertFeed()

    _log(f"Watchlist: {', '.join(news_cfg.watchlist)}")
    _log(f"Scorer enabled: {scorer.enabled} | Telegram enabled: {notifier.enabled} | "
         f"dry_run: {args.dry_run} | outcome tracking: {tracker is not None} | "
         f"paper trading: {paper is not None}")
    if paper is not None:
        s = paper.status()
        _log(f"Paper portfolio: equity ${s['equity']:,.0f} "
             f"({s['total_return_pct']:+.2f}%), {s['open_positions']} open, "
             f"{s['closed_trades']} closed.")
    if tg_cfg.respect_market_hours:
        _log(f"Market hours: {market_status('US')} | {market_status('Nordic')} "
             f"(pre-market +{tg_cfg.premarket_minutes}m)")
    else:
        _log("Market-hours gate: OFF (alerting anytime).")

    if args.once:
        n = run_scan(news_cfg, tg_cfg, fetcher, scorer, notifier, state,
                     tracker=tracker, price_at=price_at, paper=paper, feed=feed, dry_run=args.dry_run)
        _log(f"Done. {n} alert(s).")
        return

    _log(f"Starting continuous scan every {tg_cfg.scan_interval}s. Ctrl+C to stop.")
    try:
        while True:
            try:
                run_scan(news_cfg, tg_cfg, fetcher, scorer, notifier, state,
                         tracker=tracker, price_at=price_at, paper=paper, feed=feed, dry_run=args.dry_run)
            except Exception as e:
                _log(f"Scan error (continuing): {e!r}")
            time.sleep(tg_cfg.scan_interval)
    except KeyboardInterrupt:
        _log("Stopped.")


if __name__ == "__main__":
    main()

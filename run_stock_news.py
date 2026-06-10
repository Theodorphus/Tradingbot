#!/usr/bin/env python
"""News-driven stock alerting — proof-of-concept loop (Phase 1 + Claude).

Fetches recent news for one or more watchlist tickers, tags each item with the
tickers it mentions, asks Claude to judge the likely near-term price impact, and
prints the results — actionable items first.

Usage:
    # Score TSLA news (needs ANTHROPIC_API_KEY for the Claude read):
    python run_stock_news.py --ticker TSLA

    # Whole watchlist:
    python run_stock_news.py --all

    # Skip Claude (just fetch + tag, free):
    python run_stock_news.py --ticker TSLA --no-score

Set your key first (PowerShell):
    $env:ANTHROPIC_API_KEY = "sk-ant-..."

This is the standalone slice; it does not touch the crypto dashboard. Once the
loop proves useful, the same fetch+score is wired into the Flask app and a
notifier.
"""

import argparse
import os
import sys
from datetime import datetime, timezone

# Windows consoles default to cp1252 and choke on non-ASCII output. Force UTF-8
# so ticker symbols, separators, and any unicode in headlines print cleanly.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

try:
    from dotenv import load_dotenv

    load_dotenv()  # picks up ANTHROPIC_API_KEY from a local .env (gitignored)
except ImportError:
    pass

from config import StockNewsConfig
from dashboard.claude_scorer import ClaudeScorer
from dashboard.stock_news_fetcher import StockNewsFetcher


def parse_args():
    p = argparse.ArgumentParser(description="News-driven stock alerting (PoC)")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--ticker", help="Single ticker to fetch (e.g. TSLA)")
    g.add_argument("--all", action="store_true", help="Fetch the whole watchlist")
    p.add_argument("--no-score", action="store_true", help="Skip the Claude scoring step")
    p.add_argument("--price", action="store_true", help="Also fetch current price per ticker")
    p.add_argument("--limit", type=int, default=20, help="Max items to display")
    return p.parse_args()


def _age_hours(published_at: str) -> float:
    try:
        published = datetime.fromisoformat(published_at)
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        return (datetime.now(tz=timezone.utc) - published).total_seconds() / 3600
    except (ValueError, TypeError):
        return 999.0


def _current_price(ticker: str):
    try:
        import yfinance as yf

        data = yf.Ticker(ticker).fast_info
        return float(data.get("last_price") or data.get("lastPrice"))
    except Exception:
        return None


DIR_MARK = {"bullish": "+ BULL", "bearish": "- BEAR", "neutral": ". neut", "unscored": "  ?  "}


def main():
    args = parse_args()
    cfg = StockNewsConfig()

    if args.all:
        watchlist = cfg.watchlist
    else:
        ticker = (args.ticker or "TSLA").upper()
        if ticker not in cfg.watchlist:
            print(f"[warn] {ticker} not in watchlist; fetching anyway with no aliases.")
            watchlist = {ticker: []}
        else:
            watchlist = {ticker: cfg.watchlist[ticker]}

    fetcher = StockNewsFetcher(watchlist, max_news_per_ticker=cfg.max_news_per_ticker)
    print(f"Fetching news for: {', '.join(watchlist)} ...")
    items = fetcher.fetch_all()
    print(f"Got {len(items)} unique news items.\n")

    if not items:
        print("No news returned. yfinance can be flaky — try again or check the ticker.")
        return

    # Score the recent ones.
    scorer = ClaudeScorer(model=cfg.claude_model)
    if args.no_score:
        print("[--no-score] Skipping Claude interpretation.\n")
    elif not scorer.enabled:
        print(
            "[note] ANTHROPIC_API_KEY not set (or anthropic SDK missing) — "
            "showing headlines without Claude scoring.\n"
        )
    else:
        recent = [i for i in items if _age_hours(i.published_at) <= cfg.score_max_age_hours]
        print(f"Scoring {len(recent)} recent items with {cfg.claude_model} ...")
        scored = scorer.score_items(recent)
        print(f"Scored {scored} items.\n")

    # Actionable first, then by confidence.
    items.sort(key=lambda x: (x.is_actionable, x.confidence), reverse=True)

    prices = {}
    if args.price:
        for t in watchlist:
            prices[t] = _current_price(t)

    print("=" * 78)
    for item in items[: args.limit]:
        mark = DIR_MARK.get(item.direction, "  ?  ")
        flag = "  *ACTIONABLE*" if item.is_actionable else ""
        age = _age_hours(item.published_at)
        tickers = ",".join(item.tickers)
        print(f"[{mark}] {tickers:<14} {item.title[:70]}{flag}")
        if item.direction != "unscored":
            print(
                f"          {item.magnitude}/{item.time_horizon} "
                f"conf={item.confidence:.2f} — {item.reason}"
            )
        print(f"          {item.publisher} · {age:.1f}h ago · {item.url[:60]}")
        print("-" * 78)

    if prices:
        print("\nCurrent prices:")
        for t, px in prices.items():
            print(f"  {t}: {('$%.2f' % px) if px else 'n/a'}")


if __name__ == "__main__":
    main()

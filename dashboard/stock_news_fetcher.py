"""Stock news fetching + ticker tagging.

Phase 1 of the news-driven stock-trading slice. This is the stock-market
counterpart to ``news_fetcher.py`` (which is crypto/RSS only). It pulls
per-ticker news from yfinance and tags each item with the watchlist tickers it
mentions (via the alias lists in ``config.STOCK_WATCHLIST``).

It deliberately does *not* score sentiment — interpretation is delegated to
``claude_scorer.py`` so the "what does this news mean for TSLA" judgement lives
in one place. ``auto_score`` stays "unscored" until Claude fills it in.
"""

import hashlib
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

import yfinance as yf


@dataclass
class StockNewsItem:
    id: str
    title: str
    url: str
    publisher: str
    published_at: str  # ISO 8601, UTC
    summary: str
    tickers: list[str] = field(default_factory=list)  # watchlist tickers mentioned
    # Filled in by claude_scorer; "unscored" until then.
    direction: str = "unscored"   # bullish | bearish | neutral | unscored
    magnitude: str = "unknown"    # small | medium | large | unknown
    time_horizon: str = "unknown"  # minutes | hours | days | unknown
    confidence: float = 0.0
    reason: str = ""

    @property
    def is_actionable(self) -> bool:
        return (
            self.direction in ("bullish", "bearish")
            and self.magnitude in ("medium", "large")
        )


class StockNewsFetcher:
    """Fetches and tags stock news for a configured watchlist."""

    def __init__(self, watchlist: dict[str, list[str]], max_news_per_ticker: int = 15):
        self.watchlist = watchlist
        self.max_news_per_ticker = max_news_per_ticker
        self._lock = threading.Lock()

    def fetch_all(self) -> list[StockNewsItem]:
        """Fetch news for every watchlist ticker, tag, and dedupe across tickers."""
        by_id: dict[str, StockNewsItem] = {}

        with ThreadPoolExecutor(max_workers=max(1, len(self.watchlist))) as executor:
            futures = {
                executor.submit(self._fetch_ticker, ticker): ticker
                for ticker in self.watchlist
            }
            for future in as_completed(futures):
                try:
                    for item in future.result():
                        existing = by_id.get(item.id)
                        if existing is None:
                            by_id[item.id] = item
                        else:
                            # Same story surfaced under two tickers — merge tags.
                            for t in item.tickers:
                                if t not in existing.tickers:
                                    existing.tickers.append(t)
                except Exception:
                    # One ticker failing shouldn't sink the whole refresh.
                    pass

        items = list(by_id.values())
        items.sort(key=lambda x: x.published_at, reverse=True)
        return items

    def tag_tickers(self, text: str) -> list[str]:
        """Return every watchlist ticker whose aliases appear in ``text``."""
        lower = text.lower()
        hits = []
        for ticker, aliases in self.watchlist.items():
            if ticker.lower() in lower or any(alias in lower for alias in aliases):
                hits.append(ticker)
        return hits

    def _fetch_ticker(self, ticker: str) -> list[StockNewsItem]:
        raw = yf.Ticker(ticker).news or []
        items: list[StockNewsItem] = []

        for entry in raw[: self.max_news_per_ticker]:
            parsed = _normalize_entry(entry)
            if parsed is None:
                continue
            title, url, publisher, published_at, summary = parsed

            tickers = self.tag_tickers(f"{title} {summary}")
            # yfinance returned this under ``ticker``, so it's relevant even if
            # the headline used a name not in our alias list.
            if ticker not in tickers:
                tickers.append(ticker)

            item_id = hashlib.sha256((url or title).encode()).hexdigest()[:16]
            items.append(StockNewsItem(
                id=item_id,
                title=title,
                url=url,
                publisher=publisher,
                published_at=published_at,
                summary=summary[:300],
                tickers=tickers,
            ))
        return items


def _normalize_entry(entry: dict) -> Optional[tuple[str, str, str, str, str]]:
    """Flatten a yfinance news entry into (title, url, publisher, published_at, summary).

    yfinance has shipped two shapes over time:
      - legacy flat:  {"title", "link", "publisher", "providerPublishTime", "summary"}
      - newer nested: {"content": {"title", "summary", "pubDate",
                       "canonicalUrl": {"url"}, "provider": {"displayName"}}}
    Handle both so a yfinance upgrade doesn't silently empty the feed.
    """
    content = entry.get("content")
    if isinstance(content, dict):
        title = content.get("title", "")
        summary = content.get("summary") or content.get("description") or ""
        url = (content.get("canonicalUrl") or {}).get("url", "") or (
            content.get("clickThroughUrl") or {}
        ).get("url", "")
        publisher = (content.get("provider") or {}).get("displayName", "Unknown")
        published_at = _parse_pubdate(content.get("pubDate") or content.get("displayTime"))
    else:
        title = entry.get("title", "")
        url = entry.get("link", "")
        publisher = entry.get("publisher", "Unknown")
        summary = entry.get("summary", "")
        published_at = _parse_epoch(entry.get("providerPublishTime"))

    if not title:
        return None
    return title, url, publisher, published_at, summary


def _parse_epoch(ts) -> str:
    try:
        return datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OSError):
        return datetime.now(tz=timezone.utc).isoformat()


def _parse_pubdate(value) -> str:
    if not value:
        return datetime.now(tz=timezone.utc).isoformat()
    try:
        # yfinance newer format: "2026-06-10T13:45:00Z"
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone(
            timezone.utc
        ).isoformat()
    except (ValueError, TypeError):
        return datetime.now(tz=timezone.utc).isoformat()

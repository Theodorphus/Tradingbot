import hashlib
import math
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

import feedparser

FEEDS = [
    ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
    ("CoinTelegraph", "https://cointelegraph.com/rss"),
    ("CryptoNews", "https://cryptonews.com/news/feed/"),
    ("Decrypt", "https://decrypt.co/feed"),
    ("Bitcoin Magazine", "https://bitcoinmagazine.com/.rss/full/"),
]

BULLISH_WORDS = [
    "surge", "rally", "breakout", "bullish", "buy", "gain", "rise", "adoption",
    "partnership", "upgrade", "milestone", "approval", "etf", "institutional",
    "all-time high", "ath", "launch", "integration", "recovery", "soar", "jump",
    "record", "high", "boost", "positive", "growth", "expand",
]

BEARISH_WORDS = [
    "crash", "drop", "dump", "bearish", "sell", "hack", "ban", "regulate",
    "lawsuit", "fraud", "scam", "warning", "fear", "collapse", "liquidation",
    "delist", "investigation", "exploit", "vulnerability", "concern", "plunge",
    "fall", "low", "loss", "decline", "negative", "risk", "threat",
]


@dataclass
class NewsItem:
    id: str
    title: str
    url: str
    source: str
    published_at: str
    summary: str
    auto_score: str
    auto_confidence: float
    user_override: Optional[str] = None

    @property
    def effective_score(self) -> str:
        return self.user_override if self.user_override else self.auto_score


class NewsFetcher:
    def __init__(self):
        self._lock = threading.Lock()
        self._overrides: dict[str, str] = {}

    def fetch_all(self) -> list[NewsItem]:
        items: list[NewsItem] = []
        with ThreadPoolExecutor(max_workers=len(FEEDS)) as executor:
            futures = {executor.submit(self._fetch_feed, name, url): name for name, url in FEEDS}
            for future in as_completed(futures):
                try:
                    items.extend(future.result())
                except Exception:
                    pass

        seen: set[str] = set()
        deduped = []
        for item in items:
            if item.id not in seen:
                seen.add(item.id)
                deduped.append(item)

        # Apply stored overrides
        with self._lock:
            for item in deduped:
                if item.id in self._overrides:
                    item.user_override = self._overrides[item.id]

        deduped.sort(key=lambda x: x.published_at, reverse=True)
        return deduped

    def set_override(self, item_id: str, sentiment: str) -> None:
        with self._lock:
            self._overrides[item_id] = sentiment

    def score_headline(self, text: str) -> tuple[str, float]:
        lower = text.lower()
        bullish_hits = sum(1 for w in BULLISH_WORDS if w in lower)
        bearish_hits = sum(1 for w in BEARISH_WORDS if w in lower)
        total = bullish_hits + bearish_hits
        if total == 0:
            return "neutral", 0.0
        raw = (bullish_hits - bearish_hits) / total
        confidence = abs(raw)
        if raw > 0.1:
            label = "bullish"
        elif raw < -0.1:
            label = "bearish"
        else:
            label = "neutral"
        return label, round(confidence, 2)

    def net_sentiment(self, items: list[NewsItem]) -> dict:
        if not items:
            return {"label": "NEUTRAL", "score": 0.0, "confidence": 0.0,
                    "bullish_count": 0, "bearish_count": 0, "neutral_count": 0}

        now = datetime.now(tz=timezone.utc)
        total_weight = 0.0
        weighted_score = 0.0
        counts = {"bullish": 0, "bearish": 0, "neutral": 0}

        for item in items:
            try:
                published = datetime.fromisoformat(item.published_at)
                if published.tzinfo is None:
                    published = published.replace(tzinfo=timezone.utc)
                age_hours = (now - published).total_seconds() / 3600
            except (ValueError, TypeError):
                age_hours = 24.0

            weight = math.exp(-age_hours / 6.0)
            score_label = item.effective_score
            numeric = {"bullish": 1.0, "bearish": -1.0, "neutral": 0.0}.get(score_label, 0.0)

            weighted_score += numeric * weight
            total_weight += weight
            counts[score_label] = counts.get(score_label, 0) + 1

        if total_weight == 0:
            net = 0.0
        else:
            net = weighted_score / total_weight

        if net > 0.1:
            label = "BULLISH"
        elif net < -0.1:
            label = "BEARISH"
        else:
            label = "NEUTRAL"

        return {
            "label": label,
            "score": round(net, 3),
            "confidence": round(abs(net), 3),
            "bullish_count": counts.get("bullish", 0),
            "bearish_count": counts.get("bearish", 0),
            "neutral_count": counts.get("neutral", 0),
        }

    def _fetch_feed(self, source: str, url: str) -> list[NewsItem]:
        feed = feedparser.parse(url)
        items = []
        for entry in feed.entries[:20]:
            title = entry.get("title", "")
            link = entry.get("link", "")
            summary = entry.get("summary", "")
            published = _parse_date(entry)
            item_id = hashlib.sha256(link.encode()).hexdigest()[:16]
            text = title + " " + summary
            label, confidence = self.score_headline(text)
            items.append(NewsItem(
                id=item_id,
                title=title,
                url=link,
                source=source,
                published_at=published,
                summary=summary[:200],
                auto_score=label,
                auto_confidence=confidence,
            ))
        return items


def _parse_date(entry) -> str:
    for attr in ("published_parsed", "updated_parsed"):
        val = entry.get(attr)
        if val:
            try:
                import time as _time
                return datetime.fromtimestamp(_time.mktime(val), tz=timezone.utc).isoformat()
            except Exception:
                pass
    return datetime.now(tz=timezone.utc).isoformat()

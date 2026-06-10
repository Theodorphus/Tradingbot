"""Recent-alerts feed — a small rolling log the dashboard reads to show what
Claude flagged, with direction/reason/confidence. Separate from alert_state
(which is just dedupe IDs) and outcomes (which tracks price follow-through)."""

import json
import os
import threading
from datetime import datetime, timezone


class AlertFeed:
    def __init__(self, path: str = "data/stock_news/alert_feed.json", limit: int = 100):
        self.path = path
        self.limit = limit
        self._lock = threading.Lock()
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)

    def add(self, item, price=None, paper_action=None) -> None:
        entry = {
            "t": datetime.now(tz=timezone.utc).isoformat(),
            "tickers": item.tickers,
            "direction": item.direction,
            "magnitude": item.magnitude,
            "time_horizon": item.time_horizon,
            "confidence": item.confidence,
            "title": item.title,
            "reason": item.reason,
            "url": item.url,
            "publisher": item.publisher,
            "price": price,
            "paper_action": paper_action,
        }
        with self._lock:
            data = self._load()
            data.insert(0, entry)
            data = data[: self.limit]
            self._save(data)

    def recent(self, limit: int = 50) -> list[dict]:
        with self._lock:
            return self._load()[:limit]

    def _load(self) -> list:
        if not os.path.exists(self.path):
            return []
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except (json.JSONDecodeError, OSError):
            return []

    def _save(self, data: list) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, self.path)

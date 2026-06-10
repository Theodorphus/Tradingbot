"""Persistent dedupe state for alerts.

Tracks which news-item IDs have already been pushed so the scanner doesn't
re-alert the same story on every scan. Stored as JSON; entries expire after a
TTL so the file doesn't grow forever (and so a genuinely re-surfacing story can
re-alert after enough time).
"""

import json
import os
import threading
from datetime import datetime, timezone


class AlertState:
    def __init__(self, path: str, ttl_hours: float = 72.0):
        self.path = path
        self.ttl_hours = ttl_hours
        self._lock = threading.Lock()
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self._alerted: dict[str, str] = self._load()

    def already_alerted(self, item_id: str) -> bool:
        with self._lock:
            return item_id in self._alerted

    def mark_alerted(self, item_id: str) -> None:
        with self._lock:
            self._alerted[item_id] = datetime.now(tz=timezone.utc).isoformat()
            self._save()

    def prune(self) -> int:
        """Drop entries older than the TTL. Returns how many were removed."""
        now = datetime.now(tz=timezone.utc)
        removed = 0
        with self._lock:
            for item_id, ts in list(self._alerted.items()):
                try:
                    when = datetime.fromisoformat(ts)
                    age_h = (now - when).total_seconds() / 3600
                    if age_h > self.ttl_hours:
                        del self._alerted[item_id]
                        removed += 1
                except (ValueError, TypeError):
                    del self._alerted[item_id]
                    removed += 1
            if removed:
                self._save()
        return removed

    def _load(self) -> dict[str, str]:
        if not os.path.exists(self.path):
            return {}
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (json.JSONDecodeError, OSError):
            return {}

    def _save(self) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self._alerted, f, indent=2)
        os.replace(tmp, self.path)

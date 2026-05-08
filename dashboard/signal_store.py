import json
import os
import threading
import uuid
from typing import Optional


class SignalStore:
    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()
        os.makedirs(os.path.dirname(path), exist_ok=True)

    def write_signal(self, action: str) -> dict:
        signal = {
            "id": str(uuid.uuid4()),
            "action": action,
            "created_at": _now_iso(),
        }
        with self._lock:
            data = self._load()
            data["pending"] = signal
            self._save(data)
        return signal

    def get_pending(self) -> Optional[dict]:
        with self._lock:
            return self._load().get("pending")

    def clear_pending(self) -> None:
        with self._lock:
            data = self._load()
            data["pending"] = None
            self._save(data)

    def record_execution(self, signal: dict, price: float, executed_at: str) -> None:
        with self._lock:
            data = self._load()
            data["pending"] = None
            record = {**signal, "price": price, "executed_at": executed_at}
            data.setdefault("history", []).insert(0, record)
            data["history"] = data["history"][:200]
            self._save(data)

    def get_history(self, limit: int = 50) -> list:
        with self._lock:
            return self._load().get("history", [])[:limit]

    def _load(self) -> dict:
        if not os.path.exists(self.path):
            return {"pending": None, "history": []}
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return {"pending": None, "history": []}

    def _save(self, data: dict) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, self.path)


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(tz=timezone.utc).isoformat()

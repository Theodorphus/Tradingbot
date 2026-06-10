"""Outcome tracking — did the alerts actually predict the move?

When an alert fires we record Claude's prediction plus the ticker's price at
that moment ("entry"). Then, at fixed horizons (15min / 1h / 1day later), we
look up what the price actually became and compute the realized move. Over time
this answers the only question that matters: do "bullish/large" alerts actually
go up, and by how much?

Design notes:
  * **Price lookups use historical bars** (yfinance 1m/1d), so a checkpoint due
    while your PC was off is still resolved later from history — not silently
    lost. 1-minute intraday data is only retained ~7 days by Yahoo, so the 15m
    and 1h checkpoints must be resolved within that window; the 1d checkpoint
    uses daily bars and is fine for much longer.
  * Each record is "pending" until all its checkpoints resolve. ``resolve_due``
    is idempotent — safe to call every scan.
  * This measures *price prediction quality*, not trading P&L. It deliberately
    ignores commissions/slippage/position sizing — the question here is whether
    the signal has directional edge at all.
"""

import json
import os
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional

# Horizons we evaluate each alert against. Label -> minutes after entry.
HORIZONS: dict[str, int] = {
    "15m": 15,
    "1h": 60,
    "1d": 60 * 24,
}


@dataclass
class OutcomeRecord:
    item_id: str
    ticker: str
    direction: str          # bullish | bearish (neutral never alerts)
    magnitude: str          # small | medium | large
    confidence: float
    title: str
    alerted_at: str         # ISO 8601 UTC — when the alert fired
    entry_price: Optional[float]
    # checkpoint label -> {"due_at", "price", "move_pct", "correct"}; price/move
    # /correct are None until resolved.
    checkpoints: dict = field(default_factory=dict)

    @property
    def fully_resolved(self) -> bool:
        return all(cp.get("price") is not None for cp in self.checkpoints.values())


class OutcomeTracker:
    def __init__(self, path: str = "data/stock_news/outcomes.json"):
        self.path = path
        self._lock = threading.Lock()
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self._records: dict[str, dict] = self._load()

    # -- recording -----------------------------------------------------------

    def record_alert(self, item, entry_price: Optional[float]) -> None:
        """Log a fired alert and schedule its checkpoints. No-op if already logged."""
        with self._lock:
            if item.id in self._records:
                return
            now = datetime.now(tz=timezone.utc)
            checkpoints = {
                label: {
                    "due_at": (now + timedelta(minutes=mins)).isoformat(),
                    "price": None,
                    "move_pct": None,
                    "correct": None,
                }
                for label, mins in HORIZONS.items()
            }
            rec = OutcomeRecord(
                item_id=item.id,
                ticker=item.tickers[0] if item.tickers else "?",
                direction=item.direction,
                magnitude=item.magnitude,
                confidence=item.confidence,
                title=item.title,
                alerted_at=now.isoformat(),
                entry_price=entry_price,
                checkpoints=checkpoints,
            )
            self._records[item.id] = asdict(rec)
            self._save()

    # -- resolving -----------------------------------------------------------

    def resolve_due(self, price_at) -> int:
        """Resolve any checkpoints whose due time has passed.

        ``price_at(ticker, when_iso) -> Optional[float]`` looks up the historical
        price for a ticker at a timestamp. Returns the number of checkpoints
        newly resolved. Idempotent.
        """
        now = datetime.now(tz=timezone.utc)
        resolved = 0
        with self._lock:
            for rec in self._records.values():
                entry = rec.get("entry_price")
                for label, cp in rec["checkpoints"].items():
                    if cp["price"] is not None:
                        continue
                    try:
                        due = datetime.fromisoformat(cp["due_at"])
                    except (ValueError, TypeError):
                        continue
                    if due > now:
                        continue
                    price = price_at(rec["ticker"], cp["due_at"])
                    if price is None:
                        continue  # data not available yet; try again next scan
                    cp["price"] = round(price, 4)
                    if entry:
                        move = (price - entry) / entry * 100
                        cp["move_pct"] = round(move, 3)
                        # "correct" = price moved in the predicted direction.
                        if rec["direction"] == "bullish":
                            cp["correct"] = move > 0
                        elif rec["direction"] == "bearish":
                            cp["correct"] = move < 0
                    resolved += 1
            if resolved:
                self._save()
        return resolved

    def all_records(self) -> list[dict]:
        with self._lock:
            return list(self._records.values())

    def pending_count(self) -> int:
        with self._lock:
            return sum(
                1 for r in self._records.values()
                if any(cp["price"] is None for cp in r["checkpoints"].values())
            )

    # -- persistence ---------------------------------------------------------

    def _load(self) -> dict:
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
            json.dump(self._records, f, indent=2)
        os.replace(tmp, self.path)


# ---------------------------------------------------------------------------
# Historical price lookup
# ---------------------------------------------------------------------------

def make_price_at():
    """Return a ``price_at(ticker, when_iso)`` backed by yfinance history.

    Picks the bar closest to (but not after) the requested time. Uses 1-minute
    bars for recent timestamps and daily bars for older ones. Returns None when
    no suitable bar exists (e.g. market was closed, or the timestamp is beyond
    intraday retention).
    """
    import pandas as pd
    import yfinance as yf

    def price_at(ticker: str, when_iso: str) -> Optional[float]:
        try:
            when = datetime.fromisoformat(when_iso)
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            return None

        age_days = (datetime.now(tz=timezone.utc) - when).total_seconds() / 86400
        # Within ~6 days, intraday 1m bars exist; beyond that fall back to daily.
        interval = "1m" if age_days <= 6 else "1d"
        period = "7d" if interval == "1m" else "1mo"

        try:
            hist = yf.Ticker(ticker).history(period=period, interval=interval)
        except Exception:
            return None
        if hist is None or hist.empty:
            return None

        idx = hist.index
        # Normalize to UTC for comparison.
        if idx.tz is None:
            idx = idx.tz_localize("UTC")
        else:
            idx = idx.tz_convert("UTC")

        target = pd.Timestamp(when).tz_convert("UTC")
        # Bars at or before the target; take the last one (closest before).
        # idx <= target yields a numpy bool array (not a Series), so use np.
        import numpy as np

        mask = np.asarray(idx <= target)
        positions = np.nonzero(mask)[0]
        if positions.size == 0:
            return None
        return float(hist["Close"].iloc[positions[-1]])

    return price_at

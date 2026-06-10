"""Multi-ticker paper-trading engine driven by news alerts.

Hypothetical money only. The point is to produce an equity curve you can watch
for a few days before risking real capital.

Rules (configurable in PaperConfig):
  * A **bullish** actionable alert opens a long in that ticker, sized by Claude's
    confidence (min_position_pct..max_position_pct of current equity).
  * A **bearish** alert on a held ticker closes that position.
  * Optionally also close on a time limit or stop-loss/profit-target.
  * Cash can't go negative; positions are capped (max_open_positions,
    one_position_per_ticker).

Every position is marked-to-market against live prices each scan, and an equity
snapshot is appended so the dashboard can draw the curve. State persists to JSON
so it survives restarts over the multi-day test.
"""

import json
import os
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass
class Position:
    ticker: str
    shares: float
    entry_price: float
    entry_time: str
    confidence: float
    reason: str           # why we opened (the alert's reason)
    last_price: float = 0.0

    @property
    def cost_basis(self) -> float:
        return self.shares * self.entry_price

    @property
    def market_value(self) -> float:
        return self.shares * (self.last_price or self.entry_price)

    @property
    def unrealized_pnl(self) -> float:
        return self.market_value - self.cost_basis

    @property
    def unrealized_pct(self) -> float:
        return (self.unrealized_pnl / self.cost_basis * 100) if self.cost_basis else 0.0


@dataclass
class Trade:
    ticker: str
    shares: float
    entry_price: float
    exit_price: float
    entry_time: str
    exit_time: str
    pnl: float
    pnl_pct: float
    confidence: float
    open_reason: str
    close_reason: str     # "bearish_alert" | "time_exit" | "stop_loss" | "profit_target"


class StockPaperEngine:
    def __init__(self, config, price_fn):
        """``price_fn(ticker) -> Optional[float]`` provides the current price."""
        self.config = config
        self.price_fn = price_fn
        self._lock = threading.Lock()
        self.cash: float = config.starting_capital
        self.positions: dict[str, Position] = {}
        self.trades: list[Trade] = []
        self.equity_curve: list[dict] = []
        self._load()

    # -- alert handling ------------------------------------------------------

    def on_alert(self, item) -> Optional[str]:
        """Apply one actionable alert. Returns a short action string or None."""
        ticker = item.tickers[0] if item.tickers else None
        if not ticker:
            return None
        with self._lock:
            if item.direction == "bullish":
                return self._open_long(ticker, item)
            if item.direction == "bearish" and ticker in self.positions:
                return self._close(ticker, "bearish_alert")
        return None

    def _open_long(self, ticker: str, item) -> Optional[str]:
        cfg = self.config
        if cfg.one_position_per_ticker and ticker in self.positions:
            return None
        if len(self.positions) >= cfg.max_open_positions:
            return None
        price = self.price_fn(ticker)
        if not price or price <= 0:
            return None

        equity = self._equity_locked()
        pct = self._size_pct(item.confidence)
        target_value = equity * pct
        # Account for commission so cash never goes negative.
        target_value = min(target_value, self.cash / (1 + cfg.commission_pct))
        if target_value <= 0:
            return None
        shares = target_value / price
        if shares <= 0:
            return None
        cost = shares * price
        commission = cost * cfg.commission_pct
        if cost + commission > self.cash:
            return None

        self.cash -= cost + commission
        self.positions[ticker] = Position(
            ticker=ticker,
            shares=shares,
            entry_price=price,
            entry_time=_now(),
            confidence=item.confidence,
            reason=item.reason,
            last_price=price,
        )
        self._save()
        return f"BUY {ticker} {shares:.2f}@{price:.2f} ({pct:.0%} of equity)"

    def _close(self, ticker: str, reason: str) -> Optional[str]:
        pos = self.positions.get(ticker)
        if pos is None:
            return None
        price = self.price_fn(ticker) or pos.last_price or pos.entry_price
        proceeds = pos.shares * price
        commission = proceeds * self.config.commission_pct
        self.cash += proceeds - commission
        pnl = (proceeds - commission) - pos.cost_basis
        pnl_pct = (pnl / pos.cost_basis * 100) if pos.cost_basis else 0.0
        self.trades.insert(0, Trade(
            ticker=ticker,
            shares=pos.shares,
            entry_price=pos.entry_price,
            exit_price=price,
            entry_time=pos.entry_time,
            exit_time=_now(),
            pnl=round(pnl, 2),
            pnl_pct=round(pnl_pct, 2),
            confidence=pos.confidence,
            open_reason=pos.reason,
            close_reason=reason,
        ))
        del self.positions[ticker]
        self._save()
        return f"SELL {ticker} @{price:.2f} pnl={pnl:+.2f} ({reason})"

    def _size_pct(self, confidence: float) -> float:
        """Map confidence (0.55..1.0) to a position size pct (min..max)."""
        cfg = self.config
        lo, hi = 0.55, 1.0
        c = max(lo, min(hi, confidence))
        frac = (c - lo) / (hi - lo) if hi > lo else 0.0
        return cfg.min_position_pct + frac * (cfg.max_position_pct - cfg.min_position_pct)

    # -- mark to market + optional exits ------------------------------------

    def mark_to_market(self) -> None:
        """Refresh prices, apply optional time/stop exits, snapshot equity."""
        with self._lock:
            for ticker, pos in list(self.positions.items()):
                price = self.price_fn(ticker)
                if price and price > 0:
                    pos.last_price = price
                self._maybe_auto_exit(ticker, pos)
            self._snapshot_equity_locked()
            self._save()

    def _maybe_auto_exit(self, ticker: str, pos: Position) -> None:
        cfg = self.config
        if cfg.use_stop_target and pos.last_price:
            change = (pos.last_price - pos.entry_price) / pos.entry_price
            if change <= -cfg.stop_loss_pct:
                self._close(ticker, "stop_loss")
                return
            if change >= cfg.profit_target_pct:
                self._close(ticker, "profit_target")
                return
        if cfg.use_time_exit:
            try:
                entry = datetime.fromisoformat(pos.entry_time)
                held_h = (datetime.now(tz=timezone.utc) - entry).total_seconds() / 3600
                if held_h >= cfg.max_hold_hours:
                    self._close(ticker, "time_exit")
            except (ValueError, TypeError):
                pass

    # -- equity / stats ------------------------------------------------------

    def _equity_locked(self) -> float:
        return self.cash + sum(p.market_value for p in self.positions.values())

    def _snapshot_equity_locked(self) -> None:
        eq = self._equity_locked()
        self.equity_curve.append({"t": _now(), "equity": round(eq, 2),
                                  "cash": round(self.cash, 2)})
        # Keep it bounded (a few days of scans is plenty).
        self.equity_curve = self.equity_curve[-5000:]

    def status(self) -> dict:
        with self._lock:
            equity = self._equity_locked()
            invested = sum(p.market_value for p in self.positions.values())
            unrealized = sum(p.unrealized_pnl for p in self.positions.values())
            realized = sum(t.pnl for t in self.trades)
            wins = [t for t in self.trades if t.pnl > 0]
            return {
                "starting_capital": self.config.starting_capital,
                "cash": round(self.cash, 2),
                "invested": round(invested, 2),
                "equity": round(equity, 2),
                "total_return_pct": round(
                    (equity - self.config.starting_capital)
                    / self.config.starting_capital * 100, 2),
                "unrealized_pnl": round(unrealized, 2),
                "realized_pnl": round(realized, 2),
                "open_positions": len(self.positions),
                "closed_trades": len(self.trades),
                "win_rate": round(len(wins) / len(self.trades) * 100, 1) if self.trades else None,
            }

    def positions_view(self) -> list[dict]:
        with self._lock:
            return [
                {
                    "ticker": p.ticker, "shares": round(p.shares, 2),
                    "entry_price": round(p.entry_price, 2),
                    "last_price": round(p.last_price or p.entry_price, 2),
                    "market_value": round(p.market_value, 2),
                    "unrealized_pnl": round(p.unrealized_pnl, 2),
                    "unrealized_pct": round(p.unrealized_pct, 2),
                    "entry_time": p.entry_time, "confidence": p.confidence,
                    "reason": p.reason,
                }
                for p in sorted(self.positions.values(),
                                key=lambda x: x.unrealized_pnl, reverse=True)
            ]

    def trades_view(self, limit: int = 100) -> list[dict]:
        with self._lock:
            return [asdict(t) for t in self.trades[:limit]]

    def equity_view(self) -> list[dict]:
        with self._lock:
            return list(self.equity_curve)

    # -- persistence ---------------------------------------------------------

    def _save(self) -> None:
        path = self.config.state_file
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        data = {
            "cash": self.cash,
            "positions": {t: asdict(p) for t, p in self.positions.items()},
            "trades": [asdict(t) for t in self.trades],
        }
        _atomic_write(path, data)
        _atomic_write(self.config.equity_file, self.equity_curve)

    def _load(self) -> None:
        path = self.config.state_file
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.cash = data.get("cash", self.config.starting_capital)
                self.positions = {
                    t: Position(**p) for t, p in data.get("positions", {}).items()
                }
                self.trades = [Trade(**t) for t in data.get("trades", [])]
            except Exception:
                pass
        eq_path = self.config.equity_file
        if os.path.exists(eq_path):
            try:
                with open(eq_path, "r", encoding="utf-8") as f:
                    self.equity_curve = json.load(f)
            except Exception:
                self.equity_curve = []


def _now() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def _atomic_write(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
    os.replace(tmp, path)

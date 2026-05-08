import json
import os
import threading
from typing import Optional

import pandas as pd

from backtester.portfolio import Portfolio
from config import DashboardConfig
from dashboard.signal_store import SignalStore
from utils.data_fetcher import DataFetcher

_portfolio_lock = threading.Lock()


class PaperEngine:
    def __init__(self, config: DashboardConfig, signal_store: SignalStore):
        self.config = config
        self.signal_store = signal_store
        self._fetcher = DataFetcher()

    def start(self, scheduler) -> None:
        scheduler.add_job(
            self._poll,
            "interval",
            seconds=self.config.engine_poll_interval,
            id="paper_engine_poll",
            max_instances=1,
            replace_existing=True,
        )

    def _poll(self) -> None:
        try:
            price = self._get_current_price()
            if price is None:
                return

            ts = pd.Timestamp.now(tz="UTC")

            with _portfolio_lock:
                portfolio = self._load_portfolio()
                portfolio.mark_to_market(ts, price)

                signal = self.signal_store.get_pending()
                if signal is not None:
                    if signal["action"] == "buy" and portfolio.position == 0:
                        portfolio.execute_buy(ts, price, self.config.position_size_pct)
                        self.signal_store.record_execution(signal, price, ts.isoformat())
                    elif signal["action"] == "sell" and portfolio.position > 0:
                        portfolio.execute_sell(ts, price)
                        self.signal_store.record_execution(signal, price, ts.isoformat())

                self._save_portfolio(portfolio)
        except Exception:
            pass

    def get_status(self) -> dict:
        with _portfolio_lock:
            portfolio = self._load_portfolio()

        unrealized_pnl = 0.0
        unrealized_pnl_pct = 0.0
        entry_price = 0.0
        entry_time = None

        if portfolio.position > 0 and portfolio._open_entry:
            entry_price = portfolio.position_avg_price
            entry_time = portfolio._open_entry.timestamp.isoformat()
            current_value = portfolio.position * portfolio._last_price
            cost = portfolio.position * entry_price
            unrealized_pnl = current_value - cost
            unrealized_pnl_pct = (unrealized_pnl / cost * 100) if cost > 0 else 0.0

        total_pnl = sum(t.pnl for t in portfolio.trades)
        num_trades = len(portfolio.trades)

        return {
            "symbol": self.config.symbol,
            "cash": round(portfolio.cash, 2),
            "position": round(portfolio.position, 8),
            "position_avg_price": round(entry_price, 2),
            "entry_time": entry_time,
            "last_price": round(portfolio._last_price, 2),
            "equity": round(portfolio.equity, 2),
            "initial_capital": portfolio.initial_capital,
            "total_return_pct": round(
                (portfolio.equity - portfolio.initial_capital) / portfolio.initial_capital * 100, 2
            ),
            "unrealized_pnl": round(unrealized_pnl, 2),
            "unrealized_pnl_pct": round(unrealized_pnl_pct, 2),
            "total_pnl": round(total_pnl, 2),
            "num_trades": num_trades,
            "is_long": portfolio.position > 0,
        }

    def _load_portfolio(self) -> Portfolio:
        path = self.config.portfolio_file
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return Portfolio.from_dict(data)
            except Exception:
                pass
        return Portfolio(
            initial_capital=self.config.paper_capital,
            commission_pct=self.config.commission_pct,
            slippage_pct=self.config.slippage_pct,
            symbol=self.config.symbol,
        )

    def _save_portfolio(self, portfolio: Portfolio) -> None:
        path = self.config.portfolio_file
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(portfolio.to_dict(), f)
        os.replace(tmp, path)

    def _get_current_price(self) -> Optional[float]:
        try:
            df = self._fetcher.fetch_ohlcv(
                self.config.symbol,
                self.config.timeframe,
                since_days=1,
                force_refresh=True,
            )
            if df.empty:
                return None
            return float(df["close"].iloc[-1])
        except Exception:
            return None

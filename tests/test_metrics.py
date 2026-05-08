import math

import numpy as np
import pandas as pd
import pytest

from backtester.metrics import (
    max_drawdown,
    profit_factor,
    sharpe_ratio,
    total_return,
    win_rate,
)
from backtester.order import Order, OrderSide, Trade
from backtester.engine import BacktestResult
from config import BacktestConfig
from strategies.rsi_mean_reversion import RSIMeanReversionStrategy


def make_result(equity_values: list[float], trades=None) -> BacktestResult:
    dates = pd.date_range("2023-01-01", periods=len(equity_values), freq="1h", tz="UTC")
    equity_df = pd.DataFrame({"equity": equity_values, "cash": equity_values, "position_value": 0.0}, index=dates)
    config = BacktestConfig(symbol="BTC/USDT", initial_capital=equity_values[0])
    strategy = RSIMeanReversionStrategy()
    signals = pd.Series(0, index=dates)
    ohlcv = pd.DataFrame({"close": [1.0] * len(equity_values)}, index=dates)
    return BacktestResult(
        config=config,
        strategy=strategy,
        equity_df=equity_df,
        trades=trades or [],
        ohlcv_df=ohlcv,
        signals=signals,
    )


def make_trade(entry_price: float, exit_price: float, qty: float = 1.0) -> Trade:
    ts = pd.Timestamp("2023-01-01", tz="UTC")
    entry = Order(timestamp=ts, symbol="BTC/USDT", side=OrderSide.BUY,
                  quantity=qty, price=entry_price, fill_price=entry_price, commission=0.0)
    exit_ = Order(timestamp=ts + pd.Timedelta(hours=1), symbol="BTC/USDT", side=OrderSide.SELL,
                  quantity=qty, price=exit_price, fill_price=exit_price, commission=0.0)
    return Trade(entry_order=entry, exit_order=exit_)


class TestTotalReturn:
    def test_positive(self):
        result = make_result([10_000, 11_000])
        assert total_return(result) == pytest.approx(0.1)

    def test_negative(self):
        result = make_result([10_000, 9_000])
        assert total_return(result) == pytest.approx(-0.1)

    def test_zero(self):
        result = make_result([10_000, 10_000])
        assert total_return(result) == pytest.approx(0.0)


class TestMaxDrawdown:
    def test_monotone_increase_returns_zero(self):
        result = make_result([10_000, 11_000, 12_000, 13_000])
        assert max_drawdown(result) == pytest.approx(0.0)

    def test_drawdown_computed_correctly(self):
        result = make_result([10_000, 12_000, 8_000])
        dd = max_drawdown(result)
        assert dd == pytest.approx(-1 / 3, rel=1e-3)


class TestSharpeRatio:
    def test_zero_variance_returns_nan(self):
        result = make_result([10_000] * 10)
        assert math.isnan(sharpe_ratio(result))

    def test_positive_returns_positive_sharpe(self):
        equities = [10_000 * (1.001 ** i) for i in range(100)]
        result = make_result(equities)
        assert sharpe_ratio(result) > 0


class TestWinRate:
    def test_no_trades_returns_nan(self):
        result = make_result([10_000, 11_000])
        assert math.isnan(win_rate(result))

    def test_all_wins(self):
        trades = [make_trade(100, 110), make_trade(100, 120)]
        result = make_result([10_000, 11_000], trades=trades)
        assert win_rate(result) == pytest.approx(1.0)

    def test_half_wins(self):
        trades = [make_trade(100, 110), make_trade(100, 90)]
        result = make_result([10_000, 11_000], trades=trades)
        assert win_rate(result) == pytest.approx(0.5)


class TestProfitFactor:
    def test_no_losses_returns_inf(self):
        trades = [make_trade(100, 110)]
        result = make_result([10_000, 11_000], trades=trades)
        assert profit_factor(result) == float("inf")

    def test_computed_correctly(self):
        trades = [make_trade(100, 110), make_trade(100, 95)]
        result = make_result([10_000, 11_000], trades=trades)
        pf = profit_factor(result)
        assert pf == pytest.approx(10 / 5, rel=1e-3)

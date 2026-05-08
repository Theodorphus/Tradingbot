import numpy as np
import pandas as pd
import pytest

from backtester.engine import BacktestResult
from config import BacktestConfig
from strategies.rsi_mean_reversion import RSIMeanReversionStrategy


@pytest.fixture
def sample_ohlcv() -> pd.DataFrame:
    np.random.seed(42)
    n = 500
    dates = pd.date_range("2023-01-01", periods=n, freq="1h", tz="UTC")
    close = 30_000 + np.cumsum(np.random.randn(n) * 100)
    close = np.maximum(close, 100)
    df = pd.DataFrame(
        {
            "open": close * (1 + np.random.uniform(-0.001, 0.001, n)),
            "high": close * (1 + np.abs(np.random.uniform(0, 0.005, n))),
            "low": close * (1 - np.abs(np.random.uniform(0, 0.005, n))),
            "close": close,
            "volume": np.random.uniform(1, 100, n),
        },
        index=dates,
    )
    return df


@pytest.fixture
def default_config() -> BacktestConfig:
    return BacktestConfig(
        symbol="BTC/USDT",
        timeframe="1h",
        initial_capital=10_000.0,
        commission_pct=0.001,
        slippage_pct=0.0005,
        position_size_pct=0.95,
    )

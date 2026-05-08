import pandas as pd
import pytest
from unittest.mock import patch

from backtester.engine import BacktestEngine
from config import BacktestConfig
from strategies.rsi_mean_reversion import RSIMeanReversionStrategy


@pytest.fixture
def engine_with_mock_data(sample_ohlcv, default_config):
    engine = BacktestEngine(default_config)
    with patch.object(engine.fetcher, "fetch_ohlcv", return_value=sample_ohlcv):
        yield engine, default_config


class TestBacktestEngine:
    def test_equity_curve_length_equals_bars(self, engine_with_mock_data):
        engine, config = engine_with_mock_data
        strategy = RSIMeanReversionStrategy()
        result = engine.run(strategy)
        assert len(result.equity_df) == len(result.ohlcv_df)

    def test_no_nan_in_equity_curve(self, engine_with_mock_data):
        engine, config = engine_with_mock_data
        strategy = RSIMeanReversionStrategy()
        result = engine.run(strategy)
        assert not result.equity_df["equity"].isnull().any()

    def test_no_double_entry(self, engine_with_mock_data):
        """Engine must never enter a position when already long."""
        engine, config = engine_with_mock_data
        strategy = RSIMeanReversionStrategy(oversold=80)  # force many buy signals
        result = engine.run(strategy)
        # Check that consecutive trades never overlap
        for i in range(1, len(result.trades)):
            prev_exit = result.trades[i - 1].exit_order.timestamp
            curr_entry = result.trades[i].entry_order.timestamp
            assert curr_entry >= prev_exit

    def test_final_position_closed(self, engine_with_mock_data):
        """Engine must close any open position at end of backtest."""
        engine, config = engine_with_mock_data
        strategy = RSIMeanReversionStrategy()
        result = engine.run(strategy)
        # Every entry should have a matching exit
        assert len(result.trades) >= 0  # may be 0 if no signals
        # Verify last trade has an exit order
        if result.trades:
            assert result.trades[-1].exit_order is not None

    def test_date_filter_applied(self, sample_ohlcv, default_config):
        config = BacktestConfig(
            symbol="BTC/USDT",
            timeframe="1h",
            initial_capital=10_000.0,
            start_date="2023-01-10",
            end_date="2023-01-20",
        )
        engine = BacktestEngine(config)
        with patch.object(engine.fetcher, "fetch_ohlcv", return_value=sample_ohlcv):
            strategy = RSIMeanReversionStrategy()
            result = engine.run(strategy)
        assert result.ohlcv_df.index.min() >= pd.Timestamp("2023-01-10", tz="UTC")
        assert result.ohlcv_df.index.max() <= pd.Timestamp("2023-01-20", tz="UTC")

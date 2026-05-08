import pandas as pd
import pytest

from strategies.rsi_mean_reversion import RSIMeanReversionStrategy
from strategies.macd_crossover import MACDCrossoverStrategy
from strategies.bb_breakout import BollingerBandStrategy


class TestStrategyContract:
    """Verify all strategies follow the BaseStrategy contract."""

    @pytest.mark.parametrize(
        "strategy",
        [
            RSIMeanReversionStrategy(),
            MACDCrossoverStrategy(),
            BollingerBandStrategy(),
        ],
    )
    def test_signals_have_same_index_as_df(self, strategy, sample_ohlcv):
        df = strategy.prepare(sample_ohlcv.copy())
        signals = strategy.generate_signals(df)
        assert signals.index.equals(df.index)

    @pytest.mark.parametrize(
        "strategy",
        [
            RSIMeanReversionStrategy(),
            MACDCrossoverStrategy(),
            BollingerBandStrategy(),
        ],
    )
    def test_signals_only_valid_values(self, strategy, sample_ohlcv):
        df = strategy.prepare(sample_ohlcv.copy())
        signals = strategy.generate_signals(df)
        assert set(signals.unique()).issubset({-1, 0, 1})

    @pytest.mark.parametrize(
        "strategy",
        [
            RSIMeanReversionStrategy(),
            MACDCrossoverStrategy(),
            BollingerBandStrategy(),
        ],
    )
    def test_no_signal_on_nan_warmup_bars(self, strategy, sample_ohlcv):
        df = strategy.prepare(sample_ohlcv.copy())
        signals = strategy.generate_signals(df)
        # First ~slow bars should be 0 (indicator not yet warmed up)
        assert (signals.iloc[:2] == 0).all()


class TestRSIStrategy:
    def test_buy_signal_below_oversold(self, sample_ohlcv):
        strategy = RSIMeanReversionStrategy(oversold=80)
        df = strategy.prepare(sample_ohlcv.copy())
        signals = strategy.generate_signals(df)
        assert 1 in signals.values

    def test_sell_signal_above_overbought(self, sample_ohlcv):
        strategy = RSIMeanReversionStrategy(overbought=20)
        df = strategy.prepare(sample_ohlcv.copy())
        signals = strategy.generate_signals(df)
        assert -1 in signals.values

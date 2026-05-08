import numpy as np
import pandas as pd

from strategies.base import BaseStrategy
from utils.indicators import add_rsi


class RSIMeanReversionStrategy(BaseStrategy):
    """
    Enter long when RSI crosses below oversold threshold.
    Exit when RSI crosses above overbought threshold.
    Uses .shift(1) to avoid lookahead bias.
    """

    name = "RSI Mean Reversion"

    def __init__(self, rsi_length: int = 14, oversold: float = 30.0, overbought: float = 70.0):
        self.rsi_length = rsi_length
        self.oversold = oversold
        self.overbought = overbought

    def prepare(self, df: pd.DataFrame) -> pd.DataFrame:
        return add_rsi(df, length=self.rsi_length)

    def generate_signals(self, df: pd.DataFrame) -> pd.Series:
        col = f"RSI_{self.rsi_length}"
        rsi = df[col].shift(1)

        signals = pd.Series(0, index=df.index, dtype=int)
        signals[rsi < self.oversold] = 1
        signals[rsi > self.overbought] = -1
        return signals

    def get_params(self) -> dict:
        return {
            "rsi_length": self.rsi_length,
            "oversold": self.oversold,
            "overbought": self.overbought,
        }

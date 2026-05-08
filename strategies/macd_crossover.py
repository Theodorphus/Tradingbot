import pandas as pd

from strategies.base import BaseStrategy
from utils.indicators import add_macd


class MACDCrossoverStrategy(BaseStrategy):
    """
    Enter long when MACD histogram crosses from negative to positive (bullish crossover).
    Exit when MACD histogram crosses from positive to negative.
    Uses .shift(1) to avoid lookahead bias.
    """

    name = "MACD Crossover"

    def __init__(self, fast: int = 12, slow: int = 26, signal: int = 9):
        self.fast = fast
        self.slow = slow
        self.signal = signal

    def prepare(self, df: pd.DataFrame) -> pd.DataFrame:
        return add_macd(df, fast=self.fast, slow=self.slow, signal=self.signal)

    def generate_signals(self, df: pd.DataFrame) -> pd.Series:
        hist_col = f"MACDh_{self.fast}_{self.slow}_{self.signal}"
        hist = df[hist_col].shift(1)
        hist_prev = df[hist_col].shift(2)

        signals = pd.Series(0, index=df.index, dtype=int)
        # Bullish crossover: histogram turns positive
        signals[(hist > 0) & (hist_prev <= 0)] = 1
        # Bearish crossover: histogram turns negative
        signals[(hist < 0) & (hist_prev >= 0)] = -1
        return signals

    def get_params(self) -> dict:
        return {"fast": self.fast, "slow": self.slow, "signal": self.signal}

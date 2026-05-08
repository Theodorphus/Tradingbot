import pandas as pd

from strategies.base import BaseStrategy
from utils.indicators import add_bbands


class BollingerBandStrategy(BaseStrategy):
    """
    Mean reversion mode (default):
        Enter long when price touches or crosses below lower band.
        Exit when price crosses above middle band.

    Breakout mode:
        Enter long when price closes above upper band.
        Exit when price closes below middle band.

    Uses .shift(1) to avoid lookahead bias.
    """

    name = "Bollinger Bands"

    def __init__(self, length: int = 20, std: float = 2.0, mode: str = "mean_reversion"):
        if mode not in ("mean_reversion", "breakout"):
            raise ValueError("mode must be 'mean_reversion' or 'breakout'")
        self.length = length
        self.std = std
        self.mode = mode

    def prepare(self, df: pd.DataFrame) -> pd.DataFrame:
        return add_bbands(df, length=self.length, std=self.std)

    def generate_signals(self, df: pd.DataFrame) -> pd.Series:
        lower_col = f"BBL_{self.length}_{self.std}"
        mid_col = f"BBM_{self.length}_{self.std}"
        upper_col = f"BBU_{self.length}_{self.std}"

        close = df["close"].shift(1)
        lower = df[lower_col].shift(1)
        mid = df[mid_col].shift(1)
        upper = df[upper_col].shift(1)

        signals = pd.Series(0, index=df.index, dtype=int)

        if self.mode == "mean_reversion":
            signals[close <= lower] = 1
            signals[close >= mid] = -1
        else:
            signals[close >= upper] = 1
            signals[close <= mid] = -1

        return signals

    def get_params(self) -> dict:
        return {"length": self.length, "std": self.std, "mode": self.mode}

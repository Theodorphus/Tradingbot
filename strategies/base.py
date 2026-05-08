from abc import ABC, abstractmethod

import pandas as pd


class BaseStrategy(ABC):
    """
    Stateless transformer contract.

    Signal values returned by generate_signals():
        1  = enter long
       -1  = exit long
        0  = hold

    Important: generate_signals() must use .shift(1) on all indicator
    columns to avoid lookahead bias (signal based on completed bar, not
    the bar currently forming).
    """

    name: str = "BaseStrategy"

    @abstractmethod
    def prepare(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add indicator columns to df and return it."""
        ...

    @abstractmethod
    def generate_signals(self, df: pd.DataFrame) -> pd.Series:
        """
        Return pd.Series of int in {-1, 0, 1} with same index as df.
        Called after prepare(). Must not look ahead — use lagged indicators.
        """
        ...

    def get_params(self) -> dict:
        return {}

from dataclasses import dataclass
from typing import Optional

import pandas as pd

from backtester.order import Trade
from backtester.portfolio import Portfolio
from config import BacktestConfig
from strategies.base import BaseStrategy
from utils.data_fetcher import DataFetcher


@dataclass
class BacktestResult:
    config: BacktestConfig
    strategy: BaseStrategy
    equity_df: pd.DataFrame
    trades: list[Trade]
    ohlcv_df: pd.DataFrame
    signals: pd.Series


class BacktestEngine:
    def __init__(self, config: BacktestConfig):
        self.config = config
        self.fetcher = DataFetcher()

    def run(self, strategy: BaseStrategy) -> BacktestResult:
        df = self.fetcher.fetch_ohlcv(self.config.symbol, self.config.timeframe)
        df = self._apply_date_filter(df)

        df = strategy.prepare(df)
        signals = strategy.generate_signals(df)

        portfolio = Portfolio(
            initial_capital=self.config.initial_capital,
            commission_pct=self.config.commission_pct,
            slippage_pct=self.config.slippage_pct,
            symbol=self.config.symbol,
        )

        for i in range(len(df)):
            ts = df.index[i]
            price = df["close"].iloc[i]
            signal = signals.iloc[i]

            if signal == 1 and portfolio.position == 0:
                portfolio.execute_buy(ts, price, self.config.position_size_pct)
            elif signal == -1 and portfolio.position > 0:
                portfolio.execute_sell(ts, price)

            portfolio.mark_to_market(ts, price)

        # Close any open position at the last bar
        if portfolio.position > 0:
            last_ts = df.index[-1]
            last_price = df["close"].iloc[-1]
            portfolio.execute_sell(last_ts, last_price)

        return BacktestResult(
            config=self.config,
            strategy=strategy,
            equity_df=portfolio.get_equity_df(),
            trades=portfolio.trades,
            ohlcv_df=df,
            signals=signals,
        )

    def _apply_date_filter(self, df: pd.DataFrame) -> pd.DataFrame:
        if self.config.start_date:
            start = pd.Timestamp(self.config.start_date, tz="UTC")
            df = df[df.index >= start]
        if self.config.end_date:
            end = pd.Timestamp(self.config.end_date, tz="UTC")
            df = df[df.index <= end]
        return df

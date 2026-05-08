import math
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from backtester.engine import BacktestResult


def total_return(result: "BacktestResult") -> float:
    if result.equity_df.empty:
        return 0.0
    final = result.equity_df["equity"].iloc[-1]
    return (final - result.config.initial_capital) / result.config.initial_capital


def cagr(result: "BacktestResult") -> float:
    if result.equity_df.empty or len(result.equity_df) < 2:
        return 0.0
    start = result.equity_df.index[0]
    end = result.equity_df.index[-1]
    years = (end - start).total_seconds() / (365.25 * 24 * 3600)
    if years <= 0:
        return 0.0
    final_equity = result.equity_df["equity"].iloc[-1]
    ratio = final_equity / result.config.initial_capital
    return ratio ** (1 / years) - 1


def sharpe_ratio(result: "BacktestResult", risk_free_rate: float = 0.0) -> float:
    equity = result.equity_df["equity"]
    if len(equity) < 2:
        return float("nan")

    # Determine bars per year from the config timeframe
    tf = result.config.timeframe
    bars_per_year = _bars_per_year(tf)

    returns = equity.pct_change().dropna()
    excess = returns - risk_free_rate / bars_per_year
    std = excess.std()
    if std == 0:
        return float("nan")
    return float(excess.mean() / std * math.sqrt(bars_per_year))


def max_drawdown(result: "BacktestResult") -> float:
    equity = result.equity_df["equity"]
    if equity.empty:
        return 0.0
    rolling_max = equity.cummax()
    drawdown = (equity - rolling_max) / rolling_max
    return float(drawdown.min())


def win_rate(result: "BacktestResult") -> float:
    if not result.trades:
        return float("nan")
    wins = sum(1 for t in result.trades if t.pnl > 0)
    return wins / len(result.trades)


def profit_factor(result: "BacktestResult") -> float:
    gross_profit = sum(t.pnl for t in result.trades if t.pnl > 0)
    gross_loss = abs(sum(t.pnl for t in result.trades if t.pnl < 0))
    if gross_loss == 0:
        return float("inf") if gross_profit > 0 else float("nan")
    return gross_profit / gross_loss


def avg_trade_duration(result: "BacktestResult") -> pd.Timedelta:
    if not result.trades:
        return pd.Timedelta(0)
    durations = [t.duration for t in result.trades]
    total_ns = sum(d.value for d in durations)
    return pd.Timedelta(total_ns // len(durations))


def generate_report(result: "BacktestResult") -> dict:
    return {
        "strategy": result.strategy.name,
        "symbol": result.config.symbol,
        "timeframe": result.config.timeframe,
        "total_return_pct": round(total_return(result) * 100, 2),
        "cagr_pct": round(cagr(result) * 100, 2),
        "sharpe_ratio": round(sharpe_ratio(result), 3),
        "max_drawdown_pct": round(max_drawdown(result) * 100, 2),
        "win_rate_pct": round(win_rate(result) * 100, 2) if not math.isnan(win_rate(result)) else "N/A",
        "profit_factor": round(profit_factor(result), 3),
        "num_trades": len(result.trades),
        "avg_trade_duration": str(avg_trade_duration(result)),
        "initial_capital": result.config.initial_capital,
        "final_equity": round(result.equity_df["equity"].iloc[-1], 2) if not result.equity_df.empty else result.config.initial_capital,
    }


def _bars_per_year(timeframe: str) -> int:
    mapping = {
        "1m": 525_600,
        "5m": 105_120,
        "15m": 35_040,
        "30m": 17_520,
        "1h": 8_760,
        "2h": 4_380,
        "4h": 2_190,
        "6h": 1_460,
        "8h": 1_095,
        "12h": 730,
        "1d": 365,
        "3d": 122,
        "1w": 52,
    }
    return mapping.get(timeframe, 8_760)

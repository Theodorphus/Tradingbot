import os
from typing import TYPE_CHECKING, Optional

import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import matplotlib.patches as mpatches
import pandas as pd

if TYPE_CHECKING:
    from backtester.engine import BacktestResult

from backtester.metrics import generate_report


class Visualizer:
    def plot_equity_curve(
        self,
        result: "BacktestResult",
        save_path: Optional[str] = None,
    ) -> None:
        equity = result.equity_df["equity"]
        bh_equity = self._buy_and_hold(result)

        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 8), sharex=True,
                                        gridspec_kw={"height_ratios": [3, 1]})

        ax1.plot(equity.index, equity, label=result.strategy.name, linewidth=1.5)
        if bh_equity is not None:
            ax1.plot(bh_equity.index, bh_equity, label="Buy & Hold", linestyle="--",
                     linewidth=1, alpha=0.7)
        ax1.set_title(f"Equity Curve — {result.strategy.name} — {result.config.symbol}")
        ax1.set_ylabel("Portfolio Value (USDT)")
        ax1.legend()
        ax1.grid(True, alpha=0.3)

        # Drawdown panel
        rolling_max = equity.cummax()
        drawdown = (equity - rolling_max) / rolling_max * 100
        ax2.fill_between(drawdown.index, drawdown, 0, color="red", alpha=0.4, label="Drawdown %")
        ax2.set_ylabel("Drawdown %")
        ax2.set_xlabel("Date")
        ax2.grid(True, alpha=0.3)
        ax2.legend()

        plt.tight_layout()
        if save_path:
            os.makedirs(save_path, exist_ok=True)
            fig.savefig(os.path.join(save_path, "equity_curve.png"), dpi=150)
        plt.show()

    def plot_price_with_trades(
        self,
        result: "BacktestResult",
        save_path: Optional[str] = None,
    ) -> None:
        fig, ax = plt.subplots(figsize=(14, 6))

        close = result.ohlcv_df["close"]
        ax.plot(close.index, close, linewidth=0.8, color="steelblue", label="Close")

        for trade in result.trades:
            entry_ts = trade.entry_order.timestamp
            exit_ts = trade.exit_order.timestamp
            ax.scatter(entry_ts, result.ohlcv_df.loc[entry_ts, "close"] if entry_ts in result.ohlcv_df.index else trade.entry_order.fill_price,
                       marker="^", color="green", s=80, zorder=5)
            ax.scatter(exit_ts, result.ohlcv_df.loc[exit_ts, "close"] if exit_ts in result.ohlcv_df.index else trade.exit_order.fill_price,
                       marker="v", color="red", s=80, zorder=5)

        entry_patch = mpatches.Patch(color="green", label="Entry")
        exit_patch = mpatches.Patch(color="red", label="Exit")
        ax.legend(handles=[plt.Line2D([0], [0], color="steelblue", label="Close"),
                            entry_patch, exit_patch])
        ax.set_title(f"Price + Trades — {result.strategy.name} — {result.config.symbol}")
        ax.set_ylabel("Price (USDT)")
        ax.set_xlabel("Date")
        ax.grid(True, alpha=0.3)

        plt.tight_layout()
        if save_path:
            os.makedirs(save_path, exist_ok=True)
            fig.savefig(os.path.join(save_path, "price_trades.png"), dpi=150)
        plt.show()

    def plot_full_report(
        self,
        result: "BacktestResult",
        save_path: Optional[str] = None,
    ) -> None:
        report = generate_report(result)
        equity = result.equity_df["equity"]
        bh_equity = self._buy_and_hold(result)

        fig = plt.figure(figsize=(16, 12))
        fig.suptitle(
            f"{result.strategy.name} — {result.config.symbol} {result.config.timeframe}",
            fontsize=14,
            fontweight="bold",
        )

        gs = gridspec.GridSpec(3, 2, figure=fig, hspace=0.4, wspace=0.3)

        # 1. Price + trades
        ax_price = fig.add_subplot(gs[0, :])
        close = result.ohlcv_df["close"]
        ax_price.plot(close.index, close, linewidth=0.8, color="steelblue")
        for trade in result.trades:
            entry_ts = trade.entry_order.timestamp
            exit_ts = trade.exit_order.timestamp
            ep = close.get(entry_ts, trade.entry_order.fill_price)
            xp = close.get(exit_ts, trade.exit_order.fill_price)
            ax_price.scatter(entry_ts, ep, marker="^", color="green", s=50, zorder=5)
            ax_price.scatter(exit_ts, xp, marker="v", color="red", s=50, zorder=5)
        ax_price.set_title("Price + Trades")
        ax_price.set_ylabel("Price")
        ax_price.grid(True, alpha=0.3)

        # 2. Equity curve
        ax_eq = fig.add_subplot(gs[1, 0])
        ax_eq.plot(equity.index, equity, label=result.strategy.name, linewidth=1.2)
        if bh_equity is not None:
            ax_eq.plot(bh_equity.index, bh_equity, linestyle="--", alpha=0.7, label="Buy & Hold")
        ax_eq.set_title("Equity Curve")
        ax_eq.set_ylabel("Value (USDT)")
        ax_eq.legend(fontsize=8)
        ax_eq.grid(True, alpha=0.3)

        # 3. Drawdown
        ax_dd = fig.add_subplot(gs[1, 1])
        rolling_max = equity.cummax()
        drawdown = (equity - rolling_max) / rolling_max * 100
        ax_dd.fill_between(drawdown.index, drawdown, 0, color="red", alpha=0.5)
        ax_dd.set_title("Drawdown %")
        ax_dd.set_ylabel("Drawdown %")
        ax_dd.grid(True, alpha=0.3)

        # 4. Trade PnL histogram
        ax_pnl = fig.add_subplot(gs[2, 0])
        if result.trades:
            pnls = [t.pnl for t in result.trades]
            colors = ["green" if p >= 0 else "red" for p in pnls]
            ax_pnl.bar(range(len(pnls)), pnls, color=colors, alpha=0.7)
            ax_pnl.axhline(0, color="black", linewidth=0.8)
        ax_pnl.set_title("Trade PnL")
        ax_pnl.set_xlabel("Trade #")
        ax_pnl.set_ylabel("PnL (USDT)")
        ax_pnl.grid(True, alpha=0.3)

        # 5. Metrics table
        ax_tbl = fig.add_subplot(gs[2, 1])
        ax_tbl.axis("off")
        metrics = [
            ("Total Return", f"{report['total_return_pct']}%"),
            ("CAGR", f"{report['cagr_pct']}%"),
            ("Sharpe Ratio", str(report["sharpe_ratio"])),
            ("Max Drawdown", f"{report['max_drawdown_pct']}%"),
            ("Win Rate", f"{report['win_rate_pct']}%"),
            ("Profit Factor", str(report["profit_factor"])),
            ("# Trades", str(report["num_trades"])),
            ("Avg Duration", report["avg_trade_duration"]),
        ]
        tbl = ax_tbl.table(
            cellText=[[k, v] for k, v in metrics],
            colLabels=["Metric", "Value"],
            loc="center",
            cellLoc="center",
        )
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(9)
        tbl.scale(1.2, 1.5)
        ax_tbl.set_title("Performance Summary")

        if save_path:
            os.makedirs(save_path, exist_ok=True)
            fig.savefig(os.path.join(save_path, "full_report.png"), dpi=150, bbox_inches="tight")
        plt.show()

    def _buy_and_hold(self, result: "BacktestResult") -> Optional[pd.Series]:
        if result.ohlcv_df.empty:
            return None
        close = result.ohlcv_df["close"]
        initial_price = close.iloc[0]
        shares = result.config.initial_capital / initial_price
        return shares * close

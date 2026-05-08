import argparse
import sys

from backtester.engine import BacktestEngine
from backtester.metrics import generate_report
from backtester.visualizer import Visualizer
from config import BacktestConfig
from strategies.bb_breakout import BollingerBandStrategy
from strategies.macd_crossover import MACDCrossoverStrategy
from strategies.rsi_mean_reversion import RSIMeanReversionStrategy

STRATEGY_MAP = {
    "rsi": RSIMeanReversionStrategy,
    "macd": MACDCrossoverStrategy,
    "bb": BollingerBandStrategy,
}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Crypto Backtesting Bot",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py --symbol BTC/USDT --timeframe 1h --strategy rsi --start 2023-01-01 --plot
  python main.py --symbol ETH/USDT --timeframe 4h --strategy macd --start 2022-01-01 --end 2023-12-31
  python main.py --symbol BTC/USDT --strategy bb --bb-mode breakout --plot
        """,
    )
    parser.add_argument("--symbol", default="BTC/USDT", help="Trading pair (default: BTC/USDT)")
    parser.add_argument("--timeframe", default="1h", help="Candle timeframe (default: 1h)")
    parser.add_argument("--strategy", choices=list(STRATEGY_MAP.keys()), default="rsi",
                        help="Strategy to backtest (default: rsi)")
    parser.add_argument("--capital", type=float, default=10_000.0, help="Initial capital in USDT")
    parser.add_argument("--commission", type=float, default=0.001, help="Commission pct (default: 0.001 = 0.1%%)")
    parser.add_argument("--start", default=None, help="Start date YYYY-MM-DD")
    parser.add_argument("--end", default=None, help="End date YYYY-MM-DD")
    parser.add_argument("--plot", action="store_true", help="Show plots")
    parser.add_argument("--save-plots", default=None, metavar="DIR", help="Save plots to directory")

    # Strategy-specific params
    parser.add_argument("--rsi-length", type=int, default=14)
    parser.add_argument("--rsi-oversold", type=float, default=30.0)
    parser.add_argument("--rsi-overbought", type=float, default=70.0)
    parser.add_argument("--macd-fast", type=int, default=12)
    parser.add_argument("--macd-slow", type=int, default=26)
    parser.add_argument("--macd-signal", type=int, default=9)
    parser.add_argument("--bb-length", type=int, default=20)
    parser.add_argument("--bb-std", type=float, default=2.0)
    parser.add_argument("--bb-mode", choices=["mean_reversion", "breakout"], default="mean_reversion")

    return parser.parse_args(argv)


def build_strategy(args):
    name = args.strategy
    if name == "rsi":
        return RSIMeanReversionStrategy(
            rsi_length=args.rsi_length,
            oversold=args.rsi_oversold,
            overbought=args.rsi_overbought,
        )
    if name == "macd":
        return MACDCrossoverStrategy(
            fast=args.macd_fast,
            slow=args.macd_slow,
            signal=args.macd_signal,
        )
    if name == "bb":
        return BollingerBandStrategy(
            length=args.bb_length,
            std=args.bb_std,
            mode=args.bb_mode,
        )
    raise ValueError(f"Unknown strategy: {name}")


def main(argv=None):
    args = parse_args(argv)

    config = BacktestConfig(
        symbol=args.symbol,
        timeframe=args.timeframe,
        initial_capital=args.capital,
        commission_pct=args.commission,
        start_date=args.start,
        end_date=args.end,
    )

    strategy = build_strategy(args)

    print(f"\nRunning backtest: {strategy.name} on {config.symbol} [{config.timeframe}]")
    print(f"  Params: {strategy.get_params()}")
    if config.start_date or config.end_date:
        print(f"  Period: {config.start_date or 'start'} → {config.end_date or 'now'}")
    print()

    engine = BacktestEngine(config)
    result = engine.run(strategy)

    report = generate_report(result)
    col_w = 30
    print("-" * 50)
    for k, v in report.items():
        print(f"  {k:<{col_w}} {v}")
    print("-" * 50)

    if args.plot or args.save_plots:
        viz = Visualizer()
        viz.plot_full_report(result, save_path=args.save_plots)


if __name__ == "__main__":
    main()

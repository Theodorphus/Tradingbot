#!/usr/bin/env python
"""
Crypto Trading Dashboard — News + Manual Signals + Paper Trading

Usage:
    python run_dashboard.py
    python run_dashboard.py --symbol ETH/USDT --capital 5000 --port 5001
    python run_dashboard.py --use-claude   (requires ANTHROPIC_API_KEY env var)

Öppna http://127.0.0.1:5000 i webbläsaren.
"""
import argparse

from config import DashboardConfig
from dashboard.app import create_app


def parse_args():
    p = argparse.ArgumentParser(description="Crypto Trading Dashboard")
    p.add_argument("--symbol", default="BTC/USDT", help="Handelspar (default: BTC/USDT)")
    p.add_argument("--capital", type=float, default=10_000.0, help="Startkapital i USDT")
    p.add_argument("--port", type=int, default=5000, help="HTTP-port (default: 5000)")
    p.add_argument("--host", default="127.0.0.1", help="Host (default: 127.0.0.1)")
    p.add_argument("--use-claude", action="store_true", help="Aktivera Claude API för sentimentanalys")
    return p.parse_args()


def main():
    args = parse_args()
    config = DashboardConfig(
        symbol=args.symbol,
        paper_capital=args.capital,
        flask_host=args.host,
        flask_port=args.port,
        use_claude_sentiment=args.use_claude,
    )
    print(f"\n🚀 Startar Trading Dashboard")
    print(f"   Symbol:   {config.symbol}")
    print(f"   Kapital:  ${config.paper_capital:,.0f}")
    print(f"   URL:      http://{config.flask_host}:{config.flask_port}")
    print(f"   Nyheter uppdateras var {config.news_refresh_interval // 60} min")
    print(f"   Engine pollar var {config.engine_poll_interval}s")
    print(f"\n   Tryck Ctrl+C för att avsluta\n")

    app = create_app(config)
    app.run(
        host=config.flask_host,
        port=config.flask_port,
        debug=False,
        use_reloader=False,
    )


if __name__ == "__main__":
    main()

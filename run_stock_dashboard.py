#!/usr/bin/env python
"""Launch the news paper-trading dashboard on localhost.

    python run_stock_dashboard.py
    python run_stock_dashboard.py --port 5002

Then open http://127.0.0.1:5001 in your browser.

This is read-only: it visualizes the paper portfolio / equity curve / alerts
that run_stock_alerts.py writes to disk. Run the alerter in one terminal and
this in another to watch the hypothetical results update live.
"""

import argparse
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

from config import PaperConfig
from dashboard.stock_dashboard import create_stock_app


def main():
    p = argparse.ArgumentParser(description="News paper-trading dashboard")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=5001)
    args = p.parse_args()

    app = create_stock_app(PaperConfig())
    print(f"\n📈 Paper-trading dashboard: http://{args.host}:{args.port}")
    print("   (read-only view of run_stock_alerts.py's paper portfolio)")
    print("   Ctrl+C to stop\n")
    app.run(host=args.host, port=args.port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()

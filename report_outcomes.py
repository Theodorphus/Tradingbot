#!/usr/bin/env python
"""Outcome report — did the news alerts actually predict the move?

Reads the outcomes log written by run_stock_alerts.py and summarizes, per
horizon (15m / 1h / 1d):
  * hit rate  — % of alerts where price moved in the predicted direction
  * avg move  — average signed move in the predicted direction (edge size)

Broken down overall and by magnitude and confidence band, so you can see e.g.
"large/high-confidence bullish alerts hit 70% at 1h" vs. coin-flip noise.

Usage:
    python report_outcomes.py
    python report_outcomes.py --resolve   # first resolve any due checkpoints

A hit rate around 50% means no edge (coin flip). Meaningfully above 50% with a
positive avg move is a real signal. Give it time — you need a few dozen resolved
alerts before the numbers mean anything.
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

from dashboard.outcome_tracker import HORIZONS, OutcomeTracker, make_price_at


def _directional_move(rec: dict, label: str):
    """Signed move in the predicted direction (+ = correct way), or None."""
    cp = rec["checkpoints"].get(label, {})
    move = cp.get("move_pct")
    if move is None:
        return None
    return move if rec["direction"] == "bullish" else -move


def _summarize(records: list[dict], label: str, predicate=None) -> dict:
    n = 0
    hits = 0
    moves = []
    for rec in records:
        if predicate and not predicate(rec):
            continue
        cp = rec["checkpoints"].get(label, {})
        if cp.get("price") is None or cp.get("correct") is None:
            continue
        n += 1
        if cp["correct"]:
            hits += 1
        dm = _directional_move(rec, label)
        if dm is not None:
            moves.append(dm)
    hit_rate = (hits / n * 100) if n else None
    avg_move = (sum(moves) / len(moves)) if moves else None
    return {"n": n, "hit_rate": hit_rate, "avg_move": avg_move}


def _fmt(s: dict) -> str:
    if s["n"] == 0:
        return f"{'—':>7} (0)"
    hr = f"{s['hit_rate']:.0f}%"
    am = f"{s['avg_move']:+.2f}%" if s["avg_move"] is not None else "—"
    return f"{hr:>5} {am:>7} (n={s['n']})"


def main():
    parser = argparse.ArgumentParser(description="Outcome report")
    parser.add_argument("--resolve", action="store_true",
                        help="Resolve due checkpoints from price history before reporting")
    args = parser.parse_args()

    tracker = OutcomeTracker()

    if args.resolve:
        print("Resolving due checkpoints from price history ...")
        n = tracker.resolve_due(make_price_at())
        print(f"Resolved {n} checkpoint(s).\n")

    records = tracker.all_records()
    if not records:
        print("No alerts logged yet. Run the alerter (run_stock_alerts.py) and let")
        print("some actionable alerts fire first, then come back.")
        return

    pending = tracker.pending_count()
    print(f"Total alerts logged: {len(records)}  |  still pending resolution: {pending}")
    print("(hit rate = % moved as predicted; avg move = average move in the predicted direction)\n")

    labels = list(HORIZONS.keys())
    header = "  ".join(f"{l:>18}" for l in labels)
    print(f"{'':<28}{header}")
    print("-" * (28 + 20 * len(labels)))

    def row(name, predicate=None):
        cells = "  ".join(f"{_fmt(_summarize(records, l, predicate)):>18}" for l in labels)
        print(f"{name:<28}{cells}")

    row("ALL alerts")
    print()
    row("  bullish", lambda r: r["direction"] == "bullish")
    row("  bearish", lambda r: r["direction"] == "bearish")
    print()
    row("  magnitude=medium", lambda r: r["magnitude"] == "medium")
    row("  magnitude=large", lambda r: r["magnitude"] == "large")
    print()
    row("  confidence >=0.70", lambda r: r["confidence"] >= 0.70)
    row("  confidence 0.55-0.70", lambda r: 0.55 <= r["confidence"] < 0.70)

    print("\nPer-ticker (ALL horizons combined hit rate):")
    tickers = sorted({r["ticker"] for r in records})
    for t in tickers:
        recs_t = [r for r in records if r["ticker"] == t]
        # combine all horizons
        n = hits = 0
        for r in recs_t:
            for label in labels:
                cp = r["checkpoints"].get(label, {})
                if cp.get("correct") is not None:
                    n += 1
                    hits += 1 if cp["correct"] else 0
        hr = f"{hits / n * 100:.0f}%" if n else "—"
        print(f"  {t:<6} {hr:>5}  (n={n})")


if __name__ == "__main__":
    main()

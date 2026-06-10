"""Claude-based news interpretation for stock tickers.

This replaces the crude keyword bullish/bearish scoring (see
``news_fetcher.score_headline``) with a real reading of each headline: given a
news item and a specific ticker, Claude judges direction, magnitude, the time
horizon over which it expects the move to play out, a confidence, and a one-line
reason.

Design choices:
  * **Structured outputs** (``output_config.format``) guarantee valid JSON back —
    no brittle string parsing of the model's prose.
  * **Prompt caching** on the (large, fixed) system prompt makes repeat calls
    cheap (~0.1x input cost) since only the per-item user turn changes.
  * **Haiku by default** (config ``claude_model``) keeps cost in the $1-20/mo
    range; bump to ``claude-opus-4-8`` for higher-stakes interpretation.
  * **Graceful no-key fallback**: if ``ANTHROPIC_API_KEY`` is unset or the SDK
    is missing, scoring is skipped and items stay "unscored" rather than crashing
    the dashboard.

Note on speed: a human acting on a phone alert is already too late for the
first-second algorithmic spike. This scorer targets news whose move plays out
over minutes-to-hours, and ``time_horizon`` surfaces that explicitly so you can
skip "minutes" calls you can't realistically catch.
"""

import os
from typing import Optional

try:
    import anthropic
except ImportError:  # SDK not installed — scoring becomes a no-op.
    anthropic = None

from dashboard.stock_news_fetcher import StockNewsItem

SYSTEM_PROMPT = """\
You are a sell-side equity news analyst supporting a discretionary day trader.

For each news item you are given a single stock ticker and a headline (plus a
short summary when available). Judge the *likely near-term price impact on that
specific ticker*, as a trader would — not the broad market, and not long-term
fundamentals.

Calibrate carefully and avoid hype:
- direction: "bullish" (likely to push the stock up), "bearish" (down), or
  "neutral" (no clear directional edge, already priced in, or too vague).
- magnitude: expected size of the move attributable to THIS news.
  "small" (<1%), "medium" (~1-3%), "large" (>3% / a real catalyst).
- time_horizon: over what window you expect the move to mostly play out:
  "minutes" (instant algo reaction; a human is likely too late),
  "hours" (intraday narrative), or "days" (multi-session story, e.g. earnings).
- confidence: 0.0-1.0, how sure you are about the direction call.
- reason: ONE short sentence (<=20 words), plain English, no hedging filler.

Be skeptical. Most headlines are noise: rumors, recycled stories, vague
analyst chatter, or news already reflected in the price. When in doubt, return
"neutral" / "small" with low confidence rather than inventing a signal.
"""

# Structured-output schema. additionalProperties:false is required, and every
# field is required so the model can't omit one.
SCORE_SCHEMA = {
    "type": "object",
    "properties": {
        "direction": {"type": "string", "enum": ["bullish", "bearish", "neutral"]},
        "magnitude": {"type": "string", "enum": ["small", "medium", "large"]},
        "time_horizon": {"type": "string", "enum": ["minutes", "hours", "days"]},
        "confidence": {"type": "number"},
        "reason": {"type": "string"},
    },
    "required": ["direction", "magnitude", "time_horizon", "confidence", "reason"],
    "additionalProperties": False,
}


class ClaudeScorer:
    def __init__(self, model: str = "claude-haiku-4-5", api_key: Optional[str] = None):
        self.model = model
        self._client = None
        key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if anthropic is not None and key:
            self._client = anthropic.Anthropic(api_key=key)

    @property
    def enabled(self) -> bool:
        return self._client is not None

    def score_item(self, item: StockNewsItem, ticker: str) -> bool:
        """Score one news item for one ticker, mutating the item in place.

        Returns True if Claude scored it, False if scoring was skipped (no key /
        SDK) or failed. On failure the item keeps its "unscored" defaults.
        """
        if not self.enabled:
            return False

        user_text = (
            f"Ticker: {ticker}\n"
            f"Headline: {item.title}\n"
            f"Summary: {item.summary or '(none)'}"
        )

        try:
            response = self._client.messages.create(
                model=self.model,
                max_tokens=256,
                system=[
                    {
                        "type": "text",
                        "text": SYSTEM_PROMPT,
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
                output_config={
                    "format": {
                        "type": "json_schema",
                        "schema": SCORE_SCHEMA,
                    }
                },
                messages=[{"role": "user", "content": user_text}],
            )
        except Exception:
            return False

        import json

        text = next((b.text for b in response.content if b.type == "text"), None)
        if not text:
            return False
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return False

        item.direction = data.get("direction", "neutral")
        item.magnitude = data.get("magnitude", "small")
        item.time_horizon = data.get("time_horizon", "unknown")
        try:
            item.confidence = round(float(data.get("confidence", 0.0)), 2)
        except (TypeError, ValueError):
            item.confidence = 0.0
        item.reason = data.get("reason", "")
        return True

    def score_items(self, items: list[StockNewsItem]) -> int:
        """Score a batch of items against their primary (first-tagged) ticker.

        Returns the number successfully scored. An item with no tickers is
        skipped (nothing to score it against).
        """
        scored = 0
        for item in items:
            if not item.tickers:
                continue
            if self.score_item(item, item.tickers[0]):
                scored += 1
        return scored

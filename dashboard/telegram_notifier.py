"""Telegram push notifications for actionable stock-news alerts.

Uses the Telegram Bot API directly over HTTPS (``requests`` is already a
transitive dependency via yfinance), so there's no extra package to install.

Setup is in STOCK_NEWS.md: create a bot with @BotFather, put the token and your
chat id in ``.env`` as ``TELEGRAM_BOT_TOKEN`` / ``TELEGRAM_CHAT_ID``.
"""

import html
from typing import Optional

import requests

from dashboard.stock_news_fetcher import StockNewsItem

_API_BASE = "https://api.telegram.org/bot{token}/{method}"

_DIR_EMOJI = {"bullish": "🟢⬆️", "bearish": "🔴⬇️", "neutral": "⚪️"}


class TelegramNotifier:
    def __init__(self, bot_token: str, chat_id: str, timeout: float = 10.0):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.timeout = timeout

    @property
    def enabled(self) -> bool:
        return bool(self.bot_token and self.chat_id)

    def send_message(self, text: str, disable_preview: bool = True) -> bool:
        """Send a raw HTML message. Returns True on success."""
        if not self.enabled:
            return False
        url = _API_BASE.format(token=self.bot_token, method="sendMessage")
        try:
            resp = requests.post(
                url,
                json={
                    "chat_id": self.chat_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": disable_preview,
                },
                timeout=self.timeout,
            )
            return resp.ok and resp.json().get("ok", False)
        except (requests.RequestException, ValueError):
            return False

    def send_test(self) -> bool:
        return self.send_message(
            "✅ <b>Trading2 alerts connected.</b>\n"
            "You'll get a message here when Claude flags actionable stock news."
        )

    def send_alert(self, item: StockNewsItem, price: Optional[float] = None) -> bool:
        """Format and send one actionable news item."""
        return self.send_message(self.format_alert(item, price))

    @staticmethod
    def format_alert(item: StockNewsItem, price: Optional[float] = None) -> str:
        """Build the HTML message body for one alert.

        ``html.escape`` everything model/feed-derived so a ``<`` or ``&`` in a
        headline can't break Telegram's HTML parse_mode.
        """
        emoji = _DIR_EMOJI.get(item.direction, "⚪️")
        tickers = ", ".join(item.tickers)
        title = html.escape(item.title)
        reason = html.escape(item.reason)
        publisher = html.escape(item.publisher)

        price_line = f"\n💵 Price: <b>${price:,.2f}</b>" if price else ""

        # Suggested action is a nudge, not advice — the user trades manually.
        action = {
            "bullish": "Consider a LONG / buy setup",
            "bearish": "Consider a SHORT / avoid / exit setup",
        }.get(item.direction, "No clear directional edge")

        return (
            f"{emoji} <b>{tickers}</b> — {item.direction.upper()} "
            f"({item.magnitude}, {item.time_horizon})\n"
            f"<b>{title}</b>\n"
            f"🧠 {reason}\n"
            f"📊 Confidence: {item.confidence:.0%}{price_line}\n"
            f"💡 {action}\n"
            f"📰 {publisher} — <a href=\"{html.escape(item.url)}\">link</a>"
        )

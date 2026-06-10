from dataclasses import dataclass, field
from typing import Optional

EXCHANGE_ID = "binance"
DEFAULT_TIMEFRAME = "1h"
DEFAULT_SINCE_DAYS = 365
DATA_CACHE_DIR = "data/cache"


# ---------------------------------------------------------------------------
# Stock news-trading watchlist
#
# Each ticker maps to a list of aliases used to detect whether a news headline
# is "about" that ticker. Keep aliases lowercase; matching is case-insensitive.
# Add the names, products, and key people that move the stock — a Musk tweet
# moves TSLA even when the headline never says "Tesla".
#
# Nordic (Stockholm) tickers use Yahoo's ".ST" suffix — the same symbol you'd
# look up on Yahoo Finance. These are tradeable on Avanza during Stockholm hours
# (09:00–17:30 Swedish time). US tickers trade 15:30–22:00 Swedish time.
# ---------------------------------------------------------------------------
STOCK_WATCHLIST: dict[str, list[str]] = {
    # --- US ---
    "TSLA": ["tesla", "elon musk", "musk", "cybertruck", "model 3", "model y", "robotaxi"],
    "NVDA": ["nvidia", "jensen huang", "geforce", "cuda", "h100", "blackwell"],
    "AAPL": ["apple", "iphone", "tim cook", "ipad", "macbook", "vision pro"],
    "AMD": ["amd", "advanced micro devices", "lisa su", "ryzen", "radeon"],
    "META": ["meta", "facebook", "instagram", "zuckerberg", "whatsapp", "threads"],
    "COIN": ["coinbase", "brian armstrong"],
    # --- Nordic / OMX Stockholm (tradeable on Avanza during your day) ---
    "VOLV-B.ST": ["volvo", "volvo group", "volvo trucks"],
    "ERIC-B.ST": ["ericsson", "5g", "börje ekholm"],
    "INVE-B.ST": ["investor ab", "wallenberg"],
    "SEB-A.ST": ["seb", "skandinaviska enskilda"],
    "ATCO-A.ST": ["atlas copco"],
    "HM-B.ST": ["h&m", "hennes & mauritz", "h and m"],
}

# Which market each ticker trades on — drives the market-hours alert gate.
# Any ticker ending ".ST" is Nordic; everything else defaults to US.
TICKER_MARKET: dict[str, str] = {
    t: ("Nordic" if t.endswith(".ST") else "US") for t in STOCK_WATCHLIST
}


@dataclass
class StockNewsConfig:
    """Settings for the news-driven stock alerting slice (Phase 1 + Claude)."""

    watchlist: dict[str, list[str]] = field(default_factory=lambda: dict(STOCK_WATCHLIST))
    # How many news items to pull per ticker from yfinance each refresh.
    max_news_per_ticker: int = 15
    # Claude model for interpreting headlines. Haiku is cheap and fast; bump to
    # claude-opus-4-8 for higher-stakes interpretation once the loop is proven.
    claude_model: str = "claude-haiku-4-5"
    # Only call Claude on items newer than this many hours (saves tokens on stale news).
    score_max_age_hours: float = 48.0
    # An alert is "actionable" when Claude's confidence is at least this and the
    # magnitude is medium or large. Used later by the notification phase.
    alert_min_confidence: float = 0.5
    cache_dir: str = "data/stock_news"


@dataclass
class PaperConfig:
    """Hypothetical (paper) trading driven by the news alerts.

    A bullish actionable alert opens a long; a bearish alert on a held ticker
    closes it. No real money — this exists to produce an equity curve you can
    watch for a few days before risking capital.

    Exit rules beyond 'opposite alert' are OFF by default (per your choice). Flip
    the flags on to also auto-close on a time limit or stop/target — useful if
    you find positions linger open with no bearish alert to close them.
    """

    starting_capital: float = 100_000.0   # hypothetical SEK/USD; just a number
    commission_pct: float = 0.0           # set e.g. 0.0025 to model Avanza courtage
    # Confidence-scaled position sizing: size = base_pct scaled between
    # min/max by Claude's confidence (0.55->min, 1.0->max) of current equity.
    min_position_pct: float = 0.05        # 5% of equity at low confidence
    max_position_pct: float = 0.15        # 15% of equity at top confidence
    max_open_positions: int = 8           # cap simultaneous holdings
    one_position_per_ticker: bool = True  # don't stack multiple longs on a ticker

    # --- optional exit rules (off by default; bearish-alert exit always on) ---
    use_time_exit: bool = False
    max_hold_hours: float = 8.0           # ~one trading day
    use_stop_target: bool = False
    stop_loss_pct: float = 0.03           # close if down 3%
    profit_target_pct: float = 0.06       # close if up 6%

    state_file: str = "data/stock_news/paper_portfolio.json"
    equity_file: str = "data/stock_news/equity_curve.json"


@dataclass
class TelegramConfig:
    """Telegram push-alert settings.

    Secrets (bot token, chat id) are read from the environment / .env so they
    never live in source. See STOCK_NEWS.md for how to create a bot and find
    your chat id.
    """

    # Read from env at construction (via from_env); empty means "disabled".
    bot_token: str = ""
    chat_id: str = ""
    # How often the background scanner fetches + scores + alerts, in seconds.
    scan_interval: int = 300
    # Don't alert on items older than this when the scanner first starts, so a
    # cold start doesn't dump a backlog of stale "actionable" news on your phone.
    max_alert_age_hours: float = 6.0
    # Minimum confidence for an actionable item to actually fire an alert.
    # (An item must also be is_actionable: bullish/bearish + medium/large.)
    min_confidence: float = 0.55
    # Where already-alerted item IDs are persisted, to avoid re-alerting.
    state_file: str = "data/stock_news/alerted.json"
    # Only alert when the ticker's market is open (you trade on Avanza, so news
    # you can't act on for hours is just noise). Set False to alert anytime.
    respect_market_hours: bool = True
    # Minutes before the open to start alerting (news right before the bell is
    # the most tradeable). 0 = regular hours only.
    premarket_minutes: int = 30

    @classmethod
    def from_env(cls, **overrides):
        import os

        cfg = cls(
            bot_token=os.environ.get("TELEGRAM_BOT_TOKEN", ""),
            chat_id=os.environ.get("TELEGRAM_CHAT_ID", ""),
        )
        for k, v in overrides.items():
            if v is not None and hasattr(cfg, k):
                setattr(cfg, k, v)
        return cfg

    @property
    def enabled(self) -> bool:
        return bool(self.bot_token and self.chat_id)


@dataclass
class DashboardConfig:
    symbol: str = "BTC/USDT"
    timeframe: str = "1h"
    paper_capital: float = 10_000.0
    commission_pct: float = 0.001
    slippage_pct: float = 0.0005
    position_size_pct: float = 0.95
    signal_file: str = "data/signals.json"
    portfolio_file: str = "data/paper_portfolio.json"
    news_refresh_interval: int = 300
    engine_poll_interval: int = 60
    use_claude_sentiment: bool = False
    flask_host: str = "127.0.0.1"
    flask_port: int = 5000
    flask_debug: bool = False


@dataclass
class BacktestConfig:
    symbol: str
    timeframe: str = "1h"
    initial_capital: float = 10_000.0
    commission_pct: float = 0.001
    slippage_pct: float = 0.0005
    position_size_pct: float = 0.95
    start_date: Optional[str] = None
    end_date: Optional[str] = None

from dataclasses import dataclass
from typing import Optional

EXCHANGE_ID = "binance"
DEFAULT_TIMEFRAME = "1h"
DEFAULT_SINCE_DAYS = 365
DATA_CACHE_DIR = "data/cache"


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

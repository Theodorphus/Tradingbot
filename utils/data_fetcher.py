import os
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

import ccxt
import pandas as pd

from config import DATA_CACHE_DIR, DEFAULT_SINCE_DAYS, EXCHANGE_ID


class DataFetcher:
    def __init__(self, exchange_id: str = EXCHANGE_ID):
        exchange_class = getattr(ccxt, exchange_id)
        self.exchange: ccxt.Exchange = exchange_class({"enableRateLimit": True})

    def fetch_ohlcv(
        self,
        symbol: str,
        timeframe: str = "1h",
        since_days: int = DEFAULT_SINCE_DAYS,
        force_refresh: bool = False,
    ) -> pd.DataFrame:
        cache_path = self._cache_path(symbol, timeframe)
        if not force_refresh:
            cached = self._load_cache(cache_path)
            if cached is not None and self._is_fresh(cached, timeframe):
                return cached

        since_ms = int(
            (datetime.now(tz=timezone.utc) - timedelta(days=since_days)).timestamp() * 1000
        )
        df = self._fetch_from_exchange(symbol, timeframe, since_ms)
        self._save_cache(df, cache_path)
        return df

    def _cache_path(self, symbol: str, timeframe: str) -> str:
        safe_symbol = symbol.replace("/", "_")
        os.makedirs(DATA_CACHE_DIR, exist_ok=True)
        return os.path.join(DATA_CACHE_DIR, f"{safe_symbol}_{timeframe}.csv")

    def _load_cache(self, path: str) -> Optional[pd.DataFrame]:
        if not os.path.exists(path):
            return None
        try:
            df = pd.read_csv(path, index_col="timestamp", parse_dates=True)
            df.index = pd.to_datetime(df.index, utc=True)
            return df
        except Exception:
            return None

    def _save_cache(self, df: pd.DataFrame, path: str) -> None:
        df.to_csv(path)

    def _is_fresh(self, df: pd.DataFrame, timeframe: str) -> bool:
        if df.empty:
            return False
        tf_seconds = self.exchange.parse_timeframe(timeframe)
        last_bar_ts = df.index[-1]
        age = datetime.now(tz=timezone.utc) - last_bar_ts.to_pydatetime()
        return age.total_seconds() < tf_seconds * 2

    def _fetch_from_exchange(
        self, symbol: str, timeframe: str, since_ms: int
    ) -> pd.DataFrame:
        limit = 1000
        all_bars: list = []

        while True:
            bars = self.exchange.fetch_ohlcv(
                symbol, timeframe=timeframe, since=since_ms, limit=limit
            )
            if not bars:
                break
            all_bars.extend(bars)
            if len(bars) < limit:
                break
            since_ms = bars[-1][0] + 1
            time.sleep(self.exchange.rateLimit / 1000)

        columns = ["timestamp", "open", "high", "low", "close", "volume"]
        df = pd.DataFrame(all_bars, columns=columns)
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
        df.set_index("timestamp", inplace=True)
        df.drop_duplicates(inplace=True)
        df.sort_index(inplace=True)
        return df

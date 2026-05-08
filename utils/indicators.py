import pandas as pd
import ta


def add_rsi(df: pd.DataFrame, length: int = 14) -> pd.DataFrame:
    df[f"RSI_{length}"] = ta.momentum.RSIIndicator(df["close"], window=length).rsi()
    return df


def add_macd(df: pd.DataFrame, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    macd = ta.trend.MACD(df["close"], window_fast=fast, window_slow=slow, window_sign=signal)
    df[f"MACD_{fast}_{slow}_{signal}"] = macd.macd()
    df[f"MACDs_{fast}_{slow}_{signal}"] = macd.macd_signal()
    df[f"MACDh_{fast}_{slow}_{signal}"] = macd.macd_diff()
    return df


def add_bbands(df: pd.DataFrame, length: int = 20, std: float = 2.0) -> pd.DataFrame:
    bb = ta.volatility.BollingerBands(df["close"], window=length, window_dev=std)
    df[f"BBL_{length}_{std}"] = bb.bollinger_lband()
    df[f"BBM_{length}_{std}"] = bb.bollinger_mavg()
    df[f"BBU_{length}_{std}"] = bb.bollinger_hband()
    return df


def add_sma(df: pd.DataFrame, lengths: list[int]) -> pd.DataFrame:
    for length in lengths:
        df[f"SMA_{length}"] = ta.trend.SMAIndicator(df["close"], window=length).sma_indicator()
    return df


def add_ema(df: pd.DataFrame, lengths: list[int]) -> pd.DataFrame:
    for length in lengths:
        df[f"EMA_{length}"] = ta.trend.EMAIndicator(df["close"], window=length).ema_indicator()
    return df

import pandas as pd
import pytest

from backtester.portfolio import Portfolio


@pytest.fixture
def portfolio():
    return Portfolio(
        initial_capital=10_000.0,
        commission_pct=0.001,
        slippage_pct=0.0005,
        symbol="BTC/USDT",
    )


def ts(i: int = 0) -> pd.Timestamp:
    return pd.Timestamp("2023-01-01", tz="UTC") + pd.Timedelta(hours=i)


class TestExecuteBuy:
    def test_reduces_cash(self, portfolio):
        portfolio.execute_buy(ts(0), 1000.0, 0.95)
        assert portfolio.cash < 10_000.0

    def test_increases_position(self, portfolio):
        portfolio.execute_buy(ts(0), 1000.0, 0.95)
        assert portfolio.position > 0

    def test_no_double_buy(self, portfolio):
        portfolio.execute_buy(ts(0), 1000.0, 0.95)
        order2 = portfolio.execute_buy(ts(1), 1000.0, 0.95)
        assert order2 is None

    def test_fill_price_includes_slippage(self, portfolio):
        order = portfolio.execute_buy(ts(0), 1000.0, 0.95)
        assert order.fill_price > 1000.0


class TestExecuteSell:
    def test_increases_cash_after_buy(self, portfolio):
        portfolio.execute_buy(ts(0), 1000.0, 0.95)
        cash_after_buy = portfolio.cash
        portfolio.execute_sell(ts(1), 1100.0)
        assert portfolio.cash > cash_after_buy

    def test_zeroes_position(self, portfolio):
        portfolio.execute_buy(ts(0), 1000.0, 0.95)
        portfolio.execute_sell(ts(1), 1100.0)
        assert portfolio.position == 0.0

    def test_no_sell_when_flat(self, portfolio):
        order = portfolio.execute_sell(ts(0), 1000.0)
        assert order is None

    def test_creates_trade(self, portfolio):
        portfolio.execute_buy(ts(0), 1000.0, 0.95)
        portfolio.execute_sell(ts(1), 1100.0)
        assert len(portfolio.trades) == 1

    def test_fill_price_includes_slippage(self, portfolio):
        portfolio.execute_buy(ts(0), 1000.0, 0.95)
        order = portfolio.execute_sell(ts(1), 1000.0)
        assert order.fill_price < 1000.0


class TestMarkToMarket:
    def test_appends_entry(self, portfolio):
        portfolio.mark_to_market(ts(0), 1000.0)
        assert len(portfolio.equity_curve) == 1

    def test_equity_equals_cash_when_flat(self, portfolio):
        portfolio.mark_to_market(ts(0), 1000.0)
        assert portfolio.equity_curve[0]["equity"] == pytest.approx(10_000.0)

    def test_no_nan_in_equity_df(self, portfolio):
        for i in range(10):
            portfolio.mark_to_market(ts(i), 1000.0 + i * 10)
        df = portfolio.get_equity_df()
        assert not df.isnull().any().any()

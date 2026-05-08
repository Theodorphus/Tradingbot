from typing import Optional

import pandas as pd

from backtester.order import Order, OrderSide, OrderStatus, Trade


def _order_to_dict(order: Order) -> dict:
    return {
        "timestamp": order.timestamp.isoformat(),
        "symbol": order.symbol,
        "side": order.side.value,
        "quantity": order.quantity,
        "price": order.price,
        "status": order.status.value,
        "fill_price": order.fill_price,
        "commission": order.commission,
        "slippage": order.slippage,
        "order_id": order.order_id,
    }


def _order_from_dict(data: dict) -> Order:
    return Order(
        timestamp=pd.Timestamp(data["timestamp"]),
        symbol=data["symbol"],
        side=OrderSide(data["side"]),
        quantity=data["quantity"],
        price=data["price"],
        status=OrderStatus(data["status"]),
        fill_price=data["fill_price"],
        commission=data["commission"],
        slippage=data["slippage"],
        order_id=data["order_id"],
    )


class Portfolio:
    def __init__(
        self,
        initial_capital: float,
        commission_pct: float,
        slippage_pct: float,
        symbol: str = "",
    ):
        self.initial_capital = initial_capital
        self.commission_pct = commission_pct
        self.slippage_pct = slippage_pct
        self.symbol = symbol

        self.cash: float = initial_capital
        self.position: float = 0.0
        self.position_avg_price: float = 0.0
        self._last_price: float = 0.0

        self.equity_curve: list[dict] = []
        self.trades: list[Trade] = []
        self._open_entry: Optional[Order] = None

    def execute_buy(
        self, timestamp: pd.Timestamp, price: float, capital_fraction: float
    ) -> Optional[Order]:
        if self.position > 0:
            return None

        fill_price = price * (1 + self.slippage_pct)
        capital_to_use = self.cash * capital_fraction
        quantity = capital_to_use / fill_price
        commission = quantity * fill_price * self.commission_pct
        total_cost = quantity * fill_price + commission

        if total_cost > self.cash:
            quantity = (self.cash / (fill_price * (1 + self.commission_pct)))
            commission = quantity * fill_price * self.commission_pct
            total_cost = quantity * fill_price + commission

        self.cash -= total_cost
        self.position = quantity
        self.position_avg_price = fill_price

        order = Order(
            timestamp=timestamp,
            symbol=self.symbol,
            side=OrderSide.BUY,
            quantity=quantity,
            price=price,
            fill_price=fill_price,
            commission=commission,
            slippage=fill_price - price,
        )
        self._open_entry = order
        return order

    def execute_sell(
        self, timestamp: pd.Timestamp, price: float
    ) -> Optional[Order]:
        if self.position <= 0 or self._open_entry is None:
            return None

        fill_price = price * (1 - self.slippage_pct)
        quantity = self.position
        commission = quantity * fill_price * self.commission_pct
        proceeds = quantity * fill_price - commission

        self.cash += proceeds
        self.position = 0.0
        self.position_avg_price = 0.0

        order = Order(
            timestamp=timestamp,
            symbol=self.symbol,
            side=OrderSide.SELL,
            quantity=quantity,
            price=price,
            fill_price=fill_price,
            commission=commission,
            slippage=price - fill_price,
        )
        self.trades.append(Trade(entry_order=self._open_entry, exit_order=order))
        self._open_entry = None
        return order

    def mark_to_market(self, timestamp: pd.Timestamp, price: float) -> None:
        self._last_price = price
        position_value = self.position * price
        equity = self.cash + position_value
        self.equity_curve.append(
            {
                "timestamp": timestamp,
                "equity": equity,
                "cash": self.cash,
                "position_value": position_value,
            }
        )

    @property
    def equity(self) -> float:
        return self.cash + self.position * self._last_price

    def get_equity_df(self) -> pd.DataFrame:
        df = pd.DataFrame(self.equity_curve)
        if df.empty:
            return df
        df.set_index("timestamp", inplace=True)
        return df

    def to_dict(self) -> dict:
        return {
            "initial_capital": self.initial_capital,
            "commission_pct": self.commission_pct,
            "slippage_pct": self.slippage_pct,
            "symbol": self.symbol,
            "cash": self.cash,
            "position": self.position,
            "position_avg_price": self.position_avg_price,
            "_last_price": self._last_price,
            "equity_curve": [
                {
                    "timestamp": e["timestamp"].isoformat(),
                    "equity": e["equity"],
                    "cash": e["cash"],
                    "position_value": e["position_value"],
                }
                for e in self.equity_curve[-10_000:]
            ],
            "trades": [
                {
                    "entry": _order_to_dict(t.entry_order),
                    "exit": _order_to_dict(t.exit_order),
                }
                for t in self.trades
            ],
            "_open_entry": _order_to_dict(self._open_entry) if self._open_entry else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Portfolio":
        p = cls(
            initial_capital=data["initial_capital"],
            commission_pct=data["commission_pct"],
            slippage_pct=data["slippage_pct"],
            symbol=data["symbol"],
        )
        p.cash = data["cash"]
        p.position = data["position"]
        p.position_avg_price = data["position_avg_price"]
        p._last_price = data["_last_price"]
        p.equity_curve = [
            {
                "timestamp": pd.Timestamp(e["timestamp"]),
                "equity": e["equity"],
                "cash": e["cash"],
                "position_value": e["position_value"],
            }
            for e in data["equity_curve"]
        ]
        p.trades = [
            Trade(_order_from_dict(t["entry"]), _order_from_dict(t["exit"]))
            for t in data["trades"]
        ]
        p._open_entry = _order_from_dict(data["_open_entry"]) if data["_open_entry"] else None
        return p

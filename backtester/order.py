import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

import pandas as pd


class OrderSide(Enum):
    BUY = "buy"
    SELL = "sell"


class OrderStatus(Enum):
    PENDING = "pending"
    FILLED = "filled"
    CANCELLED = "cancelled"


@dataclass
class Order:
    timestamp: pd.Timestamp
    symbol: str
    side: OrderSide
    quantity: float
    price: float
    status: OrderStatus = OrderStatus.FILLED
    fill_price: Optional[float] = None
    commission: float = 0.0
    slippage: float = 0.0
    order_id: str = field(default_factory=lambda: str(uuid.uuid4()))


@dataclass
class Trade:
    entry_order: Order
    exit_order: Order

    @property
    def pnl(self) -> float:
        entry_cost = self.entry_order.quantity * self.entry_order.fill_price + self.entry_order.commission
        exit_proceeds = self.exit_order.quantity * self.exit_order.fill_price - self.exit_order.commission
        return exit_proceeds - entry_cost

    @property
    def pnl_pct(self) -> float:
        cost = self.entry_order.quantity * self.entry_order.fill_price + self.entry_order.commission
        return self.pnl / cost if cost != 0 else 0.0

    @property
    def duration(self) -> pd.Timedelta:
        return self.exit_order.timestamp - self.entry_order.timestamp

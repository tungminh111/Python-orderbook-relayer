from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Optional


class Side(Enum):
    BID = "B"
    ASK = "S"


class MessageType(Enum):
    ADD = "A"
    CANCEL = "X"
    MODIFY = "M"
    EXECUTE = "E"
    HIDDEN_TRADE = "T"


@dataclass(slots=True)
class Message:
    seq: int
    ts_ns: int
    msg_type: MessageType
    order_id: int
    side: Optional[Side]
    price: Decimal
    qty: int


@dataclass(slots=True)
class BBO:
    bid_price: Optional[Decimal]
    bid_qty: Optional[int]
    ask_price: Optional[Decimal]
    ask_qty: Optional[int]


@dataclass(slots=True)
class OrderHandleResult:
    seq: int
    ts_ns: int
    bbo: Optional[BBO]  # None if BBO unchanged
    trade_qty: int  # 0 if no trade
    trade_price: Optional[Decimal]  # None if no trade
    rejected: Optional[str] = None  # rejection reason code, None if applied


@dataclass(slots=True)
class PriceLevel:
    price: str  # formatted with 2 decimal places
    total_qty: int
    order_count: int


@dataclass(slots=True)
class Snapshot:
    seq: int
    bids: list[PriceLevel]
    asks: list[PriceLevel]
    best_bid_queue: list[int]
    best_ask_queue: list[int]


@dataclass
class Stats:
    messages_processed: int = 0
    messages_not_applied: dict[str, int] = field(default_factory=dict)
    total_executed_volume: int = 0
    vwap_numerator: Decimal = Decimal(0)  # sum(price * qty)
    total_trade_qty: int = 0  # for VWAP denominator
    live_orders: int = 0
    wall_clock_seconds: float = 0.0

    @property
    def vwap(self) -> Optional[str]:
        if self.total_trade_qty == 0:
            return None
        return f"{self.vwap_numerator / self.total_trade_qty:.4f}"

    @property
    def throughput(self) -> float:
        if self.wall_clock_seconds == 0:
            return 0.0
        return self.messages_processed / self.wall_clock_seconds

from __future__ import annotations

from decimal import Decimal
from typing import Optional

from sortedcontainers import SortedDict

from models import BBO, Message, MessageType, OrderHandleResult, PriceLevel, Side, Snapshot
from price_level import OrderNode, PriceLevelList
from profiler import Profiler, ProfiledDict, ProfiledSortedDict


class OrderBookCore:
    def __init__(self, profiler: Profiler | None = None):
        self._profiler = profiler
        if profiler:
            self._bids = ProfiledSortedDict(profiler, "book.bids_tree")
            self._asks = ProfiledSortedDict(profiler, "book.asks_tree")
            self._orders = ProfiledDict(profiler, "book.orders_map")
        else:
            self._bids: SortedDict[Decimal, PriceLevelList] = SortedDict()
            self._asks: SortedDict[Decimal, PriceLevelList] = SortedDict()
            self._orders: dict[int, tuple[OrderNode, PriceLevelList, Side]] = {}

    @property
    def live_order_count(self) -> int:
        return len(self._orders)

    def handle_order(self, msg: Message) -> OrderHandleResult:
        old_bbo = self._compute_bbo()

        trade_qty = 0
        trade_price = None
        rejected = None

        if msg.msg_type == MessageType.HIDDEN_TRADE:
            trade_qty = msg.qty
            trade_price = msg.price
        elif msg.msg_type == MessageType.ADD:
            rejected = self._handle_add(msg)
        elif msg.msg_type == MessageType.CANCEL:
            rejected = self._handle_cancel(msg)
        elif msg.msg_type == MessageType.MODIFY:
            rejected = self._handle_modify(msg)
        elif msg.msg_type == MessageType.EXECUTE:
            rejected = self._handle_execute(msg)
            if rejected is None:
                trade_qty = msg.qty
                trade_price = msg.price

        new_bbo = self._compute_bbo()
        bbo_changed = (rejected is None) and (new_bbo != old_bbo)

        return OrderHandleResult(
            seq=msg.seq,
            ts_ns=msg.ts_ns,
            bbo=new_bbo if bbo_changed else None,
            trade_qty=trade_qty,
            trade_price=trade_price,
            rejected=rejected,
        )

    def get_snapshot(self, depth: int = 5) -> Snapshot:
        bids = []
        for neg_price in self._bids.islice(0, depth):
            level = self._bids[neg_price]
            bids.append(PriceLevel(
                price=f"{level.price:.2f}",
                total_qty=level.total_qty,
                order_count=level.order_count,
            ))

        asks = []
        for price in self._asks.islice(0, depth):
            level = self._asks[price]
            asks.append(PriceLevel(
                price=f"{level.price:.2f}",
                total_qty=level.total_qty,
                order_count=level.order_count,
            ))

        best_bid_queue = []
        if self._bids:
            first_key = self._bids.keys()[0]
            best_bid_queue = self._bids[first_key].order_ids()

        best_ask_queue = []
        if self._asks:
            first_key = self._asks.keys()[0]
            best_ask_queue = self._asks[first_key].order_ids()

        return Snapshot(
            seq=0,
            bids=bids,
            asks=asks,
            best_bid_queue=best_bid_queue,
            best_ask_queue=best_ask_queue,
        )

    # -- Private handlers (return rejection reason or None) --

    def _handle_add(self, msg: Message) -> Optional[str]:
        if msg.order_id in self._orders:
            return "duplicate_order"
        tree = self._get_tree(msg.side)
        key = self._price_key(msg.side, msg.price)
        if key not in tree:
            tree[key] = PriceLevelList(msg.price, self._make_remove_cb())
        level = tree[key]
        node = level.append(msg.order_id, msg.qty)
        self._orders[msg.order_id] = (node, level, msg.side)
        return None

    def _handle_cancel(self, msg: Message) -> Optional[str]:
        if msg.order_id not in self._orders:
            return "unknown_order"
        node, level, side = self._orders[msg.order_id]
        rejection = self._validate_resting(level, side, msg)
        if rejection:
            return rejection
        if msg.qty > node.qty:
            return "qty_exceeded"
        level.reduce_qty(node, msg.qty)
        self._cleanup_level(side, level)
        return None

    def _handle_modify(self, msg: Message) -> Optional[str]:
        if msg.order_id not in self._orders:
            return "unknown_order"
        node, level, side = self._orders[msg.order_id]

        same_price = level.price == msg.price
        qty_reduced_or_equal = msg.qty <= node.qty

        if same_price and qty_reduced_or_equal:
            level.update_qty(node, msg.qty)
        else:
            level.remove(node)
            self._cleanup_level(side, level)
            # Re-add at back of (possibly new) price level
            tree = self._get_tree(msg.side)
            key = self._price_key(msg.side, msg.price)
            if key not in tree:
                tree[key] = PriceLevelList(msg.price, self._make_remove_cb())
            new_level = tree[key]
            new_node = new_level.append(msg.order_id, msg.qty)
            self._orders[msg.order_id] = (new_node, new_level, side)
        return None

    def _handle_execute(self, msg: Message) -> Optional[str]:
        if msg.order_id not in self._orders:
            return "unknown_order"
        node, level, side = self._orders[msg.order_id]
        rejection = self._validate_resting(level, side, msg)
        if rejection:
            return rejection
        if msg.qty > node.qty:
            return "qty_exceeded"
        level.reduce_qty(node, msg.qty)
        self._cleanup_level(side, level)
        return None

    # -- Helpers --

    @staticmethod
    def _validate_resting(
        level: PriceLevelList, side: Side, msg: Message,
    ) -> Optional[str]:
        """Check that message side/price match the resting order."""
        if msg.side != side or msg.price != level.price:
            return "field_mismatch"
        return None

    def _compute_bbo(self) -> BBO:
        bid_price = bid_qty = None
        if self._bids:
            first_key = self._bids.keys()[0]
            level = self._bids[first_key]
            bid_price = level.price
            bid_qty = level.total_qty

        ask_price = ask_qty = None
        if self._asks:
            first_key = self._asks.keys()[0]
            level = self._asks[first_key]
            ask_price = level.price
            ask_qty = level.total_qty

        return BBO(
            bid_price=bid_price,
            bid_qty=bid_qty,
            ask_price=ask_price,
            ask_qty=ask_qty,
        )

    def _get_tree(self, side: Side):
        return self._bids if side == Side.BID else self._asks

    @staticmethod
    def _price_key(side: Side, price: Decimal) -> Decimal:
        return -price if side == Side.BID else price

    def _cleanup_level(self, side: Side, level: PriceLevelList) -> None:
        if level.is_empty:
            tree = self._get_tree(side)
            key = self._price_key(side, level.price)
            if key in tree:
                del tree[key]

    def _make_remove_cb(self):
        def remove_id(order_id: int):
            self._orders.pop(order_id, None)
        return remove_id

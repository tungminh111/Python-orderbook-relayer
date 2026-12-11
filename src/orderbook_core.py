from decimal import Decimal

from sortedcontainers import SortedDict

from models import BBO, Message, MessageType, OrderHandleResult, PriceLevel, Side, Snapshot
from price_level import OrderNode, PriceLevelList


class OrderBookCore:
    def __init__(self):
        # Bids: negated keys so largest price is first in SortedDict iteration
        self._bids: SortedDict[Decimal, PriceLevelList] = SortedDict()
        # Asks: natural order, smallest price first
        self._asks: SortedDict[Decimal, PriceLevelList] = SortedDict()
        # order_id -> (OrderNode, PriceLevelList)
        self._orders: dict[int, tuple[OrderNode, PriceLevelList]] = {}
        # Current BBO for change detection
        self._best_bid: BBO | None = None

    @property
    def live_order_count(self) -> int:
        return len(self._orders)

    def handle_order(self, msg: Message) -> OrderHandleResult:
        old_bbo = self._compute_bbo()

        trade_qty = 0
        trade_price = None

        if msg.msg_type == MessageType.HIDDEN_TRADE:
            trade_qty = msg.qty
            trade_price = msg.price
        elif msg.msg_type == MessageType.ADD:
            self._handle_add(msg)
        elif msg.msg_type == MessageType.CANCEL:
            self._handle_cancel(msg)
        elif msg.msg_type == MessageType.MODIFY:
            self._handle_modify(msg)
        elif msg.msg_type == MessageType.EXECUTE:
            trade_qty, trade_price = self._handle_execute(msg)

        new_bbo = self._compute_bbo()
        bbo_changed = new_bbo != old_bbo

        return OrderHandleResult(
            seq=msg.seq,
            ts_ns=msg.ts_ns,
            bbo=new_bbo if bbo_changed else None,
            trade_qty=trade_qty,
            trade_price=trade_price,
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

    # -- Private handlers --

    def _handle_add(self, msg: Message) -> None:
        tree = self._get_tree(msg.side)
        key = self._price_key(msg.side, msg.price)
        if key not in tree:
            tree[key] = PriceLevelList(msg.price, self._make_remove_cb())
        level = tree[key]
        node = level.append(msg.order_id, msg.qty)
        self._orders[msg.order_id] = (node, level)

    def _handle_cancel(self, msg: Message) -> None:
        if msg.order_id not in self._orders:
            return
        node, level = self._orders[msg.order_id]
        level.reduce_qty(node, msg.qty)
        self._cleanup_level(msg.side, level)

    def _handle_modify(self, msg: Message) -> None:
        if msg.order_id not in self._orders:
            return
        node, level = self._orders[msg.order_id]

        same_price = level.price == msg.price
        qty_reduced_or_equal = msg.qty <= node.qty

        if same_price and qty_reduced_or_equal:
            # Keep queue position, just update qty
            level.update_qty(node, msg.qty)
        else:
            # Lose priority: remove from old level, add to new level
            old_side = self._side_of_level(level)
            level.remove(node)
            self._cleanup_level(old_side, level)
            # Re-add at back of (possibly new) price level
            tree = self._get_tree(msg.side)
            key = self._price_key(msg.side, msg.price)
            if key not in tree:
                tree[key] = PriceLevelList(msg.price, self._make_remove_cb())
            new_level = tree[key]
            new_node = new_level.append(msg.order_id, msg.qty)
            self._orders[msg.order_id] = (new_node, new_level)

    def _handle_execute(self, msg: Message) -> tuple[int, Decimal]:
        if msg.order_id not in self._orders:
            return msg.qty, msg.price
        node, level = self._orders[msg.order_id]
        level.reduce_qty(node, msg.qty)
        self._cleanup_level(msg.side, level)
        return msg.qty, msg.price

    # -- Helpers --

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

    def _get_tree(self, side: Side) -> SortedDict:
        return self._bids if side == Side.BID else self._asks

    @staticmethod
    def _price_key(side: Side, price: Decimal) -> Decimal:
        # Negate bids so SortedDict's ascending order gives best bid first
        return -price if side == Side.BID else price

    def _side_of_level(self, level: PriceLevelList) -> Side:
        neg_key = -level.price
        if neg_key in self._bids and self._bids[neg_key] is level:
            return Side.BID
        return Side.ASK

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

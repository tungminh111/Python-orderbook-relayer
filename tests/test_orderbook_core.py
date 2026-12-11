from decimal import Decimal

from models import BBO, Message, MessageType, Side
from orderbook_core import OrderBookCore

SEQ = 0


def _seq():
    global SEQ
    SEQ += 1
    return SEQ


def msg(msg_type, order_id=0, side=Side.BID, price="100.00", qty=100):
    s = _seq()
    return Message(
        seq=s,
        ts_ns=s * 1000,
        msg_type=msg_type,
        order_id=order_id,
        side=side,
        price=Decimal(price),
        qty=qty,
    )


def setup_function():
    global SEQ
    SEQ = 0


# ── 3a. Add ──

# 3.1
def test_add_first_bid():
    book = OrderBookCore()
    # noise: an ask on the other side
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.ASK, price="105.00", qty=10))
    r = book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    snap = book.get_snapshot()
    assert len(snap.bids) == 1
    assert snap.bids[0].total_qty == 100
    assert snap.best_bid_queue == [1]
    assert r.bbo is not None
    assert r.bbo.bid_price == Decimal("100.00")


# 3.2
def test_add_first_ask():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.BID, price="90.00", qty=50))
    r = book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.ASK, price="100.02", qty=50))
    snap = book.get_snapshot()
    assert len(snap.asks) == 1
    assert snap.asks[0].total_qty == 50
    assert snap.best_ask_queue == [1]
    assert r.bbo is not None
    assert r.bbo.ask_price == Decimal("100.02")


# 3.3
def test_add_same_price_groups():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.ASK, price="110.00", qty=5))
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    book.handle_order(msg(MessageType.ADD, order_id=2, side=Side.BID, price="100.00", qty=200))
    snap = book.get_snapshot()
    assert len(snap.bids) == 1
    assert snap.bids[0].total_qty == 300
    assert snap.bids[0].order_count == 2
    assert snap.best_bid_queue == [1, 2]


# 3.4
def test_add_different_prices_sorted():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.ASK, price="200.00", qty=1))
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    book.handle_order(msg(MessageType.ADD, order_id=2, side=Side.BID, price="99.00", qty=200))
    snap = book.get_snapshot()
    assert len(snap.bids) == 2
    assert snap.bids[0].price == "100.00"
    assert snap.bids[1].price == "99.00"
    assert snap.best_bid_queue == [1]


# 3.5
def test_add_duplicate_order_id():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    r = book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=50))
    assert r.rejected == "duplicate_order"
    snap = book.get_snapshot()
    assert snap.bids[0].total_qty == 100  # unchanged


# 3.6
def test_add_updates_bbo():
    book = OrderBookCore()
    r = book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    assert r.bbo is not None
    assert r.bbo.bid_price == Decimal("100.00")
    assert r.bbo.bid_qty == 100


# ── 3b. Cancel ──

# 3.7
def test_cancel_partial():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.ASK, price="110.00", qty=30))
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    r = book.handle_order(msg(MessageType.CANCEL, order_id=1, side=Side.BID, price="100.00", qty=40))
    assert r.rejected is None
    snap = book.get_snapshot()
    assert snap.bids[0].total_qty == 60
    assert snap.best_bid_queue == [1]


# 3.8
def test_cancel_full_removes():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.ASK, price="110.00", qty=15))
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    book.handle_order(msg(MessageType.CANCEL, order_id=1, side=Side.BID, price="100.00", qty=100))
    assert book.live_order_count == 1  # only noise order left


# 3.9
def test_cancel_unknown_order():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.BID, price="95.00", qty=50))
    r = book.handle_order(msg(MessageType.CANCEL, order_id=999, side=Side.BID, price="100.00", qty=10))
    assert r.rejected == "unknown_order"


# 3.10
def test_cancel_qty_exceeded():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=50))
    r = book.handle_order(msg(MessageType.CANCEL, order_id=1, side=Side.BID, price="100.00", qty=100))
    assert r.rejected == "qty_exceeded"
    snap = book.get_snapshot()
    assert snap.bids[0].total_qty == 50  # unchanged


# 3.11
def test_cancel_price_mismatch():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    book.handle_order(msg(MessageType.ADD, order_id=902, side=Side.ASK, price="105.00", qty=20))
    r = book.handle_order(msg(MessageType.CANCEL, order_id=1, side=Side.BID, price="99.00", qty=50))
    assert r.rejected == "field_mismatch"


# 3.12
def test_cancel_side_mismatch():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    r = book.handle_order(msg(MessageType.CANCEL, order_id=1, side=Side.ASK, price="100.00", qty=50))
    assert r.rejected == "field_mismatch"


# 3.13
def test_cancel_removes_empty_level():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    book.handle_order(msg(MessageType.CANCEL, order_id=1, side=Side.BID, price="100.00", qty=100))
    snap = book.get_snapshot()
    assert snap.bids == []
    assert snap.best_bid_queue == []


# ── 3c. Modify ──

# 3.14
def test_modify_reduce_qty_keeps_position():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.ASK, price="110.00", qty=10))
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    book.handle_order(msg(MessageType.ADD, order_id=2, side=Side.BID, price="100.00", qty=200))
    book.handle_order(msg(MessageType.MODIFY, order_id=1, side=Side.BID, price="100.00", qty=50))
    snap = book.get_snapshot()
    assert snap.best_bid_queue == [1, 2]
    assert snap.bids[0].total_qty == 250  # 50 + 200


# 3.15
def test_modify_same_qty_keeps_position():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    book.handle_order(msg(MessageType.ADD, order_id=2, side=Side.BID, price="100.00", qty=200))
    book.handle_order(msg(MessageType.ADD, order_id=903, side=Side.ASK, price="105.00", qty=25))
    book.handle_order(msg(MessageType.MODIFY, order_id=1, side=Side.BID, price="100.00", qty=100))
    snap = book.get_snapshot()
    assert snap.best_bid_queue == [1, 2]


# 3.16
def test_modify_increase_qty_loses_position():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    book.handle_order(msg(MessageType.ADD, order_id=2, side=Side.BID, price="100.00", qty=200))
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.ASK, price="110.00", qty=5))
    book.handle_order(msg(MessageType.MODIFY, order_id=1, side=Side.BID, price="100.00", qty=150))
    snap = book.get_snapshot()
    assert snap.best_bid_queue == [2, 1]
    assert snap.bids[0].total_qty == 350  # 200 + 150


# 3.17
def test_modify_new_price_loses_position():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    book.handle_order(msg(MessageType.ADD, order_id=2, side=Side.BID, price="100.00", qty=200))
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.ASK, price="115.00", qty=40))
    book.handle_order(msg(MessageType.MODIFY, order_id=1, side=Side.BID, price="99.00", qty=100))
    snap = book.get_snapshot()
    assert snap.bids[0].price == "100.00"
    assert snap.best_bid_queue == [2]  # only id=2 at 100
    assert snap.bids[1].price == "99.00"


# 3.18
def test_modify_to_new_price_creates_level():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.ASK, price="120.00", qty=10))
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    book.handle_order(msg(MessageType.MODIFY, order_id=1, side=Side.BID, price="99.00", qty=100))
    snap = book.get_snapshot()
    assert len(snap.bids) == 1
    assert snap.bids[0].price == "99.00"
    assert snap.best_bid_queue == [1]


# 3.19
def test_modify_unknown_order():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.BID, price="95.00", qty=70))
    r = book.handle_order(msg(MessageType.MODIFY, order_id=999, side=Side.BID, price="100.00", qty=100))
    assert r.rejected == "unknown_order"


# ── 3d. Execute ──

# 3.20
def test_execute_partial():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.ASK, price="110.00", qty=20))
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    r = book.handle_order(msg(MessageType.EXECUTE, order_id=1, side=Side.BID, price="100.00", qty=40))
    assert r.rejected is None
    assert r.trade_qty == 40
    assert r.trade_price == Decimal("100.00")
    snap = book.get_snapshot()
    assert snap.bids[0].total_qty == 60


# 3.21
def test_execute_full_removes():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.ASK, price="110.00", qty=35))
    book.handle_order(msg(MessageType.EXECUTE, order_id=1, side=Side.BID, price="100.00", qty=100))
    snap = book.get_snapshot()
    assert snap.bids == []
    assert book.live_order_count == 1  # only noise


# 3.22
def test_execute_unknown_order():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.BID, price="90.00", qty=10))
    r = book.handle_order(msg(MessageType.EXECUTE, order_id=999, side=Side.BID, price="100.00", qty=50))
    assert r.rejected == "unknown_order"
    assert r.trade_qty == 0


# 3.23
def test_execute_qty_exceeded():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=50))
    book.handle_order(msg(MessageType.ADD, order_id=902, side=Side.ASK, price="105.00", qty=60))
    r = book.handle_order(msg(MessageType.EXECUTE, order_id=1, side=Side.BID, price="100.00", qty=100))
    assert r.rejected == "qty_exceeded"
    snap = book.get_snapshot()
    assert snap.bids[0].total_qty == 50  # unchanged


# 3.24
def test_execute_price_mismatch():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.ASK, price="110.00", qty=15))
    r = book.handle_order(msg(MessageType.EXECUTE, order_id=1, side=Side.BID, price="99.00", qty=50))
    assert r.rejected == "field_mismatch"


# ── 3e. Hidden trade ──

# 3.25
def test_hidden_trade_passes_through():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.BID, price="99.00", qty=100))
    book.handle_order(msg(MessageType.ADD, order_id=902, side=Side.ASK, price="101.00", qty=100))
    snap_before = book.get_snapshot()
    r = book.handle_order(
        msg(MessageType.HIDDEN_TRADE, order_id=0, side=None, price="100.01", qty=30)
    )
    snap_after = book.get_snapshot()
    assert r.trade_qty == 30
    assert r.trade_price == Decimal("100.01")
    assert r.bbo is None
    assert snap_before.bids == snap_after.bids
    assert snap_before.asks == snap_after.asks


# ── 3f. BBO change detection ──

# 3.26
def test_add_at_non_best_no_bbo_change():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.ASK, price="110.00", qty=10))
    r = book.handle_order(msg(MessageType.ADD, order_id=2, side=Side.BID, price="99.00", qty=200))
    assert r.bbo is None


# 3.27
def test_add_at_best_triggers_bbo():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    r = book.handle_order(msg(MessageType.ADD, order_id=2, side=Side.BID, price="101.00", qty=50))
    assert r.bbo is not None
    assert r.bbo.bid_price == Decimal("101.00")


# 3.28
def test_cancel_at_best_triggers_bbo():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.ASK, price="110.00", qty=25))
    r = book.handle_order(msg(MessageType.CANCEL, order_id=1, side=Side.BID, price="100.00", qty=100))
    assert r.bbo is not None
    assert r.bbo.bid_price is None  # no more bids


# 3.29
def test_execute_at_non_best_no_bbo():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="100.00", qty=100))
    book.handle_order(msg(MessageType.ADD, order_id=2, side=Side.BID, price="99.00", qty=200))
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.ASK, price="110.00", qty=5))
    r = book.handle_order(msg(MessageType.EXECUTE, order_id=2, side=Side.BID, price="99.00", qty=50))
    assert r.bbo is None


# 3.30
def test_rejected_order_no_bbo():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.BID, price="99.00", qty=10))
    r = book.handle_order(msg(MessageType.CANCEL, order_id=999, side=Side.BID, price="100.00", qty=10))
    assert r.rejected == "unknown_order"
    assert r.bbo is None


# ── 3g. Snapshot ──

# 3.31
def test_empty_book_snapshot():
    book = OrderBookCore()
    snap = book.get_snapshot()
    assert snap.bids == []
    assert snap.asks == []
    assert snap.best_bid_queue == []
    assert snap.best_ask_queue == []


# 3.32
def test_depth_limits_levels():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.ASK, price="200.00", qty=1))
    for i, px in enumerate([98, 100, 97, 99, 96, 95]):
        book.handle_order(msg(MessageType.ADD, order_id=i + 1, side=Side.BID, price=f"{px}.00", qty=10))
    snap = book.get_snapshot(depth=3)
    assert len(snap.bids) == 3
    assert snap.bids[0].price == "100.00"
    assert snap.bids[1].price == "99.00"
    assert snap.bids[2].price == "98.00"


# 3.33
def test_bid_ordering_best_first():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.ASK, price="200.00", qty=1))
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.BID, price="98.00", qty=10))
    book.handle_order(msg(MessageType.ADD, order_id=2, side=Side.BID, price="100.00", qty=20))
    book.handle_order(msg(MessageType.ADD, order_id=3, side=Side.BID, price="99.00", qty=30))
    snap = book.get_snapshot()
    prices = [l.price for l in snap.bids]
    assert prices == ["100.00", "99.00", "98.00"]


# 3.34
def test_ask_ordering_best_first():
    book = OrderBookCore()
    book.handle_order(msg(MessageType.ADD, order_id=901, side=Side.BID, price="50.00", qty=1))
    book.handle_order(msg(MessageType.ADD, order_id=1, side=Side.ASK, price="102.00", qty=10))
    book.handle_order(msg(MessageType.ADD, order_id=2, side=Side.ASK, price="100.00", qty=20))
    book.handle_order(msg(MessageType.ADD, order_id=3, side=Side.ASK, price="101.00", qty=30))
    snap = book.get_snapshot()
    prices = [l.price for l in snap.asks]
    assert prices == ["100.00", "101.00", "102.00"]

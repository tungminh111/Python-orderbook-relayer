from decimal import Decimal

from models import OrderHandleResult
from stats_summary import StatsSummary


def _result(trade_qty=0, trade_price=None, rejected=None):
    return OrderHandleResult(
        seq=1, ts_ns=1000, bbo=None,
        trade_qty=trade_qty,
        trade_price=Decimal(trade_price) if trade_price else None,
        rejected=rejected,
    )


# 4.1
def test_counts_all_messages():
    ss = StatsSummary()
    ss.digest(_result(trade_qty=50, trade_price="100.00"))   # trade
    ss.digest(_result())                                      # no-trade add
    ss.digest(_result(rejected="unknown_order"))              # rejected
    assert ss.get_stats().messages_processed == 3


# 4.2
def test_tracks_rejections_by_reason():
    ss = StatsSummary()
    ss.digest(_result())  # noise: a valid non-trade message
    ss.digest(_result(rejected="unknown_order"))
    ss.digest(_result(rejected="unknown_order"))
    ss.digest(_result(rejected="qty_exceeded"))
    stats = ss.get_stats()
    assert stats.messages_not_applied == {"unknown_order": 2, "qty_exceeded": 1}


# 4.3
def test_trade_volume_accumulates():
    ss = StatsSummary()
    ss.digest(_result())  # noise: no trade
    ss.digest(_result(trade_qty=100, trade_price="100.00"))
    ss.digest(_result(trade_qty=30, trade_price="100.01"))
    assert ss.get_stats().total_executed_volume == 130


# 4.4
def test_vwap_calculation():
    ss = StatsSummary()
    ss.digest(_result())  # noise
    ss.digest(_result(trade_qty=100, trade_price="100.00"))
    ss.digest(_result(trade_qty=100, trade_price="200.00"))
    assert ss.get_stats().vwap == "150.0000"


# 4.5
def test_vwap_with_no_trades():
    ss = StatsSummary()
    ss.digest(_result())
    ss.digest(_result())
    assert ss.get_stats().vwap is None


# 4.6
def test_rejected_result_skips_trade():
    ss = StatsSummary()
    ss.digest(_result())  # noise
    ss.digest(_result(trade_qty=100, trade_price="100.00", rejected="unknown_order"))
    stats = ss.get_stats()
    assert stats.total_executed_volume == 0
    assert stats.total_trade_qty == 0

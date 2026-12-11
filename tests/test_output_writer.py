import csv
import json
import os
import tempfile
from decimal import Decimal

from models import BBO, PriceLevel, Snapshot, Stats
from output_writer import OutputWriter


def _make_writer():
    d = tempfile.mkdtemp()
    bbo = os.path.join(d, "bbo.csv")
    summary = os.path.join(d, "summary.json")
    snapshot = os.path.join(d, "snap.jsonl")
    final = os.path.join(d, "final.json")
    return OutputWriter(bbo, summary, snapshot, final), bbo, summary, snapshot, final


# 5.1
def test_bbo_csv_header():
    w, bbo_path, _, _, _ = _make_writer()
    with w:
        pass
    with open(bbo_path) as f:
        header = f.readline().strip()
    assert header == "seq,ts_ns,bid_price,bid_qty,ask_price,ask_qty"


# 5.2
def test_bbo_row_formatting():
    w, bbo_path, _, _, _ = _make_writer()
    with w:
        w.write_bbo(1, 1000, BBO(
            bid_price=Decimal("100.00"), bid_qty=200,
            ask_price=Decimal("100.05"), ask_qty=50,
        ))
    with open(bbo_path) as f:
        reader = csv.DictReader(f)
        row = next(reader)
    assert row["seq"] == "1"
    assert row["bid_price"] == "100.00"
    assert row["bid_qty"] == "200"
    assert row["ask_price"] == "100.05"
    assert row["ask_qty"] == "50"


# 5.3
def test_bbo_empty_side():
    w, bbo_path, _, _, _ = _make_writer()
    with w:
        w.write_bbo(1, 1000, BBO(
            bid_price=None, bid_qty=None,
            ask_price=Decimal("100.05"), ask_qty=50,
        ))
    with open(bbo_path) as f:
        reader = csv.DictReader(f)
        row = next(reader)
    assert row["bid_price"] == ""
    assert row["bid_qty"] == ""
    assert row["ask_price"] == "100.05"


# 5.4
def test_snapshot_jsonl_format():
    w, _, _, snap_path, _ = _make_writer()
    snap1 = Snapshot(seq=10, bids=[PriceLevel("100.00", 300, 2)], asks=[], best_bid_queue=[1, 2], best_ask_queue=[])
    snap2 = Snapshot(seq=20, bids=[], asks=[PriceLevel("101.00", 50, 1)], best_bid_queue=[], best_ask_queue=[3])
    with w:
        w.write_snapshot(snap1)
        w.write_snapshot(snap2)
    with open(snap_path) as f:
        lines = f.readlines()
    assert len(lines) == 2
    d1 = json.loads(lines[0])
    d2 = json.loads(lines[1])
    assert d1["seq"] == 10
    assert d1["bids"] == [["100.00", 300, 2]]
    assert d2["seq"] == 20
    assert d2["best_ask_queue"] == [3]


# 5.5
def test_summary_json_format():
    w, _, summary_path, _, _ = _make_writer()
    stats = Stats(
        messages_processed=100,
        messages_not_applied={"unknown_order": 2},
        total_executed_volume=500,
        vwap_numerator=Decimal("50000"),
        total_trade_qty=500,
        live_orders=10,
        wall_clock_seconds=1.5,
    )
    with w:
        w.write_summary(stats)
    with open(summary_path) as f:
        data = json.load(f)
    assert data["messages_processed"] == 100
    assert data["messages_not_applied"] == {"unknown_order": 2}
    assert data["total_executed_volume"] == 500
    assert data["vwap"] == "100.0000"
    assert data["live_orders"] == 10
    assert data["wall_clock_seconds"] == 1.5
    assert "throughput_msg_per_sec" in data

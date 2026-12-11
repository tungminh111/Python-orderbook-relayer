import csv
import json
import os
import tempfile
from pathlib import Path

import pytest

from input_reader import ParseError
from orchestrator import Orchestrator

HEADER = "seq,ts_ns,type,order_id,side,price,qty"
SAMPLE_SMALL = str(
    Path(__file__).resolve().parent.parent / "statement" / "orderbook-takehome" / "data" / "sample_small.csv"
)


def _write_csv(lines: list[str]) -> str:
    fd, path = tempfile.mkstemp(suffix=".csv")
    with os.fdopen(fd, "w") as f:
        f.write(HEADER + "\n")
        for line in lines:
            f.write(line + "\n")
    return path


def _out_paths():
    d = tempfile.mkdtemp()
    return (
        os.path.join(d, "bbo.csv"),
        os.path.join(d, "summary.json"),
        os.path.join(d, "snap.jsonl"),
        os.path.join(d, "final.json"),
    )


# 6.1
def test_sample_small_golden():
    bbo, summary, snap, final = _out_paths()
    orch = Orchestrator(SAMPLE_SMALL, bbo, summary, snap, final)
    orch.run()

    with open(final) as f:
        data = json.load(f)
    assert data["seq"] == 20
    assert data["bids"] == [["100.00", 560, 3], ["99.99", 20, 1]]
    assert data["asks"] == [["100.03", 400, 1]]
    assert data["best_bid_queue"] == [103, 101, 104]
    assert data["best_ask_queue"] == [203]

    with open(summary) as f:
        s = json.load(f)
    assert s["messages_processed"] == 20
    assert s["total_executed_volume"] == 390
    assert s["vwap"] == "100.0038"
    assert s["live_orders"] == 5
    assert s["messages_not_applied"] == {}


# 6.2
def test_snapshot_at_seq_ids():
    bbo, summary, snap, final = _out_paths()
    orch = Orchestrator(SAMPLE_SMALL, bbo, summary, snap, final, snapshot_seqs={10, 15})
    orch.run()

    with open(snap) as f:
        lines = f.readlines()
    assert len(lines) == 2  # seq 10, 15 (final is now separate)
    seqs = [json.loads(l)["seq"] for l in lines]
    assert seqs == [10, 15]

    with open(final) as f:
        data = json.load(f)
    assert data["seq"] == 20


# 6.3
def test_parse_error_crashes():
    path = _write_csv([
        "1,1000,A,101,B,100.00,100",
        "2,2000,Z,102,B,100.00,50",  # bad type
    ])
    bbo, summary, snap, final = _out_paths()
    orch = Orchestrator(path, bbo, summary, snap, final)
    with pytest.raises(ParseError):
        orch.run()


# 6.4
def test_rejection_counted():
    path = _write_csv([
        "1,1000,A,101,B,100.00,100",
        "2,2000,A,102,S,101.00,50",
        "3,3000,X,999,B,100.00,10",   # unknown order
        "4,4000,A,103,B,99.00,200",
    ])
    bbo, summary, snap, final = _out_paths()
    orch = Orchestrator(path, bbo, summary, snap, final)
    orch.run()

    with open(summary) as f:
        s = json.load(f)
    assert s["messages_processed"] == 4
    assert s["messages_not_applied"] == {"unknown_order": 1}


# 6.5
def test_empty_input():
    path = _write_csv([])
    bbo, summary, snap, final = _out_paths()
    orch = Orchestrator(path, bbo, summary, snap, final)
    orch.run()

    with open(summary) as f:
        s = json.load(f)
    assert s["messages_processed"] == 0
    assert s["live_orders"] == 0

    with open(final) as f:
        data = json.load(f)
    assert data["bids"] == []
    assert data["asks"] == []


# 6.6
def test_bbo_file_row_count():
    bbo, summary, snap, final = _out_paths()
    orch = Orchestrator(SAMPLE_SMALL, bbo, summary, snap, final)
    orch.run()

    with open(bbo) as f:
        reader = csv.reader(f)
        rows = list(reader)
    # header + 16 BBO change rows (seqs 1-3,5-6,8-13,15-17,19-20)
    assert len(rows) == 1 + 16

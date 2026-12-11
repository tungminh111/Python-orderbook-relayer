import os
import tempfile
from decimal import Decimal

import pytest

from input_reader import InputReader, ParseError
from models import MessageType, Side

HEADER = "seq,ts_ns,type,order_id,side,price,qty"


def _write_csv(lines: list[str]) -> str:
    """Write CSV lines to a temp file and return its path."""
    fd, path = tempfile.mkstemp(suffix=".csv")
    with os.fdopen(fd, "w") as f:
        f.write(HEADER + "\n")
        for line in lines:
            f.write(line + "\n")
    return path


def _collect(path: str):
    return list(InputReader(path))


# 2.1
def test_valid_row_all_types():
    path = _write_csv([
        "1,1000,A,101,B,100.00,100",
        "2,2000,X,101,B,100.00,50",
        "3,3000,M,101,B,99.00,50",
        "4,4000,E,101,B,99.00,50",
        "5,5000,T,0,,100.01,30",
    ])
    msgs = _collect(path)
    assert len(msgs) == 5
    assert msgs[0].msg_type == MessageType.ADD
    assert msgs[1].msg_type == MessageType.CANCEL
    assert msgs[2].msg_type == MessageType.MODIFY
    assert msgs[3].msg_type == MessageType.EXECUTE
    assert msgs[4].msg_type == MessageType.HIDDEN_TRADE
    assert msgs[0].side == Side.BID
    assert msgs[0].price == Decimal("100.00")
    assert msgs[0].qty == 100


# 2.2
def test_hidden_trade_blank_side():
    path = _write_csv([
        "1,1000,A,50,S,99.00,200",
        "2,2000,T,0,,100.01,30",
    ])
    msgs = _collect(path)
    assert msgs[1].side is None
    assert msgs[1].msg_type == MessageType.HIDDEN_TRADE
    assert msgs[1].price == Decimal("100.01")
    assert msgs[1].qty == 30


# 2.3
def test_bad_qty_non_integer():
    path = _write_csv(["1,1000,A,101,B,100.00,abc"])
    with pytest.raises(ParseError):
        _collect(path)


# 2.4
def test_bad_price_non_decimal():
    path = _write_csv(["1,1000,A,101,B,xyz,100"])
    with pytest.raises(ParseError):
        _collect(path)


# 2.5
def test_unknown_type():
    path = _write_csv(["1,1000,Z,101,B,100.00,100"])
    with pytest.raises(ParseError):
        _collect(path)


# 2.6
def test_unknown_side():
    path = _write_csv(["1,1000,A,101,X,100.00,100"])
    with pytest.raises(ParseError):
        _collect(path)


# 2.7
def test_missing_column():
    fd, path = tempfile.mkstemp(suffix=".csv")
    with os.fdopen(fd, "w") as f:
        f.write("seq,ts_ns,type,order_id,side,price\n")  # missing qty
        f.write("1,1000,A,101,B,100.00\n")
    with pytest.raises(ParseError):
        _collect(path)


# 2.8
def test_negative_price():
    path = _write_csv(["1,1000,A,101,B,-1.00,100"])
    with pytest.raises(ParseError):
        _collect(path)


# 2.9
def test_negative_qty():
    path = _write_csv(["1,1000,A,101,B,100.00,-5"])
    with pytest.raises(ParseError):
        _collect(path)


# 2.10
def test_zero_price_allowed():
    path = _write_csv([
        "1,1000,A,101,B,0.00,100",
        "2,2000,A,102,S,50.00,200",
    ])
    msgs = _collect(path)
    assert msgs[0].price == Decimal("0.00")


# 2.11
def test_zero_qty_allowed():
    path = _write_csv([
        "1,1000,A,101,B,100.00,0",
        "2,2000,A,102,S,50.00,75",
    ])
    msgs = _collect(path)
    assert msgs[0].qty == 0


# 2.12
def test_sequence_gap_warning(capsys):
    path = _write_csv([
        "1,1000,A,101,B,100.00,100",
        "3,3000,A,102,S,101.00,200",
    ])
    msgs = _collect(path)
    assert len(msgs) == 2
    assert "gap in sequence numbers" in capsys.readouterr().err

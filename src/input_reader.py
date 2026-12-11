from __future__ import annotations

import csv
import sys
from decimal import Decimal, InvalidOperation
from typing import Iterator

from models import Message, MessageType, Side
from profiler import Profiler


class ParseError(Exception):
    pass


class InputReader:
    def __init__(self, file_path: str, profiler: Profiler | None = None):
        self.file_path = file_path
        self._profiler = profiler

    def __iter__(self) -> Iterator[Message]:
        with open(self.file_path, newline="") as f:
            reader = csv.DictReader(f)
            prev_seq = 0
            p = self._profiler
            for row in reader:
                if p:
                    with p.measure("input.parse_row"):
                        msg = self._parse(row)
                else:
                    msg = self._parse(row)
                if msg.seq != prev_seq + 1:
                    print(
                        f"WARNING: gap in sequence numbers: expected {prev_seq + 1}, got {msg.seq}",
                        file=sys.stderr,
                    )
                prev_seq = msg.seq
                yield msg

    @staticmethod
    def _parse(row: dict) -> Message:
        """Parse a CSV row into a Message. Raises ParseError on invalid data."""
        try:
            seq = int(row["seq"])
            ts_ns = int(row["ts_ns"])
            qty = int(row["qty"])
            price = Decimal(row["price"])
        except (ValueError, InvalidOperation, KeyError) as e:
            raise ParseError(f"bad field: {e}") from e

        if price < 0:
            raise ParseError(f"negative price: {price}")
        if qty < 0:
            raise ParseError(f"negative qty: {qty}")

        type_raw = row.get("type", "").strip()
        try:
            msg_type = MessageType(type_raw)
        except ValueError:
            raise ParseError(f"unknown type: {type_raw!r}")

        side_raw = row.get("side", "").strip()
        if msg_type == MessageType.HIDDEN_TRADE:
            side = None
        elif side_raw in ("B", "S"):
            side = Side(side_raw)
        else:
            raise ParseError(f"unknown side: {side_raw!r}")

        return Message(
            seq=seq,
            ts_ns=ts_ns,
            msg_type=msg_type,
            order_id=int(row["order_id"]),
            side=side,
            price=price,
            qty=qty,
        )

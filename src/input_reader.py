import csv
import sys
from decimal import Decimal
from typing import Iterator

from models import Message, MessageType, Side


class InputReader:
    def __init__(self, file_path: str):
        self.file_path = file_path
        self._file = None

    def __iter__(self) -> Iterator[Message]:
        with open(self.file_path, newline="") as f:
            reader = csv.DictReader(f)
            prev_seq = 0
            for row in reader:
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
        side_raw = row["side"].strip()
        return Message(
            seq=int(row["seq"]),
            ts_ns=int(row["ts_ns"]),
            msg_type=MessageType(row["type"]),
            order_id=int(row["order_id"]),
            side=Side(side_raw) if side_raw else None,
            price=Decimal(row["price"]),
            qty=int(row["qty"]),
        )

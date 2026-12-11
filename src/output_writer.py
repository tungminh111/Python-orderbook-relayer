import csv
import json
from typing import TextIO

from models import BBO, Snapshot, Stats


class OutputWriter:
    def __init__(
        self,
        bbo_path: str,
        summary_path: str,
        snapshot_path: str,
        final_path: str,
    ):
        self._bbo_path = bbo_path
        self._summary_path = summary_path
        self._snapshot_path = snapshot_path
        self._final_path = final_path
        self._bbo_file: TextIO | None = None
        self._bbo_writer = None
        self._snapshot_file: TextIO | None = None

    def open(self) -> None:
        self._bbo_file = open(self._bbo_path, "w", newline="")
        self._bbo_writer = csv.writer(self._bbo_file)
        self._bbo_writer.writerow(["seq", "ts_ns", "bid_price", "bid_qty", "ask_price", "ask_qty"])
        self._snapshot_file = open(self._snapshot_path, "w")

    def close(self) -> None:
        if self._bbo_file:
            self._bbo_file.close()
        if self._snapshot_file:
            self._snapshot_file.close()

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *args):
        self.close()

    def write_bbo(self, seq: int, ts_ns: int, bbo: BBO) -> None:
        self._bbo_writer.writerow([
            seq,
            ts_ns,
            f"{bbo.bid_price:.2f}" if bbo.bid_price is not None else "",
            bbo.bid_qty if bbo.bid_qty is not None else "",
            f"{bbo.ask_price:.2f}" if bbo.ask_price is not None else "",
            bbo.ask_qty if bbo.ask_qty is not None else "",
        ])

    def write_snapshot(self, snapshot: Snapshot) -> None:
        data = {
            "seq": snapshot.seq,
            "bids": [[pl.price, pl.total_qty, pl.order_count] for pl in snapshot.bids],
            "asks": [[pl.price, pl.total_qty, pl.order_count] for pl in snapshot.asks],
            "best_bid_queue": snapshot.best_bid_queue,
            "best_ask_queue": snapshot.best_ask_queue,
        }
        self._snapshot_file.write(json.dumps(data) + "\n")

    def write_final(self, snapshot: Snapshot) -> None:
        data = {
            "seq": snapshot.seq,
            "bids": [[pl.price, pl.total_qty, pl.order_count] for pl in snapshot.bids],
            "asks": [[pl.price, pl.total_qty, pl.order_count] for pl in snapshot.asks],
            "best_bid_queue": snapshot.best_bid_queue,
            "best_ask_queue": snapshot.best_ask_queue,
        }
        with open(self._final_path, "w") as f:
            json.dump(data, f, indent=2)
            f.write("\n")

    def write_summary(self, stats: Stats) -> None:
        data = {
            "messages_processed": stats.messages_processed,
            "messages_not_applied": stats.messages_not_applied,
            "total_executed_volume": stats.total_executed_volume,
            "vwap": stats.vwap,
            "live_orders": stats.live_orders,
            "wall_clock_seconds": round(stats.wall_clock_seconds, 3),
            "throughput_msg_per_sec": round(stats.throughput, 1),
        }
        with open(self._summary_path, "w") as f:
            json.dump(data, f, indent=2)
            f.write("\n")

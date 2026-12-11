import sys
import time

from input_reader import InputReader, ParseError
from orderbook_core import OrderBookCore
from output_writer import OutputWriter
from stats_summary import StatsSummary


class Orchestrator:
    def __init__(
        self,
        input_path: str,
        bbo_path: str,
        summary_path: str,
        snapshot_path: str,
        snapshot_seqs: set[int] | None = None,
        depth: int = 5,
    ):
        self.reader = InputReader(input_path)
        self.book = OrderBookCore()
        self.stats = StatsSummary()
        self.writer = OutputWriter(bbo_path, summary_path, snapshot_path)
        self.snapshot_seqs = snapshot_seqs or set()
        self.depth = depth

    def run(self) -> None:
        start = time.perf_counter()
        last_seq = 0

        with self.writer:
            for item in self.reader:
                if isinstance(item, ParseError):
                    self.stats.record_parse_error()
                    continue
                msg = item
                last_seq = msg.seq
                result = self.book.handle_order(msg)
                self.stats.digest(result)

                if result.bbo is not None:
                    self.writer.write_bbo(result.seq, result.ts_ns, result.bbo)

                if result.seq in self.snapshot_seqs:
                    snap = self.book.get_snapshot(self.depth)
                    snap.seq = result.seq
                    self.writer.write_snapshot(snap)

            # final snapshot
            snap = self.book.get_snapshot(self.depth)
            snap.seq = last_seq
            self.writer.write_snapshot(snap)

            elapsed = time.perf_counter() - start
            self.stats.set_wall_clock(elapsed)
            self.stats.set_live_orders(self.book.live_order_count)
            self.writer.write_summary(self.stats.get_stats())

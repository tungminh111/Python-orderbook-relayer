from __future__ import annotations

import time

from input_reader import InputReader
from orderbook_core import OrderBookCore
from output_writer import OutputWriter
from profiler import Profiler
from stats_summary import StatsSummary


class Orchestrator:
    def __init__(
        self,
        input_path: str,
        bbo_path: str,
        summary_path: str,
        snapshot_path: str,
        final_path: str,
        snapshot_seqs: set[int] | None = None,
        depth: int = 5,
        profiler: Profiler | None = None,
    ):
        self.reader = InputReader(input_path, profiler=profiler)
        self.book = OrderBookCore(profiler=profiler)
        self.stats = StatsSummary()
        self.writer = OutputWriter(bbo_path, summary_path, snapshot_path, final_path)
        self.snapshot_seqs = snapshot_seqs or set()
        self.depth = depth
        self._profiler = profiler

    def run(self) -> None:
        start = time.perf_counter()
        last_seq = 0
        p = self._profiler

        with self.writer:
            for msg in self.reader:
                last_seq = msg.seq

                if p:
                    with p.measure("orderbook.handle_order"):
                        result = self.book.handle_order(msg)
                    with p.measure("stats.digest"):
                        self.stats.digest(result)
                else:
                    result = self.book.handle_order(msg)
                    self.stats.digest(result)

                if result.bbo is not None:
                    if p:
                        with p.measure("writer.write_bbo"):
                            self.writer.write_bbo(result.seq, result.ts_ns, result.bbo)
                    else:
                        self.writer.write_bbo(result.seq, result.ts_ns, result.bbo)

                if result.seq in self.snapshot_seqs:
                    if p:
                        with p.measure("writer.write_snapshot"):
                            snap = self.book.get_snapshot(self.depth)
                            snap.seq = result.seq
                            self.writer.write_snapshot(snap)
                    else:
                        snap = self.book.get_snapshot(self.depth)
                        snap.seq = result.seq
                        self.writer.write_snapshot(snap)

            # final snapshot to separate file
            snap = self.book.get_snapshot(self.depth)
            snap.seq = last_seq
            self.writer.write_final(snap)

            elapsed = time.perf_counter() - start
            self.stats.set_wall_clock(elapsed)
            self.stats.set_live_orders(self.book.live_order_count)
            self.writer.write_summary(self.stats.get_stats())

        if p:
            p.report()

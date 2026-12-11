import argparse

from orchestrator import Orchestrator
from profiler import Profiler


def parse_args():
    parser = argparse.ArgumentParser(description="Orderbook replay")
    parser.add_argument("input", help="Path to input CSV file")
    parser.add_argument("--bbo", default="bbo.csv", help="BBO output path")
    parser.add_argument("--summary", default="summary.json", help="Summary output path")
    parser.add_argument("--snapshot", default="snapshots.jsonl", help="Snapshot output path")
    parser.add_argument("--final", default="final.json", help="Final snapshot output path")
    parser.add_argument("--depth", type=int, default=5, help="Number of price levels in snapshot")
    parser.add_argument(
        "--snapshot-seqs",
        type=str,
        default="",
        help="Comma-separated seq IDs for intermediate snapshots",
    )
    parser.add_argument(
        "--profile",
        action="store_true",
        help="Enable profiling (reports counts and latency percentiles to stderr)",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    snapshot_seqs = set()
    if args.snapshot_seqs:
        snapshot_seqs = {int(s) for s in args.snapshot_seqs.split(",")}

    profiler = Profiler() if args.profile else None

    orch = Orchestrator(
        input_path=args.input,
        bbo_path=args.bbo,
        summary_path=args.summary,
        snapshot_path=args.snapshot,
        final_path=args.final,
        snapshot_seqs=snapshot_seqs,
        depth=args.depth,
        profiler=profiler,
    )
    orch.run()


if __name__ == "__main__":
    main()

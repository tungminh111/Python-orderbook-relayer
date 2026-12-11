# Orderbook Replay

Replays an exchange message feed from a CSV file, maintains a limit order book, and produces BBO, snapshot, summary, and final snapshot outputs.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install sortedcontainers
```

## Usage

```bash
python3 src/main.py <input.csv> [options]
```

Output directories are **not** created automatically — create them before running:

```bash
mkdir -p out
```

### Arguments

| Argument | Default | Description |
|---|---|---|
| `input` | *(required)* | Path to input CSV file |
| `--bbo` | `bbo.csv` | Output path for BBO changes |
| `--summary` | `summary.json` | Output path for run summary |
| `--snapshot` | `snapshots.jsonl` | Output path for intermediate book snapshots |
| `--final` | `final.json` | Output path for final book snapshot |
| `--depth` | `5` | Number of price levels per side in snapshots |
| `--snapshot-seqs` | *(none)* | Comma-separated sequence IDs for intermediate snapshots |
| `--profile` | *(off)* | Enable profiling (reports counts and latency percentiles to stderr) |

### Example

```bash
mkdir -p out
python3 src/main.py data/sample_small.csv \
  --bbo out/bbo.csv \
  --summary out/summary.json \
  --snapshot out/snapshots.jsonl \
  --final out/final.json \
  --depth 5 \
  --snapshot-seqs 10,15
```

## Input format

CSV with a header row. One message per line, processed in order.

| Column | Description |
|---|---|
| `seq` | Gateway sequence number (increases by 1 per message) |
| `ts_ns` | Exchange timestamp, nanoseconds since Unix epoch (UTC) |
| `type` | Message type: `A` (Add), `X` (Cancel), `M` (Modify), `E` (Execute), `T` (Hidden trade) |
| `order_id` | Exchange order ID (`0` for hidden trades) |
| `side` | `B` (bid) or `S` (ask); blank for hidden trades |
| `price` | Decimal price (tick size `0.01`) |
| `qty` | Integer quantity |

### Message types

- **A (Add)** — New resting order joins the back of the queue at its price level.
- **X (Cancel)** — Removes `qty` from the resting order. Order leaves the book if remaining quantity reaches 0.
- **M (Modify)** — Replaces the order's price and quantity. Keeps queue position if price is unchanged and quantity is reduced or equal; otherwise moves to back of queue at the new price.
- **E (Execute)** — Resting order traded `qty` against an incoming aggressor. Reduces remaining quantity; at 0 the order leaves the book.
- **T (Hidden trade)** — Trade against non-displayed liquidity. Does not affect the visible book but counts toward traded volume.

### Input assumptions

The input CSV is assumed to be well-formed. Any parse failure (missing or unparseable fields, unknown type or side, negative price or quantity) is a **fatal error** and the program will exit immediately. Zero price and zero quantity are allowed.

## Output formats

### BBO (`bbo.csv`)

CSV with columns: `seq, ts_ns, bid_price, bid_qty, ask_price, ask_qty`. One row per message that changes the best bid or ask. Empty strings for sides with no resting orders.

### Intermediate snapshots (`snapshots.jsonl`)

One JSON object per line. Written at each sequence ID specified via `--snapshot-seqs`.

```json
{"seq": 10, "bids": [["100.00", 400, 2], ["99.99", 300, 1]], "asks": [["100.02", 150, 2], ["100.03", 400, 1]], "best_bid_queue": [103, 101], "best_ask_queue": [201, 202]}
```

### Final snapshot (`final.json`)

JSON object with the book state after all messages are processed.

```json
{
  "seq": 20,
  "bids": [["100.00", 560, 3], ["99.99", 20, 1]],
  "asks": [["100.03", 400, 1]],
  "best_bid_queue": [103, 101, 104],
  "best_ask_queue": [203]
}
```

- `bids` / `asks` — Top N price levels (best first) as `[price, total_qty, order_count]`.
- `best_bid_queue` / `best_ask_queue` — Order IDs at the best level in queue priority order.

### Summary (`summary.json`)

```json
{
  "messages_processed": 20,
  "messages_not_applied": {},
  "total_executed_volume": 390,
  "vwap": "100.0038",
  "live_orders": 5,
  "wall_clock_seconds": 0.001,
  "throughput_msg_per_sec": 23998.8
}
```

## Error handling

### Fatal errors (program exits)

Parse failures on the input CSV: missing or unparseable fields, unknown message type, unknown side value, negative price, negative quantity.

### Rejected messages (counted, not applied)

Messages that parse successfully but fail book-level validation are skipped and counted in `messages_not_applied` by reason:

| Reason | Applies to | Condition |
|---|---|---|
| `unknown_order` | X, M, E | `order_id` not found in the book |
| `duplicate_order` | A | `order_id` already exists in the book |
| `qty_exceeded` | X, E | Message `qty` exceeds the order's remaining quantity |
| `field_mismatch` | X, E | Message `side` or `price` doesn't match the resting order |

## Profiling

Enable with `--profile`. Reports to stderr with counts, mean, P90, and P99 latencies for:

- **Component level**: `input.parse_row`, `orderbook.handle_order`, `stats.digest`, `writer.write_bbo`
- **Data structure level** (OrderBookCore internals):
  - `book.orders_map.*` — hash map operations (`contains`, `get`, `set`, `pop`)
  - `book.bids_tree.*` / `book.asks_tree.*` — sorted map operations (`contains`, `get`, `set`, `del`, `keys`, `islice`)

## Tests

```bash
pip install pytest
python -m pytest tests/ -v
```

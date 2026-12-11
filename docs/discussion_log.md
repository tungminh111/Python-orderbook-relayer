# Orderbook Replay — Discussion Log

## 1. Input Processing

### Goal
Build input parsing logic in Python for an orderbook replay program that reads CSV and produces file outputs.

### Input Format
CSV with header: `seq,ts_ns,type,order_id,side,price,qty`

Example: `1,1765414800000001000,A,101,B,100.00,100`

### Message Types
- `A` (Add) — new resting order at back of queue
- `X` (Cancel) — removes qty from order, leaves book at 0
- `M` (Modify) — replaces price/qty; keeps position if same price + reduced/equal qty, otherwise back of queue
- `E` (Execute) — resting order traded, reduces qty
- `T` (Hidden trade) — non-displayed liquidity, doesn't affect visible book

### Implementation
- `Message` dataclass with typed fields (Decimal for price, enums for Side/MessageType)
- `parse_message()` converts CSV dict-row to Message
- Sequence gap detection with stderr warning

---

## 2. Architecture Design (v1)

### Output Requirements
- **Snapshots**: book state at any seq ID + final state
- **BBO**: emitted when best bid/ask changes
- **Summary**: message counts, volume, VWAP, live orders, throughput

### Component Design
- **Orchestrator** — controls data flow: init → parse → handle → stats → write
- **InputReader** — CSV iterator yielding `Message` objects
- **OrderBookCore** — `handle_order(msg) → OrderHandleResult`, `get_snapshot(depth) → Snapshot`
- **StatsSummary** — accumulates trade volume, VWAP, rejection counts
- **OutputWriter** — `write_bbo()`, `write_snapshot()`, `write_final()`, `write_summary()`

### Design Review Feedback
- InputReader as Python iterator (not next+flag pattern)
- Snapshot triggering moved to Orchestrator (not StatsSummary)
- `OrderHandleResult` dataclass for named return fields
- OutputWriter with explicit methods instead of generic channel dispatch

### File Layout
```
src/
├── main.py            — CLI entry point (argparse)
├── orchestrator.py    — controls the data flow
├── input_reader.py    — CSV iterator, yields Message objects
├── orderbook_core.py  — handle_order + get_snapshot
├── stats_summary.py   — accumulates trade volume, VWAP, message counts
├── output_writer.py   — writes BBO csv, snapshots jsonl, final json, summary json
├── price_level.py     — doubly-linked list for order queue at a price
├── models.py          — all data classes
└── profiler.py        — optional profiling infrastructure
```

---

## 3. OrderBook Core Design

### Data Structures
- 2 SortedDicts (BSTs) for bid/ask price levels (bids use negated keys for descending order)
- Each price level: doubly-linked list (`PriceLevelList`) with total_qty tracking
- Global hashmap: `order_id → (OrderNode, PriceLevelList, Side)`
- Callback pattern: price level notifies hashmap on node removal

### Handle Order Logic
1. **T (Hidden trade)**: return trade volume/price, no book mutation
2. **A (Add)**: insert at back of price level queue, create level if needed
3. **M (Modify)**: same price + reduced/equal qty → update in-place; otherwise remove + re-add at back
4. **X (Cancel)**: reduce qty, remove node at 0
5. **E (Execute)**: reduce qty, remove node at 0, return trade info

### BBO Detection
- Compute BBO before and after each order
- Only emit when BBO actually changes
- Rejected orders never emit BBO

### Empty Level Cleanup
- When last order leaves a price level, remove it from the BST

---

## 4. Rejection Rules

### Input Assumption
Input CSV is assumed well-formed. Parse failures are **fatal** (program exits). Zero price/qty are allowed, negative values are fatal.

### Book-Level Rejections (counted in `messages_not_applied`)

| Reason | Applies to | Condition |
|---|---|---|
| `unknown_order` | X, M, E | `order_id` not found in the book |
| `duplicate_order` | A | `order_id` already exists in the book |
| `qty_exceeded` | X, E | Message `qty` exceeds remaining qty |
| `field_mismatch` | X, E | Message `side` or `price` doesn't match resting order |

### Design Decisions
- Parse errors crash immediately (not counted) — assumption is input is always valid
- Sequence gaps: warn only, do not reject
- Rejected messages: no book mutation, no trade output, no BBO emission

---

## 5. Test Plan & Implementation

### Test Modules (73 tests total)

**PriceLevelList (10 tests)** — append, remove (head/tail/middle/only), reduce_qty, update_qty

**InputReader (12 tests)** — valid parsing for all types, hidden trade blank side, parse errors (bad int, bad decimal, unknown type, unknown side, missing column, negative price, negative qty), zero price/qty allowed, sequence gap warning

**OrderBookCore (34 tests)**
- Add (6): first bid/ask, same price grouping, price sorting, duplicate rejection, BBO update
- Cancel (7): partial, full, unknown order, qty exceeded, price mismatch, side mismatch, empty level cleanup
- Modify (6): reduce keeps position, same qty keeps position, increase loses position, new price loses position, new price creates level, unknown order
- Execute (5): partial, full, unknown order, qty exceeded, price mismatch
- Hidden trade (1): passes through without book change
- BBO detection (5): non-best no change, new best triggers, cancel at best triggers, non-best execute no change, rejected no BBO
- Snapshot (4): empty book, depth limits, bid ordering, ask ordering

**StatsSummary (6 tests)** — message counting, rejection tracking, volume accumulation, VWAP calculation, no-trade VWAP, rejected skips trade

**OutputWriter (5 tests)** — BBO CSV header/formatting/empty side, snapshot JSONL format, summary JSON format

**Orchestrator integration (6 tests)** — golden test against sample_small.csv, snapshot at seq IDs, parse error crashes, rejection counted, empty input, BBO row count

### Test Design Notes
- Each OrderBookCore test includes "noise" orders (unrelated orders on the other side) to verify isolation
- Golden test validates final snapshot matches expected output exactly
- All tests run in ~0.08s

---

## 6. Final Snapshot Separation

Split final snapshot from intermediate snapshots:
- Intermediate snapshots → `snapshots.jsonl` (JSONL, one per `--snapshot-seqs` ID)
- Final snapshot → `final.json` (single JSON object, written after all messages)
- Added `--final` CLI argument (default `final.json`)

---

## 7. Profiling

### Design
- `--profile` flag enables profiling, report goes to stderr
- `Profiler` class collects nanosecond-resolution timing samples by operation name
- Context manager `profiler.measure(name)` for component-level timing

### Component-Level Metrics
- `input.parse_row` — CSV row parsing
- `orderbook.handle_order` — full order handling
- `stats.digest` — statistics accumulation
- `writer.write_bbo` — BBO CSV writing

### Data Structure Metrics (OrderBookCore)
Proxy wrappers (`ProfiledDict`, `ProfiledSortedDict`) record per-operation timings:
- `book.orders_map.*` — hash map: `contains`, `get`, `set`, `pop`
- `book.bids_tree.*` / `book.asks_tree.*` — sorted map: `contains`, `get`, `set`, `del`, `keys`, `islice`

### Report Format
Each metric reports: **count, mean, P90, P99** with auto-scaled units (ns/us/ms/s)

### Implementation Notes
- When `--profile` is off, no profiler is created — zero overhead on the hot path
- Proxy wrappers only instantiated when profiler is provided; otherwise plain `dict`/`SortedDict`

---

## CLI Reference

```bash
mkdir -p out
python3 src/main.py <input.csv> \
  --bbo out/bbo.csv \
  --summary out/summary.json \
  --snapshot out/snapshots.jsonl \
  --final out/final.json \
  --depth 5 \
  --snapshot-seqs 10,15 \
  --profile
```

## Dependencies
- Python 3.10+
- `sortedcontainers` (BST for price levels)
- `pytest` (testing)

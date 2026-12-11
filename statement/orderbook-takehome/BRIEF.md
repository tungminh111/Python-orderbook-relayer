# Take-Home Assessment: L3 Order Book Replay Engine

**Time limit:** 3 hours, hard stop. Make your last commit before the clock runs out.
**Language:** Python 3.11+
**AI tools:** Allowed and encouraged. We assess how you use them as well as what you deliver.

---

## Background

Our researchers replay historical exchange data to rebuild the limit order book at any point in the day. They use those reconstructed books for backtesting, signal research and execution analysis. Your task is to build the core of that replay engine.

You'll get a **Level 3 (order-by-order) market data feed** for one instrument. Every resting order is identified individually, and each message adds, changes or removes one order, or reports a trade.

The feed in `data/messages.csv` was captured from a production gateway. **Most of it is well-formed, but it is not guaranteed to be clean.**

---

## Feed format

CSV with a header row. One message per line, in the order received.

| Column     | Description |
|------------|-------------|
| `seq`      | Gateway sequence number. Should increase by 1 per message. |
| `ts_ns`    | Exchange timestamp, nanoseconds since Unix epoch (UTC). |
| `type`     | Message type (see below). |
| `order_id` | Exchange order ID. `0` for hidden trades. |
| `side`     | `B` (bid) or `S` (ask). Blank for hidden trades. |
| `price`    | Decimal price. The instrument's tick size is `0.01`. |
| `qty`      | Integer quantity. |

### Message types

| Type | Name | Meaning |
|------|------|---------|
| `A` | Add | A new resting order joins the **back** of the queue at its price level. |
| `X` | Cancel | Removes `qty` from the resting order. If its remaining quantity reaches 0, the order leaves the book. `side`/`price` repeat the resting order's values. |
| `M` | Modify | Replaces the order's price and quantity with the `price` and `qty` given. **Priority rule:** if the price is unchanged and the quantity is reduced (or unchanged), the order **keeps** its queue position. Any other change (new price, or larger quantity) sends it to the **back** of the queue at its new price. Side never changes. |
| `E` | Execute | The resting order traded `qty` against an incoming aggressor. Reduces its remaining quantity; at 0 the order leaves the book. `side`/`price` repeat the resting order's values. |
| `T` | Hidden trade | A trade against non-displayed liquidity. Does **not** affect the visible book, but counts toward traded volume. |

---

## Requirements

Work in roughly this order. A solid, tested Part 1–2 beats a fragile Part 1–4.

### Part 1: Core book (must have)

Process a feed file and maintain the full order book. When it finishes, print the **final book snapshot** to stdout as JSON:

```json
{
  "seq": 20,
  "bids": [["100.00", 560, 3], ["99.99", 20, 1]],
  "asks": [["100.03", 400, 1]],
  "best_bid_queue": [103, 101, 104],
  "best_ask_queue": [203]
}
```

- `bids` / `asks`: the top N price levels, best first, as `[price, total_qty, order_count]`. Price is a string with exactly 2 decimal places. N is set by a `--depth` option (default 5).
- `best_bid_queue` / `best_ask_queue`: order IDs at the best level, **in queue priority order** (front first).
- `seq`: the sequence number of the last message read.

### Part 2: Dirty data (must have)

Your engine must:

- not crash on bad input,
- not let bad input corrupt the book,
- make it visible what happened to **every** message it didn't apply as given.

Deciding what counts as bad, and what to do about each kind of problem, is up to you. Document your decisions.

### Part 3: Research outputs (should have)

1. **Snapshots:** `--snapshot-at 1000,50000,150000` writes the book state (same schema as above) at each listed `seq` to a JSON Lines file.
2. **BBO stream:** `--bbo-out PATH` writes a CSV with header `seq,ts_ns,bid_px,bid_qty,ask_px,ask_qty`. Write one row after any message that changes any of those four values. If a side of the book is empty, leave its fields blank.
3. **Run summary:** `--summary-out PATH` writes JSON containing at least:
   - messages processed, and messages not applied broken down by reason,
   - total executed volume (`E` + `T`),
   - volume-weighted average trade price (`E` + `T`), 4 decimal places, as a string,
   - number of live orders at the end,
   - wall-clock processing time and throughput (messages/sec).

### Part 4: Stretch (pick any, only if Parts 1–3 are solid)

- **Performance:** profile your engine on `messages.csv`, make a measured improvement, and report before/after throughput with what you changed and why.
- **Streaming:** accept the feed on stdin so it can sit in a Unix pipeline.
- **Packaging:** Dockerfile and/or a CI workflow that runs lint, type checks and tests.

---

## Provided files

```
data/
  messages.csv                      ~200k messages, real-world quality
  sample_small.csv                  20 clean messages covering every message type
  expected/
    sample_small_final.json         expected final snapshot (depth 5)
    sample_small_snapshot_seq11.json expected snapshot at seq 11
    sample_small_bbo.csv            expected BBO stream
    sample_small_summary.json       expected key summary values
```

Your output for `sample_small.csv` should match the expected files (JSON key order and whitespace don't matter). We'll check your `messages.csv` results against our own answer key.

---

## Deliverables

Submit a **git repository** (zipped, including the `.git` folder, or a link) containing:

1. **Source code**, runnable with a single documented command.
2. **Tests.** We care most that you test the right things.
3. **`results/`**, produced by running your engine on `data/messages.csv`:
   - `final.json`: final snapshot, depth 5
   - `snapshots.jsonl`: snapshots at seq `1000,50000,150000`
   - `summary.json`
   - `bbo_head.csv`: the first 100 rows of the BBO stream (don't commit the full file)
4. **`README.md`** covering:
   - how to install, run and test
   - design overview and key data-structure choices, with complexity
   - **assumptions** you made, and why
   - **scope cuts**: what you chose not to do
   - how you handled bad data
   - what you'd do next with more time
5. **`NOTES.md`**: a timestamped log of decisions as you work (e.g. `0:15 chose X because Y`).
6. **`AI_USAGE.md`** plus your **exported AI chat transcript(s)**, unedited. Briefly describe what you delegated to the AI, what you checked, and where you overrode it.

Please keep your git history intact. Don't squash.

---

## How we assess

| Area | What we look at |
|------|-----------------|
| Correctness | Matches the expected sample outputs and our answer key; priority rules handled exactly |
| Robustness | Behaviour on bad data; no silent corruption; clear accounting of everything not applied |
| Design | Data structures, complexity, separation of concerns, readability |
| Testing | Coverage of risky logic and edge cases, not just the happy path |
| Judgement | Assumptions, scope decisions, time management |
| AI usage | You drive the design; the AI's output is checked, tested and corrected where needed |
| Communication | README, notes and commit history a teammate could pick up |

If anything in this brief is ambiguous, **don't stop**. Make a reasonable assumption, write it down, and keep going.

Good luck.

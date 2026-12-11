# Test Plan

## 1. PriceLevelList (unit)

Tests the doubly-linked list at a single price. No CSV, no book — just call methods directly.

| # | Test name | Setup | Action | Expected |
|---|-----------|-------|--------|----------|
| 1.1 | append single | empty list | append(1, 100) | order_ids=[1], total_qty=100, order_count=1 |
| 1.2 | append preserves order | empty list | append(1,100), append(2,200), append(3,50) | order_ids=[1,2,3], total_qty=350, order_count=3 |
| 1.3 | remove head | list [1,2,3] | remove node 1 | order_ids=[2,3], total_qty=250, callback called with 1 |
| 1.4 | remove tail | list [1,2,3] | remove node 3 | order_ids=[1,2], total_qty=300, callback called with 3 |
| 1.5 | remove middle | list [1,2,3] | remove node 2 | order_ids=[1,3], total_qty=150, callback called with 2 |
| 1.6 | remove only node | list [1] | remove node 1 | is_empty=True, total_qty=0 |
| 1.7 | reduce_qty partial | list [1(qty=100)] | reduce_qty(node, 40) | node.qty=60, total_qty=60, order_ids=[1] |
| 1.8 | reduce_qty to zero removes | list [1(qty=100)] | reduce_qty(node, 100) | is_empty=True, callback called with 1 |
| 1.9 | update_qty in-place | list [1(qty=100)] | update_qty(node, 60) | node.qty=60, total_qty=60, order_ids=[1] (position unchanged) |
| 1.10 | update_qty increase | list [1(100),2(200)] | update_qty(node1, 150) | total_qty=350, order_ids=[1,2] (position unchanged) |

## 2. InputReader (unit)

Each test uses a small temporary CSV file. Tests parsing and error handling.

| # | Test name | CSV content | Expected |
|---|-----------|-------------|----------|
| 2.1 | valid row all types | one row per type (A,X,M,E,T) | 5 Message objects with correct fields |
| 2.2 | hidden trade blank side | `...,T,0,,100.01,30` | side=None, msg_type=HIDDEN_TRADE |
| 2.3 | bad qty (non-integer) | `1,...,A,101,B,100.00,abc` | raises ParseError |
| 2.4 | bad price (non-decimal) | `1,...,A,101,B,xyz,100` | raises ParseError |
| 2.5 | unknown type | `1,...,Z,101,B,100.00,100` | raises ParseError |
| 2.6 | unknown side | `1,...,A,101,X,100.00,100` | raises ParseError |
| 2.7 | missing column | row missing `qty` column | raises ParseError |
| 2.8 | negative price | `1,...,A,101,B,-1.00,100` | raises ParseError |
| 2.9 | negative qty | `1,...,A,101,B,100.00,-5` | raises ParseError |
| 2.10 | zero price allowed | `1,...,A,101,B,0.00,100` | yields valid Message |
| 2.11 | zero qty allowed | `1,...,A,101,B,100.00,0` | yields valid Message |
| 2.12 | sequence gap warning | seq 1 then seq 3 | both yield as Message, warning printed to stderr |

## 3. OrderBookCore (unit)

Directly construct Message objects and call handle_order / get_snapshot. The core of the test suite.

### 3a. Add

| # | Test name | Input messages | Assert on |
|---|-----------|----------------|-----------|
| 3.1 | add first bid | A bid 100.00 qty=100 | snapshot: 1 bid level, queue=[order_id], bbo has bid |
| 3.2 | add first ask | A ask 100.02 qty=50 | snapshot: 1 ask level, bbo has ask |
| 3.3 | add same price groups | A bid@100 id=1, A bid@100 id=2 | 1 level, total_qty summed, queue=[1,2] |
| 3.4 | add different prices sorted | A bid@100 id=1, A bid@99 id=2 | 2 levels, best bid=100, snapshot ordered [100,99] |
| 3.5 | add duplicate order_id | A id=1, then A id=1 again | second returns rejected="duplicate_order" |
| 3.6 | add updates BBO | empty book, A bid@100 | result.bbo is not None (BBO changed from empty) |

### 3b. Cancel

| # | Test name | Input messages | Assert on |
|---|-----------|----------------|-----------|
| 3.7 | cancel partial | A id=1 qty=100, X id=1 qty=40 | order remains with qty=60, total_qty=60 |
| 3.8 | cancel full removes | A id=1 qty=100, X id=1 qty=100 | order gone, level removed, live_order_count=0 |
| 3.9 | cancel unknown order | X id=999 | rejected="unknown_order" |
| 3.10 | cancel qty exceeded | A id=1 qty=50, X id=1 qty=100 | rejected="qty_exceeded", order unchanged |
| 3.11 | cancel price mismatch | A id=1 bid@100, X id=1 bid@99 | rejected="field_mismatch" |
| 3.12 | cancel side mismatch | A id=1 bid@100, X id=1 ask@100 | rejected="field_mismatch" |
| 3.13 | cancel removes empty level | A bid@100 id=1 (only order), X id=1 full cancel | level gone from BST, snapshot bids=[] |

### 3c. Modify

| # | Test name | Input messages | Assert on |
|---|-----------|----------------|-----------|
| 3.14 | modify reduce qty keeps position | A id=1 qty=100, A id=2 qty=200 (same price), M id=1 qty=50 | queue=[1,2], id=1 qty=50 |
| 3.15 | modify same qty keeps position | A id=1 qty=100, A id=2 qty=200, M id=1 qty=100 | queue=[1,2] |
| 3.16 | modify increase qty loses position | A id=1 qty=100, A id=2 qty=200, M id=1 qty=150 | queue=[2,1], id=1 qty=150 |
| 3.17 | modify new price loses position | A bid@100 id=1, A bid@100 id=2, M id=1 bid@99 qty=100 | bid@100 queue=[2], bid@99 queue=[1] |
| 3.18 | modify to new price creates level | A bid@100 id=1, M id=1 bid@99 | bid@100 removed (empty), bid@99 created |
| 3.19 | modify unknown order | M id=999 | rejected="unknown_order" |

### 3d. Execute

| # | Test name | Input messages | Assert on |
|---|-----------|----------------|-----------|
| 3.20 | execute partial | A id=1 qty=100, E id=1 qty=40 | order qty=60, result trade_qty=40, trade_price set |
| 3.21 | execute full removes | A id=1 qty=100, E id=1 qty=100 | order gone, level cleaned up |
| 3.22 | execute unknown order | E id=999 | rejected="unknown_order" |
| 3.23 | execute qty exceeded | A id=1 qty=50, E id=1 qty=100 | rejected="qty_exceeded" |
| 3.24 | execute price mismatch | A id=1 bid@100, E id=1 bid@99 | rejected="field_mismatch" |

### 3e. Hidden trade

| # | Test name | Input messages | Assert on |
|---|-----------|----------------|-----------|
| 3.25 | hidden trade passes through | T price=100.01 qty=30 | trade_qty=30, trade_price=100.01, bbo=None, book unchanged |

### 3f. BBO change detection

| # | Test name | Input messages | Assert on |
|---|-----------|----------------|-----------|
| 3.26 | add at non-best no BBO change | A bid@100, A bid@99 | second result.bbo is None |
| 3.27 | add at best triggers BBO | A bid@100, A bid@101 | second result.bbo is not None, bid_price=101 |
| 3.28 | cancel at best triggers BBO | A bid@100 id=1 (only), X id=1 full | result.bbo is not None (bid gone) |
| 3.29 | execute at non-best no BBO | A bid@100 id=1, A bid@99 id=2, E id=2 | E result.bbo is None |
| 3.30 | rejected order no BBO | X id=999 (unknown) | result.bbo is None regardless |

### 3g. Snapshot

| # | Test name | Input messages | Assert on |
|---|-----------|----------------|-----------|
| 3.31 | empty book snapshot | (none) | bids=[], asks=[], queues=[] |
| 3.32 | depth limits levels | add 6 bid price levels | get_snapshot(depth=3) returns only top 3 |
| 3.33 | bid ordering best first | A bid@98, A bid@100, A bid@99 | snapshot bids ordered [100, 99, 98] |
| 3.34 | ask ordering best first | A ask@102, A ask@100, A ask@101 | snapshot asks ordered [100, 101, 102] |

## 4. StatsSummary (unit)

Feed OrderHandleResult objects directly.

| # | Test name | Input | Expected |
|---|-----------|-------|----------|
| 4.1 | counts all messages | 3 results (1 trade, 1 no-trade, 1 rejected) | messages_processed=3 |
| 4.2 | tracks rejections by reason | 2 unknown_order + 1 qty_exceeded | messages_not_applied={"unknown_order":2, "qty_exceeded":1} |
| 4.3 | trade volume accumulates | E qty=100 + T qty=30 | total_executed_volume=130 |
| 4.4 | VWAP calculation | E price=100 qty=100, T price=200 qty=100 | vwap="150.0000" |
| 4.5 | VWAP with no trades | 1 add result | vwap=None |
| 4.6 | rejected result skips trade | result with rejected="unknown_order" and trade_qty=100 | total_executed_volume=0 (trade ignored) |

## 5. OutputWriter (unit)

Write to temp files, read back and verify format.

| # | Test name | Action | Verify |
|---|-----------|--------|--------|
| 5.1 | BBO CSV header | open() | first line = "seq,ts_ns,bid_price,bid_qty,ask_price,ask_qty" |
| 5.2 | BBO row formatting | write_bbo with both sides | row has 2-decimal prices, integer qtys |
| 5.3 | BBO empty side | write_bbo with bid_price=None | bid columns are empty strings |
| 5.4 | snapshot JSONL format | write_snapshot twice | 2 lines, each valid JSON with expected keys |
| 5.5 | summary JSON format | write_summary | valid JSON file with all expected keys |

## 6. Orchestrator (integration)

End-to-end with real CSV files, verify all output files.

| # | Test name | Input CSV | Assert on |
|---|-----------|-----------|-----------|
| 6.1 | sample_small golden | sample_small.csv | final snapshot matches expected JSON, summary totals match |
| 6.2 | snapshot at seq ids | sample_small.csv --snapshot-seqs 10,15 | 3 snapshots in JSONL (10, 15, final) |
| 6.3 | parse error crashes | CSV with 1 bad row | raises ParseError, program exits |
| 6.4 | rejection counted | CSV with cancel on nonexistent id | summary shows unknown_order=1 |
| 6.5 | empty input | header-only CSV | final snapshot empty, messages_processed=0 |
| 6.6 | BBO file has correct rows | sample_small.csv | BBO CSV row count matches expected change count |

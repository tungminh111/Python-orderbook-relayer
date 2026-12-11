# Input requirement
Data is read from a csv file and processed row by row
Format of each row is stated below

Example row:
```
1,1765414800000001000,A,101,B,100.00,100
```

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


# Output requirement 
All outputs are in csv formats

## Order snapshot 
- Snapshot after finishing the whole input file 
- Snapshot after any seq ids 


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

## BBO output

## Summary output
- messages processed, and messages not applied broken down by reason,
- total executed volume (`E` + `T`),
- volume-weighted average trade price (`E` + `T`), 4 decimal places, as a string,
- number of live orders at the end,
- wall-clock processing time and throughput (messages/sec).

## Summary the output interfaces 
- Need a function to query snapshot of the books at any point
- After each order
    + BBO message produced or if the order doesn't touch BBO
    + Trades volume + price 

# Overall design 

## First version 
### Overall flow 
The whole process will be synchronized in this version, without any monitoring 
The major components are 
- Orchestrator: control the data flow 
    1. Init related components
    2. Each round takes parsed input data
    3. Feed to OrderBookCore.handleOrder
    4. Take the result and feed to StatsSummary
    5.0. Check if need to write snapshot by the seq id (when seq id is in a specific input list). If yes call OrderBookCore to take the snapshot
    5.1. Check if need to write final result & stats summary
    5.2. Check if need to write bbo (bbo result is not None)
    6. Take the result and feed to OutputWriter
- InputReader:
    + constructor: file path
    + output: a next function that returns next order data, and a flag state that if the input is finished, write this as an iterator so fo i in InputReader works 
- OrderBookCore.handleOrder:
    + input: next order data
    + output: seq id, bbo (None if bbo doesn't change), trades volume + price, wrap these into a OrderHandleResult struct
- OrderBookCore.getSnapshot:
    + input: depth 
    + output: orderbook Snapshot
- StatsSummary.constructor
    + input: OrderBookCore entity (for getting the snapshot)
- StatsSummary.digestOrderResult 
    + input: output from handleOrder, plus the finish flag from InputReader
- StatsSummary.getSnapshot
    + input: a snapshot of summary output up to this point
- OutputWriter:
    + constructor: bbo path, summary path, snapshot, final result path
    + output: list of interfaces write_bbo, write_summary, write_snapshot, write_final_result which take a json object


### OrderBook matching strategy 
Interfaces need to support : 
- OrderBookCore.handleOrder(Order order) => OrderHandleResult(bbo, trades)
- OrderBookCore.getSnapshot(depth: int) => BookSnapshot(bids, asks, best_bid_queue, best_ask_queue)

#### handleOrder
1. If order type is T, simply return the trade volume and price the same as the order 
2. Overall data structure:
a. Maintain 2 separate BST to store bid price level s and ask price levels
b. Each price levels store a double ended linked list to maintain the order of the orders, it also needs to store a variable as total qty of the level, which is updated in add/update/remove orders, when the last order is removed from this list, remove it from bids and asks BST
c. Maintain a global hashmap of order_id => order node in the linked list to remove/modify, the orderbook needs to pass a callback to remove the id from this map so when the node is removed from price level, it can also be removed from this map
3. Handle each type following the rules in order type section
- Add: insert the order to the end of the price level, create new one if doesn't exist 
- Modify: Lookup the order node, if price different or quantity greater remove the node and create new node to the back, otherwise just update current node qty
- Cancel: Remove the node if exists
- Execute: Reduce qty, if = 0 remove the node, return the volume and price as one trade here 
4. Store a best bid / best ask price & quantity and calculate again after each order from first entry of bids and asks BST

#### orderSnapshot
Simply get transform bids/asks BST into the corresponding output formats

### Input assumption

The input CSV is assumed to be well-formed. Any parse failure (missing/unparseable fields, unknown type/side, negative price or qty) is a fatal error and the program will exit immediately. Zero price and zero qty are allowed.

### Rejection rules

Messages that pass parsing but fail book-level validation are counted in `messages_not_applied` by reason code and otherwise skipped (no book mutation, no trade output).

| Reason code | Applies to | Condition |
|---|---|---|
| `unknown_order` | X, M, E | `order_id` not found in the book |
| `duplicate_order` | A | `order_id` already exists in the book |
| `qty_exceeded` | X, E | Message `qty` exceeds the order's remaining qty |
| `field_mismatch` | X, E | Message `side` or `price` doesn't match the resting order's values |


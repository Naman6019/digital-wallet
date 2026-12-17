# Performance & EXPLAIN ANALYZE Report (1,000,000 Ledger Entries)

Measured against PostgreSQL 16 (`digital_wallet_bench`, 500,000 transfers / 1,000,000 `ledger_entries` / 100 user wallets) using [explain_1m_benchmark.py](file:///C:/Users/naman/OneDrive/Desktop/Airtribe_assignments/DigitalWallet/scripts/explain_1m_benchmark.py).

---

## 1. Nightly Reconciliation Checks (1M Entries)

| Check | Plan Strategy | Execution Time | Index vs Full Scan Decision |
|---|---|---|---|
| **Check 1: Global Balance** | `Parallel Seq Scan on ledger_entries` + `Finalize Aggregate` | `67.593 ms` | **Full table scan is optimal.** Every row in `ledger_entries` must be summed; no index can filter rows away. |
| **Check 2: Per-Transfer Balance** | `Index Scan using idx_ledger_entries_transfer_id` + `GroupAggregate` | `426.064 ms` | **Benefits from `idx_ledger_entries_transfer_id`.** Avoids a massive external hash/sort spill over 500k `transfer_id` groups, and the same index serves `GET /transfers/{id}`. |
| **Check 3: Stored vs Computed Balance** | `Parallel Seq Scan on ledger_entries` + `Partial HashAggregate` + `Hash Left Join` | `60.816 ms` | **Full table scan is optimal.** Aggregating all entries grouped by low/medium-cardinality `account_id` in parallel beats random index lookups. |
| **Check 4: User Wallet Overdrafts** | `Seq Scan on ledger_entries` + `Hash Right Join` + `HashAggregate` | `235.285 ms` | **Full table scan is acceptable** for a nightly batch job; checks all `USER_WALLET` rows in one pass. |
| **Check 5a: Orphaned Transfers** | `Merge Left Join` (`transfers_pkey` + `idx_ledger_entries_transfer_id`) | `552.864 ms` | **Benefits from both indexes.** Merge join streams both relations in `transfer_id` order without a 500k-row hash table. |

---

## 2. Statement Pagination: `OFFSET 100000` vs Keyset Cursor `(created_at, id)`

Both queries were tested against a single wallet holding 500,000 ledger entries, indexed by `idx_ledger_entries_account_statement (account_id, created_at DESC, id DESC)`.

### `OFFSET 100000`
```text
Limit  (cost=7536.76..7538.26 rows=20 width=38) (actual time=11.398..11.401 rows=20 loops=1)
  Buffers: shared hit=939 read=494 written=2
  ->  Index Scan using idx_ledger_entries_account_statement on ledger_entries le  (cost=0.42..37594.13 rows=498833 width=38) (actual time=0.040..9.162 rows=100020 loops=1)
        Index Cond: (account_id = '4'::smallint)
Execution Time: 11.423 ms
```
**Why it gets slow:** Even with the covering composite index, PostgreSQL must walk and discard `100,000` index entries (`1,433` buffer reads, `O(offset + limit)`) before returning 20 rows. Latency and I/O grow linearly with page depth.

### Keyset Cursor `(created_at, id) < ($cursor_ts, $cursor_id)`
```text
Limit  (cost=0.42..2.14 rows=20 width=38) (actual time=0.021..0.023 rows=20 loops=1)
  Buffers: shared hit=3 read=1
  ->  Index Scan using idx_ledger_entries_account_statement on ledger_entries le  (cost=0.42..34409.57 rows=400498 width=38) (actual time=0.020..0.022 rows=20 loops=1)
        Index Cond: ((account_id = '4'::smallint) AND (ROW(created_at, id) < ROW('2026-12-11 17:04:56.700057+00'::timestamp with time zone, 100001)))
Execution Time: 0.140 ms
```
**Comparison:** Keyset pagination seeks directly into the B-tree at the cursor position (`4` buffers, `0.140 ms` — **~81× faster** than `OFFSET 100000`, `O(log N + limit)` regardless of depth) and does not skip or duplicate rows when new entries arrive.

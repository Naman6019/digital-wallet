# PostgreSQL Isolation Levels Lab (Milestone 2)

Two concurrent `psql` sessions were run against PostgreSQL 16 (`digitalwallet-postgres`) using [run_isolation_lab.py](file:///C:/Users/naman/OneDrive/Desktop/Airtribe_assignments/DigitalWallet/scripts/run_isolation_lab.py) on `accounts.id = 10` (initial balance `100000` paise = ₹1,000).

---

## Case 1 — Read Committed (Postgres Default)

Session A reads the balance, Session B updates it and commits, then Session A reads again inside the same transaction.

**Commands (interleaved):**
```sql
-- Session A
BEGIN;
SELECT balance FROM accounts WHERE id = 10;

-- Session B
BEGIN;
UPDATE accounts SET balance = 75000 WHERE id = 10;
COMMIT;

-- Session A
SELECT balance FROM accounts WHERE id = 10;
COMMIT;
```

**Observed Output:**
```text
--- Session A ---
BEGIN
 balance 
---------
  100000
(1 row)

 balance 
---------
   75000
(1 row)

COMMIT

--- Session B ---
BEGIN
UPDATE 1
COMMIT
```

**Answer:** Yes — Session A sees a different value (`75000` instead of `100000`) because Read Committed takes a fresh snapshot for each statement. An unlocked balance check followed by an update is therefore unsafe under Read Committed.

---

## Case 2 — Repeatable Read

Same steps, with Session A using `BEGIN ISOLATION LEVEL REPEATABLE READ`.

**Commands (interleaved):**
```sql
-- Session A
BEGIN ISOLATION LEVEL REPEATABLE READ;
SELECT balance FROM accounts WHERE id = 10;

-- Session B
BEGIN;
UPDATE accounts SET balance = 75000 WHERE id = 10;
COMMIT;

-- Session A
SELECT balance FROM accounts WHERE id = 10;
COMMIT;
```

**Observed Output:**
```text
--- Session A ---
BEGIN
 balance 
---------
  100000
(1 row)

 balance 
---------
  100000
(1 row)

COMMIT

--- Session B ---
BEGIN
UPDATE 1
COMMIT
```

**Answer:** Session A still sees `100000`. PostgreSQL Repeatable Read holds a single transaction-level MVCC snapshot taken at the first query.

---

## Case 3 — Serializable (Read-Then-Write Conflict)

Two `SERIALIZABLE` sessions both read the balance (`100000`) and then update it based on what they read.

**Commands (interleaved):**
```sql
-- Session A
BEGIN ISOLATION LEVEL SERIALIZABLE;
SELECT balance FROM accounts WHERE id = 10;

-- Session B
BEGIN ISOLATION LEVEL SERIALIZABLE;
SELECT balance FROM accounts WHERE id = 10;
UPDATE accounts SET balance = balance - 20000 WHERE id = 10;
COMMIT;

-- Session A
UPDATE accounts SET balance = balance - 10000 WHERE id = 10;
COMMIT;
```

**Observed Output:**
```text
--- Session B ---
BEGIN
 balance 
---------
  100000
(1 row)

UPDATE 1
COMMIT

--- Session A ---
BEGIN
 balance 
---------
  100000
(1 row)

ERROR:  could not serialize access due to concurrent update
ROLLBACK
```

**Answer:** Session B commits first; Session A is aborted by PostgreSQL with `ERROR:  could not serialize access due to concurrent update` (SQLSTATE `40001`). Under Serializable, the application must implement a retry loop for `40001` errors.

---

## Case 4 — Repeatable Read with a Join

Repeat Case 2 with a join between `accounts` and `users`.

**Commands (interleaved):**
```sql
-- Session A
BEGIN ISOLATION LEVEL REPEATABLE READ;
SELECT u.name, a.balance
FROM accounts a
JOIN users u ON u.id = a.user_id
WHERE a.id = 10;

-- Session B
BEGIN;
UPDATE accounts SET balance = 50000 WHERE id = 10;
COMMIT;

-- Session A
SELECT u.name, a.balance
FROM accounts a
JOIN users u ON u.id = a.user_id
WHERE a.id = 10;
COMMIT;
```

**Observed Output:**
```text
--- Session A ---
BEGIN
     name      | balance 
---------------+---------
 Isolation Lab |  100000
(1 row)

     name      | balance 
---------------+---------
 Isolation Lab |  100000
(1 row)

COMMIT

--- Session B ---
BEGIN
UPDATE 1
COMMIT
```

**Answer:** Yes — the snapshot guarantee holds across joins. Every table read inside a `REPEATABLE READ` transaction sees the exact same consistent point-in-time snapshot, which is also why Milestone 4's nightly reconciliation job runs inside one `REPEATABLE READ` transaction.

---

## Transfer Isolation Choice: Read Committed + `SELECT ... FOR UPDATE`

Our transfer endpoints run at PostgreSQL's default **Read Committed** combined with explicit `SELECT ... FOR UPDATE` row locks acquired in ascending `accounts.id` order:
- Under Read Committed, `SELECT ... FOR UPDATE` waits for any concurrent holder to commit and then re-reads the **latest committed row version** before checking `balance >= amount`.
- Ascending `account_id` lock order (`ORDER BY id ASC`) guarantees a global lock acquisition order and prevents deadlocks between concurrent opposite-direction transfers (`A -> B` and `B -> A`).
- Compared to `SERIALIZABLE`, Read Committed + `FOR UPDATE` serializes only transactions touching the **same** account rows (no false-positive SSI aborts across unrelated wallets and no client-visible `40001` retry storms under hot-wallet contention).

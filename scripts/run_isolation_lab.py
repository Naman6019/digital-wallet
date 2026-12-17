"""Run the 4 two-session psql isolation experiments against digitalwallet-postgres."""

from __future__ import annotations

import subprocess
import time


def psql_cmd() -> list[str]:
    return [
        "docker",
        "exec",
        "-i",
        "digitalwallet-postgres",
        "psql",
        "-U",
        "wallet",
        "-d",
        "digital_wallet",
        "-v",
        "ON_ERROR_STOP=0",
    ]


def setup_lab_data() -> int:
    sql = """
    INSERT INTO users (name, email, phone, kyc_status)
    VALUES ('Isolation Lab', 'isolab@example.com', '+919000000001', 'VERIFIED')
    ON CONFLICT DO NOTHING;

    WITH u AS (SELECT id FROM users WHERE email = 'isolab@example.com')
    INSERT INTO accounts (user_id, account_kind, wallet_type, label, balance)
    SELECT id, 'USER_WALLET', 'MAIN', 'Lab Wallet', 100000 FROM u
    ON CONFLICT DO NOTHING;

    SELECT a.id FROM accounts a
    JOIN users u ON u.id = a.user_id
    WHERE u.email = 'isolab@example.com'
    ORDER BY a.id ASC LIMIT 1;
    """
    res = subprocess.run(psql_cmd() + ["-t", "-A", "-c", sql], capture_output=True, text=True, check=True)
    lines = [l.strip() for l in res.stdout.splitlines() if l.strip().isdigit()]
    return int(lines[-1])


def reset_balance(account_id: int, balance: int = 100000) -> None:
    subprocess.run(
        psql_cmd() + ["-c", f"UPDATE accounts SET balance = {balance} WHERE id = {account_id};"],
        capture_output=True,
        text=True,
        check=True,
    )


def run_two_sessions(label: str, a_cmds: list[str], b_cmds: list[str]) -> tuple[str, str]:
    """Interleave two real psql sessions via stdin pipes."""
    proc_a = subprocess.Popen(psql_cmd(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    proc_b = subprocess.Popen(psql_cmd(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    assert proc_a.stdin and proc_b.stdin
    # Step-by-step interleaving: A[0], B[0], A[1], B[1], ...
    max_len = max(len(a_cmds), len(b_cmds))
    for i in range(max_len):
        if i < len(a_cmds):
            proc_a.stdin.write(a_cmds[i] + "\n")
            proc_a.stdin.flush()
            time.sleep(0.15)
        if i < len(b_cmds):
            proc_b.stdin.write(b_cmds[i] + "\n")
            proc_b.stdin.flush()
            time.sleep(0.15)

    out_a, _ = proc_a.communicate(timeout=10)
    out_b, _ = proc_b.communicate(timeout=10)
    print(f"=== {label} ===")
    print("--- Session A ---")
    print(out_a.strip())
    print("--- Session B ---")
    print(out_b.strip())
    return out_a, out_b


if __name__ == "__main__":
    acct_id = setup_lab_data()
    print(f"Lab account_id = {acct_id}")

    # Case 1: Read Committed
    reset_balance(acct_id, 100000)
    run_two_sessions(
        "Case 1: Read Committed",
        [
            "BEGIN;",
            f"SELECT balance FROM accounts WHERE id = {acct_id};",
            "",
            f"SELECT balance FROM accounts WHERE id = {acct_id};",
            "COMMIT;",
        ],
        [
            "",
            "BEGIN;",
            f"UPDATE accounts SET balance = 75000 WHERE id = {acct_id}; COMMIT;",
            "",
            "",
        ],
    )

    # Case 2: Repeatable Read
    reset_balance(acct_id, 100000)
    run_two_sessions(
        "Case 2: Repeatable Read",
        [
            "BEGIN ISOLATION LEVEL REPEATABLE READ;",
            f"SELECT balance FROM accounts WHERE id = {acct_id};",
            "",
            f"SELECT balance FROM accounts WHERE id = {acct_id};",
            "COMMIT;",
        ],
        [
            "",
            "BEGIN;",
            f"UPDATE accounts SET balance = 75000 WHERE id = {acct_id}; COMMIT;",
            "",
            "",
        ],
    )

    # Case 3: Serializable write skew / concurrent read-then-write
    reset_balance(acct_id, 100000)
    run_two_sessions(
        "Case 3: Serializable",
        [
            "BEGIN ISOLATION LEVEL SERIALIZABLE;",
            f"SELECT balance FROM accounts WHERE id = {acct_id};",
            "",
            f"UPDATE accounts SET balance = balance - 10000 WHERE id = {acct_id};",
            "COMMIT;",
        ],
        [
            "BEGIN ISOLATION LEVEL SERIALIZABLE;",
            f"SELECT balance FROM accounts WHERE id = {acct_id};",
            f"UPDATE accounts SET balance = balance - 20000 WHERE id = {acct_id}; COMMIT;",
            "",
            "",
        ],
    )

    # Case 4: Repeatable Read with a join
    reset_balance(acct_id, 100000)
    run_two_sessions(
        "Case 4: Repeatable Read with JOIN",
        [
            "BEGIN ISOLATION LEVEL REPEATABLE READ;",
            f"SELECT u.name, a.balance FROM accounts a JOIN users u ON u.id = a.user_id WHERE a.id = {acct_id};",
            "",
            f"SELECT u.name, a.balance FROM accounts a JOIN users u ON u.id = a.user_id WHERE a.id = {acct_id};",
            "COMMIT;",
        ],
        [
            "",
            "BEGIN;",
            f"UPDATE accounts SET balance = 50000 WHERE id = {acct_id}; COMMIT;",
            "",
            "",
        ],
    )

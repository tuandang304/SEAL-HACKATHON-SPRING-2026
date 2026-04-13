"""
PostgreSQL connection helper using psycopg (v3).
"""

import os
import socket
from contextlib import contextmanager
from typing import Generator

import psycopg
import psycopg.rows
from dotenv import load_dotenv

load_dotenv()

_CONN_INFO = {
    "host": os.getenv("PGHOST", "10.1.138.254"),
    "port": int(os.getenv("PGPORT", "5432")),
    "dbname": os.getenv("PGDATABASE", "sealhackathon"),
    "user": os.getenv("PGUSER", "hieu"),
    "password": os.getenv("PGPASSWORD", "12345678"),
}


def can_reach_host(timeout: float = 3.0) -> bool:
    try:
        with socket.create_connection((_CONN_INFO["host"], _CONN_INFO["port"]), timeout=timeout):
            return True
    except OSError:
        return False


def get_connection() -> psycopg.Connection:
    if not can_reach_host():
        raise RuntimeError(
            f"Cannot reach {_CONN_INFO['host']}:{_CONN_INFO['port']} — check LAN/VPN/firewall"
        )
    return psycopg.connect(**_CONN_INFO, connect_timeout=5)


@contextmanager
def get_cursor() -> Generator:
    with get_connection() as conn:
        with conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
            yield cur


def execute_batch(sql: str, rows: list[tuple], page_size: int = 500) -> int:
    """Execute batch insert, return number of rows inserted."""
    if not rows:
        return 0
    with get_connection() as conn:
        with conn.cursor() as cur:
            psycopg.extras if False else None  # unused import guard
            for i in range(0, len(rows), page_size):
                cur.executemany(sql, rows[i : i + page_size])
        conn.commit()
    return len(rows)

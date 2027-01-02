"""The durable jobs of a pi-durable chat, read from its database without starting anything.

A job (`kb.*`, `factory.*`) that needs the user sleeps on a signal, with what it asks in its checkpoint (`ask`, see
pi_durable/kb-jobs.mjs). The turn then ends and no process is left; the database is the only record, so what waits is
always read from there and survives any restart. The server shows it, and hands the answer to a new run of the chat.
"""
from __future__ import annotations

import contextlib
import json
import sqlite3
from pathlib import Path


def live_jobs(db_path: str | Path) -> list[dict]:
    """Unfinished jobs, oldest first: `{id, kind, status, ask, wakes}`; `wakes` if it goes on by itself some time."""
    path = Path(db_path)
    if not path.is_file():
        return []
    jobs = []
    try:
        # Not mode=ro: SQLite can't open a WAL database read-only once its last writer has gone.
        with contextlib.closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=rw", uri=True, timeout=2)) as conn:
            conn.execute("PRAGMA query_only = 1")
            rows = conn.execute(
                "SELECT id, kind, status, record FROM pi_tasks WHERE status <> 'terminal' AND abort_requested = 0 "
                "AND (kind GLOB 'kb.*' OR kind GLOB 'factory.*') ORDER BY id").fetchall()
    except sqlite3.Error:
        return []
    for task_id, kind, status, record in rows:
        try:
            state = json.loads(record).get("state") or {}
        except ValueError:
            continue
        ask = (state.get("checkpoint") or {}).get("ask") if status == "sleeping" and state.get("signals") else None
        jobs.append({"id": task_id, "kind": kind, "status": status, "ask": ask or None,
                     "wakes": status != "sleeping" or state.get("until") is not None})
    return jobs


def only_waiting(jobs: list[dict]) -> bool:
    """Whether the chat can't go on until the user answers."""
    return any(j.get("ask") for j in jobs) and not any(j.get("wakes") for j in jobs)


def can_be_left(jobs: list[dict]) -> bool:
    """Whether a restart now loses nothing: every job is between two steps, asleep in its database."""
    return bool(jobs) and all(j.get("status") == "sleeping" for j in jobs)


def titles(jobs: list[dict]) -> str:
    return "; ".join(str(j["ask"].get("title") or j["kind"]) for j in jobs if j.get("ask"))

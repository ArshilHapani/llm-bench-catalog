"""Read-side queries for the catalog that the web app uses.

All access goes through a small set of helper functions so the templates and
API share one canonical way of asking the database.
"""

import sqlite3

from db import connect


def _row_to_dict(row: sqlite3.Row) -> dict:
    return {k: row[k] for k in row.keys()}


def devices() -> list[dict]:
    conn = connect()
    try:
        rows = conn.execute(
            "SELECT * FROM devices ORDER BY ram_gb DESC, name"
        ).fetchall()
        return [_row_to_dict(r) for r in rows]
    finally:
        conn.close()


def models(q: str = "") -> list[dict]:
    conn = connect()
    try:
        if q:
            like = f"%{q.lower()}%"
            rows = conn.execute(
                "SELECT * FROM models WHERE name LIKE ? OR family LIKE ? "
                "ORDER BY family, name",
                (like, like),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM models ORDER BY family, name"
            ).fetchall()
        return [_row_to_dict(r) for r in rows]
    finally:
        conn.close()


def find_model(slug: str) -> dict | None:
    conn = connect()
    try:
        row = conn.execute(
            "SELECT * FROM models WHERE slug=?", (slug,)
        ).fetchone()
        return _row_to_dict(row) if row else None
    finally:
        conn.close()


def find_device(slug: str) -> dict | None:
    conn = connect()
    try:
        row = conn.execute(
            "SELECT * FROM devices WHERE slug=?", (slug,)
        ).fetchone()
        return _row_to_dict(row) if row else None
    finally:
        conn.close()


def benchmarks_for(model_id: int, device_id: int) -> list[dict]:
    conn = connect()
    try:
        rows = conn.execute(
            """SELECT b.*, m.name AS model_name, m.family, m.params, m.kind,
                     d.name AS device_name
              FROM benchmarks b
              JOIN models m ON m.id = b.model_id
              JOIN devices d ON d.id = b.device_id
              WHERE b.model_id = ? AND b.device_id = ?
              ORDER BY b.quant""",
            (model_id, device_id),
        ).fetchall()
        return [_row_to_dict(r) for r in rows]
    finally:
        conn.close()


def compare(a_id: int, b_id: int, device_id: int,
           quant: str | None = None) -> dict:
    """Return a structured A-vs-B comparison for a device.

    The two models' benchmark rows for the device are aligned by quant so the
    UI can show them side by side. If a (model, device, quant) has no measured
    value (has_value=0), the cell shows a dash rather than a number.
    """
    a = benchmarks_for(a_id, device_id)
    b = benchmarks_for(b_id, device_id)

    def by_quant(rows):
        out = {}
        for r in rows:
            q = (r.get("quant") or "").lower()
            out[q] = r
        return out

    a_q, b_q = by_quant(a), by_quant(b)
    quants = sorted(set(a_q) | set(b_q))
    if quant:
        quants = [q for q in quants if q == quant.lower()] or quants

    rows = []
    for q in quants:
        ra = a_q.get(q)
        rb = b_q.get(q)
        rows.append({
            "quant": (q or "").upper(),
            "a": ra or {"has_value": 0, "value": None},
            "b": rb or {"has_value": 0, "value": None},
        })
    return {
        "a_model": find_model_by_id(a_id),
        "b_model": find_model_by_id(b_id),
        "device": find_device_by_id(device_id),
        "rows": rows,
    }


def find_model_by_id(mid: int) -> dict | None:
    conn = connect()
    try:
        row = conn.execute("SELECT * FROM models WHERE id=?", (mid,)).fetchone()
        return _row_to_dict(row) if row else None
    finally:
        conn.close()


def find_device_by_id(did: int) -> dict | None:
    conn = connect()
    try:
        row = conn.execute("SELECT * FROM devices WHERE id=?", (did,)).fetchone()
        return _row_to_dict(row) if row else None
    finally:
        conn.close()


def stats() -> dict:
    conn = connect()
    try:
        n_models = conn.execute("SELECT COUNT(*) FROM models").fetchone()[0]
        n_devices = conn.execute("SELECT COUNT(*) FROM devices").fetchone()[0]
        n_bench = conn.execute("SELECT COUNT(*) FROM benchmarks").fetchone()[0]
        n_measured = conn.execute(
            "SELECT COUNT(*) FROM benchmarks WHERE has_value=1"
        ).fetchone()[0]
        return {
            "models": n_models,
            "devices": n_devices,
            "benchmarks": n_bench,
            "measured": n_measured,
            "referenced_only": n_bench - n_measured,
        }
    finally:
        conn.close()
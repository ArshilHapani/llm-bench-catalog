"""SQLite catalog schema and helpers. Uses only the Python standard library
(sqlite3) so there are no heavy native deps to install.

Schema
------
devices      one row per hardware configuration (an Apple chip OR a GPU build).
models       one canonical open-weights model (family, size, params).
benchmarks   one measurement: (model, device, quant) -> tok/s / prompt / ttft,
             attributed to a source URL. This is the heart of the catalog.
sources      one row per configured upstream + its last fetch status.
sources_log  an append-only audit trail of every fetch attempt (real vs failed).

A row may reference a model/device/quant that has no numeric value yet
(has_value=0); such rows are kept so the UI can show "referenced but not
measured" rather than silently dropping the model. We never synthesise a
number to fill a gap.
"""

import sqlite3
import os

from config import DB_PATH


def connect(db_path: str = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS devices (
    id            INTEGER PRIMARY KEY,
    name          TEXT NOT NULL,                       -- canonical device name
    slug          TEXT NOT NULL UNIQUE,                -- url-safe id
    kind          TEXT NOT NULL,                     -- 'apple' | 'gpu' | 'npu'
    cpu           TEXT,                               -- e.g. 'M5' / 'GB10'
    ram_gb        INTEGER,                            -- unified / VRAM, GB
    notes         TEXT
);

CREATE TABLE IF NOT EXISTS models (
    id            INTEGER PRIMARY KEY,
    name          TEXT NOT NULL,                     -- canonical model name
    slug          TEXT NOT NULL UNIQUE,              -- url-safe id
    family        TEXT,                              -- Qwen / GLM / Llama / ...
    params        TEXT,                              -- e.g. '30B' / '30B-A3B'
    kind          TEXT,                              -- 'dense' | 'moe' | 'diffusion' | 'closed'
    notes         TEXT
);

CREATE TABLE IF NOT EXISTS benchmarks (
    id            INTEGER PRIMARY KEY,
    model_id      INTEGER NOT NULL REFERENCES models(id) ON DELETE CASCADE,
    device_id     INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    quant         TEXT NOT NULL,                     -- normalised quant label
    metric        TEXT NOT NULL DEFAULT 'tokens_per_second',
    value         REAL,                             -- NULL when not measured
    has_value     INTEGER NOT NULL DEFAULT 0,
    prompt_tps    REAL,                            -- prompt/processing tok/s if known
    ttft          REAL,                            -- time to first token (s) if known
    context       INTEGER,                         -- context length (tokens) if known
    provenance    TEXT,                            -- sourced|community|estimated
    source        TEXT,                            -- attribution URL / label
    source_name   TEXT,                            -- human-readable source
    raw_model     TEXT,                            -- original model string from source
    retrieved_at  TEXT NOT NULL                   -- ISO date the row was ingested
);

CREATE INDEX IF NOT EXISTS idx_bench_model ON benchmarks(model_id);
CREATE INDEX IF NOT EXISTS idx_bench_device ON benchmarks(device_id);
CREATE INDEX IF NOT EXISTS idx_bench_quant ON benchmarks(quant);

CREATE TABLE IF NOT EXISTS sources (
    id            TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    url           TEXT NOT NULL,
    kind          TEXT NOT NULL,
    license       TEXT,
    note          TEXT,
    provides      TEXT,
    last_status   TEXT,                            -- ok | failed
    last_error    TEXT,
    last_retrieved_at TEXT,
    rows_ingested INTEGER
);

CREATE TABLE IF NOT EXISTS sources_log (
    id            INTEGER PRIMARY KEY,
    source_id     TEXT NOT NULL,
    url           TEXT NOT NULL,
    status        TEXT NOT NULL,                   -- ok | failed | skipped
    detail        TEXT,
    rows_ingested INTEGER,
    at            TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def init_db(db_path: str = DB_PATH) -> None:
    conn = connect(db_path)
    try:
        conn.executescript(SCHEMA)
        conn.execute(
            "INSERT OR IGNORE INTO meta(key,value) VALUES('created_at', ?)",
            (_now_iso(),),
        )
        conn.commit()
    finally:
        conn.close()


def _now_iso() -> str:
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def set_last_updated(conn: sqlite3.Connection) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO meta(key,value) VALUES('last_updated', ?)",
        (_now_iso(),),
    )


def get_last_updated(conn: sqlite3.Connection) -> str:
    row = conn.execute("SELECT value FROM meta WHERE key='last_updated'").fetchone()
    return row["value"] if row else "never"
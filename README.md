# LLM Bench Catalog

A small, honest MVP for comparing local-LLM performance across devices — the
same idea as llmcheck.net / llmrequirements.com. It ingests **real** tok/s
benchmarks from open sources into a SQLite catalog, and serves a web UI to
compare any two models on a chosen device.

> **No fabricated numbers.** Every value in the catalog comes from a source the
> pipeline actually fetched. A cell that is blank or a dash on the source
> becomes "referenced but not measured" (`has_value=0`), never a made-up
> tok/s. Sources that can't be ingested are logged as `skipped`/`failed`,
> not invented. See [What is real vs missing](#what-is-real-vs-missing).

## Run it

```bash
cd llm-bench-catalog

# 1. install deps (only Flask; sqlite3 + jinja2 are stdlib / already present)
uv venv .venv && uv pip install --python .venv/bin/python flask
# (or: python3 -m venv .venv && .venv/bin/pip install flask)

# 2. populate the catalog from live sources
.venv/bin/python update_catalog.py

# 3. start the web app
.venv/bin/python app.py        # http://127.0.0.1:5000
```

If `uv`/`pip` are unavailable, install Flask another way (e.g. a system
package) or note it — the app needs only `flask` + `jinja2` on top of the
Python standard library.

Open <http://127.0.0.1:5000/>, pick a **Device**, **Model A**, **Model B**
(and optionally a quant), and the page renders a side-by-side table of tok/s
at each available quantization, with a link to the source for every row. The
landing page auto-renders a real Qwen-vs-GLM comparison so it is demonstrably
working on first load.

> **Note:** the SQLite `catalog.db` is **not committed** (binary). Create it
> with `.venv/bin/python update_catalog.py` — it rebuilds from live sources.

## The update pipeline (`update_catalog.py`)

Re-fetches the configured sources, normalises every row into the catalog
schema, dedupes, and rebuilds the catalog. It is safe to run repeatedly
(re-running refreshes `last_updated` and the `sources_log`).

```bash
.venv/bin/python update_catalog.py            # fetch + rebuild catalog
.venv/bin/python update_catalog.py --dry-run  # fetch + report, don't write
```

It also has an in-app trigger: `POST /api/refresh` re-runs the pipeline and
returns the new counts + `last_updated`.

## Scheduling it (cron)

This repo does **not** register a cron entry itself; here is the command to
schedule it on your host (or use a systemd timer, or the in-app endpoint).

```cron
# run the catalog refresh every day at 03:00
0 3 * * * cd /path/to/llm-bench-catalog && .venv/bin/python update_catalog.py >> /var/log/llm-bench-catalog.log 2>&1
```

Equivalent options:
- `*/30 * * * *` for every 30 minutes, or
- a systemd timer, or
- the in-app endpoint: `curl -X POST http://127.0.0.1:5000/api/refresh`.

## Data model

SQLite, built with the stdlib `sqlite3` — no heavy native deps.

| Table       | Key fields |
|-------------|------------|
| `devices`   | name, slug, kind (`apple`/`gpu`), cpu, ram_gb, notes |
| `models`    | name, slug, family, params, kind (`dense`/`moe`/…) |
| `benchmarks`| model_id, device_id, quant, metric, value, has_value, prompt_tps, ttft, context, provenance, source, source_name, retrieved_at |
| `sources`   | id, name, url, kind, license, last_status, rows_ingested, last_retrieved_at |
| `sources_log`| source_id, url, status, detail, rows_ingested, at (append-only audit) |
| `meta`      | `last_updated`, `created_at` |

A benchmark may have `has_value=0` (the model/device/quant is referenced but
the source gave no number) so the UI can show "—"; such rows are **not**
filled with a fabricated value.

## Sources

| Source | Kind | Status | Notes |
|--------|------|--------|-------|
| **LLMCheck** open data (`/data/benchmarks.json` + `.csv`) | json/csv | **ingested** | 891 tok/s figures, 136 models, 19 Apple chips, CC BY 4.0. The most reliable structured source. |
| **LLMRequirements** `/hardware/*` pages | html | **ingested** | Per-hardware tables incl. **2× DGX Spark 256GB**; measured/derived decode + prompt tok/s, each row attributed to a source. |
| **Spark-Arena** leaderboard | html | *skipped* | Next.js, renders entirely client-side, no JSON/CSV endpoint — unreachable for a no-browser pipeline. Logged, not invented. |
| **ModelPiper** | html | *skipped* | Redirects to toolpiper.com (retired). Logged, not invented. |

## What is real vs missing

- **Real & ingested:** llmcheck (Apple Silicon, ~1058 measured rows) and
  llmrequirements (GPU builds incl. 2×/4×/8× DGX Spark, single DGX Spark).
- **Not ingested (by design, never fabricated):** Spark-Arena and ModelPiper.
  Their absence is visible in the UI's *Sources* table and `sources_log`.
- **`has_value=0` rows** mean "referenced on that device/quant but the source
  gave no number" — shown as "—", never a guessed value.
- llmcheck rows carry a `provenance` (`sourced` / `community` / `estimated`)
  and, where available, an external URL. The UI shows this per row.

## Files

```
config.py            sources + normalisation tables
db.py                sqlite schema + helpers
fetch.py             urllib -> curl HTTP with a fallback
normalizer.py        numbers / quant / family / params / slug parsing
parse_llmrequirements.py   HTML table parser for llmrequirements
update_catalog.py    the pipeline (fetch -> normalise -> dedupe -> rebuild)
query.py             read-side queries for the app
app.py               Flask routes + JSON API
verify.py            smoke-test that real data renders
templates/           Jinja2 UI (compare / models / devices)
```

## API

- `GET  /`            comparison UI (auto-renders a default Qwen-vs-GLM comparison)
- `GET  /models`      model catalog
- `GET  /devices`     device catalog
- `GET  /api/compare?device=&a=&b=&quant=`   JSON comparison
- `GET  /api/models?q=`   model search (JSON)
- `POST /api/refresh`   re-run the update pipeline

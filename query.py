"""Read-side queries for the catalog. Thin wrappers over the SQLite catalog
used by the Flask app. Every query joins back to models/devices so the UI can
attribute each row to a source.
"""

import db


def _conn():
    return db.connect()


def last_updated():
    c = _conn()
    try:
        return db.get_last_updated(c)
    finally:
        c.close()


def sources():
    c = _conn()
    try:
        return c.execute(
            "SELECT id,name,url,kind,license,note,provides,last_status,"
            "last_error,last_retrieved_at,rows_ingested FROM sources ORDER BY name"
        ).fetchall()
    finally:
        c.close()


def source_log(limit=60):
    c = _conn()
    try:
        return c.execute(
            "SELECT source_id,url,status,detail,rows_ingested,at FROM sources_log "
            "ORDER BY at DESC LIMIT ?", (limit,)
        ).fetchall()
    finally:
        c.close()


def counts():
    c = _conn()
    try:
        n_bench = c.execute("SELECT COUNT(*) FROM benchmarks").fetchone()[0]
        n_val = c.execute("SELECT COUNT(*) FROM benchmarks WHERE has_value=1").fetchone()[0]
        n_models = c.execute("SELECT COUNT(*) FROM models").fetchone()[0]
        n_devices = c.execute("SELECT COUNT(*) FROM devices").fetchone()[0]
        return dict(benchmarks=n_bench, with_value=n_val,
                    models=n_models, devices=n_devices)
    finally:
        c.close()


def devices(kind=None):
    c = _conn()
    try:
        if kind:
            rows = c.execute(
                "SELECT * FROM devices WHERE kind=? ORDER BY name", (kind,)
            ).fetchall()
        else:
            rows = c.execute("SELECT * FROM devices ORDER BY name").fetchall()
        rows = [dict(r) for r in rows]
        for r in rows:
            r["n_bench"] = c.execute(
                "SELECT COUNT(*) FROM benchmarks WHERE device_id=?", (r["id"],)
            ).fetchone()[0]
        return rows
    finally:
        c.close()


def models(q=None, family=None):
    c = _conn()
    try:
        rows = c.execute("SELECT * FROM models ORDER BY family, name").fetchall()
        rows = [dict(r) for r in rows]
        if family:
            rows = [r for r in rows if r["family"] == family]
        if q:
            q = q.lower()
            rows = [r for r in rows
                    if q in r["name"].lower() or (r["family"] or "").lower() == q]
        for r in rows:
            r["n_bench"] = c.execute(
                "SELECT COUNT(*) FROM benchmarks WHERE model_id=?", (r["id"],)
            ).fetchone()[0]
        return rows
    finally:
        c.close()


def families():
    c = _conn()
    try:
        rows = c.execute(
            "SELECT family, COUNT(*) n FROM models WHERE family IS NOT NULL "
            "GROUP BY family ORDER BY family"
        ).fetchall()
        return rows
    finally:
        c.close()


def model_benchmarks(model_id, device_id=None):
    c = _conn()
    try:
        if device_id:
            rows = c.execute(
                "SELECT * FROM benchmarks WHERE model_id=? AND device_id=? "
                "ORDER BY quant", (model_id, device_id)
            ).fetchall()
        else:
            rows = c.execute(
                "SELECT * FROM benchmarks WHERE model_id=? ORDER BY device_id, quant",
                (model_id,)
            ).fetchall()
        for r in rows:
            r["model_name"] = _model_name(c, r["model_id"])
            r["device_name"] = _device_name(c, r["device_id"])
        return rows
    finally:
        c.close()


def _model_name(c, model_id):
    return c.execute("SELECT name FROM models WHERE id=?", (model_id,)).fetchone()


def _device_name(c, device_id):
    return c.execute("SELECT name FROM devices WHERE id=?", (device_id,)).fetchone()


def compare(device_id, model_a, model_b, quant=None):
    """Side-by-side comparison of two models on one device.

    Returns a dict with the two models' metadata, the device, and a list of
    rows keyed by quant. Each row carries each model's value / prompt / ttft /
    source so the template can show the comparison with per-row attribution.
    A row also marks which of the two is the 'leader' (higher tok/s) so the UI
    can highlight it. Missing a value is shown as '—', never invented.
    """
    c = _conn()
    try:
        dev = c.execute("SELECT * FROM devices WHERE id=?", (device_id,)).fetchone()
        ma = _model_row(c, model_a)
        mb = _model_row(c, model_b)
        ra = _rows(c, model_a, device_id)
        rb = _rows(c, model_b, device_id)
        # union of quants, ordered by a sensible quant ranking
        quants = sorted({r["quant"] for r in ra + rb}, key=_quant_rank)
        if quant:
            quants = [quant]
        rows = []
        for q in quants:
            a = next((r for r in ra if r["quant"] == q), None)
            b = next((r for r in rb if r["quant"] == q), None)
            ca, cb = _cell(a), _cell(b)
            _mark_leader(ca, cb)
            rows.append(dict(quant=q, a=ca, b=cb))
        return dict(device=dev, a=ma, b=mb, rows=rows,
                    a_rows=len(ra), b_rows=len(rb))
    finally:
        c.close()


def default_comparison():
    """Pick a (device, model A, model B) triple that yields a real comparison.

    We prefer a Qwen vs GLM pair (the headline case) on a device where BOTH
    have a measured value, so the landing page renders rows, not an empty
    table. Falls back to the device with the most models, then the first two
    models, so the landing page always shows something.
    """
    c = _conn()
    try:
        # 1) a Qwen and a GLM that share a device with a real value
        row = c.execute(
            "SELECT b1.device_id, b1.model_id, b2.model_id FROM benchmarks b1 "
            "JOIN benchmarks b2 ON b1.device_id = b2.device_id "
            "AND b1.model_id <> b2.model_id "
            "WHERE b1.has_value=1 AND b2.has_value=1 "
            "AND b1.model_id IN (SELECT id FROM models WHERE family='Qwen') "
            "AND b2.model_id IN (SELECT id FROM models WHERE family='GLM') "
            "LIMIT 1"
        ).fetchone()
        if row:
            return row[0], row[1], row[2]
        # 2) any device where two distinct models both have a value
        dev = c.execute(
            "SELECT b.device_id, COUNT(*) n FROM benchmarks b WHERE b.has_value=1 "
            "GROUP BY device_id HAVING COUNT(*)>=2 ORDER BY n DESC LIMIT 1"
        ).fetchone()
        if dev:
            two = c.execute(
                "SELECT DISTINCT model_id FROM benchmarks WHERE device_id=? AND has_value=1 "
                "LIMIT 2", (dev[0],)).fetchall()
            if len(two) >= 2:
                return dev[0], two[0][0], two[1][0]
        # 3) last resort: first device + first two models
        d = c.execute("SELECT id FROM devices ORDER BY id LIMIT 1").fetchone()
        m = c.execute("SELECT id FROM models ORDER BY id LIMIT 2").fetchall()
        if d and m:
            return d[0], m[0][0], (m[1][0] if len(m) > 1 else m[0][0])
        return None, None, None
    finally:
        c.close()


def _model_row(c, model_id):
    return c.execute("SELECT * FROM models WHERE id=?", (model_id,)).fetchone()


def _rows(c, model_id, device_id):
    return c.execute(
        "SELECT * FROM benchmarks WHERE model_id=? AND device_id=? ORDER BY quant",
        (model_id, device_id)
    ).fetchall()


def _cell(r):
    if not r:
        return None
    return dict(
        value=r["value"], has_value=bool(r["has_value"]),
        prompt_tps=r["prompt_tps"], ttft=r["ttft"],
        context=r["context"], provenance=r["provenance"],
        source=r["source"], source_name=r["source_name"],
    )


def _mark_leader(a, b):
    """Mark which of the two cells is the 'leader' (higher measured tok/s).

    Only measured values qualify; ties or a missing side are left unmarked.
    """
    for cell in (a, b):
        if cell:
            cell["leader"] = False
    va = a["value"] if a and a["has_value"] else None
    vb = b["value"] if b and b["has_value"] else None
    if va is not None and vb is not None:
        if va > vb:
            a["leader"] = True
        elif vb > va:
            b["leader"] = True


def quants():
    """Distinct quant labels in the catalog, ranked for the compare dropdown."""
    c = _conn()
    try:
        rows = [r["quant"] for r in c.execute("SELECT DISTINCT quant FROM benchmarks")]
        return sorted(rows, key=_quant_rank)
    finally:
        c.close()


_QUANT_ORDER = ["FP8", "NVFP4", "FP4", "FP16", "BF16", "FP32", "Q8_0", "Q6_K",
                "Q5_K_M", "Q5_0", "Q4_K_M", "Q4_0", "Q3_K_M", "Q2_K",
                "Q2", "Q4", "Q8", "INT4", "INT8", "native"]


def _quant_rank(q):
    try:
        return _QUANT_ORDER.index(q)
    except ValueError:
        return len(_QUANT_ORDER) + (0 if q else 999)
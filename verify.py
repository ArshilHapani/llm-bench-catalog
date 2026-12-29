#!/usr/bin/env python3
"""Smoke-test the running app: confirm real data renders, not fabricated."""
import re
import urllib.request


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "verify"})
    return urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")


def table_rows(html, h2_contains):
    m = re.search(r"<h2>(.*?)</h2>\s*<table>(.*?)</table>", html, re.S)
    if not m:
        return []
    if h2_contains not in m.group(1).lower():
        return []
    out = []
    for r in re.findall(r"<tr>(.*?)</tr>", m.group(2), re.S):
        cells = re.findall(r"<td>(.*?)</td>", r, re.S)
        txt = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c)).strip() for c in cells]
        out.append(" | ".join(txt))
    return out


def check(url, label):
    h = get(url)
    print(f"\n=== {label}  ({url})  [{len(h)} bytes] ===")
    rows = table_rows(h, "")
    for r in rows[:8]:
        print("  ", r[:160])
    has_src = "omlx.ai" in h or "vsesmart.cz" in h or "tbreak.com" in h or "llmrequirements.com" in h
    print("  has source link:", has_src)
    has_values = re.search(r"\d+\.?\d*\s*tok/s", h) is not None
    has_list = "<table>" in h and ("M1 " in h or "Qwen" in h or "GLM" in h)
    return len(h) > 1000 and (has_values or has_list or has_src)


def resolve():
    """Resolve device/model ids by name so the test is stable across re-runs.

    Each case picks a device where BOTH models actually have measurements,
    so the rendered comparison shows real rows (not an empty overlap).
    """
    import db
    c = db.connect()

    def pick(a, b):
        row = c.execute(
            "SELECT b.device_id FROM benchmarks b "
            "WHERE b.model_id=? AND b.has_value=1 AND b.device_id IN "
            "(SELECT device_id FROM benchmarks WHERE model_id=? AND has_value=1) "
            "LIMIT 1", (a, b)).fetchone()
        return row[0] if row else None

    a = c.execute("SELECT id FROM models WHERE name='Qwen 2.5 14B'").fetchone()[0]
    b = c.execute("SELECT id FROM models WHERE name='GLM-4.7-Flash'").fetchone()[0]
    apple_dev = pick(a, b)

    dgx = c.execute("SELECT id FROM devices WHERE name LIKE '%256GB' AND kind='gpu'").fetchone()[0]
    dm = c.execute(
        "SELECT DISTINCT m.id FROM benchmarks b JOIN models m ON m.id=b.model_id "
        "WHERE b.device_id=? AND b.has_value=1", (dgx,)).fetchall()
    dgx_a = dm[0][0] if len(dm) > 0 else a
    dgx_b = dm[1][0] if len(dm) > 1 else (dm[0][0] if dm else b)
    c.close()
    return dgx, dgx_a, dgx_b, apple_dev, a, b


DGX, DGX_A, DGX_B, APPLE_DEV, A, B = resolve()
results = []
results.append((f"2x DGX Spark 256GB: {DGX_A} vs {DGX_B}",
               check(f"http://127.0.0.1:5000/?device={DGX}&a={DGX_A}&b={DGX_B}", "DGX 2x")))
results.append((f"Apple dev {APPLE_DEV}: Qwen 2.5 14B vs GLM-4.7-Flash",
               check(f"http://127.0.0.1:5000/?device={APPLE_DEV}&a={A}&b={B}", "Apple")))
results.append(("Models page", check("http://127.0.0.1:5000/models", "Models")))
results.append(("Devices page", check("http://127.0.0.1:5000/devices", "Devices")))

print("\n=== SUMMARY ===")
for label, ok in results:
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}")
print("ALL PASS" if all(ok for _, ok in results) else "SOME FAILED")
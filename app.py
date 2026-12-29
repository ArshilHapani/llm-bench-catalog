#!/usr/bin/env python3
"""app.py - the comparison web app (Flask + Jinja2, stdlib sqlite3).

Routes
------
/                comparison page: pick device, model A, model B -> side-by-side
/models          model catalog
/devices         device catalog
/api/compare     JSON version of the comparison (for tooling)
/api/refresh     run the update pipeline and reload (dev convenience)

Run:  .venv/bin/python app.py   (binds 127.0.0.1:5000 by default)
"""

import os

from flask import Flask, request, jsonify, render_template, abort

import config
import db
import query
import update_catalog

app = Flask(__name__)
app.jinja_env.globals.update(last_updated=query.last_updated)


@app.route("/")
def index():
    dev = request.args.get("device")
    a = request.args.get("a")
    b = request.args.get("b")
    q = request.args.get("quant")
    compare = None
    if dev and a and b:
        compare = query.compare(int(dev), int(a), int(b), q)
    ctx = dict(
        compare=compare, q=q,
        devices=query.devices(), models=query.models(),
        quants=query.quants(), q_sel=q or "",
        sources=query.sources(),
        default_device=(compare["device"]["id"] if compare else (int(dev) if dev else None)),
        default_a=(compare["a"]["id"] if (compare and compare["a"]) else (int(a) if a else None)),
        default_b=(compare["b"]["id"] if (compare and compare["b"]) else (int(b) if b else None)),
    )
    if not (compare and compare["a"] and compare["b"]):
        d_id, a_id, b_id = query.default_comparison()
        if d_id and a_id and b_id:
            compare = query.compare(d_id, a_id, b_id, q)
        ctx.update(compare=compare)
        if not ctx["default_device"]:
            ctx["default_device"] = d_id
        if not ctx["default_a"]:
            ctx["default_a"] = a_id
        if not ctx["default_b"]:
            ctx["default_b"] = b_id
    return render_template("compare.html", **ctx)


@app.route("/models")
def models_page():
    return render_template("models.html",
                           models=query.models(),
                           families=query.families(),
                           counts=query.counts())


@app.route("/devices")
def devices_page():
    return render_template("devices.html",
                           devices=query.devices(),
                           counts=query.counts())


@app.route("/api/compare")
def api_compare():
    dev = request.args.get("device", type=int)
    a = request.args.get("a", type=int)
    b = request.args.get("b", type=int)
    q = request.args.get("quant")
    if not (dev and a and b):
        return jsonify({"error": "need device, a, b"}), 400
    comp = query.compare(dev, a, b, q)
    if not comp["a"] or not comp["b"]:
        return jsonify({"error": "model not found"}), 404
    return jsonify({
        "device": comp["device"]["name"],
        "model_a": _model_json(comp["a"]),
        "model_b": _model_json(comp["b"]),
        "rows": comp["rows"],
        "last_updated": query.last_updated(),
    })


@app.route("/api/models")
def api_models():
    q = request.args.get("q", "")
    fam = request.args.get("family")
    rows = query.models(q=q, family=fam)
    return jsonify([dict(id=r["id"], name=r["name"], family=r["family"],
                         params=r["params"], kind=r["kind"]) for r in rows])


@app.route("/api/refresh", methods=["POST"])
def api_refresh():
    try:
        out = _run_update()
        return jsonify({"ok": True, **out})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


def _model_json(m):
    if not m:
        return None
    return dict(id=m["id"], name=m["name"], family=m["family"],
                params=m["params"], kind=m["kind"])


def _run_update():
    import update_catalog as uc
    uc.main()
    return {"last_updated": query.last_updated(), **query.counts()}


def main():
    db.init_db()
    host, port = config.WEB_HOST, config.WEB_PORT
    print(f"Serving on http://{host}:{port}")
    app.run(host=host, port=port, debug=False)


if __name__ == "__main__":
    main()
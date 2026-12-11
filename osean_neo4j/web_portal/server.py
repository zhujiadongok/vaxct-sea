"""
OSEAN SEA-CDM web portal (real HTML UI for paper screenshots).

  cd osean_neo4j/web_portal
  python server.py

Then open http://127.0.0.1:8080
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

from flask import Flask, jsonify, make_response, render_template, request, send_file

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]  # repo root (he/)
sys.path.insert(0, str(ROOT / "osean_neo4j"))
sys.path.insert(0, str(ROOT / "osean_kg"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")  # before pyplot; avoid Tk crash in request threads

from sea_cdm_flow_graph import (  # noqa: E402
    POS,
    _AX_BOX,
    _NODE_H,
    _NODE_W,
    _XLIM_UI,
    _YLIM_UI,
    render_sea_cdm_figure,
)
import matplotlib.pyplot as plt  # noqa: E402

from data import (  # noqa: E402
    DISPLAY,
    PORTAL_MODE,
    TABLES,
    V14,
    ae_bundle,
    counts_for_nct,
    design_query_options,
    design_recommend,
    design_recommend_query,
    load_catalog,
    related_trials,
    search_options,
    search_studies,
    slice_table,
    study_meta,
    warm_portal_cache,
)

app = Flask(__name__, static_folder="static", template_folder="templates")


@app.get("/")
def index():
    resp = make_response(
        render_template(
            "index.html",
            portal_mode=PORTAL_MODE,
            is_phases=PORTAL_MODE in {"phases", "isolation", "phases_isolation"},
        )
    )
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    return resp


@app.get("/api/config")
def api_config():
    return jsonify(
        {
            "mode": PORTAL_MODE,
            "sea_cdm_root": str(V14),
            "is_phases": PORTAL_MODE in {"phases", "isolation", "phases_isolation"},
        }
    )


@app.get("/api/search/options")
def api_search_options():
    return jsonify(search_options())


@app.get("/api/search")
def api_search():
    return jsonify(
        search_studies(
            keyword=(request.args.get("keyword") or "").strip(),
            condition=(request.args.get("condition") or "").strip(),
            vaccine=(request.args.get("vaccine") or "").strip(),
            violin=(request.args.get("violin") or "").strip(),
            vo_id=(request.args.get("vo_id") or "").strip(),
            phase=(request.args.get("phase") or "").strip(),
            study_type=(request.args.get("study_type") or "").strip(),
            enrollment=(request.args.get("enrollment") or "").strip(),
            status=(request.args.get("status") or "").strip(),
            has_vo=(request.args.get("has_vo") or "all").strip(),
            cohort=(request.args.get("cohort") or "all").strip(),
            page=int(request.args.get("page") or 1),
            page_size=int(request.args.get("page_size") if request.args.get("page_size") not in (None, "") else 20),
        )
    )


@app.get("/api/catalog")
def api_catalog():
    default_vo = "all" if PORTAL_MODE in {"phases", "isolation", "phases_isolation"} else "with_vo"
    filt = (request.args.get("vo") or default_vo).strip()
    cat = load_catalog()
    if filt == "with_vo":
        cat = cat[cat["has_vo"] == True]  # noqa: E712
    elif filt == "without_vo":
        cat = cat[cat["has_vo"] != True]  # noqa: E712
    elif filt == "drug":
        if "is_drug" in cat.columns:
            cat = cat[cat["is_drug"].astype(str) == "1"]
        else:
            cat = cat.iloc[0:0]
    elif filt == "consent":
        if "has_informed_consent_doc" in cat.columns:
            cat = cat[cat["has_informed_consent_doc"].astype(str) == "1"]
        else:
            cat = cat.iloc[0:0]
    elif filt == "ae":
        if "has_ae_reported" in cat.columns:
            cat = cat[cat["has_ae_reported"].astype(str) == "1"]
        else:
            cat = cat.iloc[0:0]
    cols = ["nct_id", "study_name", "label", "has_vo", "arch_vo"]
    for extra in ("is_drug", "has_ae_reported", "has_informed_consent_doc", "disease_conditions", "phase"):
        if extra in cat.columns:
            cols.append(extra)
    rows = cat[cols].fillna("").to_dict(orient="records")
    return jsonify({"n": len(rows), "items": rows})


@app.get("/api/phases/overview")
def api_phases_overview():
    if PORTAL_MODE not in {"phases", "isolation", "phases_isolation"}:
        return jsonify({"ok": False, "note": "Not in PHASES mode"}), 404
    from phases import cohort_overview

    return jsonify({"ok": True, **cohort_overview()})


@app.get("/api/nct/<nct>")
def api_nct(nct: str):
    return jsonify(study_meta(nct))


@app.get("/api/nct/<nct>/counts")
def api_counts(nct: str):
    return jsonify(counts_for_nct(nct))


@app.get("/api/nct/<nct>/table/<name>")
def api_table(nct: str, name: str):
    if name not in TABLES:
        return jsonify({"error": "unknown table"}), 404
    limit = int(request.args.get("limit") or 50)
    df = slice_table(name, nct, limit=limit)
    return jsonify(
        {
            "table": name,
            "display": DISPLAY.get(name, name),
            "n": len(df),
            "columns": list(df.columns),
            "rows": df.fillna("").to_dict(orient="records"),
        }
    )


@app.get("/api/nct/<nct>/figure.png")
def api_figure(nct: str):
    selected = request.args.get("selected") or None
    # Always use server counts (memory/disk cached). Ignore all-zero client
    # payloads so the figure never sticks on ∅ 0 after a fast placeholder.
    counts = None
    raw = request.args.get("counts")
    if raw:
        try:
            import json

            parsed = {str(k): int(v) for k, v in json.loads(raw).items()}
            if any(v > 0 for v in parsed.values()):
                counts = parsed
        except Exception:
            counts = None
    if counts is None:
        counts = counts_for_nct(nct)
    fig = render_sea_cdm_figure(counts, selected=selected, paper=False)
    buf = io.BytesIO()
    try:
        fig.savefig(buf, format="png", dpi=140, facecolor="#FFFFFF")
    finally:
        plt.close(fig)
    buf.seek(0)
    return send_file(buf, mimetype="image/png")


@app.get("/api/layout")
def api_layout():
    """Node positions + hit boxes for click mapping (figure axes coords)."""
    nodes = []
    for key, (x, y) in POS.items():
        nodes.append(
            {
                "key": key,
                "label": DISPLAY.get(key, key),
                "x": x,
                "y": y,
                "w": _NODE_W,
                "h": _NODE_H,
            }
        )
    return jsonify(
        {
            "ax": list(_AX_BOX),
            "xlim": list(_XLIM_UI),
            "ylim": list(_YLIM_UI),
            "nodes": nodes,
            "tables": TABLES,
        }
    )


@app.get("/api/nct/<nct>/related")
def api_related(nct: str):
    mode = (request.args.get("mode") or "exact").strip()
    limit = int(request.args.get("limit") or 80)
    return jsonify(related_trials(nct, mode=mode, limit=limit))


@app.get("/api/nct/<nct>/ae")
def api_ae(nct: str):
    top_n = int(request.args.get("top_n") or 15)
    return jsonify(ae_bundle(nct, top_n=top_n))


@app.get("/api/nct/<nct>/design")
def api_design(nct: str):
    method = (request.args.get("method") or "ontsim_knn").strip()
    k = int(request.args.get("k") or 20)
    return jsonify(design_recommend(nct, method=method, k=k))


@app.get("/api/design/options")
def api_design_options():
    return jsonify(design_query_options())


@app.get("/api/design/recommend")
def api_design_query():
    method = (request.args.get("method") or "ontsim_knn").strip()
    k = int(request.args.get("k") or 20)
    return jsonify(
        design_recommend_query(
            disease=(request.args.get("disease") or "").strip(),
            phase=(request.args.get("phase") or "").strip(),
            purpose=(request.args.get("purpose") or "").strip(),
            arch_vo=(request.args.get("arch_vo") or "").strip(),
            vo_platform=(request.args.get("vo_platform") or "").strip(),
            route=(request.args.get("route") or "unknown").strip(),
            method=method,
            k=k,
            nct=(request.args.get("nct") or "").strip(),
            intervention_type=(request.args.get("intervention_type") or "").strip(),
        )
    )


if __name__ == "__main__":
    import os

    # Pick up HTML/CSS edits without a full restart (debug stays off).
    app.config["TEMPLATES_AUTO_RELOAD"] = True
    app.jinja_env.auto_reload = True
    host = os.environ.get("OSEAN_PORTAL_HOST", "127.0.0.1")
    port = int(os.environ.get("OSEAN_PORTAL_PORT", "8080"))
    mode = os.environ.get("OSEAN_PORTAL_MODE", "vaccine")
    sea = os.environ.get("OSEAN_SEA_CDM_ROOT", "")
    print(f"OSEAN portal ({mode}) → http://{host}:{port}")
    if sea:
        print(f"  SEA-CDM root: {sea}")
    import threading

    threading.Thread(target=warm_portal_cache, daemon=True, name="portal-warm").start()
    app.run(host=host, port=port, debug=False, threaded=True)

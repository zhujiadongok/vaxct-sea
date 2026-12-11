"""NCT / SEA-CDM table access for the web portal (no Streamlit)."""

from __future__ import annotations

import os
import re
import threading
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_SEA = ROOT / "SEA-CDM AACT vaccine remapped" / "v1.4"
# Override for CT-SEA-PHASES etc.: set OSEAN_SEA_CDM_ROOT to a portal/ table folder
V14 = Path(os.environ.get("OSEAN_SEA_CDM_ROOT", str(_DEFAULT_SEA))).expanduser().resolve()
_VO_ENV = os.environ.get("OSEAN_VO_MAP", "").strip()
VO_MAP = Path(_VO_ENV).expanduser().resolve() if _VO_ENV else (
    ROOT / "osean_kg" / "ckpts" / "sea_ml_v14" / "disease_vo_map.csv"
)
PROFILE = V14 / "study_context_profile.csv"
_ARM_ENV = os.environ.get("OSEAN_ARM_AE_INDEX", "").strip()
ARM = Path(_ARM_ENV).expanduser().resolve() if _ARM_ENV else (
    ROOT / "osean_kg" / "ckpts" / "sea_ml_v14" / "arm_ae_index.csv.gz"
)
PORTAL_MODE = (os.environ.get("OSEAN_PORTAL_MODE") or "vaccine").strip().lower()

TABLES = [
    "study",
    "experiment",
    "documentation",
    "subject",
    "groups",
    "interventions",
    "material",
    "occurrence",
    "sample",
    "assay",
    "results",
    "analysis",
    "provider",
    "site",
    "ontology",
]

LARGE = {"occurrence", "results", "groups"}

DISPLAY = {
    "study": "Study",
    "experiment": "Experiment",
    "assay": "Assay",
    "analysis": "Analysis",
    "interventions": "Intervention",
    "occurrence": "Occurrence",
    "subject": "Subject",
    "sample": "Sample",
    "groups": "Group",
    "material": "Material",
    "results": "Result",
    "ontology": "Ontology",
    "documentation": "Documentation",
    "provider": "Provider",
    "site": "Site",
}


def norm_nct(raw: str) -> str:
    s = (raw or "").strip().upper()
    m = re.search(r"NCT\d+", s)
    return m.group(0) if m else s


def _nct_from_study_id(study_id: str) -> str:
    m = re.search(r"NCT\d+", str(study_id or "").upper())
    return m.group(0) if m else ""


@lru_cache(maxsize=1)
def load_vo_map() -> pd.DataFrame:
    # PHASES / non-vaccine modes: do not require VO grounding
    if PORTAL_MODE in {"phases", "isolation", "phases_isolation"}:
        return pd.DataFrame(columns=["nct_id", "arch_vo"])
    if not VO_MAP.exists():
        return pd.DataFrame(columns=["nct_id", "arch_vo"])
    return pd.read_csv(VO_MAP, dtype=str)


@lru_cache(maxsize=1)
def load_profile() -> pd.DataFrame:
    if not PROFILE.exists():
        return pd.DataFrame()
    return pd.read_csv(PROFILE, dtype=str)


@lru_cache(maxsize=1)
def load_catalog() -> pd.DataFrame:
    study = pd.read_csv(
        V14 / "study.csv",
        dtype=str,
        usecols=lambda c: c in {"study_id", "study_name", "reference_id"},
    )
    rows = []
    for _, r in study.iterrows():
        nct = norm_nct(str(r.get("reference_id") or "")) or _nct_from_study_id(
            str(r.get("study_id") or "")
        )
        if not nct:
            continue
        name = str(r.get("study_name") or "").strip()
        short = (name[:72] + "…") if len(name) > 72 else name
        rows.append(
            {
                "nct_id": nct,
                "study_name": name,
                "label": f"{nct} — {short}" if short else nct,
            }
        )
    cat = (
        pd.DataFrame(rows)
        .drop_duplicates(subset=["nct_id"])
        .sort_values("nct_id")
        .reset_index(drop=True)
    )
    vo = load_vo_map()
    if not vo.empty and "arch_vo" in vo.columns:
        vo = vo.copy()
        vo["nct_id"] = vo["nct_id"].astype(str).str.upper()
        has_vo = set(
            vo.loc[vo["arch_vo"].fillna("").astype(str).str.startswith("VO_"), "nct_id"]
        )
        cat["has_vo"] = cat["nct_id"].isin(has_vo)
        arch = vo.groupby("nct_id")["arch_vo"].apply(
            lambda s: ";".join(sorted({x for x in s.dropna() if str(x).startswith("VO_")}))
        )
        cat = cat.merge(arch.rename("arch_vo"), left_on="nct_id", right_index=True, how="left")
    else:
        cat["has_vo"] = False
        cat["arch_vo"] = ""

    prof = load_profile()
    if not prof.empty and "nct_id" in prof.columns:
        keep = [
            c
            for c in (
                "nct_id",
                "disease_conditions",
                "vaccine_type_vo_id",
                "phase",
                "primary_purpose",
                "study_type",
                "enrollment",
                "overall_status",
                "specific_vaccine_name",
                "specific_vaccine_type",
                "violin_vaccine_entity",
            )
            if c in prof.columns
        ]
        p = prof[keep].copy()
        p["nct_id"] = p["nct_id"].astype(str).str.upper()
        p = p.drop_duplicates(subset=["nct_id"])
        cat = cat.merge(p, on="nct_id", how="left")

    if PORTAL_MODE in {"phases", "isolation", "phases_isolation"}:
        try:
            from phases import load_flags

            fl = load_flags()
            if not fl.empty:
                keep_f = [
                    c
                    for c in (
                        "nct_id",
                        "is_drug",
                        "has_ae_reported",
                        "has_informed_consent_doc",
                    )
                    if c in fl.columns
                ]
                cat = cat.merge(fl[keep_f], on="nct_id", how="left")
        except Exception:
            pass
        for c in ("is_drug", "has_ae_reported", "has_informed_consent_doc"):
            if c not in cat.columns:
                cat[c] = "0"
    return cat


def study_meta(nct: str) -> dict:
    nct = norm_nct(nct)
    cat = load_catalog()
    row = cat[cat["nct_id"] == nct]
    if row.empty:
        return {"nct_id": nct, "found": False}
    r = row.iloc[0]
    vo = load_vo_map()
    how = ""
    arch = str(r.get("arch_vo") or "")
    if not vo.empty:
        hit = vo[vo["nct_id"].astype(str).str.upper() == nct]
        if not hit.empty:
            arch = str(hit.iloc[0].get("arch_vo") or arch)
            how = str(hit.iloc[0].get("how") or "")
    return {
        "nct_id": nct,
        "found": True,
        "study_name": str(r.get("study_name") or ""),
        "arch_vo": arch,
        "how": how,
        "phase": str(r.get("phase") or ""),
        "disease_conditions": str(r.get("disease_conditions") or ""),
        "vaccine_type_vo_id": str(r.get("vaccine_type_vo_id") or ""),
        "primary_purpose": str(r.get("primary_purpose") or ""),
        "has_vo": bool(r.get("has_vo")),
    }


def _row_mentions_nct(df: pd.DataFrame, nct: str) -> pd.Series:
    if df.empty:
        return pd.Series(dtype=bool)
    id_cols = [
        c
        for c in df.columns
        if c.endswith("_id") or c in ("material", "comments", "reference_id")
    ]
    if not id_cols:
        id_cols = list(df.columns)
    mask = pd.Series(False, index=df.index)
    for c in id_cols:
        mask = mask | df[c].fillna("").str.contains(nct, regex=False)
    return mask


@lru_cache(maxsize=32)
def load_table(name: str) -> pd.DataFrame:
    if name == "provider":
        return pd.DataFrame(
            columns=[
                "provider_id",
                "provider_type",
                "provider_role",
                "provider_sponsor",
            ]
        )
    if name == "site":
        return pd.DataFrame(columns=["site_id", "site_name", "site_type", "site_country_id"])
    path = V14 / f"{name}.csv"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, dtype=str, low_memory=False)


_NCT_FIND = re.compile(r"NCT\d+", re.I)
_INDEX_LOCK = threading.Lock()
_PREVIEW_ROWS = {
    "occurrence": 500,
    "results": 100,
    "groups": 100,
}


def _id_columns(df: pd.DataFrame) -> list[str]:
    id_cols = [
        c
        for c in df.columns
        if c.endswith("_id") or c in ("material", "comments", "reference_id")
    ]
    return id_cols or list(df.columns)


def _nct_pairs(df: pd.DataFrame) -> pd.DataFrame:
    """Row index + NCT pairs, matching the old contains() scan across ID columns."""
    if df.empty:
        return pd.DataFrame(columns=["index", "_nct"])
    frames: list[pd.DataFrame] = []
    for c in _id_columns(df):
        found = df[c].fillna("").astype(str).str.upper().str.findall(_NCT_FIND)
        exploded = found.explode().dropna()
        exploded = exploded[exploded.astype(str).str.len() > 0]
        if exploded.empty:
            continue
        frames.append(pd.DataFrame({"_nct": exploded.astype(str).str.upper()}, index=exploded.index))
    if not frames:
        return pd.DataFrame(columns=["index", "_nct"])
    pairs = pd.concat(frames).reset_index()
    pairs = pairs.drop_duplicates(subset=["index", "_nct"])
    return pairs.sort_values(["index", "_nct"], kind="mergesort")


def _count_cap(table: str) -> int:
    return 2_000 if table in LARGE else 10_000


def _preview_cap(table: str) -> int:
    return int(_PREVIEW_ROWS.get(table, 100))


def _preview_from_pairs(df: pd.DataFrame, pairs: pd.DataFrame, preview_n: int) -> dict[str, list[dict]]:
    preview: dict[str, list[dict]] = {}
    if pairs.empty:
        return preview
    filled = df.fillna("")
    for nct, sub in pairs.groupby("_nct", sort=False):
        idxs = sub["index"].tolist()[:preview_n]
        preview[str(nct).upper()] = filled.loc[idxs].to_dict(orient="records")
    return preview


def _index_from_frame(name: str, df: pd.DataFrame) -> dict:
    preview_n = _preview_cap(name)
    if df.empty:
        return {"counts": {}, "preview": {}, "columns": list(df.columns)}
    pairs = _nct_pairs(df)
    if pairs.empty:
        return {"counts": {}, "preview": {}, "columns": list(df.columns)}
    counts = {str(k).upper(): int(v) for k, v in pairs.groupby("_nct").size().items()}
    preview = _preview_from_pairs(df, pairs, preview_n)
    return {"counts": counts, "preview": preview, "columns": list(df.columns)}


def _index_large_csv(name: str, path: Path) -> dict:
    preview_n = _preview_cap(name)
    counts: dict[str, int] = defaultdict(int)
    preview: dict[str, list[dict]] = defaultdict(list)
    columns: list[str] = []
    for chunk in pd.read_csv(path, dtype=str, chunksize=150_000, low_memory=False):
        if not columns:
            columns = list(chunk.columns)
        pairs = _nct_pairs(chunk)
        if pairs.empty:
            continue
        for key, n in pairs.groupby("_nct").size().items():
            counts[str(key).upper()] += int(n)
        filled = chunk.fillna("")
        for nct, sub in pairs.groupby("_nct", sort=False):
            key = str(nct).upper()
            have = preview[key]
            room = preview_n - len(have)
            if room <= 0:
                continue
            idxs = sub["index"].tolist()[:room]
            have.extend(filled.loc[idxs].to_dict(orient="records"))
    return {"counts": dict(counts), "preview": dict(preview), "columns": columns}


@lru_cache(maxsize=16)
def _portal_table_index_uncached(name: str) -> dict:
    path = V14 / f"{name}.csv"
    if not path.exists():
        return {"counts": {}, "preview": {}, "columns": []}
    # Keep smaller tables in pandas memory; stream the ~1GB results file once.
    if name == "results":
        return _index_large_csv(name, path)
    df = load_table(name) if name not in LARGE else pd.read_csv(path, dtype=str, low_memory=False)
    return _index_from_frame(name, df)


def portal_table_index(name: str) -> dict:
    with _INDEX_LOCK:
        return _portal_table_index_uncached(name)


def slice_table(name: str, nct: str, limit: int = 100) -> pd.DataFrame:
    nct = norm_nct(nct)
    if name == "ontology":
        df = load_table("ontology")
        return df.head(limit)
    if name in ("provider", "site"):
        return load_table(name)

    path = V14 / f"{name}.csv"
    if not path.exists():
        return pd.DataFrame()

    idx = portal_table_index(name)
    rows = list(idx.get("preview", {}).get(nct, []))
    cols = idx.get("columns") or []
    if rows:
        return pd.DataFrame(rows).head(limit)
    if not cols:
        cols = list(pd.read_csv(path, dtype=str, nrows=0).columns)
    return pd.DataFrame(columns=cols)


def counts_for_nct(nct: str) -> dict[str, int]:
    """Per-table row counts from the one-time NCT index."""
    nct = norm_nct(nct)
    out: dict[str, int] = {t: 0 for t in TABLES}
    for table in TABLES:
        if table in ("provider", "site"):
            continue
        if table == "ontology":
            out[table] = int(len(load_table("ontology")))
            continue
        raw = int(portal_table_index(table).get("counts", {}).get(nct, 0))
        out[table] = min(raw, _count_cap(table))
    return out


def warm_portal_cache() -> None:
    """Build NCT indexes once so opening a study does not rescan huge CSVs."""
    print("Warming portal NCT indexes…", flush=True)
    load_catalog()
    load_vo_map()
    for name in TABLES:
        if name in ("provider", "site"):
            continue
        if name == "ontology":
            load_table("ontology")
            continue
        portal_table_index(name)
        print(f"  indexed {name}", flush=True)
    if PORTAL_MODE not in {"phases", "isolation", "phases_isolation"}:
        _load_arm()
        try:
            _ae_model_bundle()
            print("  loaded AE Model B", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"  AE model warmup skipped: {exc}", flush=True)
    print("Portal NCT indexes ready.", flush=True)


def _disease_bucket(text: str) -> str:
    try:
        from sea_ml import disease_bucket

        return disease_bucket(text)
    except Exception:
        t = (text or "").lower()
        for key in (
            "covid",
            "influenza",
            "pneumococcal",
            "meningococcal",
            "hepatitis",
            "hpv",
            "rsv",
            "malaria",
            "zoster",
            "rotavirus",
            "cancer",
        ):
            if key in t:
                return key
        return "other"


def analysis_context(nct: str) -> dict:
    meta = study_meta(nct)
    vo = str(meta.get("arch_vo") or "").split(";")[0].strip()
    platform = str(meta.get("vaccine_type_vo_id") or "")
    if not platform.startswith("VO_"):
        platform = vo
    disease_raw = str(meta.get("disease_conditions") or "")
    return {
        **meta,
        "arch_vo": vo,
        "vo_platform": platform,
        "disease": _disease_bucket(disease_raw),
        "disease_raw": disease_raw,
        "purpose": str(meta.get("primary_purpose") or "PREVENTION") or "PREVENTION",
        "phase": str(meta.get("phase") or "unknown"),
    }


def related_trials(nct: str, mode: str = "exact", limit: int = 80) -> dict:
    """Exact VO match vs ontology-expanded related trials (same as Streamlit story)."""
    if PORTAL_MODE in {"phases", "isolation", "phases_isolation"}:
        from phases import related_trials_phases

        return related_trials_phases(nct, mode=mode, limit=limit)

    ctx = analysis_context(nct)
    vo = ctx["arch_vo"]
    vo_map = load_vo_map()
    if not vo or not vo.startswith("VO_") or vo_map.empty:
        return {
            "vo": vo,
            "mode": mode,
            "exact_n": 0,
            "ontology_n": 0,
            "delta": 0,
            "rows": [],
            "note": "No VO grounding",
        }

    vo_map = vo_map.copy()
    vo_map["nct_id"] = vo_map["nct_id"].astype(str).str.upper()
    exact = set(vo_map.loc[vo_map["arch_vo"] == vo, "nct_id"])
    expanded = set(_expand_vo_ids(vo))
    ont = set(vo_map.loc[vo_map["arch_vo"].isin(expanded), "nct_id"])
    only_ont = ont - exact
    hits = sorted(exact if mode != "ontology" else ont)
    self_nct = ctx["nct_id"]
    hits = [x for x in hits if x != self_nct][:limit]
    cat = load_catalog().set_index("nct_id")
    rows = []
    for x in hits:
        name = str(cat.loc[x, "study_name"]) if x in cat.index else ""
        rows.append(
            {
                "nct_id": x,
                "study_name": name,
                "arch_vo": vo if x in exact else str(
                    vo_map.loc[vo_map["nct_id"] == x, "arch_vo"].iloc[0]
                    if (vo_map["nct_id"] == x).any()
                    else ""
                ),
                "added_by_ontology": x in only_ont,
            }
        )
    return {
        "vo": vo,
        "mode": mode,
        "exact_n": len(exact),
        "ontology_n": len(ont),
        "delta": len(ont) - len(exact),
        "only_ontology_n": len(only_ont),
        "rows": rows,
        "note": "",
    }


@lru_cache(maxsize=1)
def _load_arm() -> pd.DataFrame:
    if not ARM.exists():
        return pd.DataFrame()
    df = pd.read_csv(ARM, dtype=str, compression="gzip")
    if "nct_id" in df.columns:
        df = df.copy()
        df["nct_id"] = df["nct_id"].astype(str).str.upper()
    return df


@lru_cache(maxsize=1)
def _ae_model_bundle() -> dict:
    from sea_ml import load_bundle

    return load_bundle(ROOT / "osean_kg" / "ckpts" / "sea_ml_v14")


@lru_cache(maxsize=256)
def _expand_vo_ids(vo: str) -> tuple[str, ...]:
    try:
        from vo_query_structure import expand_query_vo_ids

        expanded = expand_query_vo_ids(vo, include_descendants=True, descendant_depth=3)
        return tuple(sorted(expanded))
    except Exception:
        return (vo,)


def ae_bundle(nct: str, top_n: int = 15) -> dict:
    """Reported AEs (arm index or Occurrence) + Model B predictions."""
    if PORTAL_MODE in {"phases", "isolation", "phases_isolation"}:
        from phases import ae_bundle_phases

        return ae_bundle_phases(nct, top_n=top_n)

    ctx = analysis_context(nct)
    nct = ctx["nct_id"]
    reported_rows: list[dict] = []
    reported_source = ""

    arm = _load_arm()
    if not arm.empty and "nct_id" in arm.columns:
        hit = arm[arm["nct_id"] == nct].copy()
        if not hit.empty:
            reported_source = "arm_ae_index"
            if {"ae_term", "arm_role"}.issubset(hit.columns):
                if "row_count" in hit.columns:
                    hit["row_count"] = pd.to_numeric(hit["row_count"], errors="coerce").fillna(0)
                    top = (
                        hit.groupby(["ae_term", "arm_role"], dropna=False, as_index=False)["row_count"]
                        .sum()
                        .rename(columns={"row_count": "rows"})
                    )
                else:
                    top = (
                        hit.groupby(["ae_term", "arm_role"], dropna=False)
                        .size()
                        .reset_index(name="rows")
                    )
                top = top.sort_values("rows", ascending=False).head(40)
                reported_rows = top.to_dict(orient="records")
            else:
                reported_rows = hit.head(40).to_dict(orient="records")

    if not reported_rows:
        occ = slice_table("occurrence", nct, limit=200)
        if not occ.empty:
            reported_source = "occurrence"
            name_col = "occurrence_name" if "occurrence_name" in occ.columns else occ.columns[0]
            vc = occ[name_col].fillna("").astype(str).value_counts().head(40)
            reported_rows = [{"ae_term": k, "arm_role": "", "rows": int(v)} for k, v in vc.items() if k]

    predicted: list[dict] = []
    pred_note = ""
    vo = ctx["arch_vo"]
    if vo.startswith("VO_"):
        try:
            from sea_ml import predict_aes_query
            from vo_architecture import ontology_node

            bundle = _ae_model_bundle()
            pred = predict_aes_query(
                bundle["models"]["B"],
                bundle["labels"],
                vo=vo,
                vo_platform=ctx["vo_platform"],
                arm_role="vaccine",
                route="(any)",
                dose="(any)",
                sex="(any)",
                older=None,
                child=None,
                disease=ctx["disease"],
                top_n=top_n,
            )
            predicted = pred.fillna("").to_dict(orient="records")
            lab = (ontology_node(vo) or {}).get("label", vo)
            pred_note = f"{lab} ({vo}) · disease≈{ctx['disease']} · arm=vaccine"
        except Exception as exc:  # noqa: BLE001
            pred_note = f"AE model unavailable: {exc}"
    else:
        pred_note = "No VO on this NCT — skip AE prediction."

    return {
        "nct_id": nct,
        "reported": reported_rows,
        "reported_source": reported_source,
        "reported_note": (
            ""
            if reported_rows
            else "No reported AE rows for this NCT in arm index / occurrence."
        ),
        "predicted": predicted,
        "predicted_note": pred_note,
        "context": {
            "vo": vo,
            "vo_platform": ctx["vo_platform"],
            "disease": ctx["disease"],
            "phase": ctx["phase"],
        },
    }


def _vo_label(vid: str) -> str:
    vid = str(vid or "").strip()
    if not vid:
        return ""
    try:
        from vo_architecture import ontology_node

        lab = str((ontology_node(vid) or {}).get("label") or "").strip()
        if lab and lab != vid:
            return f"{lab} ({vid})"
    except Exception:
        pass
    return vid


def design_query_options() -> dict:
    """Dropdown values for user-driven design recommendation."""
    if PORTAL_MODE in {"phases", "isolation", "phases_isolation"}:
        from phases import design_query_options_phases

        return design_query_options_phases()

    try:
        from ctr.infer import load_bundle
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "note": f"CTR bundle not available: {exc}"}
    try:
        bundle = load_bundle()
    except FileNotFoundError:
        return {"ok": False, "note": "Missing CTR studies under ckpts/sea_ml_v14/ctr/optimize/"}

    studies = bundle["studies"]
    diseases = sorted({d for d in studies["disease"].astype(str) if d and d != "nan"})
    phases = sorted({p for p in studies["phase"].astype(str) if p and p not in {"unknown", "nan", ""}})
    purposes = sorted(
        {p for p in studies["primary_purpose"].astype(str) if p and p not in {"unknown", "nan", ""}}
    )
    vos = sorted({v for v in studies["arch_vo"].astype(str) if str(v).startswith("VO_")})
    platforms = sorted({v for v in studies["vo_platform"].astype(str) if str(v).startswith("VO_")})
    vo_items = [{"id": v, "label": _vo_label(v)} for v in vos]
    plat_items = [{"id": v, "label": _vo_label(v)} for v in (platforms or vos)]
    return {
        "ok": True,
        "mode": "vaccine",
        "diseases": diseases,
        "phases": phases,
        "purposes": purposes or ["PREVENTION", "TREATMENT"],
        "vaccines": vo_items,
        "platforms": plat_items,
        "methods": ["ontsim_knn", "exact_knn", "hist_gbdt"],
    }


def design_recommend_query(
    *,
    disease: str,
    phase: str,
    purpose: str,
    arch_vo: str,
    vo_platform: str = "",
    route: str = "unknown",
    method: str = "ontsim_knn",
    k: int = 20,
    nct: str = "",
    intervention_type: str = "",
) -> dict:
    """Recommend design from user-selected conditions (not only the open NCT)."""
    if PORTAL_MODE in {"phases", "isolation", "phases_isolation"}:
        from phases import design_recommend_phases_query

        return design_recommend_phases_query(
            disease=disease,
            phase=phase,
            purpose=purpose,
            intervention_type=intervention_type,
            method=method or "feature_knn",
            k=k,
        )

    vo = str(arch_vo or "").strip()
    if not vo.startswith("VO_"):
        return {
            "ok": False,
            "note": "Pick a vaccine / Material VO before recommending.",
            "recommendation": {},
            "support": [],
        }
    try:
        from ctr.infer import load_bundle, recommend_design
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "note": f"CTR bundle not available: {exc}", "recommendation": {}, "support": []}
    try:
        bundle = load_bundle()
    except FileNotFoundError:
        return {
            "ok": False,
            "note": "Missing CTR studies under ckpts/sea_ml_v14/ctr/optimize/",
            "recommendation": {},
            "support": [],
        }

    studies = bundle["studies"]
    diseases = sorted({d for d in studies["disease"].unique() if d})
    phases = sorted({p for p in studies["phase"].unique() if p and p != "unknown"})
    disease_n = disease if disease in diseases else (diseases[0] if diseases else "other")
    phase_n = phase if phase in phases else (phases[0] if phases else "PHASE3")
    purpose_n = purpose if purpose not in ("", "nan", "None", None) else "PREVENTION"
    platform = vo_platform if str(vo_platform).startswith("VO_") else vo

    try:
        out = recommend_design(
            disease=disease_n,
            arch_vo=vo,
            vo_platform=platform,
            phase=phase_n,
            primary_purpose=purpose_n,
            route=route or "unknown",
            method=method,
            label_setting="A",
            k=k,
        )
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "note": f"Recommend failed: {exc}", "recommendation": {}, "support": []}

    rec = out.get("recommendation") or {}
    support = out.get("support") or []
    if isinstance(support, pd.DataFrame):
        support = support.head(20).fillna("").to_dict(orient="records")
    elif isinstance(support, list):
        support = support[:20]

    return {
        "ok": True,
        "note": "",
        "query": {
            "nct_id": nct or "USER_QUERY",
            "disease": disease_n,
            "phase": phase_n,
            "purpose": purpose_n,
            "arch_vo": vo,
            "vo_platform": platform,
            "method": method,
        },
        "recommendation": rec if isinstance(rec, dict) else {"value": rec},
        "paper_field_mean_acc": out.get("paper_field_mean_acc"),
        "support": support,
    }


def design_recommend(
    nct: str,
    *,
    method: str = "ontsim_knn",
    k: int = 20,
) -> dict:
    """CTR design recommendation for this NCT’s context."""
    if PORTAL_MODE in {"phases", "isolation", "phases_isolation"}:
        from phases import design_recommend_phases

        return design_recommend_phases(nct, method=method or "feature_knn", k=k)

    ctx = analysis_context(nct)
    vo = ctx["arch_vo"]
    if not vo.startswith("VO_"):
        return {
            "ok": False,
            "note": "No VO on this NCT — pick a study with VO grounding.",
            "recommendation": {},
            "support": [],
        }
    try:
        from ctr.infer import load_bundle, recommend_design
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "note": f"CTR bundle not available: {exc}", "recommendation": {}, "support": []}

    try:
        bundle = load_bundle()
    except FileNotFoundError:
        return {
            "ok": False,
            "note": "Missing CTR studies under ckpts/sea_ml_v14/ctr/optimize/",
            "recommendation": {},
            "support": [],
        }

    studies = bundle["studies"]
    diseases = sorted({d for d in studies["disease"].unique() if d})
    phases = sorted({p for p in studies["phase"].unique() if p and p != "unknown"})
    disease = ctx["disease"] if ctx["disease"] in diseases else (diseases[0] if diseases else "other")
    phase = ctx["phase"] if ctx["phase"] in phases else (phases[0] if phases else "PHASE3")
    purpose = ctx["purpose"] if ctx["purpose"] not in ("", "nan", "None") else "PREVENTION"
    platform = ctx["vo_platform"] if str(ctx["vo_platform"]).startswith("VO_") else vo

    try:
        out = recommend_design(
            disease=disease,
            arch_vo=vo,
            vo_platform=platform,
            phase=phase,
            primary_purpose=purpose,
            route="unknown",
            method=method,
            label_setting="A",
            k=k,
        )
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "note": f"Recommend failed: {exc}", "recommendation": {}, "support": []}

    rec = out.get("recommendation") or {}
    support = out.get("support") or []
    if isinstance(support, pd.DataFrame):
        support = support.head(20).fillna("").to_dict(orient="records")
    elif isinstance(support, list):
        support = support[:20]

    return {
        "ok": True,
        "note": "",
        "query": {
            "nct_id": ctx["nct_id"],
            "disease": disease,
            "phase": phase,
            "purpose": purpose,
            "arch_vo": vo,
            "vo_platform": platform,
            "method": method,
        },
        "recommendation": rec if isinstance(rec, dict) else {"value": rec},
        "paper_field_mean_acc": out.get("paper_field_mean_acc"),
        "support": support,
    }


_ENROLLMENT_BUCKETS = (
    ("any", "Any size"),
    ("le_50", "1–50"),
    ("51_100", "51–100"),
    ("101_500", "101–500"),
    ("501_1000", "501–1000"),
    ("gt_1000", "More than 1000"),
)


def _clean_vals(series: pd.Series) -> list[str]:
    out = []
    seen = set()
    for raw in series.fillna("").astype(str):
        v = raw.strip()
        if not v or v.lower() in {"nan", "none", "null"}:
            continue
        if v not in seen:
            seen.add(v)
            out.append(v)
    return sorted(out, key=str.lower)


def _enrollment_bucket(raw: object) -> str:
    try:
        n = float(str(raw).strip())
    except (TypeError, ValueError):
        return ""
    if n <= 50:
        return "le_50"
    if n <= 100:
        return "51_100"
    if n <= 500:
        return "101_500"
    if n <= 1000:
        return "501_1000"
    return "gt_1000"


def search_options() -> dict:
    cat = load_catalog()
    return {
        "ok": True,
        "mode": PORTAL_MODE,
        "phases": _clean_vals(cat["phase"]) if "phase" in cat.columns else [],
        "study_types": _clean_vals(cat["study_type"]) if "study_type" in cat.columns else [],
        "statuses": _clean_vals(cat["overall_status"]) if "overall_status" in cat.columns else [],
        "enrollment": [{"id": k, "label": lab} for k, lab in _ENROLLMENT_BUCKETS],
        "n_studies": int(len(cat)),
    }


def _contains(series: pd.Series, needle: str) -> pd.Series:
    q = str(needle or "").strip()
    if not q:
        return pd.Series(True, index=series.index)
    return series.fillna("").astype(str).str.contains(q, case=False, regex=False)


def search_studies(
    *,
    keyword: str = "",
    condition: str = "",
    vaccine: str = "",
    violin: str = "",
    vo_id: str = "",
    phase: str = "",
    study_type: str = "",
    enrollment: str = "",
    status: str = "",
    has_vo: str = "all",
    cohort: str = "all",
    page: int = 1,
    page_size: int = 20,
) -> dict:
    cat = load_catalog().copy()
    mask = pd.Series(True, index=cat.index)

    kw = str(keyword or "").strip()
    if kw:
        blob_cols = [
            c
            for c in (
                "nct_id",
                "study_name",
                "disease_conditions",
                "specific_vaccine_name",
                "violin_vaccine_entity",
                "arch_vo",
            )
            if c in cat.columns
        ]
        blob = cat[blob_cols[0]].fillna("").astype(str)
        for c in blob_cols[1:]:
            blob = blob.str.cat(cat[c].fillna("").astype(str), sep=" ")
        mask &= blob.str.contains(kw, case=False, regex=False)

    if condition and "disease_conditions" in cat.columns:
        mask &= _contains(cat["disease_conditions"], condition)
    if vaccine:
        name_hit = (
            _contains(cat["specific_vaccine_name"], vaccine)
            if "specific_vaccine_name" in cat.columns
            else pd.Series(False, index=cat.index)
        )
        type_hit = (
            _contains(cat["specific_vaccine_type"], vaccine)
            if "specific_vaccine_type" in cat.columns
            else pd.Series(False, index=cat.index)
        )
        mask &= name_hit | type_hit
    if violin and "violin_vaccine_entity" in cat.columns:
        mask &= _contains(cat["violin_vaccine_entity"], violin)
    if vo_id and "arch_vo" in cat.columns:
        mask &= _contains(cat["arch_vo"], vo_id)
    if phase and phase.lower() not in {"any", "any phase"} and "phase" in cat.columns:
        mask &= cat["phase"].fillna("").astype(str) == phase
    if study_type and study_type.lower() not in {"any", "any type"} and "study_type" in cat.columns:
        mask &= cat["study_type"].fillna("").astype(str) == study_type
    if status and status.lower() not in {"all", "all statuses"} and "overall_status" in cat.columns:
        mask &= cat["overall_status"].fillna("").astype(str) == status
    if enrollment and enrollment not in {"", "any"} and "enrollment" in cat.columns:
        buckets = cat["enrollment"].map(_enrollment_bucket)
        mask &= buckets == enrollment

    vo_filt = str(has_vo or "all").strip()
    if vo_filt == "with_vo" and "has_vo" in cat.columns:
        mask &= cat["has_vo"] == True  # noqa: E712
    elif vo_filt == "without_vo" and "has_vo" in cat.columns:
        mask &= cat["has_vo"] != True  # noqa: E712

    cohort_filt = str(cohort or "all").strip()
    if cohort_filt == "drug" and "is_drug" in cat.columns:
        mask &= cat["is_drug"].astype(str) == "1"
    elif cohort_filt == "ae" and "has_ae_reported" in cat.columns:
        mask &= cat["has_ae_reported"].astype(str) == "1"
    elif cohort_filt == "consent" and "has_informed_consent_doc" in cat.columns:
        mask &= cat["has_informed_consent_doc"].astype(str) == "1"

    hit = cat.loc[mask].sort_values("nct_id")
    total = int(len(hit))
    requested = 20 if page_size is None else int(page_size)
    if requested <= 0:
        size = total
        pages = 1
        page_n = 1
        start = 0
    else:
        size = max(1, min(requested, 50))
        pages = max(1, (total + size - 1) // size) if total else 1
        page_n = max(1, min(int(page or 1), pages))
        start = (page_n - 1) * size
    cols = [
        c
        for c in (
            "nct_id",
            "study_name",
            "disease_conditions",
            "phase",
            "study_type",
            "overall_status",
            "enrollment",
            "specific_vaccine_name",
            "violin_vaccine_entity",
            "arch_vo",
            "has_vo",
            "primary_purpose",
            "is_drug",
            "has_ae_reported",
            "has_informed_consent_doc",
        )
        if c in hit.columns
    ]
    rows = hit.iloc[start : start + size][cols].fillna("").to_dict(orient="records")
    for row in rows:
        name = str(row.get("study_name") or "").strip()
        short = (name[:72] + "…") if len(name) > 72 else name
        row["label"] = f"{row.get('nct_id')} — {short}" if short else str(row.get("nct_id") or "")
    return {
        "ok": True,
        "n": total,
        "page": page_n,
        "page_size": size,
        "pages": pages,
        "items": rows,
    }

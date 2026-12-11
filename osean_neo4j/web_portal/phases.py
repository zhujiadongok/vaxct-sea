"""PHASES / Social-Isolation analytics (no VO dependency)."""

from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PHASES_SEA = ROOT / "SEA-CDM AACT PHASES isolation remapped"
PHASES_PORTAL = PHASES_SEA / "portal"
PHASES_AACT = ROOT / "AACT Database" / "phases_isolation_nct_subset"
FLAGS = ROOT / "CT-SEA-PHASES" / "cohort_flags.csv"

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = {
    "and",
    "or",
    "the",
    "of",
    "in",
    "to",
    "a",
    "an",
    "with",
    "for",
    "on",
    "by",
    "at",
    "from",
    "as",
    "is",
    "are",
    "be",
    "this",
    "that",
    "study",
    "trial",
    "clinical",
}


def _tokens(text: str) -> set[str]:
    toks = {t for t in _TOKEN.findall((text or "").lower()) if len(t) > 2 and t not in _STOP}
    return toks


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    if not inter:
        return 0.0
    return inter / len(a | b)


@lru_cache(maxsize=1)
def load_profile() -> pd.DataFrame:
    path = PHASES_PORTAL / "study_context_profile.csv"
    if not path.exists():
        path = PHASES_SEA / "study_context_profile.csv"
    if not path.exists():
        return pd.DataFrame()
    df = pd.read_csv(path, dtype=str)
    df["nct_id"] = df["nct_id"].astype(str).str.upper()
    return df.drop_duplicates("nct_id")


@lru_cache(maxsize=1)
def load_intervention_types() -> dict[str, set[str]]:
    path = PHASES_AACT / "interventions.txt"
    if not path.exists():
        return {}
    iv = pd.read_csv(path, sep="|", dtype=str)
    out: dict[str, set[str]] = {}
    for _, r in iv.iterrows():
        nct = str(r.get("nct_id") or "").upper()
        t = str(r.get("intervention_type") or "").strip().upper()
        if not nct or not t:
            continue
        out.setdefault(nct, set()).add(t)
    return out


@lru_cache(maxsize=1)
def load_flags() -> pd.DataFrame:
    if FLAGS.exists():
        df = pd.read_csv(FLAGS, dtype=str)
        df["nct_id"] = df["nct_id"].astype(str).str.upper()
        return df
    return build_cohort_flags(write=True)


def build_cohort_flags(*, write: bool = True) -> pd.DataFrame:
    """Tag drug / AE / informed-consent (ICF) studies in the isolation cohort."""
    prof = load_profile()
    if prof.empty:
        return pd.DataFrame()

    iv_path = PHASES_AACT / "interventions.txt"
    drug_ncts: set[str] = set()
    if iv_path.exists():
        iv = pd.read_csv(iv_path, sep="|", dtype=str)
        typ = iv["intervention_type"].fillna("").str.upper()
        drug_ncts |= set(
            iv.loc[typ.isin({"DRUG", "BIOLOGICAL", "COMBINATION PRODUCT"}), "nct_id"]
            .astype(str)
            .str.upper()
        )

    consent_ncts: set[str] = set()
    docs = PHASES_AACT / "provided_documents.txt"
    if docs.exists():
        d = pd.read_csv(docs, sep="|", dtype=str)
        if "has_icf" in d.columns:
            m = d["has_icf"].fillna("").str.lower().isin({"t", "true", "1", "yes"})
            consent_ncts |= set(d.loc[m, "nct_id"].astype(str).str.upper())
        if "document_type" in d.columns:
            m2 = d["document_type"].fillna("").str.lower().str.contains("consent|icf")
            consent_ncts |= set(d.loc[m2, "nct_id"].astype(str).str.upper())

    occ_path = PHASES_PORTAL / "occurrence.csv"
    if not occ_path.exists():
        occ_path = PHASES_SEA / "occurrence.csv"
    ae_ncts: set[str] = set()
    if occ_path.exists():
        occ = pd.read_csv(occ_path, dtype=str, usecols=lambda c: c in {"occurrence_id", "occurrence_severity"})
        # occurrence_id embeds NCT
        sev = occ["occurrence_severity"].fillna("").str.lower()
        ae_rows = occ.loc[sev.isin({"serious", "other", "deaths", "severe"})]
        for oid in ae_rows["occurrence_id"].astype(str):
            m = re.search(r"NCT\d+", oid.upper())
            if m:
                ae_ncts.add(m.group(0))
        # also number_of_sae from profile
    if "number_of_sae_subjects" in prof.columns:
        sae = pd.to_numeric(prof["number_of_sae_subjects"], errors="coerce").fillna(0)
        ae_ncts |= set(prof.loc[sae > 0, "nct_id"].astype(str).str.upper())

    rows = []
    for _, r in prof.iterrows():
        nct = str(r["nct_id"]).upper()
        rows.append(
            {
                "nct_id": nct,
                "is_drug": "1" if nct in drug_ncts else "0",
                "has_ae_reported": "1" if nct in ae_ncts else "0",
                "has_informed_consent_doc": "1" if nct in consent_ncts else "0",
                "phase": r.get("phase") or "",
                "primary_purpose": r.get("primary_purpose") or "",
                "allocation": r.get("allocation") or "",
                "masking": r.get("masking") or "",
                "intervention_model": r.get("intervention_model") or "",
                "disease_conditions": r.get("disease_conditions") or "",
                "enrollment": r.get("enrollment") or "",
            }
        )
    out = pd.DataFrame(rows)
    if write:
        FLAGS.parent.mkdir(parents=True, exist_ok=True)
        out.to_csv(FLAGS, index=False)
        summary = {
            "n_studies": len(out),
            "n_drug": int((out["is_drug"] == "1").sum()),
            "n_ae": int((out["has_ae_reported"] == "1").sum()),
            "n_consent_icf": int((out["has_informed_consent_doc"] == "1").sum()),
        }
        import json

        (FLAGS.parent / "cohort_summary.json").write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )
    return out


def _feature_bag(nct: str, prof_row: pd.Series, iv_types: set[str]) -> set[str]:
    bag = _tokens(str(prof_row.get("disease_conditions") or ""))
    for t in iv_types:
        bag.add(f"iv:{t.lower()}")
    for key in ("phase", "primary_purpose", "allocation", "masking", "intervention_model"):
        val = str(prof_row.get(key) or "").strip().lower()
        if val and val not in {"nan", "none", "null", ""}:
            bag.add(f"{key}:{val}")
    return bag


@lru_cache(maxsize=1)
def _all_feature_bags() -> dict[str, set[str]]:
    prof = load_profile()
    ivmap = load_intervention_types()
    bags: dict[str, set[str]] = {}
    for _, r in prof.iterrows():
        nct = str(r["nct_id"]).upper()
        bags[nct] = _feature_bag(nct, r, ivmap.get(nct, set()))
    return bags


def related_trials_phases(nct: str, mode: str = "exact", limit: int = 80) -> dict:
    """Similarity among isolation cohort: exact=high Jaccard; ontology≈expanded soft match."""
    nct = (nct or "").strip().upper()
    bags = _all_feature_bags()
    if nct not in bags:
        return {
            "vo": "",
            "mode": mode,
            "exact_n": 0,
            "ontology_n": 0,
            "delta": 0,
            "rows": [],
            "note": "NCT not in PHASES isolation cohort",
        }

    query = bags[nct]
    thresh = 0.22 if mode == "ontology" else 0.32
    scored_all: list[tuple[float, str]] = []
    for other, bag in bags.items():
        if other == nct:
            continue
        scored_all.append((_jaccard(query, bag), other))
    scored_all.sort(key=lambda x: (-x[0], x[1]))
    scored = [(sc, o) for sc, o in scored_all if sc >= thresh]
    # Always surface a usable neighbor list for the portal
    if len(scored) < min(15, limit):
        seen = {n for _, n in scored}
        for sc, other in scored_all:
            if other in seen:
                continue
            scored.append((sc, other))
            seen.add(other)
            if len(scored) >= min(25, max(limit, 15)):
                break

    from data import load_catalog  # local import avoids cycle at module load

    cat = load_catalog().set_index("nct_id")
    flags = load_flags().set_index("nct_id") if not load_flags().empty else pd.DataFrame()
    rows = []
    for sc, other in scored[:limit]:
        name = str(cat.loc[other, "study_name"]) if other in cat.index else ""
        fl = flags.loc[other] if other in flags.index else None
        rows.append(
            {
                "nct_id": other,
                "study_name": name,
                "arch_vo": f"sim={sc:.2f}",
                "similarity": round(sc, 3),
                "added_by_ontology": mode == "ontology" and sc < 0.42,
                "is_drug": bool(fl is not None and str(fl.get("is_drug")) == "1"),
                "has_ae": bool(fl is not None and str(fl.get("has_ae_reported")) == "1"),
            }
        )

    high = sum(1 for sc, _ in scored_all if sc >= 0.32)
    soft_n = sum(1 for sc, _ in scored_all if sc >= 0.22)
    return {
        "vo": "PHASES-feature-similarity",
        "mode": mode,
        "exact_n": high,
        "ontology_n": soft_n if mode == "ontology" else high,
        "delta": max(0, soft_n - high) if mode == "ontology" else 0,
        "only_ontology_n": max(0, soft_n - high) if mode == "ontology" else 0,
        "rows": rows,
        "note": (
            "PHASES mode: related trials by condition + design + intervention-type similarity "
            "(no VO). 'Ontology expand' uses a softer threshold."
        ),
    }


def ae_bundle_phases(nct: str, top_n: int = 15) -> dict:
    nct = (nct or "").strip().upper()
    from data import slice_table, study_meta

    meta = study_meta(nct)
    occ = slice_table("occurrence", nct, limit=500)
    reported_rows: list[dict] = []
    reported_source = ""
    if not occ.empty and "occurrence_severity" in occ.columns:
        sev = occ["occurrence_severity"].fillna("").str.lower()
        ae = occ.loc[sev.isin({"serious", "other", "deaths", "severe"})].copy()
        if not ae.empty:
            reported_source = "occurrence_ae"
            name_col = "occurrence_name" if "occurrence_name" in ae.columns else ae.columns[0]
            vc = ae[name_col].fillna("").astype(str).value_counts().head(40)
            reported_rows = [
                {"ae_term": k, "arm_role": "", "rows": int(v), "severity": "mixed"}
                for k, v in vc.items()
                if k
            ]
            # attach dominant severity per term
            for row in reported_rows:
                sub = ae.loc[ae[name_col].astype(str) == row["ae_term"], "occurrence_severity"]
                if not sub.empty:
                    row["severity"] = str(sub.mode().iloc[0])

    # frequency "prediction": cohort-level top AE terms excluding this NCT
    predicted: list[dict] = []
    pred_note = ""
    occ_all = PHASES_PORTAL / "occurrence.csv"
    if not occ_all.exists():
        occ_all = PHASES_SEA / "occurrence.csv"
    if occ_all.exists():
        all_occ = pd.read_csv(occ_all, dtype=str)
        sev = all_occ["occurrence_severity"].fillna("").str.lower()
        ae_all = all_occ.loc[sev.isin({"serious", "other", "deaths", "severe"})].copy()
        ae_all["_nct"] = ae_all["occurrence_id"].astype(str).str.extract(r"(NCT\d+)", expand=False)
        ae_all = ae_all[ae_all["_nct"] != nct]
        if not ae_all.empty:
            vc = ae_all["occurrence_name"].fillna("").astype(str).value_counts().head(top_n)
            total = float(vc.sum()) or 1.0
            predicted = [
                {"ae_term": k, "score": round(v / total, 4), "support_rows": int(v)}
                for k, v in vc.items()
                if k
            ]
            pred_note = (
                f"Cohort frequency prior over isolation AE terms "
                f"(excluding {nct}; not vaccine Model B)."
            )
        else:
            pred_note = "No AE rows elsewhere in the isolation cohort."
    else:
        pred_note = "Occurrence table missing."

    flags = load_flags()
    fl = flags[flags["nct_id"] == nct]
    return {
        "nct_id": nct,
        "reported": reported_rows,
        "reported_source": reported_source,
        "reported_note": (
            ""
            if reported_rows
            else "No severity-tagged AE rows for this NCT (many isolation trials report no CT.gov AEs)."
        ),
        "predicted": predicted,
        "predicted_note": pred_note,
        "context": {
            "vo": "",
            "vo_platform": "",
            "disease": str(meta.get("disease_conditions") or "")[:120],
            "phase": str(meta.get("phase") or ""),
            "is_drug": bool(not fl.empty and str(fl.iloc[0].get("is_drug")) == "1"),
            "has_informed_consent_doc": bool(
                not fl.empty and str(fl.iloc[0].get("has_informed_consent_doc")) == "1"
            ),
        },
    }


def design_query_options_phases() -> dict:
    prof = load_profile()
    ivmap = load_intervention_types()
    phases = sorted(
        {str(p).strip() for p in prof.get("phase", pd.Series(dtype=str)).fillna("") if str(p).strip() not in {"", "nan", "None"}}
    )
    purposes = sorted(
        {
            str(p).strip()
            for p in prof.get("primary_purpose", pd.Series(dtype=str)).fillna("")
            if str(p).strip() not in {"", "nan", "None"}
        }
    )
    iv_types = sorted({t for types in ivmap.values() for t in types})
    diseases = [
        "Social Isolation",
        "Loneliness",
        "Depression",
        "Anxiety",
        "Older Adults",
    ]
    return {
        "ok": True,
        "mode": "phases",
        "diseases": diseases,
        "phases": phases or ["NA"],
        "purposes": purposes or ["TREATMENT", "PREVENTION", "BASIC_SCIENCE", "SUPPORTIVE_CARE"],
        "intervention_types": iv_types or ["BEHAVIORAL", "DRUG", "DEVICE", "OTHER"],
        "methods": ["feature_knn"],
    }


def _phases_query_bag(
    *,
    disease: str,
    phase: str,
    purpose: str,
    intervention_type: str,
) -> set[str]:
    bag = _tokens(disease)
    for key, val in (
        ("phase", phase),
        ("primary_purpose", purpose),
    ):
        v = str(val or "").strip().lower()
        if v and v not in {"nan", "none", "null", ""}:
            bag.add(f"{key}:{v}")
    iv = str(intervention_type or "").strip()
    if iv:
        bag.add(f"iv:{iv.lower()}")
    return bag


def design_recommend_phases_query(
    *,
    disease: str,
    phase: str,
    purpose: str,
    intervention_type: str = "",
    method: str = "feature_knn",
    k: int = 20,
) -> dict:
    bags = _all_feature_bags()
    prof = load_profile().set_index("nct_id")
    q = _phases_query_bag(
        disease=disease, phase=phase, purpose=purpose, intervention_type=intervention_type
    )
    if not q:
        return {
            "ok": False,
            "note": "Select at least a condition / phase / purpose / intervention type.",
            "recommendation": {},
            "support": [],
        }
    scored = sorted(
        ((_jaccard(q, bag), other) for other, bag in bags.items()),
        key=lambda x: (-x[0], x[1]),
    )
    neighbors = [other for sc, other in scored[: max(k, 5)] if sc > 0]
    if not neighbors:
        neighbors = [other for _, other in scored[: max(k, 5)]]
    rec = _vote_design(prof, neighbors)
    support = _phases_support(prof, scored)
    return {
        "ok": True,
        "note": f"PHASES feature-kNN from your selected conditions (k={len(neighbors)}, method={method}).",
        "recommendation": rec,
        "support": support,
        "query": {
            "nct_id": "USER_QUERY",
            "disease": disease,
            "phase": phase,
            "purpose": purpose,
            "intervention_type": intervention_type,
            "method": method,
        },
    }


def _vote_design(prof: pd.DataFrame, neighbors: list[str]) -> dict[str, str]:
    fields = ("allocation", "masking", "intervention_model", "primary_purpose", "phase")
    rec: dict[str, str] = {}
    for f in fields:
        votes = Counter(
            str(prof.loc[o, f]).strip()
            for o in neighbors
            if o in prof.index and str(prof.loc[o, f] or "").strip() not in {"", "nan", "None"}
        )
        rec[f] = votes.most_common(1)[0][0] if votes else ""
    enr = []
    for o in neighbors:
        if o not in prof.index:
            continue
        try:
            enr.append(float(prof.loc[o, "enrollment"]))
        except Exception:
            pass
    if enr:
        med = sorted(enr)[len(enr) // 2]
        rec["enrollment_bucket"] = "<50" if med < 50 else ("50–199" if med < 200 else "≥200")
    else:
        rec["enrollment_bucket"] = ""
    return rec


def _phases_support(prof: pd.DataFrame, scored: list[tuple[float, str]]) -> list[dict]:
    from data import load_catalog

    cat = load_catalog().set_index("nct_id")
    support = []
    for sc, other in scored[:20]:
        support.append(
            {
                "nct_id": other,
                "similarity": round(sc, 3),
                "study_name": str(cat.loc[other, "study_name"]) if other in cat.index else "",
                "allocation": str(prof.loc[other, "allocation"]) if other in prof.index else "",
                "masking": str(prof.loc[other, "masking"]) if other in prof.index else "",
                "intervention_model": (
                    str(prof.loc[other, "intervention_model"]) if other in prof.index else ""
                ),
                "phase": str(prof.loc[other, "phase"]) if other in prof.index else "",
            }
        )
    return support


def design_recommend_phases(nct: str, *, method: str = "feature_knn", k: int = 20) -> dict:
    nct = (nct or "").strip().upper()
    bags = _all_feature_bags()
    prof = load_profile().set_index("nct_id")
    if nct not in bags or nct not in prof.index:
        return {
            "ok": False,
            "note": "NCT not in PHASES isolation cohort",
            "recommendation": {},
            "support": [],
        }

    q = bags[nct]
    scored = sorted(
        (( _jaccard(q, bag), other) for other, bag in bags.items() if other != nct),
        key=lambda x: (-x[0], x[1]),
    )
    neighbors = [other for sc, other in scored[: max(k, 5)] if sc > 0]
    if not neighbors:
        neighbors = [other for _, other in scored[: max(k, 5)]]

    rec = _vote_design(prof, neighbors)
    support = _phases_support(prof, scored)
    return {
        "ok": True,
        "note": f"PHASES feature-kNN over isolation cohort (k={len(neighbors)}, method={method}).",
        "recommendation": rec,
        "support": support,
        "query": {
            "nct_id": nct,
            "phase": str(prof.loc[nct, "phase"]) if nct in prof.index else "",
            "purpose": str(prof.loc[nct, "primary_purpose"]) if nct in prof.index else "",
            "primary_purpose": str(prof.loc[nct, "primary_purpose"]) if nct in prof.index else "",
        },
    }


def cohort_overview() -> dict:
    flags = load_flags()
    return {
        "n_studies": int(len(flags)),
        "n_drug": int((flags["is_drug"] == "1").sum()) if not flags.empty else 0,
        "n_ae": int((flags["has_ae_reported"] == "1").sum()) if not flags.empty else 0,
        "n_consent_icf": int((flags["has_informed_consent_doc"] == "1").sum()) if not flags.empty else 0,
        "drug_ncts": sorted(flags.loc[flags["is_drug"] == "1", "nct_id"].tolist()) if not flags.empty else [],
        "consent_ncts": (
            sorted(flags.loc[flags["has_informed_consent_doc"] == "1", "nct_id"].tolist())
            if not flags.empty
            else []
        ),
    }

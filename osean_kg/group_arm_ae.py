"""
SEA-CDM Group-arm AE analytics.

Official path used here:
  Study -> Group (RESULT / DESIGN) -> Intervention -> Material
  Group <- Result (Adverse Event Summary)  ==  Occurrence (same AACT event id)

Arm role (vaccine | control | other) is inferred from:
  1) Group title keywords (placebo / saline / vaccine …)
  2) DESIGN Group -receives-> Intervention material, then title-matched to RESULT Group

AACT reports AE by result group, not by individual Subject. Roles are arm-level, not PHI.
"""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path
from typing import Optional

import pandas as pd

from vaxct_ae_analysis import (
    NCT_RE,
    load_study_vo_map,
    norm_ae_term,
    parse_comment_field,
    vo_label,
)

ROOT = Path(__file__).resolve().parents[1]
SEA = ROOT / "SEA-CDM VaxCT VO enriched"
CACHE = Path(__file__).resolve().parent / "cache" / "vaxct_arm_ae_index.csv.gz"
GROUP_ROLE_CACHE = Path(__file__).resolve().parent / "cache" / "vaxct_group_arm_roles.csv"

CTRL_STRONG = re.compile(
    r"(placebo|saline|sham|vehicle|dummy|no vaccine|unvaccinated|untreated|"
    r"no therapy|no treatment|observation only)",
    re.I,
)
CTRL_WEAK = re.compile(r"\b(control(s)?|comparator)\b", re.I)
# Do not require a word-boundary after the stem: "vaccine" must match "vaccin".
VAX_KW = re.compile(
    r"(vaccin\w*|immuniz\w*|antigen|mrna|conjugate|adjuvant\w*|"
    r"\bmcg\b|\bpfu\b|\bdose\b|menacwy|dtap|tdap|mmr\b|bcg\b)",
    re.I,
)
TOTAL_KW = re.compile(
    r"\b(total|overall|all (participants|subjects|patients)|pooled|combined)\b",
    re.I,
)
PLACEBO_MAT = re.compile(r"\b(placebo|saline|sham|vehicle|dummy)\b", re.I)
_TITLE_STOP = frozenset(
    {
        "group", "cohort", "arm", "the", "and", "of", "for", "with", "plus",
        "participants", "subjects", "patients", "years", "year", "old",
        "enrollment", "phase", "stage", "study", "trial", "optional",
        "sub", "post", "challenge",
    }
)
_BRANDS = (
    "nimenrix", "mencevax", "infanrix", "flumist", "boostrix", "synflorix",
    "pneumovax", "prevenar", "prevnar", "gardasil", "cervarix", "fluzone",
    "flublok", "flucelvax", "shingrix", "arexvy", "comirnaty", "spikevax",
    "vaxzevria", "rotarix", "rotateq", "engerix", "havrix", "twinrix",
    "adacel", "pentacel", "varivax", "zostavax", "bexsero", "menveo",
    "trumenba", "heplisav", "recombivax", "bnt162", "mrna-1273", "moderna",
    "pfizer", "fluarix", "fluvirin", "afluria", "quadracel", "vaxelis",
    "hexaxim", "pentaxim", "kinrix", "hiberix", "acthib", "pedvax",
)


def _nct(text: str) -> Optional[str]:
    m = NCT_RE.search(str(text or ""))
    return m.group(1) if m else None


def _norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(title or "").lower()).strip()


def _title_tokens(title: str) -> set[str]:
    return {
        w
        for w in re.findall(r"[a-z0-9][a-z0-9+\-]{2,}", _norm_title(title))
        if w not in _TITLE_STOP
    }


_PRODUCT_LEXICON: set[str] | None = None


def _product_lexicon() -> set[str]:
    global _PRODUCT_LEXICON
    if _PRODUCT_LEXICON is not None:
        return _PRODUCT_LEXICON
    lex = {b.lower() for b in _BRANDS}
    mat_path = SEA / "materials.csv"
    if mat_path.exists():
        for name in pd.read_csv(mat_path, dtype=str, usecols=["material_name"])["material_name"].dropna():
            n = _norm_title(name)
            if len(n) >= 5 and not PLACEBO_MAT.search(n) and n not in {"vaccine", "influenza vaccine"}:
                lex.add(n)
                for tok in _title_tokens(name):
                    if len(tok) >= 6:
                        lex.add(tok)
    vo_path = SEA / "study_vo_mapping.csv"
    if vo_path.exists():
        vo = pd.read_csv(vo_path, dtype=str, usecols=lambda c: c in {"specific_vaccine_name", "violin_vaccine_entity"})
        for col in vo.columns:
            for name in vo[col].dropna():
                n = _norm_title(str(name))
                if len(n) >= 5:
                    lex.add(n)
    _PRODUCT_LEXICON = lex
    return lex


def classify_title(title: str) -> str:
    t = str(title or "")
    if not t.strip():
        return "other"
    if TOTAL_KW.search(t):
        return "total"
    if CTRL_STRONG.search(t):
        return "control"
    if CTRL_WEAK.search(t) and not VAX_KW.search(t):
        return "control"
    if VAX_KW.search(t):
        return "vaccine"
    blob = _norm_title(t)
    lex = _product_lexicon()
    if blob in lex:
        return "vaccine"
    toks = _title_tokens(t)
    if any(tok in lex or tok in {b.lower() for b in _BRANDS} for tok in toks):
        return "vaccine"
    if any(p in blob for p in _BRANDS if len(p) >= 5):
        return "vaccine"
    return "other"


def _match_design(result_title: str, design_titles: list[tuple[str, str]]) -> str:
    rt = _norm_title(result_title)
    rtoks = _title_tokens(result_title)
    if not rt:
        return ""
    best_id = ""
    best_score = 0
    for dgid, dt in design_titles:
        nd = _norm_title(dt)
        if nd and (nd == rt or rt in nd or nd in rt):
            return dgid
        overlap = rtoks & _title_tokens(dt)
        score = sum(2 if len(w) >= 6 else 1 for w in overlap)
        if score > best_score:
            best_score = score
            best_id = dgid
    if best_score >= 2:
        return best_id
    return ""


def classify_intervention_text(material: str, comments: str, intervention_type: str = "") -> str:
    blob = f"{material} {comments}"
    if PLACEBO_MAT.search(blob):
        return "control"
    if VAX_KW.search(blob) or str(intervention_type).upper() == "BIOLOGICAL":
        return "vaccine"
    return "other"


def _iter_group_meta(groups_csv: Path):
    usecols = ["group_id", "comments", "reference_source"]
    for chunk in pd.read_csv(groups_csv, dtype=str, chunksize=80_000, usecols=usecols):
        for row in chunk.itertuples(index=False):
            gid = str(row.group_id)
            nct = _nct(gid)
            if not nct:
                continue
            yield {
                "group_id": gid,
                "nct_id": nct,
                "kind": "design" if gid.startswith("GROUP_DESIGN_") else (
                    "result" if gid.startswith("GROUP_RESULT_") else "other"
                ),
                "title": parse_comment_field(row.comments, "title") or "",
                "description": parse_comment_field(row.comments, "description") or "",
                "reference_source": str(row.reference_source or ""),
            }


def _design_roles_from_interventions(intervention_csv: Path) -> dict[str, str]:
    """GROUP_DESIGN_* -> vaccine|control|other via group-receives Intervention."""
    roles: dict[str, str] = {}
    usecols = ["intervention_id", "material", "intervention_type", "comments"]
    for chunk in pd.read_csv(intervention_csv, dtype=str, chunksize=20_000, usecols=usecols):
        for row in chunk.itertuples(index=False):
            ir = classify_intervention_text(
                str(row.material or ""),
                str(row.comments or ""),
                str(row.intervention_type or ""),
            )
            nct = _nct(str(row.intervention_id))
            if not nct:
                continue
            m = re.search(r"design_group_id=([0-9;,\s]+)", str(row.comments or ""))
            if not m:
                continue
            for dgid in re.findall(r"\d+", m.group(1)):
                gid = f"GROUP_DESIGN_{nct}_{dgid}"
                prev = roles.get(gid, "other")
                if ir == "control" or (ir == "vaccine" and prev != "control"):
                    roles[gid] = ir
                elif prev == "other":
                    roles[gid] = ir
    return roles


def build_group_roles(
    groups_csv: Path,
    intervention_csv: Path,
) -> pd.DataFrame:
    design_iv = _design_roles_from_interventions(intervention_csv)
    recs = list(_iter_group_meta(groups_csv))
    design_titles: dict[str, list[tuple[str, str]]] = defaultdict(list)
    nct_iv_roles: dict[str, set[str]] = defaultdict(set)
    for rec in recs:
        if rec["kind"] == "design":
            design_titles[rec["nct_id"]].append((rec["group_id"], rec["title"]))
            nct_iv_roles[rec["nct_id"]].add(design_iv.get(rec["group_id"], "other"))

    rows = []
    for rec in recs:
        title_role = classify_title(rec["title"]) or classify_title(rec["description"])
        iv_role = design_iv.get(rec["group_id"], "other") if rec["kind"] == "design" else "other"
        matched_design = ""
        if rec["kind"] == "result":
            matched_design = _match_design(rec["title"], design_titles.get(rec["nct_id"], []))
            if matched_design:
                iv_role = design_iv.get(matched_design, "other")
            elif title_role == "other":
                known = nct_iv_roles.get(rec["nct_id"], set()) - {"other"}
                if known == {"vaccine"}:
                    iv_role = "vaccine"
                elif known == {"control"}:
                    iv_role = "control"
        rows.append({**rec, "title_role": title_role, "iv_role": iv_role, "matched_design": matched_design})

    out = pd.DataFrame(rows)

    def _final(row) -> str:
        if row.title_role == "total":
            return "total"
        if row.title_role == "control" or row.iv_role == "control":
            return "control"
        if row.title_role == "vaccine" or row.iv_role == "vaccine":
            return "vaccine"
        return "other"

    out["arm_role"] = out.apply(_final, axis=1)
    return out


def _ae_term_from_result_comments(comments: str) -> str:
    return (
        parse_comment_field(comments, "adverse_event_term")
        or parse_comment_field(comments, "event_term")
        or ""
    )


def build_arm_ae_index(
    results_csv: Path,
    group_roles: pd.DataFrame,
    study_vo_csv: Path,
) -> pd.DataFrame:
    role_map = group_roles.set_index("group_id")["arm_role"].to_dict()
    title_map = group_roles.set_index("group_id")["title"].to_dict()
    parts = []
    usecols = ["results_id", "group_id", "analysis_type", "comments"]
    for chunk in pd.read_csv(results_csv, dtype=str, chunksize=200_000, usecols=usecols):
        ae = chunk[chunk["analysis_type"].fillna("").str.contains("Adverse Event", case=False)].copy()
        if ae.empty:
            continue
        ae["nct_id"] = ae["group_id"].map(_nct)
        miss = ae["nct_id"].isna()
        if miss.any():
            ae.loc[miss, "nct_id"] = ae.loc[miss, "results_id"].map(_nct)
        ae["ae_term"] = ae["comments"].map(_ae_term_from_result_comments).str.strip()
        ae = ae[ae["nct_id"].notna() & ae["ae_term"].fillna("").ne("")]
        if ae.empty:
            continue
        ae["ae_norm"] = ae["ae_term"].map(norm_ae_term)
        ae["arm_role"] = ae["group_id"].map(role_map).fillna("other")
        ae["group_title"] = ae["group_id"].map(title_map).fillna("")
        ae["organ_system"] = ae["comments"].map(lambda c: parse_comment_field(c, "organ_system"))
        ae["subjects_affected"] = ae["comments"].map(lambda c: parse_comment_field(c, "subjects_affected"))
        ae["subjects_at_risk"] = ae["comments"].map(lambda c: parse_comment_field(c, "subjects_at_risk"))
        parts.append(
            ae[
                [
                    "nct_id",
                    "group_id",
                    "arm_role",
                    "group_title",
                    "ae_term",
                    "ae_norm",
                    "organ_system",
                    "subjects_affected",
                    "subjects_at_risk",
                ]
            ]
        )
    raw = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    if raw.empty:
        return raw
    raw["subjects_affected_n"] = pd.to_numeric(raw["subjects_affected"], errors="coerce").fillna(0).astype("int64")
    vo = load_study_vo_map(study_vo_csv)
    agg = (
        raw.groupby(["nct_id", "group_id", "arm_role", "ae_norm", "ae_term"], dropna=False)
        .agg(
            row_count=("ae_term", "size"),
            subjects_affected_sum=("subjects_affected_n", "sum"),
            organ_system=("organ_system", "first"),
            group_title=("group_title", "first"),
        )
        .reset_index()
    )
    return agg.merge(vo, on="nct_id", how="left")


def load_group_roles(
    groups_csv: Optional[Path] = None,
    intervention_csv: Optional[Path] = None,
    rebuild: bool = False,
) -> pd.DataFrame:
    groups_csv = Path(groups_csv) if groups_csv else SEA / "groups.csv"
    intervention_csv = Path(intervention_csv) if intervention_csv else SEA / "intervention.csv"
    if GROUP_ROLE_CACHE.exists() and not rebuild:
        return pd.read_csv(GROUP_ROLE_CACHE, dtype=str)
    roles = build_group_roles(groups_csv, intervention_csv)
    GROUP_ROLE_CACHE.parent.mkdir(parents=True, exist_ok=True)
    roles.to_csv(GROUP_ROLE_CACHE, index=False)
    return roles


def load_arm_ae_index(
    *,
    rebuild: bool = False,
    results_csv: Optional[Path] = None,
    study_vo_csv: Optional[Path] = None,
) -> pd.DataFrame:
    if CACHE.exists() and not rebuild:
        return pd.read_csv(CACHE, dtype=str, compression="gzip")
    roles = load_group_roles(rebuild=rebuild)
    idx = build_arm_ae_index(
        Path(results_csv) if results_csv else SEA / "results.csv",
        roles,
        Path(study_vo_csv) if study_vo_csv else SEA / "study_vo_mapping.csv",
    )
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    idx.to_csv(CACHE, index=False, compression="gzip")
    return idx


def studies_with_roles(arm_index: pd.DataFrame) -> pd.DataFrame:
    """One row per NCT: which arm roles reported AE."""
    g = (
        arm_index.groupby("nct_id")["arm_role"]
        .agg(lambda s: sorted(set(s.dropna())))
        .reset_index(name="roles")
    )
    g["has_vaccine"] = g["roles"].map(lambda xs: "vaccine" in xs)
    g["has_control"] = g["roles"].map(lambda xs: "control" in xs)
    g["paired"] = g["has_vaccine"] & g["has_control"]
    vo = arm_index[["nct_id", "vaccine_type_vo_id"]].drop_duplicates("nct_id")
    return g.merge(vo, on="nct_id", how="left")


def filter_arm_index(
    arm_index: pd.DataFrame,
    *,
    arm_role: Optional[str] = None,
    vaccine_type_vo_id: Optional[str] = None,
    paired_only: bool = False,
    subject_demo=None,
    intervention_profile=None,
    subject_filters: Optional[dict] = None,
    intervention_filters: Optional[dict] = None,
) -> pd.DataFrame:
    out = arm_index
    if vaccine_type_vo_id:
        out = out[out["vaccine_type_vo_id"] == vaccine_type_vo_id]
    if paired_only:
        paired = set(studies_with_roles(arm_index).loc[lambda d: d["paired"], "nct_id"])
        out = out[out["nct_id"].isin(paired)]
    if arm_role:
        out = out[out["arm_role"] == arm_role]
    if subject_demo is not None or intervention_profile is not None:
        from vaxct_ae_analysis import filter_ae_index_conditional

        out = filter_ae_index_conditional(
            out,
            subject_demo=subject_demo,
            intervention_profile=intervention_profile,
            subject_filters=subject_filters,
            intervention_filters=intervention_filters,
        )
    return out


def top_aes_for_arm(
    arm_index: pd.DataFrame,
    arm_role: str,
    *,
    vaccine_type_vo_id: Optional[str] = None,
    paired_only: bool = False,
    top_n: int = 10,
    subject_demo=None,
    intervention_profile=None,
    subject_filters: Optional[dict] = None,
    intervention_filters: Optional[dict] = None,
) -> pd.DataFrame:
    sub = filter_arm_index(
        arm_index,
        arm_role=arm_role,
        vaccine_type_vo_id=vaccine_type_vo_id,
        paired_only=paired_only,
        subject_demo=subject_demo,
        intervention_profile=intervention_profile,
        subject_filters=subject_filters,
        intervention_filters=intervention_filters,
    )
    if sub.empty:
        return pd.DataFrame(
            columns=["rank", "ae_term", "ae_norm", "trial_count", "arm_count", "mention_count", "n_studies"]
        )
    n_studies = int(sub["nct_id"].nunique())
    def _label(s: pd.Series) -> str:
        mode = s.dropna().astype(str).mode()
        if mode.empty:
            return ""
        return str(mode.iloc[0])

    agg = (
        sub.groupby("ae_norm", dropna=False)
        .agg(
            ae_term=("ae_term", _label),
            trial_count=("nct_id", "nunique"),
            arm_count=("group_id", "nunique"),
            mention_count=("row_count", lambda s: pd.to_numeric(s, errors="coerce").fillna(0).sum()),
        )
        .reset_index()
        .sort_values(["trial_count", "mention_count"], ascending=False)
        .head(top_n)
    )
    agg.insert(0, "rank", range(1, len(agg) + 1))
    agg["n_studies"] = n_studies
    agg["arm_role"] = arm_role
    if vaccine_type_vo_id:
        agg["vaccine_type_vo_id"] = vaccine_type_vo_id
        agg["vo_label"] = vo_label(vaccine_type_vo_id)
    return agg


def paired_contrast(
    arm_index: pd.DataFrame,
    *,
    vaccine_type_vo_id: Optional[str] = None,
    top_n: int = 8,
) -> pd.DataFrame:
    """Same AE terms on paired studies: trial presence plus subjects-affected intensity.

    AACT often lists the same AE vocabulary on every arm, so trial_count can tie.
    subjects_affected_sum / arm_count is the Group-level signal.
    """
    vax = top_aes_for_arm(
        arm_index, "vaccine", vaccine_type_vo_id=vaccine_type_vo_id, paired_only=True, top_n=top_n
    )
    if vax.empty:
        return vax
    ctrl = filter_arm_index(
        arm_index, arm_role="control", vaccine_type_vo_id=vaccine_type_vo_id, paired_only=True
    )
    vax_raw = filter_arm_index(
        arm_index, arm_role="vaccine", vaccine_type_vo_id=vaccine_type_vo_id, paired_only=True
    )
    rows = []
    for rec in vax.itertuples(index=False):
        c = ctrl[ctrl["ae_norm"] == rec.ae_norm]
        v = vax_raw[vax_raw["ae_norm"] == rec.ae_norm]
        v_aff = int(pd.to_numeric(v.get("subjects_affected_sum"), errors="coerce").fillna(0).sum()) if not v.empty else 0
        c_aff = int(pd.to_numeric(c.get("subjects_affected_sum"), errors="coerce").fillna(0).sum()) if not c.empty else 0
        rows.append(
            {
                "ae_term": rec.ae_term,
                "ae_norm": rec.ae_norm,
                "vaccine_trials": int(rec.trial_count),
                "control_trials": int(c["nct_id"].nunique()) if not c.empty else 0,
                "vaccine_arms": int(rec.arm_count),
                "control_arms": int(c["group_id"].nunique()) if not c.empty else 0,
                "vaccine_affected": v_aff,
                "control_affected": c_aff,
            }
        )
    out = pd.DataFrame(rows)
    out["delta_trials"] = out["vaccine_trials"] - out["control_trials"]
    out["delta_affected"] = out["vaccine_affected"] - out["control_affected"]
    if vaccine_type_vo_id:
        out["vaccine_type_vo_id"] = vaccine_type_vo_id
        out["vo_label"] = vo_label(vaccine_type_vo_id)
    return out


def coverage_summary(arm_index: pd.DataFrame, group_roles: pd.DataFrame) -> dict:
    st = studies_with_roles(arm_index)
    ae_groups = set(arm_index["group_id"].unique())
    roles_ae = group_roles[group_roles["group_id"].isin(ae_groups)]
    return {
        "ae_rows": int(len(arm_index)),
        "ae_result_groups": int(len(ae_groups)),
        "studies_with_ae_groups": int(st["nct_id"].nunique()),
        "studies_vaccine_arm": int(st["has_vaccine"].sum()),
        "studies_control_arm": int(st["has_control"].sum()),
        "studies_paired_vaccine_control": int(st["paired"].sum()),
        "ae_groups_by_role": roles_ae["arm_role"].value_counts().to_dict(),
        "design_groups": int((group_roles["kind"] == "design").sum()),
        "design_groups_with_iv_role": int(
            ((group_roles["kind"] == "design") & (group_roles["iv_role"] != "other")).sum()
        ),
    }

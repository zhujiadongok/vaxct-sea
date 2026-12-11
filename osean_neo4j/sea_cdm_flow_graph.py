"""Official SEA-CDM schema figure — same layout/relations as the advisor diagram."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")  # headless; safe under Flask worker threads
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle

# Palette matching the official SEA-CDM figure
PROC = "#C44E52"
PROC_E = "#8B2E32"
MAT = "#4C72B0"
MAT_E = "#2F4A7A"
INFO = "#E6B422"
INFO_E = "#A07A10"
SITE = "#55A868"
SITE_E = "#2E6B3C"
ARROW = "#2F5F8F"
INK = "#1A1A1A"
MUTED = "#555555"
BG = "#FFFFFF"

# UI vs paper typography / sizing (figure coords + pt sizes)
_STYLE_UI: dict[str, Any] = {
    "figsize": (8.8, 3.55),
    "dpi": 150,
    "node_w": 0.112,
    "node_h": 0.068,
    "title_fs": 8.6,
    "title_fs_long": 7.4,
    "count_fs": 6.8,
    "edge_fs": 6.2,
    "legend_fs": 6.6,
    "arrow_lw": 1.05,
    "arrow_ms": 8,
    "node_lw": 1.25,
    "selected_lw": 2.3,
    "tray_lw": 1.0,
    "legend_box": 0.014,
    "legend_step": 0.018,
    "legend_xy": (0.81, 0.575),  # a bit higher above the tray
}

_STYLE_PAPER: dict[str, Any] = {
    "figsize": (11.0, 8.0),
    "dpi": 300,
    "node_w": 0.155,
    "node_h": 0.095,
    "title_fs": 12.5,
    "title_fs_long": 11.0,
    "count_fs": 10.0,
    "edge_fs": 9.5,
    "legend_fs": 9.5,
    "arrow_lw": 1.55,
    "arrow_ms": 13,
    "node_lw": 1.75,
    "selected_lw": 3.1,
    "tray_lw": 1.4,
    "legend_box": 0.024,
    "legend_step": 0.032,
    "legend_xy": (0.805, 0.30),  # bottom-right blank above tray
}

# Exact edges from the official figure (source_key, relation, target_key)
SEA_CDM_EDGES: list[tuple[str, str, str]] = [
    ("study", "has part", "experiment"),
    ("experiment", "has part", "assay"),
    ("experiment", "has part", "interventions"),
    ("experiment", "has participant", "subject"),
    ("assay", "has participant", "subject"),
    ("assay", "derived from", "results"),
    ("subject", "participates in", "interventions"),
    ("subject", "has history", "occurrence"),
    ("groups", "has member", "subject"),
    ("sample", "derived from", "subject"),
    ("sample", "input of", "assay"),
    ("analysis", "has input", "groups"),
    ("analysis", "derived from", "results"),
    ("results", "is about", "sample"),
]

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

# Official layout — tray pulled up under Analysis (kill mid-band white)
POS = {
    "study": (0.17, 0.91),
    "experiment": (0.36, 0.91),
    "assay": (0.55, 0.91),
    "results": (0.80, 0.79),
    "interventions": (0.17, 0.74),
    "subject": (0.36, 0.74),
    "sample": (0.55, 0.74),
    "occurrence": (0.17, 0.57),
    "groups": (0.36, 0.57),
    "analysis": (0.64, 0.59),
    # hangers — close under the graph
    "ontology": (0.14, 0.42),
    "documentation": (0.31, 0.42),
    "material": (0.48, 0.42),
    "provider": (0.65, 0.42),
    "site": (0.82, 0.42),
}

KIND = {
    "study": "process",
    "experiment": "process",
    "assay": "process",
    "analysis": "process",
    "interventions": "process",
    "occurrence": "process",
    "subject": "material",
    "sample": "material",
    "groups": "material",
    "material": "material",
    "provider": "material",
    "results": "info",
    "ontology": "info",
    "documentation": "info",
    "site": "site",
}

FACE = {"process": PROC, "material": MAT, "info": INFO, "site": SITE}
EDGE = {"process": PROC_E, "material": MAT_E, "info": INFO_E, "site": SITE_E}

# Must match add_axes([...]) / UI node size in render_sea_cdm_figure
_AX_BOX = (0.004, 0.004, 0.992, 0.992)
_XLIM_UI = (0.04, 0.97)
_YLIM_UI = (0.350, 0.960)  # flush under dashed tray; trim top air
_XLIM_PAPER = (0.02, 0.98)
_YLIM_PAPER = (0.05, 0.98)
_NODE_W = float(_STYLE_UI["node_w"])
_NODE_H = float(_STYLE_UI["node_h"])


def _node(ax, x, y, w, h, title: str, subtitle: str, kind: str) -> None:
    face, edge = FACE[kind], EDGE[kind]
    ax.add_patch(
        FancyBboxPatch(
            (x - w / 2, y - h / 2),
            w,
            h,
            boxstyle="round,pad=0.004,rounding_size=0.018",
            facecolor=face,
            edgecolor=edge,
            linewidth=1.5,
            zorder=3,
        )
    )
    ax.text(
        x,
        y + h * 0.18,
        title,
        ha="center",
        va="center",
        fontsize=10,
        fontweight="bold",
        color="white",
        zorder=5,
    )
    ax.text(
        x,
        y - h * 0.22,
        subtitle,
        ha="center",
        va="center",
        fontsize=8,
        color="#F4F8FC",
        zorder=5,
    )


def _arrow(
    ax,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    label: str | None = None,
    rad: float = 0.0,
    lw: float = 1.25,
    *,
    fontsize: float = 7.0,
    mutation_scale: float = 11.0,
) -> None:
    ax.add_patch(
        FancyArrowPatch(
            (x1, y1),
            (x2, y2),
            arrowstyle="-|>",
            mutation_scale=mutation_scale,
            linewidth=lw,
            color=ARROW,
            connectionstyle=f"arc3,rad={rad}",
            zorder=2,
        )
    )
    if label:
        mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        ax.text(
            mx,
            my + 0.012,
            label,
            ha="center",
            va="bottom",
            fontsize=fontsize,
            color=ARROW,
            fontstyle="italic",
            zorder=6,
            bbox=dict(
                boxstyle="round,pad=0.15",
                facecolor="white",
                edgecolor="none",
                alpha=1.0,
            ),
        )


def _port(xy: tuple[float, float], dx: float, dy: float) -> tuple[float, float]:
    return xy[0] + dx, xy[1] + dy


def _count_line(counts: dict[str, int], key: str) -> str:
    n = int(counts.get(key, 0) or 0)
    return f"{'✓' if n > 0 else '∅'} {n}"


def _blend_hex(color: str, toward: str = "#FFFFFF", amount: float = 0.35) -> str:
    """Lighten a hex color toward white (mild fade, text stays readable)."""

    def _rgb(h: str) -> tuple[int, int, int]:
        h = h.lstrip("#")
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)

    r1, g1, b1 = _rgb(color)
    r2, g2, b2 = _rgb(toward)
    r = int(r1 * (1 - amount) + r2 * amount)
    g = int(g1 * (1 - amount) + g2 * amount)
    b = int(b1 * (1 - amount) + b2 * amount)
    return f"#{r:02X}{g:02X}{b:02X}"


def _style(paper: bool) -> dict[str, Any]:
    return dict(_STYLE_PAPER if paper else _STYLE_UI)


def render_sea_cdm_figure(
    counts: dict[str, int] | None = None,
    *,
    selected: str | None = None,
    paper: bool = False,
) -> Any:
    """Draw the official SEA-CDM schema with the same node positions and relations.

    paper=True: larger fonts/nodes, high-DPI canvas for manuscript figures.
    paper=False: UI style (slightly enlarged for on-screen clarity).
    """
    counts = counts or {}
    stl = _style(paper)
    # Paper export defaults to no selection highlight unless caller passes selected
    fig = plt.figure(figsize=stl["figsize"], dpi=stl["dpi"])
    fig.patch.set_facecolor(BG)
    ax = fig.add_axes(list(_AX_BOX))
    # Crop empty bands so the white frame hugs the diagram
    x0, x1 = _XLIM_PAPER if paper else _XLIM_UI
    y0, y1 = _YLIM_PAPER if paper else _YLIM_UI
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.axis("off")

    nw, nh = float(stl["node_w"]), float(stl["node_h"])
    hx = nw * 0.48  # horizontal port offset ≈ half-width
    hy = nh * 0.52  # vertical port offset ≈ half-height

    for key, (x, y) in POS.items():
        kind = KIND[key]
        face, edge = FACE[kind], EDGE[kind]
        if selected and key != selected:
            face = _blend_hex(face, "#FFFFFF", 0.42)
            edge = _blend_hex(edge, "#FFFFFF", 0.35)
        lw = stl["selected_lw"] if selected == key else stl["node_lw"]
        w = nw * (1.06 if selected == key else 1.0)
        h = nh * (1.06 if selected == key else 1.0)
        ax.add_patch(
            FancyBboxPatch(
                (x - w / 2, y - h / 2),
                w,
                h,
                boxstyle="round,pad=0.004,rounding_size=0.018",
                facecolor=face,
                edgecolor="#111111" if selected == key else edge,
                linewidth=lw,
                zorder=3,
                clip_on=False,
            )
        )
        title = DISPLAY[key]
        title_fs = stl["title_fs_long"] if len(title) >= 12 else stl["title_fs"]
        ax.text(
            x,
            y + h * 0.16,
            title,
            ha="center",
            va="center",
            fontsize=title_fs,
            fontweight="bold",
            color="white",
            zorder=5,
            clip_on=True,
        )
        ax.text(
            x,
            y - h * 0.22,
            _count_line(counts, key),
            ha="center",
            va="center",
            fontsize=stl["count_fs"],
            color="#F4F8FC",
            zorder=5,
            clip_on=True,
        )

    # Official relation arrows (same labels/directions as advisor figure)
    s, e, a = POS["study"], POS["experiment"], POS["assay"]
    r, sub, sam = POS["results"], POS["subject"], POS["sample"]
    iv, occ, grp, an = POS["interventions"], POS["occurrence"], POS["groups"], POS["analysis"]

    edge_kw = dict(
        lw=stl["arrow_lw"],
        fontsize=stl["edge_fs"],
        mutation_scale=stl["arrow_ms"],
    )
    _arrow(ax, *_port(s, hx, 0), *_port(e, -hx, 0), "has part", **edge_kw)
    _arrow(ax, *_port(e, hx, 0), *_port(a, -hx, 0), "has part", **edge_kw)
    _arrow(
        ax,
        *_port(a, hx * 0.85, -hy * 0.35),
        *_port(r, -hx * 0.6, hy * 0.7),
        "derived from",
        rad=0.05,
        **edge_kw,
    )
    _arrow(ax, *_port(e, 0, -hy), *_port(sub, 0, hy), "has participant", **edge_kw)
    _arrow(
        ax,
        *_port(a, -hx * 0.25, -hy),
        *_port(sub, hx * 0.7, hy * 0.9),
        "has participant",
        rad=-0.12,
        **edge_kw,
    )
    _arrow(
        ax,
        *_port(e, -hx * 0.7, -hy * 0.7),
        *_port(iv, hx * 0.7, hy * 0.7),
        "has part",
        rad=0.12,
        **edge_kw,
    )
    _arrow(ax, *_port(sub, -hx, 0), *_port(iv, hx, 0), "participates in", **edge_kw)
    _arrow(
        ax,
        *_port(sub, -hx * 0.6, -hy),
        *_port(occ, hx * 0.6, hy),
        "has history",
        rad=0.08,
        **edge_kw,
    )
    _arrow(ax, *_port(grp, 0, hy), *_port(sub, 0, -hy), "has member", **edge_kw)
    _arrow(ax, *_port(sam, -hx, 0), *_port(sub, hx, 0), "derived from", **edge_kw)
    _arrow(ax, *_port(sam, 0, hy), *_port(a, 0, -hy), "input of", **edge_kw)
    _arrow(
        ax,
        *_port(an, -hx * 0.85, -hy * 0.15),
        *_port(grp, hx * 0.85, hy * 0.5),
        "has input",
        rad=0.08,
        **edge_kw,
    )
    _arrow(
        ax,
        *_port(an, hx * 0.45, hy * 0.9),
        *_port(r, -hx * 0.25, -hy),
        "derived from",
        rad=-0.05,
        **edge_kw,
    )
    _arrow(
        ax,
        *_port(r, -hx * 0.45, -hy * 0.9),
        *_port(sam, hx * 0.55, hy * 0.9),
        "is about",
        rad=-0.1,
        **edge_kw,
    )

    # Hangers tray (dashed box) — tight around bottom row
    ax.add_patch(
        Rectangle(
            (0.045, 0.355),
            0.86,
            0.125 if paper else 0.118,
            fill=False,
            linestyle="--",
            linewidth=stl["tray_lw"],
            edgecolor="#888888",
            zorder=1,
        )
    )

    # Legend — bottom-right blank (above hanger tray, right of Analysis)
    lx, ly = stl["legend_xy"]
    box = stl["legend_box"]
    step = stl["legend_step"]
    legend_items = [
        ("Process", PROC, PROC_E),
        ("Material Entity", MAT, MAT_E),
        ("Information Content", INFO, INFO_E),
        ("Site", SITE, SITE_E),
    ]
    n_leg = len(legend_items)
    panel_h = (n_leg - 1) * step + box + 0.018
    panel_w = 0.195
    ax.add_patch(
        FancyBboxPatch(
            (lx - 0.010, ly - (n_leg - 1) * step - 0.010),
            panel_w,
            panel_h,
            boxstyle="round,pad=0.006",
            facecolor="#ffffff",
            edgecolor="#d0d7e0",
            lw=0.9,
            zorder=4,
        )
    )
    for i, (lab, face, edge) in enumerate(legend_items):
        yy = ly - i * step
        ax.add_patch(
            FancyBboxPatch(
                (lx, yy),
                box,
                box,
                boxstyle="round,pad=0.002",
                facecolor=face,
                edgecolor=edge,
                lw=1.2,
                zorder=5,
            )
        )
        ax.text(
            lx + box + 0.012,
            yy + box / 2,
            lab,
            fontsize=stl["legend_fs"],
            va="center",
            color=INK,
            zorder=5,
        )

    return fig


def export_sea_cdm_figure(
    counts: dict[str, int] | None = None,
    path: str | Path | None = None,
    *,
    selected: str | None = None,
    formats: tuple[str, ...] = ("png", "pdf"),
    dpi: int = 300,
) -> dict[str, Path]:
    """Write a paper-ready SEA-CDM figure (no UI chrome). Returns {ext: path}."""
    out: dict[str, Path] = {}
    base = Path(path) if path else Path("sea_cdm_figure")
    if base.suffix.lower() in {".png", ".pdf", ".svg"}:
        # Caller passed a concrete file; use its stem and requested formats
        stem = base.with_suffix("")
    else:
        stem = base

    fig = render_sea_cdm_figure(counts, selected=selected, paper=True)
    try:
        for fmt in formats:
            dest = stem.with_suffix(f".{fmt.lstrip('.')}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(dest, format=fmt.lstrip("."), dpi=dpi, facecolor=BG, bbox_inches=None)
            out[fmt.lstrip(".")] = dest
    finally:
        plt.close(fig)
    return out


def figure_png_bytes(
    counts: dict[str, int] | None = None,
    *,
    selected: str | None = None,
    paper: bool = True,
    dpi: int | None = None,
) -> bytes:
    """In-memory PNG for Streamlit download_button."""
    from io import BytesIO

    stl = _style(paper)
    fig = render_sea_cdm_figure(counts, selected=selected, paper=paper)
    buf = BytesIO()
    try:
        fig.savefig(
            buf,
            format="png",
            dpi=dpi or stl["dpi"],
            facecolor=BG,
            bbox_inches=None,
        )
    finally:
        plt.close(fig)
    buf.seek(0)
    return buf.getvalue()


def edges_status_table(counts: dict[str, int]) -> pd.DataFrame:
    rows = []
    for src, rel, tgt in SEA_CDM_EDGES:
        rows.append(
            {
                "source": DISPLAY[src],
                "relation": rel,
                "target": DISPLAY[tgt],
                "source_rows": counts.get(src, 0),
                "target_rows": counts.get(tgt, 0),
            }
        )
    return pd.DataFrame(rows)


def mermaid_flow(counts: dict[str, int]) -> str:
    """Kept for compatibility; prefer render_sea_cdm_figure for the UI."""
    lines = ["flowchart TB"]
    for k, name in DISPLAY.items():
        n = counts.get(k, 0)
        lines.append(f'  {k}["{name}<br/>{"✓" if n else "∅"} {n}"]')
    for s, r, t in SEA_CDM_EDGES:
        lines.append(f"  {s} -- {r} --> {t}")
    return "\n".join(lines)


def render_sea_cdm_plotly(counts: dict[str, int] | None = None, *, selected: str | None = None):
    """Same layout as the official figure, Plotly-clickable; mild fade for unselected."""
    import plotly.graph_objects as go

    counts = counts or {}
    keys = list(POS.keys())
    xs = [POS[k][0] for k in keys]
    ys = [POS[k][1] for k in keys]
    # Mild fade via color mix (NOT opacity) so white labels stay readable
    colors = []
    lines = []
    sizes = []
    widths = []
    for k in keys:
        face = FACE[KIND[k]]
        edge = EDGE[KIND[k]]
        if selected and k != selected:
            colors.append(_blend_hex(face, "#FFFFFF", 0.42))
            lines.append(_blend_hex(edge, "#FFFFFF", 0.35))
            sizes.append(58)
            widths.append(1.5)
        else:
            colors.append(face)
            lines.append("#111111" if k == selected else edge)
            sizes.append(74 if k == selected else 64)
            widths.append(3.5 if k == selected else 2)
    texts = [f"<b>{DISPLAY[k]}</b><br>{_count_line(counts, k)}" for k in keys]

    fig = go.Figure()

    for src, rel, tgt in SEA_CDM_EDGES:
        x0, y0 = POS[src]
        x1, y1 = POS[tgt]
        fig.add_annotation(
            x=x1,
            y=y1,
            ax=x0,
            ay=y0,
            xref="x",
            yref="y",
            axref="x",
            ayref="y",
            showarrow=True,
            arrowhead=3,
            arrowsize=1,
            arrowwidth=1.4,
            arrowcolor=ARROW,
            standoff=18,
            startstandoff=18,
        )
        fig.add_annotation(
            x=(x0 + x1) / 2,
            y=(y0 + y1) / 2 + 0.018,
            text=f"<i>{rel}</i>",
            showarrow=False,
            font=dict(size=10, color=ARROW),
            bgcolor="rgba(255,255,255,0.85)",
        )

    fig.add_shape(
        type="rect",
        x0=0.03,
        y0=0.03,
        x1=0.97,
        y1=0.17,
        line=dict(color="#888888", width=1.2, dash="dash"),
        fillcolor="rgba(0,0,0,0)",
    )

    fig.add_trace(
        go.Scatter(
            x=xs,
            y=ys,
            mode="markers+text",
            marker=dict(
                size=sizes,
                color=colors,
                symbol="square",
                line=dict(width=widths, color=lines),
                opacity=1.0,
            ),
            text=texts,
            textposition="middle center",
            textfont=dict(color="#FFFFFF", size=12),
            customdata=keys,
            hovertemplate="%{text}<extra></extra>",
            name="SEA-CDM",
            selected=dict(marker=dict(opacity=1.0), textfont=dict(color="#FFFFFF")),
            unselected=dict(marker=dict(opacity=1.0), textfont=dict(color="#FFFFFF")),
        )
    )

    for lab, face in [
        ("Process", PROC),
        ("Material Entity", MAT),
        ("Information Content", INFO),
        ("Site", SITE),
    ]:
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                marker=dict(size=12, color=face, symbol="square"),
                name=lab,
                hoverinfo="skip",
            )
        )

    fig.update_layout(
        width=1100,
        height=780,
        margin=dict(l=20, r=20, t=20, b=20),
        plot_bgcolor=BG,
        paper_bgcolor=BG,
        xaxis=dict(visible=False, range=[0, 1], fixedrange=True),
        yaxis=dict(visible=False, range=[0, 1], fixedrange=True, scaleanchor="x", scaleratio=1),
        showlegend=True,
        legend=dict(orientation="v", x=0.78, y=0.28, bgcolor="rgba(255,255,255,0.8)"),
        clickmode="event",
        dragmode=False,
    )
    return fig, keys


def _hit_test_node(data_x: float, data_y: float, selected: str | None) -> str | None:
    """Return table key if click is inside a node rectangle."""
    for key, (nx, ny) in POS.items():
        scale = 1.06 if selected == key else 1.0
        hw = (_NODE_W * scale) / 2.0
        hh = (_NODE_H * scale) / 2.0
        if abs(data_x - nx) <= hw and abs(data_y - ny) <= hh:
            return key
    return None


def click_sea_cdm_figure(counts: dict[str, int], *, key_prefix: str = "sea") -> str:
    """Clickable figure via image coordinates (pixel-aligned; no Plotly hit-box drift)."""
    from io import BytesIO

    import streamlit as st
    from PIL import Image
    from streamlit_image_coordinates import streamlit_image_coordinates

    state_key = f"{key_prefix}_selected_table"
    if state_key not in st.session_state:
        st.session_state[state_key] = "study"

    sel = st.session_state[state_key]
    fig = render_sea_cdm_figure(counts, selected=sel, paper=False)
    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=_STYLE_UI["dpi"], facecolor=BG)  # fixed canvas
    plt.close(fig)
    buf.seek(0)
    img = Image.open(buf).convert("RGB")
    nat_w, nat_h = img.size

    st.caption("Click a colored box to open its table below.")
    # Fixed display width keeps click mapping stable
    display_w = 1000
    click = streamlit_image_coordinates(
        img,
        key=f"{key_prefix}_img_click_v4",
        width=display_w,
    )

    ax_x0, ax_y0, ax_w, ax_h = _AX_BOX
    if click and "x" in click and "y" in click:
        # Prefer displayed size from the component; fall back to natural size
        disp_w = float(click.get("width") or display_w)
        disp_h = float(click.get("height") or (display_w * nat_h / nat_w))
        fx = float(click["x"]) / disp_w
        fy = 1.0 - float(click["y"]) / disp_h
        if ax_x0 <= fx <= ax_x0 + ax_w and ax_y0 <= fy <= ax_y0 + ax_h:
            x0, x1 = _XLIM_UI
            y0, y1 = _YLIM_UI
            data_x = x0 + ((fx - ax_x0) / ax_w) * (x1 - x0)
            data_y = y0 + ((fy - ax_y0) / ax_h) * (y1 - y0)
            hit = _hit_test_node(data_x, data_y, sel)
            if hit and st.session_state[state_key] != hit:
                st.session_state[state_key] = hit
                st.rerun()

    # Middle buttons — same action as clicking a box
    st.markdown("**Or pick a table**")
    keys = list(POS.keys())
    per_row = 5
    for row_i in range(0, len(keys), per_row):
        row = keys[row_i : row_i + per_row]
        cols = st.columns(len(row))
        for col, key in zip(cols, row):
            n = int(counts.get(key, 0) or 0)
            label = f"{DISPLAY.get(key, key)} ({n})"
            clicked = col.button(
                label,
                key=f"{key_prefix}_btn_{key}",
                type="primary" if key == st.session_state[state_key] else "secondary",
                use_container_width=True,
            )
            if clicked and st.session_state[state_key] != key:
                st.session_state[state_key] = key
                st.rerun()

    return st.session_state[state_key]


def click_node_picker(counts: dict[str, int], *, key_prefix: str = "sea") -> str | None:
    """Backward-compatible alias → clickable figure."""
    return click_sea_cdm_figure(counts, key_prefix=key_prefix)

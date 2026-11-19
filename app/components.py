"""Shared Streamlit helpers: page setup, sidebar, badges, data-source labels and cached models.

Why a shared module: every page needs the same sidebar (active design, batch, data-source badge),
the same decision colours, the same cached inspector and the same "every chart says where its data
came from" rule, so they live in one place.
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:  # allow `streamlit run app/Home.py` without an editable install
    sys.path.insert(0, str(ROOT / "src"))

from jewelinspect.viz.overlays import DECISION_HEX, SLOT_HEX  # noqa: E402

SOURCE_COLOURS = {"synthetic": "#6A5ACD", "real": "#2E8B57", "simulated-demo": "#B8860B"}
DECISIONS = ["PASS", "REVIEW", "REWORK", "REJECT"]


def page(title: str, icon: str = "💎") -> None:
    st.set_page_config(page_title=f"JewelInspect · {title}", page_icon=icon, layout="wide")


def badge(text: str, colour: str) -> str:
    return (f"<span style='background:{colour};color:white;padding:3px 10px;border-radius:12px;"
            f"font-weight:600;font-size:0.9em'>{text}</span>")


def decision_badge(decision: str) -> str:
    return badge(decision, DECISION_HEX.get(decision, "#555"))


def source_badge(source: str) -> str:
    return badge(f"data: {source}", SOURCE_COLOURS.get(source, "#555"))


def slot_badge(status: str) -> str:
    return badge(status, SLOT_HEX.get(status, "#555"))


def sources_label(df) -> str:
    """'data: simulated-demo' (or several) — appended to every chart title."""
    try:
        vals = sorted(df["data_source"].dropna().unique().tolist())
    except Exception:  # noqa: BLE001
        vals = []
    return "data: " + (", ".join(vals) if vals else "none")


def demo_banner(df=None) -> None:
    if df is not None and len(df) and "simulated-demo" in set(df["data_source"]):
        st.warning("**SIMULATED DEMO DATA** — these records were created by `python -m jewelinspect demo seed` "
                   "(synthetic renders inspected by the real pipeline, timestamps simulated). They are not real "
                   "production results. Remove them with `python -m jewelinspect demo reset`.", icon="🧪")


@st.cache_data(show_spinner=False)
def design_ids() -> list[str]:
    from jewelinspect.designs.spec_io import list_design_ids

    return list_design_ids()


@st.cache_resource(show_spinner="Loading inspection models…")
def get_inspector(design_id: str, detector: str = "auto", sahi: bool = False):
    from jewelinspect.inspect.factory import build_inspector

    return build_inspector(design_id, detector=detector, sahi=sahi or None)


@st.cache_data(show_spinner=False)
def golden_rgb(design_id: str):
    import cv2

    from jewelinspect.config import get_paths

    p = get_paths().designs / design_id / "golden_L1.jpg"
    im = cv2.imread(str(p))
    return None if im is None else cv2.cvtColor(im, cv2.COLOR_BGR2RGB)


def suggest_design(img) -> list[tuple[str, float]]:
    """Rank designs for an uploaded photo by silhouette shape (Hu moments of the segmented piece vs each
    design's zone mask). Fast and model-free; the operator confirms the choice."""
    import cv2
    import numpy as np

    from jewelinspect.config import get_paths
    from jewelinspect.preprocess.segment import piece_mask

    pm, _ = piece_mask(img)
    if not pm.any():
        return []
    out = []
    for d in design_ids():
        z = cv2.imread(str(get_paths().designs / d / "zones.png"), cv2.IMREAD_GRAYSCALE)
        if z is None:
            continue
        s = cv2.matchShapes((pm > 0).astype(np.uint8), (z > 0).astype(np.uint8), cv2.CONTOURS_MATCH_I1, 0)
        out.append((d, float(s)))
    return sorted(out, key=lambda t: t[1])


def sidebar(default_source: str = "synthetic") -> dict:
    """Sidebar with active design, active batch and the data-source badge. Returns the selections."""
    with st.sidebar:
        st.markdown("### 💎 JewelInspect")
        ids = design_ids()
        if not ids:
            st.error("No design specs found. Run `python -m jewelinspect synth --quick` first.")
            return {"design": None, "batch": None, "source": default_source}
        cur = st.session_state.get("active_design", "HALO-01" if "HALO-01" in ids else ids[0])
        design = st.selectbox("Active design", ids, index=ids.index(cur) if cur in ids else 0, key="sb_design")
        st.session_state["active_design"] = design
        batch = st.session_state.get("active_batch")
        st.caption(f"Active batch: {batch or '—'}")
        source = st.session_state.get("data_source", default_source)
        st.markdown(source_badge(source), unsafe_allow_html=True)
        st.caption("Offline app · RVCE AI&ML EL 2026–27")
    return {"design": design, "batch": batch, "source": source}


def model_warnings(insp) -> None:
    mv = insp.model_versions()
    for w in getattr(insp, "warnings", []):
        st.warning(w)
    if mv.get("detector", "").startswith("classical"):
        st.warning("No trained YOLO detector found: using the classical baseline detector (lower accuracy). "
                   "Train with `python -m jewelinspect train detector --quick`.")
    if mv.get("anomaly") == "none":
        st.info("No anomaly model loaded: surface anomalies (dents, stains) are not checked.")

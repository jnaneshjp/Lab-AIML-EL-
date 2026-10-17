"""Shared Streamlit helpers: page setup, sidebar, badges and cached models.

Why a shared module: every page needs the same sidebar (active design, batch, data-source badge),
the same decision colours and the same cached inspector, so they live in one place.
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


@st.cache_data(show_spinner=False)
def design_ids() -> list[str]:
    from jewelinspect.designs.spec_io import list_design_ids

    return list_design_ids()


@st.cache_resource(show_spinner="Loading inspection models…")
def get_inspector(design_id: str, detector: str = "auto"):
    from jewelinspect.inspect.factory import build_inspector

    return build_inspector(design_id, detector=detector)


def sidebar(default_source: str = "synthetic") -> dict:
    """Sidebar with active design, active batch and the data-source badge. Returns the selections."""
    with st.sidebar:
        st.markdown("### 💎 JewelInspect")
        ids = design_ids()
        if not ids:
            st.error("No design specs found. Run `python -m jewelinspect synth --quick` first.")
            return {"design": None, "batch": None, "source": default_source}
        cur = st.session_state.get("active_design", ids[0] if "HALO-01" not in ids else "HALO-01")
        design = st.selectbox("Active design", ids, index=ids.index(cur) if cur in ids else 0, key="sb_design")
        st.session_state["active_design"] = design
        batch = st.session_state.get("active_batch")
        st.caption(f"Active batch: {batch or '—'}")
        source = st.session_state.get("data_source", default_source)
        st.markdown(source_badge(source), unsafe_allow_html=True)
        st.caption("Offline app · RVCE AI&ML EL 2026–27")
    return {"design": design, "batch": batch, "source": source}

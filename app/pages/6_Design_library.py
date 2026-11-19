"""Design library: view specs over golden images; register a new design from a golden image; JSON import/export."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import numpy as np
import pandas as pd
import streamlit as st
from components import design_ids, golden_rgb, page, sidebar

page("Design library", "📐")
sel = sidebar()
st.title("📐 Design library")

from jewelinspect.designs.golden import build_spec, propose_slots, save_design  # noqa: E402
from jewelinspect.designs.spec_io import export_json, import_json, load_spec, save_spec, validate_spec  # noqa: E402

ROLE_BGR = {"centre": (40, 40, 220), "side": (220, 120, 30), "accent": (60, 170, 60)}


def draw_spec(img_rgb: np.ndarray, slots: list[dict], scale: float = 1.0) -> np.ndarray:
    out = img_rgb.copy()
    for s in slots:
        c = ROLE_BGR.get(s.get("role"), (128, 128, 128))[::-1]
        x, y, r = int(s["x"] * scale), int(s["y"] * scale), max(2, int(s["diameter"] * scale / 2))
        cv2.circle(out, (x, y), r, c, 2)
        cv2.putText(out, str(s["slot_id"]), (x - r, y - r - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.45, c, 1)
    return out


tab_view, tab_new, tab_io = st.tabs(["View specs", "Register from a golden image", "JSON import / export"])
with tab_view:
    ids = design_ids()
    d = st.selectbox("Design", ids, index=ids.index(sel["design"]) if sel["design"] in ids else 0)
    spec = load_spec(d)
    g = golden_rgb(d)
    c1, c2 = st.columns([3, 2])
    if g is not None:
        sc = g.shape[1] / spec.canonical_size
        c1.image(draw_spec(g, [s.model_dump() for s in spec.slots], sc), use_container_width=True,
                 caption=f"{d} v{spec.version} — source: {spec.source} (red centre, blue side, green accent)")
    c2.markdown(f"**{spec.name}** · family {spec.family} · {spec.expected_count} stones · symmetry {spec.symmetry_order} · "
                f"metal {spec.metal} · held out: {spec.held_out}")
    c2.dataframe(pd.DataFrame([{k: v for k, v in s.model_dump().items() if k in ("slot_id", "role", "shape", "diameter",
                                                                                "colour_name", "tol_offset", "tol_size")}
                               for s in spec.slots]), hide_index=True, use_container_width=True)

with tab_new:
    st.markdown("1. Upload a photo of a **defect-free** piece (top view). 2. Check the proposed slots, edit roles and "
                "tolerances. 3. Preview. 4. Save.")
    up = st.file_uploader("Golden image", type=["jpg", "jpeg", "png"], key="golden_up")
    if up is not None:
        img = cv2.imdecode(np.frombuffer(up.read(), np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            st.error("The file could not be read as an image.")
        else:
            if st.session_state.get("golden_name") != up.name:
                gc, table = propose_slots(img)
                st.session_state.update(golden_name=up.name, golden_c=gc, golden_table=table)
            gc, table = st.session_state["golden_c"], st.session_state["golden_table"]
            st.caption(f"{len(table)} slots proposed automatically — edit, add or delete rows below.")
            edited = st.data_editor(table, num_rows="dynamic", use_container_width=True, key="slot_editor",
                                    column_config={"role": st.column_config.SelectboxColumn(options=["centre", "side", "accent"]),
                                                   "shape": st.column_config.SelectboxColumn(
                                                       options=["round", "oval", "marquise", "pear", "princess", "cabochon"])})
            st.image(draw_spec(cv2.cvtColor(gc, cv2.COLOR_BGR2RGB), edited.to_dict("records")), width=560,
                     caption="Preview in the canonical design frame")
            a, b, c = st.columns(3)
            new_id = a.text_input("Design id", "NEW-01")
            new_name = b.text_input("Name", "New design (golden image)")
            sym = c.number_input("Symmetry order", 1, 24, 1)
            if st.button("Save design", type="primary"):
                if new_id in design_ids():
                    st.error(f"{new_id} already exists; choose another id.")
                elif edited.empty:
                    st.error("A design needs at least one slot.")
                else:
                    try:
                        spec, zm = build_spec(new_id, new_name, gc, edited, symmetry_order=int(sym))
                        errs = validate_spec(spec)
                        if errs:
                            st.error("Validation failed: " + "; ".join(errs))
                        else:
                            path = save_design(spec, gc, zm)
                            from jewelinspect.store.db import upsert_design

                            upsert_design(spec, data_source="real")
                            design_ids.clear()
                            st.success(f"Saved {path}. The new design is now selectable everywhere.")
                    except Exception as exc:  # noqa: BLE001
                        st.error(f"Could not build the spec: {exc}")

with tab_io:
    ids = design_ids()
    d = st.selectbox("Export design", ids, key="exp_d")
    st.download_button("⬇️ spec.json", export_json(load_spec(d)), file_name=f"{d}.json", mime="application/json")
    up = st.file_uploader("Import a spec JSON (format: docs/DESIGN_SPEC_FORMAT.md)", type=["json"], key="imp")
    if up is not None:
        try:
            spec = import_json(up.read().decode("utf-8"))
            errs = validate_spec(spec)
            st.write(f"{spec.design_id}: {spec.expected_count} slots; validation: {'OK' if not errs else errs}")
            if not errs and st.button("Save imported spec"):
                st.success(f"Saved {save_spec(spec)} (add golden_L1.jpg and zones.png in that folder for registration).")
                design_ids.clear()
        except Exception as exc:  # noqa: BLE001
            st.error(f"Invalid spec file: {exc}")

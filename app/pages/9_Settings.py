"""Settings: view and edit configs/policy.yaml with validation (a bad edit is never saved)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st
import yaml
from components import page, sidebar

page("Settings", "⚙️")
sidebar()
st.title("⚙️ Settings — inspection policy")
st.markdown("Severity weights, tolerances and decision rules are **business assumptions**, not code "
            "(docs/POLICY.md). Edits are validated before they are written; the previous file is kept as "
            "`configs/policy.yaml.bak`.")

from jewelinspect.policy import policy_path  # noqa: E402
from jewelinspect.schemas import Policy  # noqa: E402

p = policy_path()
text = p.read_text(encoding="utf-8")
new = st.text_area("configs/policy.yaml", text, height=520)
c1, c2 = st.columns(2)
if c1.button("Validate"):
    try:
        Policy.model_validate(yaml.safe_load(new))
        st.success("Valid policy.")
    except Exception as exc:  # noqa: BLE001
        st.error(f"Invalid: {exc}")
if c2.button("Save", type="primary"):
    try:
        Policy.model_validate(yaml.safe_load(new))
        p.with_suffix(".yaml.bak").write_text(text, encoding="utf-8")
        p.write_text(new, encoding="utf-8")
        st.cache_resource.clear()  # inspectors must reload the policy
        st.success("Saved. Inspectors will use the new policy on the next inspection.")
    except Exception as exc:  # noqa: BLE001
        st.error(f"Not saved — invalid policy: {exc}")

"""Timed walk-through of docs/DEMO_SCRIPT_STREAMLIT.md: every step is driven through Streamlit's AppTest (same code as the
browser), so the timings are measured, not guessed. Output: ``results/demo_timing.json``.

Measured = machine time for the page to load and the action to finish on this laptop; talking time is planned
separately in the script and labelled as a plan.
"""

from __future__ import annotations

import json
import time


def _by_label(widgets, label: str):
    for w in widgets:
        if getattr(w, "label", None) == label:
            return w
    raise KeyError(label)


def time_demo(sim_pieces: int = 20) -> dict:
    from streamlit.testing.v1 import AppTest

    from jewelinspect.config import get_paths

    app = get_paths().root / "app"
    steps = []

    def step(name: str, page: str, action=None, check=None):
        t0 = time.perf_counter()
        at = AppTest.from_file(str(app / page if page == "Home.py" else app / "pages" / page), default_timeout=600).run()
        if action is not None:
            at = action(at)
        dt = time.perf_counter() - t0
        ok = not at.exception
        info = check(at) if (check and ok) else ""
        steps.append({"step": name, "page": page, "seconds": round(dt, 1), "ok": ok,
                      "exception": str(at.exception[0].message)[:200] if at.exception else "", "observed": info})

    def md_text(at) -> str:
        return " ".join(m.value for m in at.markdown)[:4000]

    def inspect_case(case: str):
        def act(at):
            _by_label(at.radio, "Image source").set_value("Sample case (synthetic)").run()
            _by_label(at.selectbox, "Case").set_value(case).run()
            return _by_label(at.button, "Run inspection").click().run()
        return act

    def decision_of(at) -> str:
        t = md_text(at)
        for d in ("PASS", "REVIEW", "REWORK", "REJECT"):
            if f">{d}<" in t:
                return f"decision {d}"
        return "decision not found in page"

    step("1 Home: KPIs and simulated-demo banner", "Home.py", check=lambda at: f"{len(at.metric)} KPI tiles")
    step("2 Inspect: missing accent stone", "1_Inspect.py", inspect_case("missing_accent"), decision_of)
    step("3 Inspect: misaligned centre", "1_Inspect.py", inspect_case("misaligned"), decision_of)
    step("4 Inspect: harsh glare", "1_Inspect.py", inspect_case("glare"), decision_of)
    step("5 Review queue", "2_Review_queue.py", check=lambda at: f"{len(at.selectbox)} selectors")
    step("6 Batch: KPIs, Pareto, per-slot heatmap", "3_Batch.py", check=lambda at: f"{len(at.metric)} KPI tiles")
    step("7 History & before/after", "4_History.py", check=lambda at: f"{len(at.dataframe)} tables")
    step("8 Analytics: per-slot defect map", "5_Analytics.py", check=lambda at: "loaded")
    step("9 Design library", "6_Design_library.py", check=lambda at: f"{len(at.tabs)} tabs")

    def sim(at):
        _by_label(at.slider, "Pieces").set_value(sim_pieces).run()
        _by_label(at.slider, "… after N pieces").set_value(5).run()
        return _by_label(at.button, "▶️ Start simulation").click().run()

    def sim_check(at):
        txt = " ".join(e.value for e in at.error) + " " + " ".join(s.value for s in at.success) + \
              " " + " ".join(w.value for w in at.warning)
        return "drift alert raised" if "Drift detected" in txt or "ALERT" in txt else "no alert in this run"

    step(f"10 Simulator: drift at slot k ({sim_pieces} pieces)", "7_Simulator.py", sim, sim_check)
    step("11 Model & data", "8_Model_and_data.py", check=lambda at: f"{len(at.tabs)} tabs")
    out = {"data_source": "simulated-demo + synthetic sample cases", "measured_on": "this laptop (see reports/environment.md)",
           "steps": steps, "total_machine_seconds": round(sum(s["seconds"] for s in steps), 1)}
    p = get_paths().results / "demo_timing.json"
    p.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":  # pragma: no cover
    print(json.dumps(time_demo(), indent=1))

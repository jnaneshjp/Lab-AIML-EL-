"""Colour-tolerance study on the TRAIN split: why the colour check uses chromaticity only.

Finding (Phase 6 debugging): with full CIEDE2000, acceptable stones differ from their spec colour by large
amounts purely because of lightness (lighting preset, facet sparkle, glare), so the colour check fired on half
of all acceptable stones. A stone's identity (white vs ruby vs sapphire) lives in its chromaticity (a*, b*),
so we compare colours at equal lightness ("chroma ΔE") and set the tolerance from the distribution of
acceptable stones on the training split. Output: ``results/colour_tolerance_train.json``.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd


def chroma_delta_e(lab: np.ndarray, ref: np.ndarray) -> np.ndarray:
    """CIEDE2000 with the measured lightness replaced by the reference lightness."""
    from skimage.color import deltaE_ciede2000

    lab = np.array(lab, dtype=np.float64, copy=True).reshape(-1, 3)
    ref = np.asarray(ref, dtype=np.float64).reshape(-1, 3)
    lab[:, 0] = ref[:, 0]
    return deltaE_ciede2000(lab, ref)


def colour_tolerance_study(dataset: Path, quantile: float = 0.99) -> dict:
    from jewelinspect.config import get_paths
    from jewelinspect.designs.spec_io import load_spec
    from jewelinspect.preprocess.color import hex_to_lab

    dataset = Path(dataset)
    f = get_paths().processed / dataset.name / "stone_features.csv"
    df = pd.read_csv(f, low_memory=False)
    s = df[df["slot_id"].notna() & (df["matched"] == 1) & (df["is_empty_box"] == 0) & (df["split"] == "train")].copy()
    ref = {}
    for d in s["design"].unique():
        for sl in load_spec(d, dataset / "designs").slots:
            ref[(d, sl.slot_id)] = hex_to_lab(sl.colour)
    R = np.stack([ref[(d, k)] for d, k in zip(s["design"], s["slot_id"])])
    s["dE_chroma"] = chroma_delta_e(s[["L_mean", "a_mean", "b_mean"]].to_numpy(), R)
    swapped = s["gt_colour"] != s["exp_colour"]
    groups = {"ok": s[s["gt_status"] == "ok"], "wrong_colour": s[(s["gt_status"] == "wrong_stone") & swapped],
              "wrong_size_same_colour": s[(s["gt_status"] == "wrong_stone") & ~swapped]}
    out = {"data_source": "synthetic", "dataset": dataset.name, "split": "train",
           "features_detector": sorted(df["detector"].dropna().unique().tolist()), "quantile": quantile}
    for k, g in groups.items():
        out[k] = {"n": int(len(g)),
                  "full_delta_e_percentiles_50_95_99": np.percentile(g["delta_e"], [50, 95, 99]).round(2).tolist() if len(g) else [],
                  "chroma_delta_e_percentiles_5_50_95_99": np.percentile(g["dE_chroma"], [5, 50, 95, 99]).round(2).tolist()
                  if len(g) else []}
    tol = float(np.round(np.quantile(groups["ok"]["dE_chroma"], quantile), 1))
    out["chosen_colour_de_tol"] = tol
    # Coloured stones vary much more in saturation with lighting than white ones, so each spec colour gets its own
    # tolerance (same quantile of its own acceptable stones; never below the global value).
    per = {}
    for name, g in groups["ok"].groupby("exp_colour"):
        if len(g) >= 50:
            per[str(name)] = float(max(tol, np.round(np.quantile(g["dE_chroma"], quantile), 1)))
    out["chosen_colour_de_tol_by_colour"] = per
    out["n_ok_by_colour"] = groups["ok"]["exp_colour"].value_counts().to_dict()
    tol_row = groups["wrong_colour"]["exp_colour"].map(lambda c: per.get(str(c), tol))
    out["wrong_colour_detected_at_per_colour_tol"] = float((groups["wrong_colour"]["dE_chroma"] > tol_row).mean())         if len(groups["wrong_colour"]) else None
    ok_tol = groups["ok"]["exp_colour"].map(lambda c: per.get(str(c), tol))
    out["ok_false_alarm_at_per_colour_tol"] = float((groups["ok"]["dE_chroma"] > ok_tol).mean())
    out["wrong_colour_detected_at_tol"] = float((groups["wrong_colour"]["dE_chroma"] > tol).mean()) if len(groups["wrong_colour"]) else None
    out["ok_false_alarm_at_tol"] = float((groups["ok"]["dE_chroma"] > tol).mean())
    p = get_paths().results / "colour_tolerance_train.json"
    p.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out

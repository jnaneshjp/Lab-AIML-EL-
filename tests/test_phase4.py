"""Phase 4: cleansing (fault injection), per-stone features, registration evaluation helpers."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd


def test_phash_and_hamming():
    from jewelinspect.data.clean import hamming_matrix, phash

    rng = np.random.default_rng(0)
    a = (rng.random((64, 64)) * 255).astype(np.uint8)
    b = a.copy()
    b[:2, :2] = 0  # tiny change → near-identical hash
    c = 255 - a  # inverted → very different hash
    D = hamming_matrix([phash(a), phash(b), phash(c)])
    assert D[0, 0] == 0 and D[0, 1] <= 4 and D[0, 2] > 20


def test_fault_injection_selftest_catches_every_fault(tiny_dataset, tmp_path, monkeypatch):
    """Injected faults (corrupt, duplicate, bad labels, missing label, metadata, leakage, blank) are dropped."""
    from jewelinspect import config
    from jewelinspect.data.clean import fault_injection_selftest

    monkeypatch.setattr(config.Paths, "results", property(lambda self: tmp_path / "results"))
    out = fault_injection_selftest(tiny_dataset, tmp_path / "selftest", n_images=14)
    assert out["n_injected"] >= 7
    assert out["n_caught"] == out["n_injected"], out["faults"]
    assert out["false_drops"] == []


def test_clean_dataset_keeps_valid_data(tiny_dataset, tmp_path, monkeypatch):
    from jewelinspect import config
    from jewelinspect.data.clean import clean_dataset, write_cleaning_report

    monkeypatch.setattr(config.Paths, "results", property(lambda self: tmp_path / "results"))
    res = clean_dataset(tiny_dataset, out_root=tmp_path / "proc", report_path=tmp_path / "r.md", workers=1)
    assert res.n_before == res.n_after  # the generator produces clean data
    assert [s["check"][0] for s in res.steps] == list("12345678")
    man = pd.read_csv(res.manifest_path)
    assert {"keep", "drop_reason", "flags", "q_blur_var", "phash"} <= set(man.columns)
    md = write_cleaning_report([res], tmp_path / "r.md").read_text(encoding="utf-8")
    assert "Before" in md and "Leakage audit" in md


def test_stone_feature_rows_have_spec_columns(tiny_dataset):
    """One row per expected slot (plus unassigned detections) with the spec's feature groups."""
    from jewelinspect.features.build import image_rows
    from jewelinspect.features.stone import FEATURE_COLUMNS
    from jewelinspect.synth.outputs import read_manifest

    r = next(r for r in read_manifest(tiny_dataset) if r["design"] == "HALO-01" and r["split"] == "train")
    rows = image_rows((str(tiny_dataset / r["path"]), str(tiny_dataset / r["meta_path"]),
                       str(tiny_dataset / "designs"), "classical", "synthetic"))
    df = pd.DataFrame(rows)
    slots = df[df["slot_id"] != ""]
    meta = json.loads((tiny_dataset / r["meta_path"]).read_text(encoding="utf-8"))
    assert len(slots) == len(meta["slots"])
    needed = {"image_id", "piece_id", "design", "data_source", "split", "slot_id", "role", "zone_id", "lighting",
              "view_bin", "shape", "exp_x", "exp_y", "exp_diameter", "exp_colour", "matched", "det_conf", "obs_x",
              "obs_y", "obs_diameter", "aspect", "ellipticity", "offset_px", "offset_norm", "offset_angle",
              "diam_ratio", "L_mean", "a_mean", "b_mean", "delta_e", "local_contrast", "glare_fraction",
              "dark_fraction", "sharpness", "lbp_entropy", "glcm_contrast", "nn_spacing_norm", "spacing_dev",
              "gt_status"}
    assert needed <= set(df.columns), needed - set(df.columns)
    assert set(FEATURE_COLUMNS) <= set(df.columns)
    assert slots["gt_status"].notna().all()
    assert (df["data_source"] == "synthetic").all()


def test_layout_features_spacing():
    from jewelinspect.features.stone import layout_features

    proj = np.array([[0.0, 0.0], [10.0, 0.0], [20.0, 0.0]])
    obs = proj.copy()
    obs[2] = [25.0, 0.0]  # third stone pushed outwards
    out = layout_features(obs, np.array([True, True, True]), proj, np.full(3, 5.0))
    assert abs(out[0]["nn_spacing_norm"] - 2.0) < 1e-9 and abs(out[0]["spacing_dev"]) < 1e-9
    assert out[2]["spacing_dev"] > 0.9


def test_registration_truth_uses_exact_slot_positions():
    """The evaluator must use the renderer's exact slot projections, not a rounded homography."""
    from jewelinspect.eval.registration_eval import _errors, true_slot_geometry

    meta = {"slots": [{"expected_xy": [10.0, 20.0], "expected_diameter_px": 8.0},
                      {"expected_xy": [30.0, 20.0], "expected_diameter_px": 8.0}],
            "H_design_to_image": [[2, 0, 0], [0, 2, 0], [0, 0, 1]]}
    xy = np.array([[5.0, 10.0], [15.0, 10.0]])
    p, d = true_slot_geometry(meta, xy, np.array([4.0, 4.0]))
    assert np.allclose(p, [[10, 20], [30, 20]]) and np.allclose(d, 8)
    # a hypothesis that swaps the two slot labels: identity error large, set error zero
    H_swap = np.array([[-2.0, 0, 40.0], [0, 2.0, 0], [0, 0, 1]])
    px, frac, set_frac = _errors(H_swap, p, d, xy)
    assert frac > 1.0 and set_frac < 1e-9


def test_silhouette_iou_prefers_true_pose():
    from jewelinspect.preprocess.register import silhouette_iou

    design = np.zeros((100, 100), np.uint8)
    design[20:40, 10:90] = 1  # a bar (like a shank)
    piece = np.zeros((200, 200), np.uint8)
    piece[40:80, 20:180] = 255  # the same bar at scale 2
    H_true = np.diag([2.0, 2.0, 1.0])
    H_rot = np.array([[0, -2.0, 200.0], [2.0, 0, 0], [0, 0, 1]])  # rotated 90°
    assert silhouette_iou(H_true, design, piece) > 0.9 > 0.5 > silhouette_iou(H_rot, design, piece)

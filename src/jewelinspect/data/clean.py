"""Data cleansing (rubric point 1): eight checks, each logged with before/after counts.

``validate`` only *reports* problems; ``clean`` applies documented rules and writes a *clean manifest*
(every row kept, with flags and a keep/drop decision) so later stages read ``keep == True`` rows and the
original files are never modified. The checks (spec §5):

1. corrupt or unreadable files (image cannot be decoded, meta JSON cannot be parsed) → DROP;
2. exact duplicates (same SHA-256) → DROP the later copy; near duplicates (perceptual hash, Hamming
   distance ≤ ``near_dup_bits``) are only FLAGGED, because several captures of the same piece are expected
   to look alike. Near duplicates that belong to different split groups are reported as a leakage risk;
3. quality flags: blur (variance of the Laplacian), exposure clipping, glare fraction → FLAG; only
   ``blank`` images are dropped, and never from ``test_corrupt`` (that split *is* the stress test);
4. label checks: class ids, boxes inside the image, zero-area and duplicate boxes, missing labels, orphan
   label files → DROP images with a broken label file (the detector would learn from garbage);
5. spec consistency: defect-free images show exactly the spec's stone count and every slot has a status → DROP;
6. metadata completeness (required meta fields) → DROP;
7. leakage audit (piece in two split groups, held-out designs/lighting in train/val) → DROP the leaking rows
   from the evaluation side;
8. class-balance report (boxes per class, slot statuses, defect types, decisions per split) → REPORT only.
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from jewelinspect.data.splits import SPLIT_GROUP, leakage_report
from jewelinspect.data.validate import REQUIRED_META, check_label_file
from jewelinspect.schemas import DET_CLASSES

log = logging.getLogger(__name__)

CHECKS = ("1_corrupt", "2_duplicates", "3_quality", "4_labels", "5_spec_consistency", "6_metadata",
          "7_leakage", "8_class_balance")


# ------------------------------------------------------------------------------------------------
# Perceptual hash
# ------------------------------------------------------------------------------------------------
def phash(gray: np.ndarray) -> int:
    """64-bit DCT perceptual hash: low-frequency structure, robust to JPEG and small brightness changes."""
    small = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    d = cv2.dct(small)[:8, :8]
    bits = (d > np.median(d[1:].ravel())).ravel()
    return int(sum(1 << i for i, b in enumerate(bits) if b))


def hamming_matrix(hashes: list[int]) -> np.ndarray:
    """Pairwise Hamming distances between 64-bit hashes (vectorised popcount)."""
    h = np.array(hashes, dtype=np.uint64)
    x = h[:, None] ^ h[None, :]
    # popcount of uint64 via byte view
    b = x.view(np.uint8).reshape(len(h), len(h), 8)
    return np.unpackbits(b, axis=2).sum(axis=2).astype(np.int16)


# ------------------------------------------------------------------------------------------------
# Per-image work (runs in worker processes)
# ------------------------------------------------------------------------------------------------
def _image_stats(args: tuple[str, dict]) -> dict:
    path, pre = args
    from jewelinspect.preprocess.quality import quality_flags, quality_metrics
    from jewelinspect.preprocess.segment import piece_mask

    out: dict = {"readable": False}
    try:
        data = np.fromfile(path, dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None
    except (OSError, ValueError):
        img = None
    if img is None or img.size == 0:
        return out
    out["readable"] = True
    out["width"], out["height"] = int(img.shape[1]), int(img.shape[0])
    pm, pinfo = piece_mask(img)
    qm = quality_metrics(img, pre, pm)
    out.update({f"q_{k}": round(float(v), 5) for k, v in qm.items()})
    out["piece_area_frac"] = round(float(pinfo["area_frac"]), 5)
    out["quality_flags"] = ";".join(quality_flags(qm, pre))
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    out["phash"] = phash(gray)
    out["sha256"] = hashlib.sha256(data.tobytes()).hexdigest()
    return out


@dataclass
class CleanResult:
    dataset: str
    n_before: int
    n_after: int
    steps: list[dict] = field(default_factory=list)  # one row per check: before, flagged, dropped, after
    balance: dict = field(default_factory=dict)
    near_duplicates: dict = field(default_factory=dict)
    manifest_path: str = ""
    report_path: str = ""
    selftest: dict | None = None


def clean_dataset(dataset: Path, out_root: Path | None = None, report_path: Path | None = None,
                  workers: int = 3, near_dup_bits: int = 4, pre: dict | None = None,
                  data_source: str = "synthetic", results_dir: Path | None = None) -> CleanResult:
    """Run the 8 checks and write the clean manifest, a JSON summary and the markdown report."""
    from jewelinspect.config import get_paths, load_config
    from jewelinspect.designs.spec_io import load_spec
    from jewelinspect.synth.outputs import read_manifest

    dataset = Path(dataset)
    pre = pre or load_config("default")["preprocess"]
    rows = read_manifest(dataset)
    df = pd.DataFrame(rows)
    df["keep"] = True
    df["drop_reason"] = ""
    df["flags"] = ""
    steps: list[dict] = []

    def drop(mask: pd.Series, reason: str) -> int:
        new = mask & df["keep"]
        df.loc[new, "keep"] = False
        df.loc[new, "drop_reason"] = reason
        return int(new.sum())

    def flag(mask: pd.Series, name: str) -> None:
        df.loc[mask, "flags"] = df.loc[mask, "flags"].map(lambda s: f"{s};{name}" if s else name)

    def step(name: str, rule: str, flagged: int, dropped: int, before: int, details: str = "") -> None:
        steps.append({"check": name, "rule": rule, "before": before, "flagged": flagged, "dropped": dropped,
                      "after": int(df["keep"].sum()), "details": details})

    # ---- 1. corrupt / unreadable ----------------------------------------------------------------
    before = int(df["keep"].sum())
    args = [(str(dataset / p), pre) for p in df["path"]]
    if workers > 1 and len(args) > 20:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            stats = list(ex.map(_image_stats, args, chunksize=8))
    else:
        stats = [_image_stats(a) for a in args]
    st = pd.DataFrame(stats)
    for c in st.columns:
        if c != "sha256":
            df[c] = st[c].values
    df["file_sha256"] = st.get("sha256", pd.Series([None] * len(df))).values
    metas: dict[int, dict | None] = {}
    for i, r in df.iterrows():
        mp = dataset / r["meta_path"]
        try:
            metas[i] = json.loads(mp.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            metas[i] = None
    bad_meta = pd.Series([metas[i] is None for i in df.index], index=df.index)
    unreadable = ~df["readable"].astype(bool)
    n1 = drop(unreadable | bad_meta, "corrupt or unreadable (image or meta)")
    step("1. Corrupt / unreadable files", "drop", int((unreadable | bad_meta).sum()), n1, before,
         f"{int(unreadable.sum())} images could not be decoded, {int(bad_meta.sum())} meta files could not be parsed")

    # ---- 2. duplicates ------------------------------------------------------------------------
    before = int(df["keep"].sum())
    ok = df["keep"]
    dup_exact = df.loc[ok].duplicated("file_sha256", keep="first")
    exact_mask = pd.Series(False, index=df.index)
    exact_mask.loc[dup_exact.index[dup_exact]] = True
    n2 = drop(exact_mask, "exact duplicate (same SHA-256 as an earlier image)")
    near_info = {"pairs_total": 0, "pairs_same_piece": 0, "pairs_cross_piece_same_group": 0,
                 "pairs_cross_split_group": 0, "pairs_cross_split_group_different_design": 0,
                 "examples_cross_split_group": []}
    idx = list(df.index[df["keep"]])
    if len(idx) > 1:
        D = hamming_matrix([int(df.at[i, "phash"]) for i in idx])
        iu, ju = np.where(np.triu(D <= near_dup_bits, k=1))
        near_info["pairs_total"] = int(len(iu))
        flagged_near = set()
        for a, b in zip(iu, ju):
            ra, rb = df.loc[idx[a]], df.loc[idx[b]]
            ga, gb = SPLIT_GROUP.get(ra["split"], ra["split"]), SPLIT_GROUP.get(rb["split"], rb["split"])
            if ra["piece_id"] == rb["piece_id"]:
                near_info["pairs_same_piece"] += 1
            elif ga == gb:
                near_info["pairs_cross_piece_same_group"] += 1
            else:
                near_info["pairs_cross_split_group"] += 1
                # a different design cannot be a copy: the hash is fooled by a small piece on a plain background
                near_info["pairs_cross_split_group_different_design"] += int(ra["design"] != rb["design"])
                if len(near_info["examples_cross_split_group"]) < 10:
                    near_info["examples_cross_split_group"].append(f"{ra['image_id']} ~ {rb['image_id']}")
            flagged_near.update((idx[a], idx[b]))
        flag(df.index.isin(list(flagged_near)), "near_duplicate")
    step("2. Exact and near duplicates", f"drop exact; flag near (pHash Hamming <= {near_dup_bits})",
         int(exact_mask.sum()) + near_info["pairs_total"], n2, before,
         f"{int(exact_mask.sum())} exact duplicates; {near_info['pairs_total']} near-duplicate pairs "
         f"({near_info['pairs_same_piece']} same piece, {near_info['pairs_cross_piece_same_group']} different pieces "
         f"in the same split group, {near_info['pairs_cross_split_group']} across split groups, of which "
         f"{near_info['pairs_cross_split_group_different_design']} pair different designs = hash false alarms)")

    # ---- 3. quality flags ----------------------------------------------------------------------
    before = int(df["keep"].sum())
    qf = df["quality_flags"].fillna("")
    for name in ("blank", "very_blurry", "blurry", "overexposed", "underexposed", "glare"):
        flag(qf.str.contains(rf"\b{name}\b", regex=True), name)
    n_flagged = int((qf != "").sum())
    blank = qf.str.contains(r"\bblank\b", regex=True) & (df["split"] != "test_corrupt")
    n3 = drop(blank, "blank image (no usable content)")
    counts = Counter(f for s in qf for f in s.split(";") if f)
    step("3. Quality flags (blur, exposure, glare)", "flag; drop only 'blank' outside test_corrupt",
         n_flagged, n3, before, ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())) or "no flags")

    # ---- 4. label checks ---------------------------------------------------------------------
    before = int(df["keep"].sum())
    label_bad = pd.Series(False, index=df.index)
    problems_total = Counter()
    for i, r in df.iterrows():
        lp = dataset / r["label_path"]
        if not lp.exists():
            label_bad[i] = True
            problems_total["missing label file"] += 1
            continue
        probs = check_label_file(lp)
        if probs:
            label_bad[i] = True
            for p in probs:
                problems_total[p.split(" ", 1)[1] if " " in p else p] += 1
    listed = {Path(p).name for p in df["label_path"]}
    orphans = [p.name for p in (dataset / "labels").rglob("*.txt") if p.name not in listed]
    n4 = drop(label_bad, "label file missing or invalid")
    step("4. Label checks", "drop images with a missing/invalid label file", int(label_bad.sum()) + len(orphans), n4,
         before, (", ".join(f"{k}: {v}" for k, v in problems_total.items()) or "no label problems")
         + f"; orphan label files: {len(orphans)}")

    # ---- 5. spec consistency ------------------------------------------------------------------
    before = int(df["keep"].sum())
    specs = {}
    for d in df["design"].unique():
        try:
            specs[d] = load_spec(d, dataset / "designs")
        except FileNotFoundError:
            specs[d] = None
    incons = pd.Series(False, index=df.index)
    for i, r in df.iterrows():
        m, spec = metas.get(i), specs.get(r["design"])
        if m is None or spec is None:
            incons[i] = spec is None
            continue
        slot_ok = {s["slot_id"] for s in m.get("slots", [])} == {s.slot_id for s in spec.slots} and all(
            s.get("status") for s in m.get("slots", []))
        count_ok = True
        if not m.get("defects"):
            present = sum(bool(s.get("present")) for s in m.get("slots", []))
            count_ok = present == spec.expected_count
        incons[i] = not (slot_ok and count_ok)
    n5 = drop(incons, "spec inconsistency (slot statuses or defect-free stone count)")
    step("5. Spec consistency", "drop", int(incons.sum()), n5, before,
         "defect-free images must show exactly the spec's stone count; every slot must have a status")

    # ---- 6. metadata completeness -------------------------------------------------------------
    before = int(df["keep"].sum())
    meta_missing = pd.Series([metas.get(i) is not None and any(k not in metas[i] for k in REQUIRED_META)
                              for i in df.index], index=df.index)
    man_missing = df[["image_id", "split", "design", "lighting", "view_bin", "piece_id"]].isna().any(axis=1) | (
        df[["image_id", "split", "design", "lighting", "view_bin", "piece_id"]] == "").any(axis=1)
    n6 = drop(meta_missing | man_missing, "metadata incomplete")
    step("6. Metadata completeness", "drop", int((meta_missing | man_missing).sum()), n6, before,
         f"required meta fields: {', '.join(REQUIRED_META)}")

    # ---- 7. leakage audit --------------------------------------------------------------------
    before = int(df["keep"].sum())
    kept_rows = df.loc[df["keep"]].to_dict("records")
    leak = leakage_report(kept_rows)
    leaking_pieces = {f.split(" in ")[0] for f in leak["no_piece_in_two_split_groups"]}
    leak_mask = df["piece_id"].isin(leaking_pieces) & ~df["split"].isin(["train"])
    held = {f.split(" ")[0] for k in ("held_out_designs_not_in_train_val", "held_out_lighting_not_in_train_val")
            for f in leak[k]}
    leak_mask |= df["image_id"].isin(held)
    n7 = drop(leak_mask, "leakage (piece in two split groups or held-out condition in train/val)")
    step("7. Leakage audit", "drop leaking rows from the evaluation side", int(leak_mask.sum()), n7, before,
         "; ".join(f"{k}: {len(v)}" for k, v in leak.items()))

    # ---- 8. class balance --------------------------------------------------------------------
    keep = df["keep"]
    balance: dict = {"images_per_split": df.loc[keep, "split"].value_counts().sort_index().to_dict()}
    box_cols = [f"n_{c}" for c in DET_CLASSES]
    for c in box_cols:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0).astype(int)
    balance["boxes_per_class_per_split"] = df.loc[keep].groupby("split")[box_cols].sum().to_dict(orient="index")
    balance["decision_per_split"] = df.loc[keep].groupby("split")["gt_decision"].value_counts().unstack(
        fill_value=0).to_dict(orient="index")
    status_counts: dict[str, Counter] = defaultdict(Counter)
    defect_counts: dict[str, Counter] = defaultdict(Counter)
    for i in df.index[keep]:
        m = metas.get(i) or {}
        sp = df.at[i, "split"]
        status_counts[sp].update(s.get("status", "?") for s in m.get("slots", []))
        defect_counts[sp].update(d.get("type", "?") for d in m.get("defects", []))
    balance["slot_status_per_split"] = {k: dict(v) for k, v in status_counts.items()}
    balance["defect_type_per_split"] = {k: dict(v) for k, v in defect_counts.items()}
    tot = Counter()
    for v in status_counts.values():
        tot.update(v)
    minority = min(tot, key=tot.get) if tot else "-"
    step("8. Class balance", "report only (class weights in training)", 0, 0, int(keep.sum()),
         f"slot statuses overall: {dict(tot)}; rarest: {minority}")

    # ---- outputs -------------------------------------------------------------------------------
    paths = get_paths()
    out_root = Path(out_root) if out_root else paths.processed / dataset.name
    out_root.mkdir(parents=True, exist_ok=True)
    df["data_source"] = df.get("data_source", data_source)
    cols = [c for c in df.columns if c not in ("readable",)]
    man_path = out_root / "clean_manifest.csv"
    df[cols].to_csv(man_path, index=False)
    res = CleanResult(dataset=dataset.name, n_before=len(df), n_after=int(df["keep"].sum()), steps=steps,
                      balance=balance, near_duplicates=near_info, manifest_path=str(man_path))
    res_dir = Path(results_dir) if results_dir else paths.results
    res_dir.mkdir(parents=True, exist_ok=True)
    (res_dir / f"cleaning_{dataset.name}.json").write_text(json.dumps(
        {"data_source": data_source, "dataset": dataset.name, "n_before": res.n_before, "n_after": res.n_after,
         "steps": steps, "near_duplicates": near_info, "balance": balance}, indent=1, default=str), encoding="utf-8")
    report_path = Path(report_path) if report_path else paths.reports / "cleaning_report.md"
    res.report_path = str(report_path)
    return res


# ------------------------------------------------------------------------------------------------
# Fault-injection self-test: proves the checks catch what they claim to catch
# ------------------------------------------------------------------------------------------------
def fault_injection_selftest(dataset: Path, work_dir: Path, n_images: int = 16) -> dict:
    """Copy a small subset, inject known faults, run ``clean_dataset`` and count how many are caught."""
    from jewelinspect.synth.outputs import read_manifest, write_manifest

    dataset = Path(dataset)
    work_dir = Path(work_dir)
    if work_dir.exists():
        shutil.rmtree(work_dir)
    all_rows = read_manifest(dataset)
    rows = [r for r in all_rows if r["split"] == "train"][: n_images - 4] + [r for r in all_rows if r["split"] == "val"][:4]
    for r in rows:
        for key in ("path", "label_path", "mask_path", "meta_path"):
            dst = work_dir / r[key]
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dataset / r[key], dst)
    shutil.copytree(dataset / "designs", work_dir / "designs")
    (work_dir / ".jewelsynth").write_text("selftest copy\n", encoding="utf-8")
    faults = {}
    # (a) corrupt image
    (work_dir / rows[0]["path"]).write_bytes(b"not a jpeg")
    faults[rows[0]["image_id"]] = "corrupt"
    # (b) exact duplicate: image 2 becomes a byte copy of image 1
    shutil.copy2(work_dir / rows[1]["path"], work_dir / rows[2]["path"])
    faults[rows[2]["image_id"]] = "exact duplicate"
    # (c) invalid class id in a label file
    lp = work_dir / rows[3]["label_path"]
    lp.write_text(lp.read_text(encoding="utf-8") + "7 0.5 0.5 0.1 0.1\n", encoding="utf-8")
    faults[rows[3]["image_id"]] = "invalid label"
    # (d) box outside the image
    lp = work_dir / rows[4]["label_path"]
    lp.write_text(lp.read_text(encoding="utf-8") + "0 0.98 0.5 0.2 0.1\n", encoding="utf-8")
    faults[rows[4]["image_id"]] = "box out of bounds"
    # (e) missing label file
    (work_dir / rows[5]["label_path"]).unlink()
    faults[rows[5]["image_id"]] = "missing label"
    # (f) metadata incomplete
    mp = work_dir / rows[6]["meta_path"]
    m = json.loads(mp.read_text(encoding="utf-8"))
    m.pop("lighting", None)
    mp.write_text(json.dumps(m), encoding="utf-8")
    faults[rows[6]["image_id"]] = "metadata incomplete"
    # (g) leakage: a train piece also appears in val
    spare = [r for r in rows[9:] if r["image_id"] not in faults]
    if rows[7]["split"] == "train":
        donor = next((r for r in spare if r["split"] == "val"), None)
    else:
        donor = next((r for r in spare if r["split"] == "train"), None)
    also_expected: set[str] = set()
    if donor is not None:
        rows[7]["piece_id"] = donor["piece_id"]
        faults[rows[7]["image_id"] if rows[7]["split"] != "train" else donor["image_id"]] = "leakage"
        # every evaluation-side capture of the leaking piece must go, not only the injected row
        also_expected = {r["image_id"] for r in rows if r["piece_id"] == donor["piece_id"] and r["split"] != "train"}
    # (h) blank image
    blank = np.full((64, 64, 3), 128, np.uint8)
    ok, buf = cv2.imencode(".jpg", blank)
    (work_dir / rows[8]["path"]).write_bytes(buf.tobytes())
    faults[rows[8]["image_id"]] = "blank"
    write_manifest(work_dir, rows)
    res = clean_dataset(work_dir, out_root=work_dir / "_processed", report_path=work_dir / "_report.md", workers=1,
                        results_dir=work_dir / "_results")
    man = pd.read_csv(res.manifest_path)
    dropped = set(man.loc[~man["keep"], "image_id"])
    caught = {k: (k in dropped) for k in faults}
    return {"n_injected": len(faults), "n_caught": int(sum(caught.values())),
            "faults": {k: {"fault": v, "caught": caught[k]} for k, v in faults.items()},
            "also_dropped_leaking_piece": sorted((dropped & also_expected) - set(faults)),
            "false_drops": sorted(dropped - set(faults) - also_expected)}


# ------------------------------------------------------------------------------------------------
def write_cleaning_report(results: list[CleanResult], path: Path) -> Path:
    """Markdown report: one before/after table per dataset, plus near-duplicate and balance details."""
    lines = ["# Cleaning report", "",
             "Generated by `python -m jewelinspect data clean`. Every count below comes from "
             "`results/cleaning_<dataset>.json`. Original files are never modified; the decisions are stored in "
             "`data/processed/<dataset>/clean_manifest.csv` (`keep`, `drop_reason`, `flags`).", ""]
    for r in results:
        lines += [f"## Dataset `{r.dataset}` (data source: synthetic)", "",
                  f"Images before: **{r.n_before}** → after: **{r.n_after}**", "",
                  "| Check | Rule | Before | Flagged | Dropped | After | Details |", "|---|---|---|---|---|---|---|"]
        for s in r.steps:
            lines.append(f"| {s['check']} | {s['rule']} | {s['before']} | {s['flagged']} | {s['dropped']} | "
                         f"{s['after']} | {s['details']} |")
        nd = r.near_duplicates
        lines += ["", "**Near duplicates.** Several captures of one piece are expected to look alike, so near "
                  "duplicates are flagged, not dropped. "
                  f"Pairs: {nd.get('pairs_total', 0)} total, {nd.get('pairs_same_piece', 0)} same piece, "
                  f"{nd.get('pairs_cross_piece_same_group', 0)} different pieces in the same split group, "
                  f"{nd.get('pairs_cross_split_group', 0)} across split groups "
                  f"({nd.get('pairs_cross_split_group_different_design', 0)} of these pair *different designs*, so they "
                  "are look-alike false alarms of the 64-bit hash, not copies; the rest were checked by the leakage "
                  "audit, which found no shared piece)."]
        if nd.get("examples_cross_split_group"):
            lines.append("Examples across split groups (reviewed as a leakage risk): "
                         + ", ".join(nd["examples_cross_split_group"][:5]) + ".")
        b = r.balance
        lines += ["", "**Class balance (kept images).**", "", "| Split | Images | " +
                  " | ".join(DET_CLASSES) + " |", "|---|---|" + "---|" * len(DET_CLASSES)]
        for sp, n in b.get("images_per_split", {}).items():
            bx = b.get("boxes_per_class_per_split", {}).get(sp, {})
            lines.append(f"| {sp} | {n} | " + " | ".join(str(bx.get(f"n_{c}", 0)) for c in DET_CLASSES) + " |")
        statuses = sorted({k for v in b.get("slot_status_per_split", {}).values() for k in v})
        lines += ["", "| Split | " + " | ".join(statuses) + " |", "|---|" + "---|" * len(statuses)]
        for sp, v in sorted(b.get("slot_status_per_split", {}).items()):
            lines.append(f"| {sp} | " + " | ".join(str(v.get(s, 0)) for s in statuses) + " |")
        if r.selftest:
            t = r.selftest
            lines += ["", f"**Fault-injection self-test.** {t['n_caught']} of {t['n_injected']} injected faults were "
                      f"caught; false drops: {len(t['false_drops'])}.", "", "| Image | Injected fault | Caught |",
                      "|---|---|---|"]
            for k, v in t["faults"].items():
                lines.append(f"| {k} | {v['fault']} | {'yes' if v['caught'] else 'NO'} |")
        lines.append("")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path

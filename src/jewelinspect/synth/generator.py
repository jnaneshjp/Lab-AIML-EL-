"""JewelSynth dataset generator: plan → render → write (spec §4a, §4c).

Determinism: every image has its own seed list ``[seed, design_index, piece_index, capture_code]``.
Random numbers never depend on the order in which images are rendered, so one process and many
processes produce byte-identical files (tested in ``tests/test_synth.py``).

Leakage control: the split is decided per *piece instance* before anything is rendered. All
captures of a piece (including its reworked "after" capture) share that split. L3 (harsh glare)
captures are rendered only for test pieces and held-out designs only appear in their own split.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import shutil
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from jewelinspect.config import config_hash, deep_merge, get_paths, load_config
from jewelinspect.designs.families import Family, all_families, get_family
from jewelinspect.designs.spec_io import save_spec, validate_spec
from jewelinspect.designs.zones import VALUE_TO_KIND, default_zones
from jewelinspect.inspect.decision import decide_confident
from jewelinspect.inspect.severity import extent_area, extent_misaligned, extent_scratch, make_defect
from jewelinspect.policy import load_policy
from jewelinspect.schemas import DET_CLASSES, DesignSpec, Policy
from jewelinspect.synth.backgrounds import MM_PER_DESIGN_PX
from jewelinspect.synth.camera import CameraParams, sample_camera, view_bin
from jewelinspect.synth.pieces import Piece, StoneState, reworked, sample_piece
from jewelinspect.synth.render import Capture, design_assets, render_capture

log = logging.getLogger(__name__)
MARKER_FILE = ".jewelsynth"


def spec_from_family(fam: Family) -> DesignSpec:
    return DesignSpec(design_id=fam.design_id, name=fam.name, family=fam.family, category=fam.category, version=1,
                      source="synthetic-cad", canonical_size=1024, mm_per_px=MM_PER_DESIGN_PX,
                      symmetry_order=fam.symmetry_order, metal=fam.metal, golden_images=["golden_L1.jpg"],
                      zone_mask="zones.png", slots=fam.slots, zones=default_zones(), held_out=fam.held_out,
                      notes=fam.notes)


def nominal_piece(spec: DesignSpec, metal: str | None = None) -> Piece:
    stones = {s.slot_id: StoneState(slot_id=s.slot_id, role=s.role, colour=s.colour, colour_name=s.colour_name,
                                    shape=s.shape, aspect=s.aspect, prongs=["ok"] * s.prong_count) for s in spec.slots}
    return Piece(piece_id=f"{spec.design_id}-GOLDEN", design_id=spec.design_id, metal=metal or spec.metal,
                 stones=stones)


def render_golden(fam: Family, spec: DesignSpec, cfg: dict, size: int = 1024) -> np.ndarray:
    """Defect-free reference render: L1 diffuse light, straight-down view, white background, no noise."""
    light = dict(cfg["lighting"]["L1"])
    light["noise"] = 0.0
    light["sparkle"] = 0.0
    cap = Capture("golden", "L1", "white", 0, CameraParams(jpeg_quality=95), {})
    out = render_capture(fam, spec, nominal_piece(spec), cap, light, size, cfg["supersample"],
                         np.random.default_rng([0, 0]), cfg["metals"])
    return out.image


def build_designs(cfg: dict, root: Path | None = None) -> dict[str, DesignSpec]:
    """Write spec.json, zones.png and golden_L1.jpg for all 10 families (validated)."""
    root = Path(root) if root else get_paths().designs
    specs = {}
    golden_size = int(cfg.get("golden_size", 1024))
    for fam in all_families():
        spec = spec_from_family(fam)
        errs = validate_spec(spec)
        if errs:
            raise ValueError(f"{spec.design_id}: {errs}")
        d = root / spec.design_id
        d.mkdir(parents=True, exist_ok=True)
        save_spec(spec, root)
        _, zmask, _ = design_assets(spec.design_id)
        cv2.imwrite(str(d / "zones.png"), zmask)
        cv2.imwrite(str(d / "golden_L1.jpg"), render_golden(fam, spec, cfg, golden_size),
                    [cv2.IMWRITE_JPEG_QUALITY, 95])
        specs[spec.design_id] = spec
    return specs


# ---------------------------------------------------------------------------------------------
# Planning
# ---------------------------------------------------------------------------------------------
@dataclass
class Job:
    image_id: str
    split: str
    design_id: str
    design_index: int
    piece_index: int
    piece: Piece
    kind: str  # as-made | reworked | unseen_lighting
    lighting: str
    background: str
    bg_variant: int
    camera: CameraParams
    hard_negatives: dict[str, str] = field(default_factory=dict)
    seed: list[int] = field(default_factory=list)


def _split_pieces(n: int, rng: np.random.Generator, fr: dict) -> list[str]:
    order = rng.permutation(n)
    n_val = max(1, int(round(fr["val"] * n))) if n >= 3 else 0
    n_test = max(1, int(round(fr["test"] * n))) if n >= 3 else 0
    n_train = n - n_val - n_test
    labels = ["train"] * n_train + ["val"] * n_val + ["test"] * n_test
    out = [""] * n
    for pos, idx in enumerate(order):
        out[idx] = labels[pos]
    return out


def _choice(rng: np.random.Generator, table: dict[str, float]) -> str:
    keys = list(table.keys())
    p = np.array([table[k] for k in keys], dtype=np.float64)
    return str(rng.choice(keys, p=p / p.sum()))


def _hard_negatives(spec: DesignSpec, piece: Piece, lighting: str, rng: np.random.Generator, cfg: dict) -> dict:
    hn = {}
    for s in spec.slots:
        st = piece.stones[s.slot_id]
        if not st.present or st.shape == "cabochon":
            continue
        for mode, c in cfg["hard_negatives"].items():
            p = c["L3_prob"] if lighting == "L3" else c["base_prob"]
            if rng.random() < p:
                hn[s.slot_id] = mode
                break
    return hn


def plan_jobs(cfg: dict, specs: dict[str, DesignSpec], seed: int) -> list[Job]:
    jobs: list[Job] = []
    fams = all_families()
    only = set(cfg.get("designs") or [f.design_id for f in fams])
    for di, fam in enumerate(fams):
        if fam.design_id not in only:
            continue
        spec = specs[fam.design_id]
        n = cfg["pieces_per_heldout_design"] if fam.held_out else cfg["pieces_per_seen_design"]
        splits = ["test_unseen_design"] * n if fam.held_out else \
            _split_pieces(n, np.random.default_rng([seed, di, 777]), cfg["splits"])
        _, zmask, _ = design_assets(fam.design_id)
        for pi in range(n):
            prng = np.random.default_rng([seed, di, pi])
            piece_id = f"{fam.design_id}-P{pi:03d}"
            piece = sample_piece(fam, spec, zmask, piece_id, prng, cfg)
            split = splits[pi]
            n_cap = int(prng.integers(cfg["captures_per_piece"][0], cfg["captures_per_piece"][1] + 1))
            plan = [("as-made", f"C{c + 1:02d}", piece, 100 + c, None) for c in range(n_cap)]
            if piece.defective and prng.random() < cfg["after_capture_prob"]:
                plan.append(("reworked", "A01", reworked(piece, spec), 200, None))
            if split == "test":
                n_u = int(prng.integers(cfg["unseen_lighting_captures"][0], cfg["unseen_lighting_captures"][1] + 1))
                plan += [("unseen_lighting", f"U{u + 1:02d}", piece, 300 + u, "L3") for u in range(n_u)]
            used_lights: list[str] = []
            for kind, suffix, pc, code, forced_light in plan:
                crng = np.random.default_rng([seed, di, pi, code])
                if forced_light:
                    light = forced_light
                else:
                    choices = [li for li in cfg["splits"]["seen_lighting"]
                               if kind != "reworked" or li not in used_lights[-1:]]
                    light = str(choices[int(crng.integers(len(choices)))])
                    used_lights.append(light)
                bg = _choice(crng, cfg["backgrounds"])
                cam = sample_camera(crng, cfg, tray=(bg == "tray"))
                jobs.append(Job(image_id=f"{fam.design_id}_P{pi:03d}_{suffix}",
                                split="test_unseen_lighting" if kind == "unseen_lighting" else split,
                                design_id=fam.design_id, design_index=di, piece_index=pi, piece=pc, kind=kind,
                                lighting=light, background=bg, bg_variant=int(crng.integers(2)), camera=cam,
                                hard_negatives=_hard_negatives(spec, pc, light, crng, cfg),
                                seed=[seed, di, pi, code]))
    return jobs


# ---------------------------------------------------------------------------------------------
# Ground truth
# ---------------------------------------------------------------------------------------------
def gt_defects(spec: DesignSpec, piece: Piece, surface_gt: list[dict], policy: Policy) -> list:
    """Ground-truth Defect list for a rendered capture, scored with the same policy as inspection."""
    zone_kind = {z.zone_id: z.kind for z in spec.zones}
    out = []
    metal, _, _ = design_assets(spec.design_id)
    piece_area = float((metal > 127).sum())
    n = 0
    for s in spec.slots:
        st = piece.stones[s.slot_id]
        zk = zone_kind[s.zone_id]
        if st.status == "missing" or not st.present:
            out.append(make_defect(f"GT{n:02d}", "missing_stone", policy, role=s.role, zone_kind=zk, slot_id=s.slot_id,
                                   zone_id=s.zone_id, source_module="ground_truth"))
            n += 1
        elif st.status == "misaligned":
            off = math.hypot(st.dx, st.dy) / s.diameter
            out.append(make_defect(f"GT{n:02d}", "misaligned_stone", policy, role=s.role, zone_kind=zk,
                                   slot_id=s.slot_id, zone_id=s.zone_id, extent=extent_misaligned(off, s.tol_offset),
                                   source_module="ground_truth", evidence=f"offset_norm={off:.3f}"))
            n += 1
        elif st.status == "wrong_stone":
            out.append(make_defect(f"GT{n:02d}", "wrong_stone", policy, role=s.role, zone_kind=zk, slot_id=s.slot_id,
                                   zone_id=s.zone_id, source_module="ground_truth"))
            n += 1
        elif st.status == "tilted":
            out.append(make_defect(f"GT{n:02d}", "tilted_stone", policy, role=s.role, zone_kind=zk, slot_id=s.slot_id,
                                   zone_id=s.zone_id, source_module="ground_truth"))
            n += 1
        if any(p != "ok" for p in st.prongs):
            out.append(make_defect(f"GT{n:02d}", "prong_defect", policy, role=s.role, zone_kind=zk, slot_id=s.slot_id,
                                   zone_id=s.zone_id, source_module="ground_truth"))
            n += 1
    for sg in surface_gt:
        zk = VALUE_TO_KIND.get(sg["zone_value"], "metal_front")
        if sg["kind"] == "scratch":
            ext = extent_scratch(sg["length_design"], spec.canonical_size, policy)
            out.append(make_defect(f"GT{n:02d}", "scratch", policy, zone_kind=zk, extent=ext,
                                   source_module="ground_truth", evidence=f"length={sg['length_design']:.0f}px"))
        else:
            ext = extent_area(sg["area_design"] / max(piece_area, 1.0), policy)
            out.append(make_defect(f"GT{n:02d}", "surface_anomaly", policy, zone_kind=zk, extent=ext,
                                   source_module="ground_truth", evidence=f"unlabelled {sg['kind']}"))
        n += 1
    return out


def _r(x, nd: int = 4):
    if isinstance(x, float):
        return round(x, nd)
    if isinstance(x, list):
        return [_r(v, nd) for v in x]
    if isinstance(x, tuple):
        return [_r(v, nd) for v in x]
    if isinstance(x, dict):
        return {k: _r(v, nd) for k, v in x.items()}
    if isinstance(x, (np.floating,)):
        return round(float(x), nd)
    if isinstance(x, (np.integer,)):
        return int(x)
    return x


def _yolo_lines(labels: list[dict], size: int) -> list[str]:
    lines = []
    for lab in labels:
        x1, y1, x2, y2 = lab["bbox"]
        if x2 - x1 < 1 or y2 - y1 < 1:
            continue
        cls = DET_CLASSES.index(lab["cls"])
        lines.append(f"{cls} {(x1 + x2) / 2 / size:.6f} {(y1 + y2) / 2 / size:.6f} {(x2 - x1) / size:.6f} "
                     f"{(y2 - y1) / size:.6f}")
    return lines


def _write(path: Path, data: bytes) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def render_job(job: Job, cfg: dict, out_dir: Path, policy_raw: dict) -> dict:
    """Render one image and write image, label, mask and meta files. Returns the manifest record."""
    policy = Policy.model_validate(policy_raw)
    fam = get_family(job.design_id)
    from jewelinspect.synth.generator import spec_from_family  # local: keeps worker import light

    spec = spec_from_family(fam)
    rng = np.random.default_rng(job.seed + [9])
    light = cfg["lighting"][job.lighting]
    cap = Capture(job.image_id, job.lighting, job.background, job.bg_variant, job.camera, job.hard_negatives)
    res = render_capture(fam, spec, job.piece, cap, light, cfg["image_size"], cfg["supersample"], rng, cfg["metals"])
    defects = gt_defects(spec, job.piece, res.surface, policy)
    decision, reasons, q = decide_confident(defects, policy)
    size = cfg["image_size"]
    ok, jpg = cv2.imencode(".jpg", res.image, [cv2.IMWRITE_JPEG_QUALITY, int(job.camera.jpeg_quality)])
    ok2, png = cv2.imencode(".png", res.mask)
    if not (ok and ok2):
        raise RuntimeError(f"encode failed for {job.image_id}")
    rel_img = Path("images") / job.split / f"{job.image_id}.jpg"
    rel_lab = Path("labels") / job.split / f"{job.image_id}.txt"
    rel_mask = Path("masks") / job.split / f"{job.image_id}.png"
    rel_meta = Path("meta") / job.split / f"{job.image_id}.json"
    h_img = _write(out_dir / rel_img, jpg.tobytes())
    yolo = _yolo_lines(res.labels, size)
    label_txt = "\n".join(yolo)
    h_lab = _write(out_dir / rel_lab, (label_txt + ("\n" if label_txt else "")).encode("utf-8"))
    h_mask = _write(out_dir / rel_mask, png.tobytes())
    vb = view_bin(job.camera.tilt_deg, cfg["camera"]["view_bins"])
    meta = {
        "image_id": job.image_id, "file": rel_img.as_posix(), "split": job.split, "data_source": "synthetic",
        "design_id": job.design_id, "design_version": spec.version, "piece_id": job.piece.piece_id,
        "state": job.piece.state, "capture_kind": job.kind, "seed": job.seed, "lighting": job.lighting,
        "lighting_name": light["name"], "background": job.background, "view_bin": vb,
        "camera": job.camera.to_dict(), "light_azimuth_deg": res.light_az_deg, "image_size": [size, size],
        "H_design_to_image": res.H.tolist(),
        "mm_per_px": MM_PER_DESIGN_PX / float(np.sqrt(abs(np.linalg.det(res.H[:2, :2])))),
        "metal": job.piece.metal, "slots": res.slots, "surface_defects": res.surface,
        "labels": [lab for lab in res.labels if lab["bbox"][2] - lab["bbox"][0] >= 1
                   and lab["bbox"][3] - lab["bbox"][1] >= 1],  # exactly the boxes written to the label file
        "hard_negatives": job.hard_negatives,
        "injected": job.piece.injected, "defects": [d.model_dump(mode="json") for d in defects],
        "gt_decision": decision, "gt_decision_reasons": reasons, "gt_quality_score": q,
        "gt_note": "Ground-truth decision = the inspection policy applied to the injected ground-truth defects.",
    }
    meta_r = _r(meta)
    # The homography is stored at full precision: its perspective terms are ~1e-4, so rounding them to
    # 4 decimals moved projected points by up to ~16 px (found while debugging registration in Phase 4).
    meta_r["H_design_to_image"] = [[float(v) for v in row] for row in res.H.tolist()]
    meta_bytes = json.dumps(meta_r, indent=1, sort_keys=True).encode("utf-8")
    h_meta = _write(out_dir / rel_meta, meta_bytes)
    n_lab = {c: sum(line.split()[0] == str(i) for line in yolo) for i, c in enumerate(DET_CLASSES)}
    return {
        "image_id": job.image_id, "path": rel_img.as_posix(), "sha256": h_img, "split": job.split,
        "design": job.design_id, "lighting": job.lighting, "view_bin": vb, "piece_id": job.piece.piece_id,
        "state": job.piece.state, "kind": job.kind, "background": job.background, "data_source": "synthetic",
        "label_path": rel_lab.as_posix(), "label_sha256": h_lab, "mask_path": rel_mask.as_posix(),
        "mask_sha256": h_mask, "meta_path": rel_meta.as_posix(), "meta_sha256": h_meta,
        "gt_decision": decision, "n_defects": len(defects), "tilt_deg": round(job.camera.tilt_deg, 2),
        **{f"n_{c}": v for c, v in n_lab.items()},
    }


def _corrupt(img: np.ndarray, kind: str, level: int, cfg: dict, rng: np.random.Generator) -> tuple[np.ndarray, int]:
    c = cfg["corruption"]
    q = 95
    if kind == "blur":
        img = cv2.GaussianBlur(img, (0, 0), c["blur_sigma_px"][level])
    elif kind == "noise":
        n = rng.standard_normal(img.shape).astype(np.float32) * c["noise_sigma"][level] * 255
        img = np.clip(img.astype(np.float32) + n, 0, 255).astype(np.uint8)
    elif kind == "jpeg":
        q = int(c["jpeg_quality"][level])
    return img, q


def make_corrupt(records: list[dict], cfg: dict, out_dir: Path, seed: int) -> list[dict]:
    """test_corrupt: graded blur / noise / JPEG versions of as-made test images (labels unchanged)."""
    base = sorted([r for r in records if r["split"] == "test" and r["kind"] == "as-made"], key=lambda r: r["image_id"])
    rng = np.random.default_rng([seed, 4242])
    if not base:
        return []
    pick = rng.choice(len(base), size=min(cfg["corrupt_base_images"], len(base)), replace=False)
    out = []
    for i in sorted(pick.tolist()):
        r = base[i]
        img = cv2.imread(str(out_dir / r["path"]))
        meta = json.loads((out_dir / r["meta_path"]).read_text(encoding="utf-8"))
        for kind in ("blur", "noise", "jpeg"):
            for level in range(3):
                crng = np.random.default_rng([seed, 4242, i, level, len(kind)])
                im2, q = _corrupt(img, kind, level, cfg, crng)
                iid = f"{r['image_id']}_{kind}{level + 1}"
                ok, jpg = cv2.imencode(".jpg", im2, [cv2.IMWRITE_JPEG_QUALITY, q])
                rel_img = Path("images/test_corrupt") / f"{iid}.jpg"
                rel_lab = Path("labels/test_corrupt") / f"{iid}.txt"
                rel_mask = Path("masks/test_corrupt") / f"{iid}.png"
                rel_meta = Path("meta/test_corrupt") / f"{iid}.json"
                h_img = _write(out_dir / rel_img, jpg.tobytes())
                h_lab = _write(out_dir / rel_lab, (out_dir / r["label_path"]).read_bytes())
                h_mask = _write(out_dir / rel_mask, (out_dir / r["mask_path"]).read_bytes())
                m2 = dict(meta)
                m2.update({"image_id": iid, "file": rel_img.as_posix(), "split": "test_corrupt",
                           "capture_kind": "corrupt", "base_image_id": r["image_id"],
                           "corruption": {"type": kind, "level": level + 1}})
                m2r = _r(m2)
                m2r["H_design_to_image"] = meta["H_design_to_image"]  # keep full precision (see D36)
                h_meta = _write(out_dir / rel_meta, json.dumps(m2r, indent=1, sort_keys=True).encode("utf-8"))
                rec = dict(r)
                rec.update({"image_id": iid, "path": rel_img.as_posix(), "sha256": h_img, "split": "test_corrupt",
                            "kind": f"corrupt_{kind}{level + 1}", "label_path": rel_lab.as_posix(), "label_sha256": h_lab,
                            "mask_path": rel_mask.as_posix(), "mask_sha256": h_mask, "meta_path": rel_meta.as_posix(),
                            "meta_sha256": h_meta})
                out.append(rec)
    return out


def _render_job_star(args):
    return render_job(*args)


def generate(mode: str = "quick", seed: int | None = None, out: Path | None = None, workers: int = 1,
             designs_root: Path | None = None, overrides: dict | None = None) -> Path:
    """Generate a full JewelSynth dataset and return its folder.

    ``overrides`` is merged into the config (tests use it for tiny, fast datasets)."""
    cfg = load_config("synth", mode)
    if overrides:
        cfg = deep_merge(cfg, overrides)
    seed = int(cfg["seed"] if seed is None else seed)
    out_dir = Path(out) if out else get_paths().synth / mode
    if out_dir.exists():
        if not (out_dir / MARKER_FILE).exists() and any(out_dir.iterdir()):
            raise FileExistsError(f"{out_dir} exists and is not a JewelSynth folder; refusing to overwrite")
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    (out_dir / MARKER_FILE).write_text("generated by jewelinspect synth\n", encoding="utf-8")
    t0 = time.time()
    specs = build_designs(cfg, designs_root)
    for did in specs:  # copy specs and golden images into the dataset folder
        shutil.copytree((Path(designs_root) if designs_root else get_paths().designs) / did, out_dir / "designs" / did)
    policy = load_policy()
    policy_raw = policy.model_dump(mode="json")
    jobs = plan_jobs(cfg, specs, seed)
    log.info("JewelSynth %s: %d planned images, seed %d, workers %d", mode, len(jobs), seed, workers)
    args = [(j, cfg, out_dir, policy_raw) for j in jobs]
    t1 = time.time()
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            records = list(ex.map(_render_job_star, args, chunksize=4))
    else:
        records = [render_job(*a) for a in args]
    t_render = time.time() - t1
    records += make_corrupt(records, cfg, out_dir, seed)
    from jewelinspect.synth.outputs import write_dataset_files

    stats = {"mode": mode, "seed": seed, "workers": workers, "n_images": len(records),
             "render_seconds": round(t_render, 1), "total_seconds": round(time.time() - t0, 1),
             "images_per_second_render": round(len(jobs) / max(t_render, 1e-6), 2),
             "config_hash": config_hash(cfg, policy_raw)}
    write_dataset_files(out_dir, records, cfg, specs, stats)
    log.info("JewelSynth done: %d images in %.1fs (%.2f img/s rendering)", len(records), stats["total_seconds"],
             stats["images_per_second_render"])
    return out_dir

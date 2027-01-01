"""One-class anomaly detection (S3): a minimal in-repo PatchCore [4] and a registered 1−SSIM baseline.

Why one-class: dents, porosity, stains and solder blobs are never labelled (and real workshops cannot
label every kind of surface damage). Both models learn only what *good* pieces look like.

PatchCore, step by step:
1. Rectify: warp the photo into the design frame (cropped to the piece's bounding box), so the same
   pixel always shows the same part of the design.
2. Features: a frozen ImageNet ResNet-18 (WideResNet-50-2 for --full); layer2 + layer3 feature maps,
   each averaged over a 3×3 neighbourhood (local context), layer3 upsampled to layer2's grid, concatenated.
   Every grid cell is one "patch" vector.
3. Memory bank: the patch vectors of all defect-free training images, reduced by a greedy coreset
   (keep the 1–10% of patches that best cover the rest), per design or shared across designs.
4. Score: each test patch's distance to its nearest neighbour in the bank, upsampled and Gaussian-smoothed
   into an anomaly map; masked to metal/setting zones and down-weighted under glare. Image score = max.

SSIM baseline: 1 − SSIM between the rectified photo and the rectified golden image (skimage
``structural_similarity(full=True)``), with the same masking, smoothing and thresholding.
Thresholds are calibrated on *validation good* images.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import cv2
import numpy as np

from jewelinspect.config import get_paths, load_config, set_seed
from jewelinspect.schemas import DesignSpec

log = logging.getLogger(__name__)


# ------------------------------------------------------------------------------------------------
# Geometry: rectify into the design crop
# ------------------------------------------------------------------------------------------------
def design_crop_box(zmask: np.ndarray | None, canonical: int, margin: float = 0.06) -> tuple[float, float, float]:
    """Square (x0, y0, side) in design px around the piece silhouette (zones > 0)."""
    if zmask is None or not (zmask > 0).any():
        return 0.0, 0.0, float(canonical)
    ys, xs = np.nonzero(zmask > 0)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    side = max(x1 - x0, y1 - y0) * (1 + 2 * margin)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return float(cx - side / 2), float(cy - side / 2), float(side)


def crop_to_image(H: np.ndarray, box: tuple[float, float, float], size: int) -> np.ndarray:
    """3×3 map from rectified-crop pixels to photo pixels (photo = H · design, design = crop scaled)."""
    x0, y0, side = box
    s = side / size
    C = np.array([[s, 0, x0], [0, s, y0], [0, 0, 1]], np.float64)
    return np.asarray(H, np.float64) @ C


def rectify(img: np.ndarray, H: np.ndarray, box: tuple[float, float, float], size: int,
            interp: int = cv2.INTER_LINEAR) -> np.ndarray:
    M = crop_to_image(H, box, size)
    return cv2.warpPerspective(img, M, (size, size), flags=interp | cv2.WARP_INVERSE_MAP,
                               borderMode=cv2.BORDER_CONSTANT)


def stone_mask(spec: DesignSpec, box: tuple[float, float, float], size: int, frac: float = 0.55) -> np.ndarray:
    """1 inside each stone disc (radius ``frac`` × diameter) in crop px. Stone appearance (sparkle, colour,
    an empty seat) is judged by slot verification and stage-2; the anomaly map covers metal and settings."""
    x0, y0, side = box
    s = size / side
    m = np.zeros((size, size), np.uint8)
    for sl in spec.slots:
        cv2.circle(m, (int(round((sl.x - x0) * s)), int(round((sl.y - y0) * s))), max(1, int(round(frac * sl.diameter * s))),
                   1, -1)
    return m


def zone_crop(zmask: np.ndarray | None, box: tuple[float, float, float], size: int) -> np.ndarray:
    """The zone-label image cut to the same design crop (nearest neighbour keeps label values)."""
    if zmask is None:
        return np.ones((size, size), np.uint8)
    x0, y0, side = box  # NOTE: callers remove stone interiors with ``stone_mask`` (see ``analysis_zone``)
    s = side / size
    C = np.array([[s, 0, x0], [0, s, y0], [0, 0, 1]], np.float64)
    return cv2.warpPerspective(zmask, C, (size, size), flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP)


def analysis_zone(zmask: np.ndarray | None, spec: DesignSpec, box, size: int) -> np.ndarray:
    """Zone labels of metal and settings with the stone interiors removed (0 = not analysed)."""
    zc = zone_crop(zmask, box, size).copy()
    zc[stone_mask(spec, box, size) > 0] = 0
    return zc


def _prep(img: np.ndarray) -> np.ndarray:
    from jewelinspect.preprocess.color import gray_world

    return gray_world(img)


# ------------------------------------------------------------------------------------------------
# Backbone features
# ------------------------------------------------------------------------------------------------
UNUSED_LAYERS = ("layer4.", "fc.")  # PatchCore reads layer2 and layer3 only


def bundled_backbone_path(name: str) -> Path:
    return get_paths().demo_models / "anomaly" / f"backbone_{name}.pt"


def export_backbone(name: str = "resnet18") -> Path:
    """Save the layers PatchCore uses next to the demo weights (11 MB instead of 47 MB)."""
    import torch

    out = bundled_backbone_path(name)
    if not out.exists():
        state = _backbone(name).net.state_dict()
        torch.save({k: v.clone() for k, v in state.items() if not k.startswith(UNUSED_LAYERS)}, out)
    return out


class Backbone:
    """Frozen ImageNet backbone returning the aggregated layer2+layer3 patch grid."""

    def __init__(self, name: str = "resnet18", kernel: int = 3):
        import os

        import torch
        import torchvision

        os.environ.setdefault("TORCH_HOME", str(get_paths().models / "pretrained" / "torch"))
        bundled = bundled_backbone_path(name)
        if name == "resnet18" and bundled.exists():
            # committed copy of the same ImageNet weights without layer4/fc, which PatchCore never runs:
            # the demo must not download anything
            net = torchvision.models.resnet18(weights=None)
            missing, unexpected = net.load_state_dict(torch.load(bundled, map_location="cpu", weights_only=True), strict=False)
            if unexpected or any(not k.startswith(UNUSED_LAYERS) for k in missing):
                raise RuntimeError(f"{bundled.name} does not match ResNet-18")
        elif name == "resnet18":
            net = torchvision.models.resnet18(weights=torchvision.models.ResNet18_Weights.IMAGENET1K_V1)
        elif name == "wide_resnet50_2":
            net = torchvision.models.wide_resnet50_2(weights=torchvision.models.Wide_ResNet50_2_Weights.IMAGENET1K_V1)
        else:
            raise ValueError(name)
        self.net = net.eval()
        self.name = name
        self.kernel = kernel
        self.torch = torch
        self.mean = torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1)
        self.std = torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1)

    def __call__(self, imgs_bgr: list[np.ndarray]):
        """(N, D, h, w) float32 tensor of patch features."""
        torch = self.torch
        F = torch.nn.functional
        x = torch.from_numpy(np.stack([im[:, :, ::-1] for im in imgs_bgr]).astype(np.float32) / 255.0)
        x = (x.permute(0, 3, 1, 2) - self.mean) / self.std
        with torch.no_grad():
            n = self.net
            x = n.maxpool(n.relu(n.bn1(n.conv1(x))))
            l1 = n.layer1(x)
            l2 = n.layer2(l1)
            l3 = n.layer3(l2)
            p = self.kernel // 2
            a2 = F.avg_pool2d(l2, self.kernel, 1, p)
            a3 = F.avg_pool2d(l3, self.kernel, 1, p)
            a3 = F.interpolate(a3, size=a2.shape[-2:], mode="bilinear", align_corners=False)
            return torch.cat([a2, a3], dim=1)


def greedy_coreset(feats: np.ndarray, fraction: float, proj_dim: int = 128, seed: int = 0) -> np.ndarray:
    """Indices of a k-center greedy coreset (PatchCore's subsampling). A random projection makes the
    distance computations cheaper; it approximately preserves distances (Johnson–Lindenstrauss)."""
    import torch

    n = len(feats)
    k = max(1, int(round(fraction * n)))
    if k >= n:
        return np.arange(n)
    g = torch.Generator().manual_seed(seed)
    X = torch.from_numpy(feats.astype(np.float32))
    if X.shape[1] > proj_dim:
        P = torch.randn(X.shape[1], proj_dim, generator=g) / np.sqrt(proj_dim)
        X = X @ P
    sel = [int(torch.randint(n, (1,), generator=g))]
    mind = torch.cdist(X, X[sel[-1]][None]).squeeze(1)
    for _ in range(k - 1):
        i = int(torch.argmax(mind))
        sel.append(i)
        mind = torch.minimum(mind, torch.cdist(X, X[i][None]).squeeze(1))
    return np.array(sel)


def nn_distance(q: np.ndarray, bank: np.ndarray, chunk: int = 4096) -> np.ndarray:
    import torch

    Q = torch.from_numpy(q.astype(np.float32))
    B = torch.from_numpy(bank.astype(np.float32))
    out = []
    for i in range(0, len(Q), chunk):
        out.append(torch.cdist(Q[i:i + chunk], B).min(dim=1).values)
    return torch.cat(out).numpy()


# ------------------------------------------------------------------------------------------------
# Map post-processing shared by PatchCore and SSIM
# ------------------------------------------------------------------------------------------------
def finish_map(raw: np.ndarray, size: int, sigma: float, zcrop: np.ndarray, glare_crop: np.ndarray | None,
               glare_weight: float) -> np.ndarray:
    m = cv2.resize(raw.astype(np.float32), (size, size), interpolation=cv2.INTER_LINEAR)
    if sigma > 0:
        m = cv2.GaussianBlur(m, (0, 0), sigma)
    m = m * (zcrop > 0)
    if glare_crop is not None:
        m = m * (1.0 - glare_weight * (glare_crop > 0))
    return m


def regions_from_map(m: np.ndarray, thr: float, min_area_frac: float, zcrop: np.ndarray, M_crop2img: np.ndarray,
                     spec: DesignSpec, zone_kind_by_value: dict[int, str], box: tuple[float, float, float],
                     size: int, slot_px: dict | None = None) -> list[dict]:
    """Connected components above the threshold → region dicts (bbox in photo px, zone, area, score)."""
    from jewelinspect.preprocess.register import apply_h

    above = (m > thr).astype(np.uint8)
    n, lab, stats, cents = cv2.connectedComponentsWithStats(above, connectivity=8)
    zone_area = max(1, int((zcrop > 0).sum()))
    out = []
    x0, y0, side = box
    s = side / size
    for i in range(1, n):
        area = int(stats[i, cv2.CC_STAT_AREA])
        if area < min_area_frac * size * size:
            continue
        x, y, w, h = (int(stats[i, k]) for k in (cv2.CC_STAT_LEFT, cv2.CC_STAT_TOP, cv2.CC_STAT_WIDTH, cv2.CC_STAT_HEIGHT))
        corners = apply_h(M_crop2img, np.array([[x, y], [x + w, y], [x, y + h], [x + w, y + h]], float))
        cx, cy = cents[i]
        zv = int(zcrop[int(min(size - 1, cy)), int(min(size - 1, cx))])
        peak = float(m[lab == i].max())
        reg = {"bbox": (float(corners[:, 0].min()), float(corners[:, 1].min()), float(corners[:, 0].max()),
                        float(corners[:, 1].max())),
               "area_frac": area / zone_area, "score": peak, "threshold": float(thr),
               "score_norm": float(min(1.0, peak / max(2 * thr, 1e-9))),
               "zone_kind": zone_kind_by_value.get(zv, "metal_front"),
               "design_xy": (x0 + cx * s, y0 + cy * s)}
        # attribute to the nearest slot if the region sits on it (so logical defects are not double-counted)
        best = None
        for sl in spec.slots:
            dd = np.hypot(reg["design_xy"][0] - sl.x, reg["design_xy"][1] - sl.y) / sl.diameter
            if dd < 0.9 and (best is None or dd < best[1]):
                best = (sl.slot_id, dd)
        if best:
            reg["slot_id"] = best[0]
        out.append(reg)
    return out


def zone_kinds(spec: DesignSpec) -> dict[int, str]:
    return {z.label_value: z.kind for z in spec.zones}


# ------------------------------------------------------------------------------------------------
# Models
# ------------------------------------------------------------------------------------------------
class PatchCoreModel:
    name = "patchcore"

    def __init__(self, path: Path, backbone: Backbone | None = None):
        import torch

        ck = torch.load(path, map_location="cpu", weights_only=False)
        self.bank = ck["bank"].astype(np.float32)
        self.size = int(ck["input_size"])
        self.backbone_name = ck["backbone"]
        self.thr_image = float(ck["thr_image"])
        self.thr_pixel = float(ck["thr_pixel"])
        self.sigma = float(ck["smooth_sigma"])
        self.glare_weight = float(ck["glare_weight"])
        self.min_region = float(ck["min_region_frac"])
        self.scope = ck["scope"]
        self.version = f"{ck['scope']}:{ck['backbone']}:{ck.get('mode', '')}"
        self.boxes = ck.get("boxes", {})
        self._bb = backbone

    @property
    def backbone(self) -> Backbone:
        if self._bb is None:
            self._bb = _backbone(self.backbone_name)
        return self._bb

    def raw_map(self, rect: np.ndarray) -> np.ndarray:
        f = self.backbone([_prep(rect)])[0]
        D, h, w = f.shape
        q = f.permute(1, 2, 0).reshape(-1, D).numpy()
        return nn_distance(q, self.bank).reshape(h, w)

    def score(self, img: np.ndarray, H: np.ndarray, spec: DesignSpec, zmask: np.ndarray | None,
              glare: np.ndarray | None, pmask: np.ndarray | None = None):
        box = tuple(self.boxes.get(spec.design_id) or design_crop_box(zmask, spec.canonical_size))
        rect = rectify(img, H, box, self.size)
        zc = analysis_zone(zmask, spec, box, self.size)
        gc = rectify(glare, H, box, self.size, cv2.INTER_NEAREST) if glare is not None else None
        m = finish_map(self.raw_map(rect), self.size, self.sigma, zc, gc, self.glare_weight)
        M = crop_to_image(H, box, self.size)
        regs = regions_from_map(m, self.thr_pixel, self.min_region, zc, M, spec, zone_kinds(spec), box, self.size)
        amap = cv2.warpPerspective(m, M, (img.shape[1], img.shape[0]), flags=cv2.INTER_LINEAR)  # M: crop px -> photo px
        return amap, regs, float(m.max())


class SSIMModel:
    """Registered 1 − SSIM against the golden image (no training; thresholds from val good images)."""

    name = "ssim"

    def __init__(self, golden_by_design: dict[str, np.ndarray], size: int = 256, sigma: float = 4.0,
                 glare_weight: float = 0.7, thr_image: float = 0.5, thr_pixel: float = 0.5, min_region: float = 0.0008,
                 boxes: dict | None = None, version: str = "1"):
        self.golden = golden_by_design
        self.size = size
        self.sigma = sigma
        self.glare_weight = glare_weight
        self.thr_image = thr_image
        self.thr_pixel = thr_pixel
        self.min_region = min_region
        self.boxes = boxes or {}
        self.version = version

    def raw_map(self, rect: np.ndarray, design_id: str, box) -> np.ndarray:
        from skimage.metrics import structural_similarity

        from jewelinspect.preprocess.color import clahe_l

        g = self.golden[design_id]
        x0, y0, side = box
        s = side / self.size
        C = np.array([[s, 0, x0], [0, s, y0], [0, 0, 1]], np.float64)
        gr = cv2.warpPerspective(g, C, (self.size, self.size), flags=cv2.INTER_AREA | cv2.WARP_INVERSE_MAP)
        a = cv2.cvtColor(clahe_l(_prep(rect)), cv2.COLOR_BGR2GRAY)
        b = cv2.cvtColor(clahe_l(_prep(gr)), cv2.COLOR_BGR2GRAY)
        _, S = structural_similarity(a, b, full=True, data_range=255, win_size=7)
        return np.clip(1.0 - S, 0, 2)

    def score(self, img, H, spec, zmask, glare, pmask=None):
        box = tuple(self.boxes.get(spec.design_id) or design_crop_box(zmask, spec.canonical_size))
        rect = rectify(img, H, box, self.size)
        zc = analysis_zone(zmask, spec, box, self.size)
        gc = rectify(glare, H, box, self.size, cv2.INTER_NEAREST) if glare is not None else None
        m = finish_map(self.raw_map(rect, spec.design_id, box), self.size, self.sigma, zc, gc, self.glare_weight)
        M = crop_to_image(H, box, self.size)
        regs = regions_from_map(m, self.thr_pixel, self.min_region, zc, M, spec, zone_kinds(spec), box, self.size)
        amap = cv2.warpPerspective(m, M, (img.shape[1], img.shape[0]), flags=cv2.INTER_LINEAR)  # M: crop px -> photo px
        return amap, regs, float(m.max())


_BACKBONES: dict[str, Backbone] = {}


def _backbone(name: str) -> Backbone:
    if name not in _BACKBONES:
        _BACKBONES[name] = Backbone(name)
    return _BACKBONES[name]


# ------------------------------------------------------------------------------------------------
# Training
# ------------------------------------------------------------------------------------------------
def good_images(dataset: Path, split: str, design: str | None = None) -> list[dict]:
    """Defect-free images: no labelled defect, no unlabelled surface anomaly, no hard negative."""
    from jewelinspect.synth.outputs import read_manifest

    out = []
    for r in read_manifest(dataset):
        if r["split"] != split or (design and r["design"] != design):
            continue
        meta = json.loads((Path(dataset) / r["meta_path"]).read_text(encoding="utf-8"))
        if meta.get("defects") or meta.get("surface_defects") or any(meta.get("hard_negatives", {}).values()):
            continue
        out.append({**r, "meta": meta})
    return out


def _true_h(meta: dict) -> np.ndarray:
    return np.array(meta["H_design_to_image"], np.float64)


def _load(dataset: Path, r: dict) -> np.ndarray:
    return cv2.imread(str(Path(dataset) / r["path"]))


def fit_patchcore(mode: str, seed: int | None = None) -> dict:
    """Fit per-design and shared memory banks; calibrate thresholds on val good images; also calibrate SSIM.

    Training images are rectified with their TRUE homography (known for synthetic data) so the memory bank
    is not polluted by registration errors; at inspection time the estimated registration is used."""
    import torch

    from jewelinspect.designs.spec_io import load_spec

    cfg = load_config("train_anomaly", mode)
    seed = int(cfg["seed"] if seed is None else seed)
    set_seed(seed)
    p = get_paths()
    dataset = p.synth / cfg["dataset"]
    size = int(cfg["input_size"])
    bb = _backbone(cfg["backbone"])
    out_dir = p.models / "anomaly" / mode
    out_dir.mkdir(parents=True, exist_ok=True)
    designs_dir = dataset / "designs"
    seen = sorted({r["design"] for r in good_images(dataset, "train")})
    summary: dict = {"mode": mode, "dataset": cfg["dataset"], "data_source": "synthetic", "backbone": cfg["backbone"],
                     "input_size": size, "coreset_fraction": cfg["coreset_fraction"], "per_design": {}}
    t_all = time.time()
    coresets, boxes, goldens = {}, {}, {}
    ssim_scores_img, ssim_scores_px = [], []
    common = {"input_size": size, "backbone": cfg["backbone"], "smooth_sigma": float(cfg["smooth_sigma"]),
              "glare_weight": float(cfg["glare_weight"]), "min_region_frac": float(cfg["min_region_frac"]),
              "mode": mode}
    for d in seen:
        t0 = time.time()
        spec = load_spec(d, designs_dir)
        zmask = cv2.imread(str(designs_dir / d / "zones.png"), cv2.IMREAD_GRAYSCALE)
        box = design_crop_box(zmask, spec.canonical_size)
        boxes[d] = box
        goldens[d] = cv2.imread(str(designs_dir / d / "golden_L1.jpg"))
        tr = good_images(dataset, "train", d)[: int(cfg["max_images_per_design"])]
        feats = []
        for r in tr:
            rect = rectify(_load(dataset, r), _true_h(r["meta"]), box, size)
            f = bb([_prep(rect)])[0]
            feats.append(f.permute(1, 2, 0).reshape(-1, f.shape[0]).numpy())
        if not feats:
            continue
        F = np.concatenate(feats)
        idx = greedy_coreset(F, float(cfg["coreset_fraction"]), int(cfg["projection_dim"]), seed)
        bank = F[idx]
        coresets[d] = bank
        zc = analysis_zone(zmask, spec, box, size)
        # thresholds from validation GOOD images of this design
        va = good_images(dataset, "val", d)
        thr_source = "val good images"
        if not va:  # (tiny/quick datasets only) no val good image of this design: in-sample, flagged as such
            va, thr_source = tr, "train good images (in-sample; no val good images available)"
        img_scores, px_scores, s_img, s_px = [], [], [], []
        ssim_tmp = SSIMModel({d: goldens[d]}, size, float(cfg["smooth_sigma"]), float(cfg["glare_weight"]), boxes={d: box})
        for r in va:
            img = _load(dataset, r)
            rect = rectify(img, _true_h(r["meta"]), box, size)
            f = bb([_prep(rect)])[0]
            q = f.permute(1, 2, 0).reshape(-1, f.shape[0]).numpy()
            raw = nn_distance(q, bank).reshape(f.shape[1], f.shape[2])
            m = finish_map(raw, size, float(cfg["smooth_sigma"]), zc, None, 0.0)
            img_scores.append(float(m.max()))
            px_scores.append(m[zc > 0])
            ms = finish_map(ssim_tmp.raw_map(rect, d, box), size, float(cfg["smooth_sigma"]), zc, None, 0.0)
            s_img.append(float(ms.max()))
            s_px.append(ms[zc > 0])
        thr_img = float(np.quantile(img_scores, 0.95))
        thr_px = float(np.quantile(np.concatenate(px_scores), 0.999))
        torch.save({"bank": bank.astype(np.float16), "thr_image": thr_img, "thr_pixel": thr_px, "scope": d,
                    "boxes": {d: box}, **common}, out_dir / f"patchcore_{d}.pt")
        ssim_scores_img += s_img
        ssim_scores_px += s_px
        summary["per_design"][d] = {"n_train_good": len(tr), "n_val_good": len(va), "n_patches": int(len(F)),
                                    "bank_size": int(len(bank)), "thr_image": thr_img, "thr_pixel": thr_px,
                                    "thr_source": thr_source,
                                    "seconds": round(time.time() - t0, 1)}
        log.info("PatchCore %s: %d good train images → bank %d/%d (%.0fs)", d, len(tr), len(bank), len(F), time.time() - t0)
    # shared bank: a coreset of the per-design coresets ("coreset of coresets"), same total size as one design's
    if coresets:
        U = np.concatenate(list(coresets.values()))
        target = max(len(b) for b in coresets.values()) * 2
        idx = greedy_coreset(U, min(1.0, target / len(U)), int(cfg["projection_dim"]), seed)
        shared = U[idx]
        thr_i = [v["thr_image"] for v in summary["per_design"].values()]
        thr_p = [v["thr_pixel"] for v in summary["per_design"].values()]
        # shared thresholds: recomputed on val good images of every seen design
        img_scores, px_scores = [], []
        for d in coresets:
            zmask = cv2.imread(str(designs_dir / d / "zones.png"), cv2.IMREAD_GRAYSCALE)
            zc = analysis_zone(zmask, load_spec(d, designs_dir), boxes[d], size)
            for r in good_images(dataset, "val", d)[:10]:
                rect = rectify(_load(dataset, r), _true_h(r["meta"]), boxes[d], size)
                f = bb([_prep(rect)])[0]
                q = f.permute(1, 2, 0).reshape(-1, f.shape[0]).numpy()
                m = finish_map(nn_distance(q, shared).reshape(f.shape[1], f.shape[2]), size,
                               float(cfg["smooth_sigma"]), zc, None, 0.0)
                img_scores.append(float(m.max()))
                px_scores.append(m[zc > 0])
        thr_img = float(np.quantile(img_scores, 0.95)) if img_scores else float(np.median(thr_i))
        thr_px = float(np.quantile(np.concatenate(px_scores), 0.999)) if px_scores else float(np.median(thr_p))
        torch.save({"bank": shared.astype(np.float16), "thr_image": thr_img, "thr_pixel": thr_px, "scope": "shared",
                    "boxes": boxes, **common}, out_dir / "patchcore_shared.pt")
        summary["shared"] = {"bank_size": int(len(shared)), "from_union": int(len(U)), "thr_image": thr_img,
                             "thr_pixel": thr_px}
    ssim_cfg = {"size": size, "sigma": float(cfg["smooth_sigma"]), "glare_weight": float(cfg["glare_weight"]),
                "thr_image": float(np.quantile(ssim_scores_img, 0.95)) if ssim_scores_img else 0.5,
                "thr_pixel": float(np.quantile(np.concatenate(ssim_scores_px), 0.999)) if ssim_scores_px else 0.5,
                "min_region": float(cfg["min_region_frac"]), "boxes": {k: list(v) for k, v in boxes.items()}}
    (out_dir / "ssim.json").write_text(json.dumps(ssim_cfg, indent=1), encoding="utf-8")
    summary["ssim"] = {k: v for k, v in ssim_cfg.items() if k != "boxes"}
    summary["train_seconds"] = round(time.time() - t_all, 1)
    (p.results / f"train_anomaly_{mode}.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    from jewelinspect.models.detector import write_registry

    write_registry("anomaly", {"path": str(out_dir.relative_to(p.root)).replace("\\", "/"), "mode": mode,
                               "data_source": "synthetic"})
    return summary


# ------------------------------------------------------------------------------------------------
# Loading for inspection
# ------------------------------------------------------------------------------------------------
_CACHE: dict = {}


def anomaly_dir() -> Path | None:
    from jewelinspect.models.detector import read_registry, resolve_model_path

    d = resolve_model_path(read_registry().get("anomaly", {}).get("path"))
    if d is None:
        demo = get_paths().demo_models / "anomaly"
        d = demo if demo.exists() and any(demo.glob("*.pt")) else None
    return d


def load_ssim(d: Path) -> SSIMModel | None:
    from jewelinspect.config import get_paths as gp

    f = d / "ssim.json"
    if not f.exists():
        return None
    c = json.loads(f.read_text(encoding="utf-8"))
    designs = gp().designs
    goldens = {p.parent.name: cv2.imread(str(p)) for p in designs.glob("*/golden_L1.jpg")}
    return SSIMModel(goldens, c["size"], c["sigma"], c["glare_weight"], c["thr_image"], c["thr_pixel"], c["min_region"],
                     {k: tuple(v) for k, v in c.get("boxes", {}).items()}, version=d.name)


def load_default_anomaly(design_id: str, kind: str = "auto", scope: str = "auto"):
    """PatchCore (per-design bank if it exists, else the shared bank), or SSIM; None if nothing is trained."""
    d = anomaly_dir()
    if d is None or kind == "none":
        return None
    key = (str(d), design_id, kind, scope)
    if key in _CACHE:
        return _CACHE[key]
    model = None
    if kind in ("auto", "patchcore"):
        per = d / f"patchcore_{design_id}.pt"
        shared = d / "patchcore_shared.pt"
        path = per if per.exists() and scope in ("auto", "per_design") else shared if shared.exists() else None
        if path is not None:
            model = PatchCoreModel(path)
    if model is None and kind in ("auto", "ssim"):
        model = load_ssim(d)
    _CACHE[key] = model
    return model


# ------------------------------------------------------------------------------------------------
# Threshold re-calibration under inspection conditions
# ------------------------------------------------------------------------------------------------
def _val_image_scores(args: tuple) -> dict:
    """Run the inspection front end (detector + ESTIMATED registration) on one val good image and score it with every
    anomaly model, exactly as at inspection time."""
    img_path, design, designs_root, model_dir = args
    from jewelinspect.inspect.factory import build_inspector

    insp = build_inspector(design, stage2="none", anomaly="none", designs_root=Path(designs_root))
    _, art = insp.inspect_full(img_path, data_source="synthetic")
    if art.H is None:
        return {"design": design, "ok": False}
    d = Path(model_dir)
    out = {"design": design, "ok": True, "scores": {}}
    rng = np.random.default_rng(0)
    for key, path in (("per_design", d / f"patchcore_{design}.pt"), ("shared", d / "patchcore_shared.pt")):
        if path.exists():
            m = PatchCoreModel(path)
            amap, _, s = m.score(art.image, art.H, insp.spec, insp.zmask, art.glare, art.piece)
            px = amap[amap > 0]
            out["scores"][key] = (s, rng.choice(px, min(3000, len(px)), replace=False).tolist() if len(px) else [])
    ssim = load_ssim(d)
    if ssim is not None:
        amap, _, s = ssim.score(art.image, art.H, insp.spec, insp.zmask, art.glare, art.piece)
        px = amap[amap > 0]
        out["scores"]["ssim"] = (s, rng.choice(px, min(3000, len(px)), replace=False).tolist() if len(px) else [])
    return out


def recalibrate_thresholds(dataset: Path, split: str = "val", workers: int = 2, img_q: float = 0.95,
                           px_q: float = 0.999) -> dict:
    """Set every anomaly model's thresholds from GOOD images of ``split`` scored with the ESTIMATED registration.

    Why: thresholds fitted with the true homography were too low for inspection, where a registration error of a few
    pixels makes metal edges look anomalous (Phase 7 val analysis: most false REWORKs of good pieces). Same quantiles
    as training; the old values are kept in the results file."""
    import torch

    if split.startswith("test"):
        raise ValueError("thresholds must never be fitted on test data")
    from concurrent.futures import ProcessPoolExecutor

    dataset = Path(dataset)
    d = anomaly_dir()
    rows = good_images(dataset, split)
    args = [(str(dataset / r["path"]), r["design"], str(dataset / "designs"), str(d)) for r in rows]
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            res = list(ex.map(_val_image_scores, args, chunksize=2))
    else:
        res = [_val_image_scores(a) for a in args]
    res = [r for r in res if r["ok"]]
    report: dict = {"data_source": "synthetic", "split": split, "registration": "estimated (as at inspection)",
                    "n_images": len(res), "quantiles": {"image": img_q, "pixel": px_q}, "models": {}}

    def thr(key: str, design: str | None):
        sel = [r["scores"][key] for r in res if key in r["scores"] and (design is None or r["design"] == design)]
        if len(sel) < 3:
            return None
        return float(np.quantile([s for s, _ in sel], img_q)), float(np.quantile(np.concatenate([np.array(p) for _, p in sel if p]), px_q))

    for p in sorted(d.glob("patchcore_*.pt")):
        ck = torch.load(p, map_location="cpu", weights_only=False)
        scope = ck["scope"]
        t = thr("shared" if scope == "shared" else "per_design", None if scope == "shared" else scope)
        if t is None:
            report["models"][p.stem] = {"kept_training_thresholds": True}
            continue
        report["models"][p.stem] = {"old": [ck["thr_image"], ck["thr_pixel"]], "new": list(t)}
        ck["thr_image"], ck["thr_pixel"] = t
        ck["thr_source"] = f"{split} good images, estimated registration"
        torch.save(ck, p)
    t = thr("ssim", None)
    sj = d / "ssim.json"
    if t is not None and sj.exists():
        c = json.loads(sj.read_text(encoding="utf-8"))
        report["models"]["ssim"] = {"old": [c["thr_image"], c["thr_pixel"]], "new": list(t)}
        c["thr_image"], c["thr_pixel"] = t
        sj.write_text(json.dumps(c, indent=1), encoding="utf-8")
    _CACHE.clear()
    (get_paths().results / f"anomaly_thresholds_{split}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return report

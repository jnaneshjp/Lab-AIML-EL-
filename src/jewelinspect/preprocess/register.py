"""Registration: find the transform that maps the design frame onto the photo.

Why it matters: "slot H07 is empty" only makes sense once we know *where* H07 is in this photo.

Strategy B — design-aware geometry (used first):
1. We do not know which detection is which slot, so we *hypothesise* correspondences: pick two
   detections and two slots of compatible size, compute the similarity transform (scale, rotation,
   translation) that maps the two slots onto the two detections, and count how many other slots then
   land on a detection (RANSAC). Missing and extra stones simply do not vote.
2. ICP refinement: match projected slots to detections (Hungarian), re-fit, repeat. With enough
   well-spread matches we fit a homography to absorb camera tilt.
3. Symmetric designs: a 12-fold halo fits equally well after a 30° turn. We evaluate all
   ``symmetry_order`` rotations, keep the best, and flag the result *ambiguous* when another rotation
   is almost as good (ties are broken by a small-rotation prior and an optional appearance score).

Strategy A — appearance (ORB/AKAZE features against the golden image) is added in Phase 4 and the
pipeline keeps whichever strategy has the lower robust residual.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment

from jewelinspect.schemas import DesignSpec, Detection, Registration


@dataclass
class RegResult:
    H: np.ndarray | None
    method: str
    residual_norm: float
    inlier_ratio: float
    n_matched: int
    ambiguous: bool = False
    candidates: list[dict] = field(default_factory=list)
    alternatives: list[np.ndarray] = field(default_factory=list)  # other symmetric hypotheses (B)

    silhouette_iou: float | None = None  # overlap of the warped design outline with the piece mask

    def ok(self, max_residual: float, min_inlier: float, min_iou: float = 0.0) -> bool:
        if self.H is None or self.residual_norm > max_residual:
            return False
        if self.silhouette_iou is not None and self.silhouette_iou < min_iou:
            return False
        return self.inlier_ratio >= min_inlier

    def to_schema(self, max_residual: float, min_inlier: float, min_iou: float = 0.0) -> Registration:
        return Registration(method=self.method, residual_norm=float(self.residual_norm),
                            inlier_ratio=float(self.inlier_ratio), ok=self.ok(max_residual, min_inlier, min_iou),
                            ambiguous=self.ambiguous, n_matched=self.n_matched,
                            silhouette_iou=self.silhouette_iou,
                            H=None if self.H is None else np.asarray(self.H, float).tolist())


def apply_h(H: np.ndarray, pts: np.ndarray) -> np.ndarray:
    pts = np.asarray(pts, dtype=np.float64).reshape(-1, 2)
    hom = np.hstack([pts, np.ones((len(pts), 1))]) @ np.asarray(H, np.float64).T
    return hom[:, :2] / hom[:, 2:3]


def local_scale(H: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """Design px → image px scale at each point (handles perspective)."""
    p = apply_h(H, pts)
    px = apply_h(H, pts + [1.0, 0.0])
    py = apply_h(H, pts + [0.0, 1.0])
    return 0.5 * (np.linalg.norm(px - p, axis=1) + np.linalg.norm(py - p, axis=1))


def similarity_from_pairs(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """Least-squares similarity (Umeyama) mapping src → dst as a 3×3 matrix."""
    src = np.asarray(src, np.float64)
    dst = np.asarray(dst, np.float64)
    mu_s, mu_d = src.mean(0), dst.mean(0)
    a, b = src - mu_s, dst - mu_d
    var = (a ** 2).sum() / len(src)
    cov = b.T @ a / len(src)
    U, S, Vt = np.linalg.svd(cov)
    D = np.eye(2)
    if np.linalg.det(U) * np.linalg.det(Vt) < 0:
        D[1, 1] = -1
    R = U @ D @ Vt
    s = float(np.trace(np.diag(S) @ D) / max(var, 1e-12))
    t = mu_d - s * R @ mu_s
    H = np.eye(3)
    H[:2, :2] = s * R
    H[:2, 2] = t
    return H


def _sim_params(H: np.ndarray) -> tuple[float, float]:
    """(scale, rotation_deg) of the linear part of H."""
    a, b = H[0, 0], H[1, 0]
    return float(math.hypot(a, b)), float(math.degrees(math.atan2(b, a)))


def match_slots(H: np.ndarray, slots_xy: np.ndarray, slots_d: np.ndarray, det_xy: np.ndarray,
                gate: float, det_d: np.ndarray | None = None,
                size_range: tuple[float, float] = (0.45, 2.2)) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Hungarian assignment of projected slots to detections with gating.

    Cost = centre distance ÷ projected slot diameter. Pairs further than ``gate`` or with an
    implausible size (a facet-sized blob is never matched to a centre slot) are not allowed.
    Returns (slot_idx, det_idx, cost) of accepted pairs.
    """
    if len(det_xy) == 0 or len(slots_xy) == 0:
        return np.zeros(0, int), np.zeros(0, int), np.zeros(0)
    proj = apply_h(H, slots_xy)
    dproj = slots_d * local_scale(H, slots_xy)
    cost = np.linalg.norm(proj[:, None, :] - det_xy[None, :, :], axis=2) / np.maximum(dproj[:, None], 1e-6)
    big = cost.copy()
    big[big > gate] = 1e6
    if det_d is not None:
        ratio = det_d[None, :] / np.maximum(dproj[:, None], 1e-6)
        big[(ratio < size_range[0]) | (ratio > size_range[1])] = 1e6
    r, c = linear_sum_assignment(big)
    keep = big[r, c] < 1e6
    return r[keep], c[keep], cost[r[keep], c[keep]]


def rotation_deg(H: np.ndarray) -> float:
    """In-plane rotation (degrees) of the linear part of H."""
    return float(math.degrees(math.atan2(H[1, 0], H[0, 0])))


def angle_diff(a: float, b: float) -> float:
    """Smallest absolute difference between two angles in degrees."""
    return abs((a - b + 180.0) % 360.0 - 180.0)


def silhouette_iou(H: np.ndarray, design_mask: np.ndarray, piece: np.ndarray, size: int = 256) -> float:
    """IoU between the design silhouette warped into the photo and the segmented piece mask.

    Why: it judges a registration hypothesis by the *whole metal outline* (shank, bail, head), which
    does not depend on how well the stones were detected and breaks most symmetric ties (a halo ring
    rotated by 30° has the same stones but its shank points elsewhere). ``design_mask`` is in
    design-frame pixels (any size; it is resized to the canonical frame internally)."""
    if piece is None or not piece.any():
        return 0.0
    sp = size / float(max(piece.shape[:2]))
    pw, ph = max(1, int(round(piece.shape[1] * sp))), max(1, int(round(piece.shape[0] * sp)))
    ps = cv2.resize(piece, (pw, ph), interpolation=cv2.INTER_NEAREST) > 0
    ds = size / float(design_mask.shape[1])
    dm = cv2.resize((design_mask > 0).astype(np.uint8), (size, int(round(design_mask.shape[0] * ds))),
                    interpolation=cv2.INTER_NEAREST)
    W = np.diag([sp, sp, 1.0]) @ np.asarray(H, np.float64) @ np.diag([1 / ds, 1 / ds, 1.0])
    wm = cv2.warpPerspective(dm, W, (pw, ph), flags=cv2.INTER_NEAREST) > 0
    u = int((wm | ps).sum())
    return float((wm & ps).sum() / u) if u else 0.0


def slot_support(H: np.ndarray, spec: DesignSpec, dets: list[Detection], gate: float = 0.45,
                 inlier: float = 0.25) -> tuple[float, float]:
    """(fraction of slots with a detection within ``inlier`` × diameter, median inlier cost)."""
    use = [d for d in dets if d.cls in ("stone", "empty_setting")]
    if not use:
        return 0.0, 1.0
    slots_xy = np.array([(s.x, s.y) for s in spec.slots], np.float64)
    slots_d = np.array([s.diameter for s in spec.slots], np.float64)
    det_xy = np.array([d.centre for d in use], np.float64)
    det_d = np.array([d.diameter for d in use], np.float64)
    _, _, cost = match_slots(H, slots_xy, slots_d, det_xy, gate, det_d)
    inl = cost <= inlier
    return float(inl.sum()) / len(slots_xy), float(np.median(cost[inl])) if inl.any() else 1.0


def _spread_ok(pts: np.ndarray, min_n: int = 8) -> bool:
    """Enough 2-D spread for an affine map / homography (not all points on a line)."""
    if len(pts) < min_n:
        return False
    ev = np.linalg.eigvalsh(np.cov((pts - pts.mean(0)).T))
    return bool(ev[0] > 0.05 * ev[1] and ev[0] > 25.0)


def fit_model(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """Pick the transform the evidence can support.

    3 points determine an affine map exactly, so a misaligned stone would be "explained away".
    We therefore use a similarity (4 dof) for < 5 inliers, an affine map for 5-7 well-spread
    inliers, and a homography (camera tilt) only with ≥ 8 well-spread inliers."""
    if len(src) >= 8 and _spread_ok(src):
        Hn, _ = cv2.findHomography(src, dst, 0)
        if Hn is not None and np.isfinite(Hn).all():
            return Hn / Hn[2, 2]
    if len(src) >= 5 and _spread_ok(src, min_n=5):
        A, _ = cv2.estimateAffine2D(src, dst, method=cv2.LMEDS)
        if A is not None:
            return np.vstack([A, [0, 0, 1]])
    return similarity_from_pairs(src, dst)


def _refine(H: np.ndarray, slots_xy, slots_d, det_xy, gate: float, iters: int = 6, det_d=None,
            inlier_thr: float = 0.12) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Trimmed ICP: match with the full gate, but re-fit only on tight inliers, so a misaligned stone
    (offset > tolerance) cannot drag the frame towards itself."""
    si = di = cost = np.zeros(0)
    for it in range(iters):
        g = gate if it > 0 else gate * 1.2
        si, di, cost = match_slots(H, slots_xy, slots_d, det_xy, g, det_d)
        if len(si) < 2:
            break
        thr = max(inlier_thr, float(np.median(cost)) * 1.5) if it < 2 else inlier_thr
        tight = cost <= thr
        if tight.sum() < 2:
            tight = cost <= np.sort(cost)[1]
        H = fit_model(slots_xy[si[tight]], det_xy[di[tight]])
    si, di, cost = match_slots(H, slots_xy, slots_d, det_xy, gate, det_d)
    return H, si, di, cost


def _score(cost: np.ndarray, n_slots: int, gate: float) -> float:
    return float(np.sum(1.0 - (cost / gate) ** 2)) / max(n_slots, 1)


def register_geometry(spec: DesignSpec, dets: list[Detection], image_size: tuple[int, int],
                      gate: float = 0.45, scale_range: tuple[float, float] = (0.6, 1.5), iterations: int = 1500,
                      seed: int = 0, rotation_prior_deg: float = 30.0, appearance_score=None,
                      rotation_center_deg: float = 0.0) -> RegResult:
    """Strategy B. ``appearance_score(H) -> float`` (lower = better) breaks symmetric ties if given."""
    w, h = image_size
    slots_xy = np.array([(s.x, s.y) for s in spec.slots], np.float64)
    slots_d = np.array([s.diameter for s in spec.slots], np.float64)
    use = [d for d in dets if d.cls in ("stone", "empty_setting")]
    if not use:
        return RegResult(None, "B-geometry", float("inf"), 0.0, 0)
    det_xy = np.array([d.centre for d in use], np.float64)
    det_d = np.array([d.diameter for d in use], np.float64)
    s_nom = w / float(spec.canonical_size)
    smin, smax = scale_range[0] * s_nom, scale_range[1] * s_nom
    n = len(slots_xy)

    if n == 1:  # single-stone design: translation + scale only (rotation cannot be observed)
        ratio = det_d / slots_d[0]
        ok = (ratio > smin) & (ratio < smax)
        if not ok.any():
            return RegResult(None, "B-geometry", float("inf"), 0.0, 0)
        conf = np.array([d.conf for d in use])
        j = int(np.argmax(np.where(ok, conf * det_d, -1)))
        s = float(ratio[j])
        H = np.array([[s, 0, det_xy[j, 0] - s * slots_xy[0, 0]], [0, s, det_xy[j, 1] - s * slots_xy[0, 1]], [0, 0, 1]])
        return RegResult(H, "B-geometry(single-slot)", 0.0, 1.0, 1, ambiguous=False)

    # candidate correspondences: detection i may be slot j if their sizes are compatible
    ratio = det_d[:, None] / slots_d[None, :]
    compat = (ratio > smin * 0.75) & (ratio < smax * 1.3)
    pairs = np.argwhere(compat)
    if len(pairs) < 2:
        return RegResult(None, "B-geometry", float("inf"), 0.0, 0)
    rng = np.random.default_rng(seed)
    best = (-1.0, None)
    for _ in range(iterations):
        a, b = rng.choice(len(pairs), 2, replace=False)
        (i1, j1), (i2, j2) = pairs[a], pairs[b]
        if i1 == i2 or j1 == j2:
            continue
        dd = np.linalg.norm(det_xy[i1] - det_xy[i2])
        ds = np.linalg.norm(slots_xy[j1] - slots_xy[j2])
        if ds < 1e-6 or not (smin <= dd / ds <= smax):
            continue
        H = similarity_from_pairs(slots_xy[[j1, j2]], det_xy[[i1, i2]])
        si, di, cost = match_slots(H, slots_xy, slots_d, det_xy, gate, det_d)
        sc = _score(cost, n, gate)
        if sc > best[0]:
            best = (sc, H)
    if best[1] is None:
        return RegResult(None, "B-geometry", float("inf"), 0.0, 0)
    H0 = best[1]
    # symmetric candidates: rotate the design about its slot centroid by 360/k before mapping
    k = max(1, spec.symmetry_order)
    c = slots_xy.mean(0)
    cands = []
    for m in range(k):
        a = 2 * math.pi * m / k
        R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
        T = np.array([[1, 0, c[0]], [0, 1, c[1]], [0, 0, 1]]) @ R @ np.array([[1, 0, -c[0]], [0, 1, -c[1]], [0, 0, 1]])
        Hm, si, di, cost = _refine(H0 @ T, slots_xy, slots_d, det_xy, gate, det_d=det_d)
        if len(si) == 0:
            continue
        _, rot = _sim_params(Hm)
        rot = (rot - rotation_center_deg + 180.0) % 360.0 - 180.0  # relative to the expected orientation
        res = float(np.median(cost))
        inl = cost <= 0.25
        res = float(np.median(cost[inl])) if inl.any() else res
        cand = {"H": Hm, "score": _score(cost, n, gate), "residual": res, "n": int(inl.sum()), "rotation": rot}
        if appearance_score is not None:
            cand["appearance"] = float(appearance_score(Hm))
        cands.append(cand)
    if not cands:
        return RegResult(None, "B-geometry", float("inf"), 0.0, 0)
    top = max(c_["score"] for c_ in cands)
    near = [c_ for c_ in cands if c_["score"] >= top - 0.03]
    if appearance_score is not None and len(near) > 1:
        near.sort(key=lambda c_: (c_["appearance"], abs(c_["rotation"])))
    else:
        near.sort(key=lambda c_: (abs(c_["rotation"]) > rotation_prior_deg, -c_["score"], abs(c_["rotation"])))
    chosen = near[0]
    ambiguous = len(near) > 1 and not (appearance_score is not None and
                                       near[1]["appearance"] - near[0]["appearance"] > 0.15 * abs(near[0]["appearance"]) + 1e-6)
    if ambiguous and appearance_score is None:
        # the rotation prior resolves it only if exactly one candidate lies inside the prior
        inside = [c_ for c_ in near if abs(c_["rotation"]) <= rotation_prior_deg]
        ambiguous = len(inside) != 1
    return RegResult(chosen["H"], "B-geometry", chosen["residual"], chosen["n"] / n, chosen["n"], ambiguous,
                     [{k_: v for k_, v in c_.items() if k_ != "H"} for c_ in cands],
                     [c_["H"] for c_ in cands if c_ is not chosen])

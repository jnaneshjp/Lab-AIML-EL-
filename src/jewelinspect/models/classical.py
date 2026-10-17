"""Classical (no-learning) stone and empty-seat finder — the baseline detector of E1.

Idea, step by step:
1. *Design-aware scale.* The spec tells us the stone diameters, and the image size tells us roughly
   how many pixels one design pixel is. So we only search for stones of plausible sizes.
2. *Template matching* (normalised cross-correlation) with two synthetic templates per size:
   a set stone (bright facets inside a dark girdle ring, on metal) and an empty seat (a dark cup with a
   black culet hole). Peaks of the correlation map are candidates.
3. *Dark-seat heuristic.* A candidate whose interior is mostly much darker than the metal ring around it
   is an empty setting; otherwise it is a stone.
4. *Refinement.* The radius is refined from the radial brightness profile (the girdle is the darkest
   ring), which gives a better diameter for the wrong-size check.

It needs no training data, which makes it a useful baseline — and its failures (glare, dark
reflections, tiny stones) are exactly the cases that motivate the learned detector.
"""

from __future__ import annotations

import math

import cv2
import numpy as np
from scipy.ndimage import maximum_filter

from jewelinspect.schemas import DesignSpec, Detection

SCALES = (0.82, 1.0, 1.2)


def _stone_template(r: float) -> np.ndarray:
    R = int(math.ceil(1.5 * r)) + 1
    yy, xx = np.mgrid[-R:R + 1, -R:R + 1].astype(np.float32)
    d = np.sqrt(xx * xx + yy * yy)
    t = np.full_like(d, 0.6)
    t[d < r * 1.08] = 0.15
    t[d < r * 0.9] = 0.75
    t[d < r * 0.5] = 0.85
    return cv2.GaussianBlur(t, (0, 0), max(0.5, 0.06 * r))


def _empty_template(r: float) -> np.ndarray:
    R = int(math.ceil(1.5 * r)) + 1
    yy, xx = np.mgrid[-R:R + 1, -R:R + 1].astype(np.float32)
    d = np.sqrt(xx * xx + yy * yy)
    t = np.full_like(d, 0.6)
    inside = d < r
    t[inside] = 0.08 + 0.25 * (d[inside] / r)
    t[d < 0.15 * r] = 0.0
    return cv2.GaussianBlur(t, (0, 0), max(0.5, 0.06 * r))


def diameter_groups(diams: list[float], tol: float = 0.15) -> list[float]:
    """Cluster spec diameters (within ±15%) so we run one search per stone size."""
    groups: list[list[float]] = []
    for d in sorted(diams):
        if groups and d <= groups[-1][0] * (1 + 2 * tol):
            groups[-1].append(d)
        else:
            groups.append([d])
    return [float(np.mean(g)) for g in groups]


def _radial_profile(gray: np.ndarray, cx: float, cy: float, r_max: float, n: int = 24) -> tuple[np.ndarray, np.ndarray]:
    radii = np.linspace(0.3, r_max, n)
    ang = np.linspace(0, 2 * np.pi, 32, endpoint=False)
    xs = cx + radii[:, None] * np.cos(ang)[None, :]
    ys = cy + radii[:, None] * np.sin(ang)[None, :]
    vals = cv2.remap(gray, xs.astype(np.float32), ys.astype(np.float32), cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_REFLECT)
    return radii, vals.mean(axis=1)


def _disc_stats(gray: np.ndarray, cx: float, cy: float, r_in: float, r0: float, r1: float) -> tuple[float, float, float]:
    h, w = gray.shape
    R = int(math.ceil(r1)) + 1
    x0, x1, y0, y1 = max(0, int(cx) - R), min(w, int(cx) + R + 1), max(0, int(cy) - R), min(h, int(cy) + R + 1)
    if x1 <= x0 or y1 <= y0:
        return 0.0, 0.0, 0.0
    patch = gray[y0:y1, x0:x1]
    yy, xx = np.mgrid[y0:y1, x0:x1]
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    inner = patch[d < r_in]
    ring = patch[(d >= r0) & (d < r1)]
    if inner.size == 0 or ring.size == 0:
        return 0.0, 0.0, 0.0
    ring_mean = float(np.median(ring))
    dark_frac = float((inner < 0.45 * ring_mean).mean()) if ring_mean > 1e-3 else 0.0
    return float(inner.mean()), ring_mean, dark_frac


def seat_emptiness(gray: np.ndarray, cx: float, cy: float, r: float) -> tuple[bool, float, float]:
    """Dark-seat heuristic on the RAW grey image (CLAHE would brighten the cup).

    An empty seat is (a) mostly much darker than the metal around it and (b) almost black at its
    centre, where the culet hole is. A dark coloured stone (ruby, sapphire) is dark too, but its
    table in the middle is not black — that is what condition (b) checks.
    Returns (is_empty, dark_fraction, centre_to_ring_ratio)."""
    _, ring, dark = _disc_stats(gray, cx, cy, 0.55 * r, 1.15 * r, 1.6 * r)
    centre, _, _ = _disc_stats(gray, cx, cy, max(1.0, 0.18 * r), 1.15 * r, 1.6 * r)
    ratio = centre / ring if ring > 1e-3 else 1.0
    return bool(dark >= 0.45 and ratio <= 0.2), dark, float(ratio)


def ring_completeness(gray: np.ndarray, cx: float, cy: float, r: float, sectors: int = 16) -> float:
    """Share of angular sectors in which a dark girdle ring separates the stone from brighter metal.

    A real stone (or empty seat) is closed all around; the straight edge of a shank or a bezel line
    only darkens a few sectors. Per direction we take the darkest radius in 0.75–1.1·r (large stones
    have dark pavilion facets just inside the girdle) and compare it with the metal at 1.3–1.5·r.
    Prongs break a few sectors, which is why the threshold is not 100%."""
    ang = np.linspace(0, 2 * np.pi, sectors * 4, endpoint=False)
    radii = np.array([0.75, 0.83, 0.91, 1.0, 1.1, 1.3, 1.4, 1.5]) * r
    xs = cx + radii[:, None] * np.cos(ang)[None, :]
    ys = cy + radii[:, None] * np.sin(ang)[None, :]
    v = cv2.remap(gray, xs.astype(np.float32), ys.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    ring = v[:5].min(axis=0)
    outside = v[5:].mean(axis=0)
    ok = (outside - ring) > 0.06
    return float((ok.reshape(sectors, 4).mean(axis=1) >= 0.5).mean())


def edge_radius(gray: np.ndarray, cx: float, cy: float, r: float) -> float:
    """Stone radius = where brightness rises fastest from the dark girdle to the metal (outer edge)."""
    radii, prof = _radial_profile(gray, cx, cy, 1.5 * r, n=40)
    grad = np.gradient(prof, radii)
    band = (radii > 0.65 * r) & (radii < 1.35 * r)
    if not band.any():
        return r
    return float(radii[band][np.argmax(grad[band])])


def _ring_kernel(r: float) -> np.ndarray:
    """Zero-mean "girdle" kernel: +0.5·mean(inside) + 0.5·mean(outside) − mean(ring).

    It responds strongly where a dark ring of radius ≈ r separates a brighter stone from brighter
    metal — the visual signature of a set stone's girdle — and gives ~0 on flat areas."""
    R = int(math.ceil(1.55 * r)) + 1
    yy, xx = np.mgrid[-R:R + 1, -R:R + 1].astype(np.float32)
    d = np.sqrt(xx * xx + yy * yy)
    k = np.zeros_like(d)
    inside, ring, out = d < 0.7 * r, (d >= 0.85 * r) & (d < 1.12 * r), (d >= 1.25 * r) & (d < 1.55 * r)
    k[inside] = 0.5 / max(inside.sum(), 1)
    k[out] = 0.5 / max(out.sum(), 1)
    k[ring] = -1.0 / max(ring.sum(), 1)
    return k


def _dark_kernel(r: float) -> np.ndarray:
    """mean(metal ring around) − mean(disc inside): responds to dark seats (and dark stones)."""
    R = int(math.ceil(1.55 * r)) + 1
    yy, xx = np.mgrid[-R:R + 1, -R:R + 1].astype(np.float32)
    d = np.sqrt(xx * xx + yy * yy)
    k = np.zeros_like(d)
    inside, out = d < 0.75 * r, (d >= 1.15 * r) & (d < 1.55 * r)
    k[inside] = -1.0 / max(inside.sum(), 1)
    k[out] = 1.0 / max(out.sum(), 1)
    return k


def circle_fit_radius(gray: np.ndarray, cx: float, cy: float, r: float, n_ang: int = 32) -> float:
    """Robust radius: per direction, where brightness rises fastest from the girdle to the metal;
    the median over directions ignores prongs and sparkles that spoil single directions."""
    radii = np.linspace(0.6 * r, 1.4 * r, 33)
    ang = np.linspace(0, 2 * np.pi, n_ang, endpoint=False)
    xs = cx + radii[:, None] * np.cos(ang)[None, :]
    ys = cy + radii[:, None] * np.sin(ang)[None, :]
    v = cv2.remap(gray, xs.astype(np.float32), ys.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    g = np.diff(v, axis=0)
    edge = radii[1:][np.argmax(g, axis=0)] - 0.5 * (radii[1] - radii[0])
    return float(np.median(edge))


def find_stones(img: np.ndarray, spec: DesignSpec, piece_mask: np.ndarray | None = None,
                min_response: float = 0.05, max_candidates: int = 400, min_ring: float = 0.6) -> list[Detection]:
    """Return stone and empty_setting detections (bbox in image px, conf in [0, 1])."""
    from jewelinspect.preprocess.color import clahe_l, gray_world

    h, w = img.shape[:2]
    raw = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0  # for darkness statistics
    gray = cv2.cvtColor(clahe_l(gray_world(img)), cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0  # for matching
    s0 = w / float(spec.canonical_size)
    allowed = None
    if piece_mask is not None and piece_mask.any():
        allowed = cv2.dilate(piece_mask, np.ones((9, 9), np.uint8)) > 0
    accepted: list[tuple[float, float, float, float]] = []  # x, y, r, conf
    dets: list[Detection] = []
    diams = [s.diameter for s in spec.slots]
    # Largest stones first: once a big stone is confidently found, smaller "stones" inside it are facets.
    for d in sorted(diameter_groups(diams), reverse=True):
        n_expected = sum(1 for x in diams if abs(x - d) <= 0.3 * d)
        cap = 2 * n_expected + 3  # design-aware: we know how many stones of this size exist
        n_group = 0
        r_nom = max(2.0, 0.5 * d * s0)
        smooth = cv2.GaussianBlur(gray, (0, 0), max(0.6, 0.1 * r_nom))  # average out facet sparkle
        best = np.full((h, w), -1.0, np.float32)
        best_kind = np.zeros((h, w), np.uint8)
        best_r = np.full((h, w), r_nom, np.float32)
        for sc in SCALES:
            r = max(2.0, r_nom * sc)
            for kind, ker in ((0, _ring_kernel(r)), (1, _dark_kernel(r))):
                resp = cv2.filter2D(smooth, -1, ker, borderType=cv2.BORDER_REFLECT)
                if kind == 1:
                    resp = resp * 0.8  # a dark disc alone is weaker evidence than a full girdle ring
                upd = resp > best
                best[upd] = resp[upd]
                best_kind[upd] = kind
                best_r[upd] = r
        peaks = (best == maximum_filter(best, size=max(3, int(1.1 * r_nom)))) & (best > min_response)
        if allowed is not None:
            peaks &= allowed
        ys, xs = np.nonzero(peaks)
        order = np.argsort(-best[ys, xs])[:max_candidates]
        for i in order:
            y, x = int(ys[i]), int(xs[i])
            r = float(best_r[y, x])
            if n_group >= cap:
                break
            if any(math.hypot(x - ax, y - ay) < (max(0.9 * ar, 1.2 * r) if ac >= 0.7 else 1.2 * min(r, ar))
                   for ax, ay, ar, ac in accepted):
                continue  # inside a confidently found larger stone (its facets), or a duplicate
            empty, dark, _ = seat_emptiness(raw, x, y, r)
            ring = ring_completeness(smooth, x, y, r)
            if ring < min_ring and not empty:
                continue
            if not empty:
                # search the girdle edge around the spec's nominal size (not the matched template scale),
                # so a bright seat collar just outside the stone is not mistaken for its edge
                r = 0.5 * r + 0.5 * circle_fit_radius(smooth, x, y, r_nom)
            conf = float(np.clip(0.5 * max(ring, float(empty)) + 0.5 * min(1.0, float(best[y, x]) / 0.2), 0.05, 1.0))
            cls = "empty_setting" if empty else "stone"
            dets.append(Detection(cls=cls, bbox=(x - r, y - r, x + r, y + r), conf=conf, source="classical"))
            accepted.append((x, y, r, conf))
            n_group += 1
    return dets

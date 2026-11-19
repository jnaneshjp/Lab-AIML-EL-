"""Register a new design from a golden (defect-free) photo: auto-propose slots → human edits → save.

Spec source (b) in §3: the tool *proposes*; a person confirms. Steps:
1. Square-pad and resize the photo to the canonical design frame (1024 px).
2. Segment the piece (same code as inspection) — the metal silhouette.
3. Find round stones inside the piece with Hough circles over several radius bands, kept only if a dark
   girdle ring closes around them (the same ring test as the classical finder) — candidate stones.
4. Suggest roles by size (largest clearly bigger than the rest → centre; small → accent; else side),
   default tolerances by role (DECISIONS D19), and the colour at each stone's centre.
The editable table is then turned into a validated ``DesignSpec`` plus golden image and zone mask.
"""

from __future__ import annotations

import cv2
import numpy as np
import pandas as pd

from jewelinspect.schemas import DesignSpec, Slot

TOL_BY_ROLE = {"centre": 0.15, "side": 0.20, "accent": 0.25}


def to_canonical(img: np.ndarray, size: int = 1024) -> np.ndarray:
    h, w = img.shape[:2]
    s = size / max(h, w)
    r = cv2.resize(img, (int(round(w * s)), int(round(h * s))), interpolation=cv2.INTER_AREA)
    border = np.median(np.concatenate([r[0], r[-1], r[:, 0], r[:, -1]]), axis=0).astype(np.uint8)
    out = np.full((size, size, 3), border, np.uint8)
    y0, x0 = (size - r.shape[0]) // 2, (size - r.shape[1]) // 2
    out[y0:y0 + r.shape[0], x0:x0 + r.shape[1]] = r
    return out


def propose_slots(golden: np.ndarray, min_diam_frac: float = 0.012, max_diam_frac: float = 0.2,
                  max_slots: int = 60) -> tuple[np.ndarray, pd.DataFrame]:
    """Returns (canonical golden image, DataFrame of proposed slots for the editable table)."""
    from jewelinspect.models.classical import ring_completeness
    from jewelinspect.preprocess.color import clahe_l, gray_world
    from jewelinspect.preprocess.segment import piece_mask

    g = to_canonical(golden)
    S = g.shape[0]
    pm, _ = piece_mask(g)
    gray = cv2.cvtColor(clahe_l(gray_world(g)), cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (0, 0), 1.5)
    gf = gray.astype(np.float32) / 255.0
    rmin, rmax = 0.5 * min_diam_frac * S, 0.5 * max_diam_frac * S
    cands = []
    lo = rmin
    while lo < rmax:  # radius bands, each ~2x wide: Hough is most reliable over a narrow radius range
        hi = min(rmax, 2 * lo)
        c = cv2.HoughCircles(blur, cv2.HOUGH_GRADIENT_ALT, dp=1.5, minDist=1.5 * lo, param1=150, param2=0.75,
                             minRadius=int(lo), maxRadius=int(hi))
        for x, y, r in (c[0] if c is not None else []):
            if 0 <= int(y) < S and 0 <= int(x) < S and pm[int(y), int(x)] > 0:
                ring = ring_completeness(gf, x, y, r)
                if ring >= 0.5:
                    cands.append((float(x), float(y), float(r), ring))
        if hi >= rmax:
            break
        lo = hi * 0.9  # bands overlap by 10%
    # 1) duplicates = the same stone found twice at a similar scale: keep the more ring-like one
    cands.sort(key=lambda c: -c[3])
    keep: list[tuple] = []
    for c in cands:
        dup = any(np.hypot(c[0] - k[0], c[1] - k[1]) < 0.7 * max(c[2], k[2]) and 0.5 < c[2] / k[2] < 2.0 for k in keep)
        if not dup:
            keep.append(c)
    # 2) a big circle enclosing several smaller candidates is an outline (e.g. a halo frame), not a stone
    keep = [c for c in keep if sum(1 for k in keep if k[2] < 0.6 * c[2] and np.hypot(c[0] - k[0], c[1] - k[1]) < c[2]) < 2]
    # 3) real stones do not overlap: apply the spec validator's overlap rule, keeping the more ring-like one
    from jewelinspect.designs.spec_io import MAX_OVERLAP

    final: list[tuple] = []
    for c in sorted(keep, key=lambda c: -c[3]):
        if all(c[2] + k[2] - np.hypot(c[0] - k[0], c[1] - k[1]) <= MAX_OVERLAP * 2 * min(c[2], k[2]) for k in final):
            final.append(c)
    keep = final[:max_slots]
    rows = []
    if keep:
        diam = np.array([2 * k[2] for k in keep])
        big = diam.max()
        med = float(np.median(diam))
        for i, (cx, cy, r, ring) in enumerate(sorted(keep, key=lambda k: (-k[2], k[1], k[0]))):
            d = 2 * r
            role = "centre" if (d == big and big > 1.4 * med and len(keep) > 1) or len(keep) == 1 else \
                ("accent" if d < 0.6 * big else "side")
            b, gg, rr = g[int(cy), int(cx)].tolist()
            rows.append({"slot_id": f"S{i + 1:02d}", "role": role, "shape": "round", "x": round(float(cx), 1),
                         "y": round(float(cy), 1), "diameter": round(float(d), 1), "colour": f"#{rr:02X}{gg:02X}{b:02X}",
                         "colour_name": "white", "prong_count": 4, "tol_offset": TOL_BY_ROLE[role], "tol_size": 0.15,
                         "ring_score": round(float(ring), 2)})
    return g, pd.DataFrame(rows)


def build_spec(design_id: str, name: str, golden_canonical: np.ndarray, table: pd.DataFrame,
               category: str = "ring", symmetry_order: int = 1) -> tuple[DesignSpec, np.ndarray]:
    """Editable table → validated DesignSpec + zone mask (centre/setting discs + metal from the silhouette)."""
    from jewelinspect.designs.zones import ZONE_IDS, default_zones, zone_mask
    from jewelinspect.preprocess.segment import piece_mask

    slots = []
    for r in table.to_dict("records"):
        role = r["role"] if r["role"] in TOL_BY_ROLE else "side"
        slots.append(Slot(slot_id=str(r["slot_id"]), role=role, shape=r.get("shape") or "round", x=float(r["x"]),
                          y=float(r["y"]), diameter=float(r["diameter"]), colour=str(r.get("colour") or "#F2F4F8"),
                          colour_name=str(r.get("colour_name") or "white"), prong_count=int(r.get("prong_count") or 4),
                          tol_offset=float(r["tol_offset"]), tol_size=float(r["tol_size"]),
                          zone_id=ZONE_IDS["centre_setting"] if role == "centre" else ZONE_IDS["setting"]))
    metal, _ = piece_mask(golden_canonical)
    zm = zone_mask(slots, (metal > 0).astype(np.uint8) * 255)
    spec = DesignSpec(design_id=design_id, name=name, family="golden-image", category=category, source="golden-image",
                      canonical_size=golden_canonical.shape[0], symmetry_order=symmetry_order, golden_images=["golden_L1.jpg"],
                      zone_mask="zones.png", slots=slots, zones=default_zones(),
                      notes="registered from a golden image with the Design library page (slots confirmed by a person)")
    return spec, zm


def save_design(spec: DesignSpec, golden_canonical: np.ndarray, zmask: np.ndarray, root=None) -> str:
    from jewelinspect.designs.spec_io import designs_dir, save_spec

    d = designs_dir(root) / spec.design_id
    d.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(d / "golden_L1.jpg"), golden_canonical)
    cv2.imwrite(str(d / "zones.png"), zmask)
    return str(save_spec(spec, root))

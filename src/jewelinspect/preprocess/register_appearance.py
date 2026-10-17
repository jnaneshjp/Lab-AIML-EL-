"""Strategy A — appearance-based registration against the design's golden image.

1. Contrast-normalise both images (gray-world + CLAHE) and convert to grey.
2. Detect AKAZE (or ORB) keypoints, restricted to the piece (golden: metal/setting zones; photo: piece mask).
3. Match descriptors with a brute-force matcher and keep only unambiguous matches (Lowe's ratio test:
   best match clearly better than the second best).
4. Fit a transform with RANSAC (robust to wrong matches): homography with ≥ 12 inliers, otherwise a
   similarity (``cv2.estimateAffinePartial2D``).
The golden image is (almost exactly) the design frame, so the result maps design px → photo px.

Why have Strategy A at all: it uses the *metal* (shank, bail, head outline), so it still works when many
stones are missing, and it can measure a single-stone design's misalignment (the stone is not what we
align on). Its weakness: different lighting/metal finish change the appearance features.
"""

from __future__ import annotations

import cv2
import numpy as np

from jewelinspect.preprocess.color import clahe_l, gray_world
from jewelinspect.preprocess.register import RegResult, match_slots
from jewelinspect.schemas import DesignSpec, Detection


class AppearanceRegistrar:
    """Holds the golden image's keypoints so each inspection only computes the photo's."""

    def __init__(self, spec: DesignSpec, golden: np.ndarray, zmask: np.ndarray | None = None,
                 method: str = "akaze", ratio: float = 0.8, max_side: int = 900):
        self.spec = spec
        self.method = method
        self.ratio = ratio
        self.max_side = max_side
        self.feat = cv2.AKAZE_create(threshold=0.0005) if method == "akaze" else cv2.ORB_create(4000)
        g = self._prep(golden)
        self.g_scale = min(1.0, max_side / max(golden.shape[:2]))
        g_small = cv2.resize(g, None, fx=self.g_scale, fy=self.g_scale, interpolation=cv2.INTER_AREA)
        m = None
        if zmask is not None:
            m = (cv2.resize(zmask, (g_small.shape[1], g_small.shape[0]), interpolation=cv2.INTER_NEAREST) > 0)
            m = cv2.dilate(m.astype(np.uint8) * 255, np.ones((15, 15), np.uint8))
        self.kp_g, self.des_g = self.feat.detectAndCompute(g_small, m)
        # silhouette template for ECC refinement (design frame at ECC resolution)
        self.ecc_size = 256
        gm = (zmask > 0).astype(np.uint8) * 255 if zmask is not None else None
        if gm is None:
            from jewelinspect.preprocess.segment import piece_mask

            gm, _ = piece_mask(golden)
        self.ecc_scale = self.ecc_size / float(golden.shape[1])
        tmpl = cv2.resize(gm, (self.ecc_size, int(round(golden.shape[0] * self.ecc_scale))), interpolation=cv2.INTER_AREA)
        self.ecc_template = cv2.GaussianBlur(tmpl.astype(np.float32) / 255.0, (0, 0), 2.0)
        self.golden_area = float((gm > 0).sum())
        # golden image px → design px (the golden render is the design frame shifted by 0.25 px)
        self.G2D = np.array([[1, 0, 0.25], [0, 1, 0.25], [0, 0, 1]], dtype=np.float64) @ np.diag(
            [1 / self.g_scale, 1 / self.g_scale, 1.0])

    @staticmethod
    def _prep(img: np.ndarray) -> np.ndarray:
        return cv2.cvtColor(clahe_l(gray_world(img)), cv2.COLOR_BGR2GRAY)

    def _features(self, img: np.ndarray, piece: np.ndarray | None) -> tuple[np.ndarray | None, dict]:
        """Feature-based estimate (design px → photo px) and diagnostics; H is None if it fails."""
        info = {"feature_matches": 0, "feature_inliers": 0}
        if self.des_g is None or len(self.kp_g) < 8:
            return None, info
        s = min(1.0, self.max_side / max(img.shape[:2]))
        g = cv2.resize(self._prep(img), None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        m = None
        if piece is not None and piece.any():
            m = cv2.dilate(cv2.resize(piece, (g.shape[1], g.shape[0]), interpolation=cv2.INTER_NEAREST),
                           np.ones((15, 15), np.uint8))
        kp, des = self.feat.detectAndCompute(g, m)
        if des is None or len(kp) < 8:
            return None, info
        pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(self.des_g, des, k=2)
        good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < self.ratio * p[1].distance]
        info["feature_matches"] = len(good)
        if len(good) < 6:
            return None, info
        src = np.float32([self.kp_g[mm.queryIdx].pt for mm in good])
        dst = np.float32([kp[mm.trainIdx].pt for mm in good])
        A, inl = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=4.0)
        if A is None or int(inl.sum()) < 6:
            return None, info
        info["feature_inliers"] = int(inl.sum())
        H = np.vstack([A, [0, 0, 1]])
        H_full = np.diag([1 / s, 1 / s, 1.0]) @ H @ np.linalg.inv(self.G2D)
        return H_full / H_full[2, 2], info

    def _moments_init(self, piece: np.ndarray, rotation_deg: float = 0.0) -> np.ndarray | None:
        """Initial similarity from the silhouettes' centroids and areas (rotation from the prior)."""
        ys, xs = np.nonzero(piece)
        if len(xs) < 50:
            return None
        s = float(np.sqrt(len(xs) / max(self.golden_area, 1.0)))
        cx, cy = float(xs.mean()), float(ys.mean())
        t = np.radians(rotation_deg)
        R = s * np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])
        H = np.eye(3)
        H[:2, :2] = R
        H[:2, 2] = np.array([cx, cy]) - R @ np.array([512.0, 512.0])
        return H

    def _ecc(self, H_init: np.ndarray, piece: np.ndarray) -> tuple[np.ndarray | None, float]:
        """Refine design→photo with ECC on blurred silhouettes (robust to lighting and sparkle)."""
        sp = self.ecc_size / float(max(piece.shape[:2]))
        inp = cv2.resize(piece, (int(round(piece.shape[1] * sp)), int(round(piece.shape[0] * sp))),
                         interpolation=cv2.INTER_AREA)
        inp = cv2.GaussianBlur(inp.astype(np.float32) / 255.0, (0, 0), 2.0)
        # template = zone mask in design px scaled by ecc_scale; input = photo mask scaled by sp
        T = np.diag([self.ecc_scale, self.ecc_scale, 1.0])
        W0 = np.diag([sp, sp, 1.0]) @ H_init @ np.linalg.inv(T)
        W0 = (W0 / W0[2, 2]).astype(np.float32)
        try:
            cc, W = cv2.findTransformECC(self.ecc_template, inp, W0, cv2.MOTION_HOMOGRAPHY,
                                         (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 100, 1e-5), None, 5)
        except cv2.error:
            return None, 0.0
        H = np.diag([1 / sp, 1 / sp, 1.0]) @ W.astype(np.float64) @ T
        return H / H[2, 2], float(cc)

    def register(self, img: np.ndarray, piece: np.ndarray | None, dets: list[Detection],
                 rotation_prior_deg: float = 0.0) -> RegResult:
        method = f"A-{self.method}+ecc"
        H_feat, info = self._features(img, piece)
        if piece is None or not piece.any():
            if H_feat is None:
                return RegResult(None, method, float("inf"), 0.0, 0)
            res = self.score(H_feat, dets, f"A-{self.method}")
            res.candidates = [info]
            return res
        H0 = H_feat if H_feat is not None else self._moments_init(piece, rotation_prior_deg)
        if H0 is None:
            return RegResult(None, method, float("inf"), 0.0, 0)
        H, cc = self._ecc(H0, piece)
        info["ecc_correlation"] = cc
        if H is None or cc < 0.6:
            if H_feat is None:
                return RegResult(None, method, float("inf"), 0.0, 0)
            H, method = H_feat, f"A-{self.method}"
        res = self.score(H, dets, method)
        res.candidates = [info]
        if len(self.spec.slots) == 1:
            # Single-stone design: the slot residual is meaningless (the stone itself may be the defect).
            # Trust is based on how well the silhouettes overlap instead.
            res.residual_norm = float(max(0.0, 1.0 - cc)) if cc else float("inf")
            res.inlier_ratio = 1.0 if cc >= 0.85 else 0.0
            res.n_matched = 1 if cc >= 0.85 else 0
        return res

    def score(self, H: np.ndarray, dets: list[Detection], method: str) -> RegResult:
        """Same slot-consistency residual as Strategy B, so the two can be compared fairly."""
        use = [d for d in dets if d.cls in ("stone", "empty_setting")]
        slots_xy = np.array([(sl.x, sl.y) for sl in self.spec.slots], np.float64)
        slots_d = np.array([sl.diameter for sl in self.spec.slots], np.float64)
        if not use:
            return RegResult(H, method, 1.0, 0.0, 0)
        det_xy = np.array([d.centre for d in use], np.float64)
        det_d = np.array([d.diameter for d in use], np.float64)
        si, di, cost = match_slots(H, slots_xy, slots_d, det_xy, 0.45, det_d)
        inl = cost <= 0.25
        res = float(np.median(cost[inl])) if inl.any() else 1.0
        return RegResult(H, method, res, float(inl.sum()) / len(slots_xy), int(inl.sum()))

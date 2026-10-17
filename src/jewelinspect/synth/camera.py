"""Camera model for JewelSynth: pose → homography, plus lens/sensor effects.

The piece lies on a flat tray, so the mapping from the tray plane to the image is a *homography*
(a 3×3 matrix). We build it from physical parameters a student can picture: in-plane rotation,
distance (scale), translation and tilt of the camera away from straight-down. Storing the exact
matrix gives exact ground truth for registration (spec §7, registration evaluation).

Frames: design frame d (canonical 1024 px) → render image r (2× output) → output image o.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import cv2
import numpy as np

CANON = 1024.0


@dataclass
class CameraParams:
    rotation_deg: float = 0.0
    scale: float = 1.0
    tx_frac: float = 0.0
    ty_frac: float = 0.0
    tilt_deg: float = 0.0
    tilt_axis_deg: float = 0.0
    focal_frac: float = 1.3
    defocus_sigma_out: float = 0.0
    motion_len_out: float = 0.0
    motion_angle_deg: float = 0.0
    exposure: float = 1.0
    wb: tuple[float, float, float] = (1.0, 1.0, 1.0)
    jpeg_quality: int = 92

    def to_dict(self) -> dict:
        d = asdict(self)
        d["wb"] = list(self.wb)
        return d


def view_bin(tilt_deg: float, bins: list[list[float]]) -> str:
    for lo, hi in bins:
        if lo <= tilt_deg < hi or (tilt_deg == hi == bins[-1][1]):
            return f"{int(lo)}-{int(hi)}"
    return f"{int(bins[-1][0])}-{int(bins[-1][1])}"


def sample_camera(rng: np.random.Generator, cfg: dict, tray: bool = False) -> CameraParams:
    cam = cfg["camera"]
    rot = cam["tray_rotation_deg"] if tray else cam["rotation_deg"]
    scl = cam["tray_scale"] if tray else cam["scale"]
    tilt = cam["tray_tilt_deg"] if tray else cam["tilt_deg"]
    motion = rng.random() < cam["motion_prob"]
    q = cfg["jpeg_quality"]
    return CameraParams(
        rotation_deg=float(rng.uniform(*rot)),
        scale=float(rng.uniform(*scl)),
        tx_frac=float(rng.uniform(*cam["translate_frac"])),
        ty_frac=float(rng.uniform(*cam["translate_frac"])),
        tilt_deg=float(rng.uniform(*tilt)),
        tilt_axis_deg=float(rng.uniform(0, 180)),
        focal_frac=float(cam["focal_frac"]),
        defocus_sigma_out=float(rng.uniform(*cam["defocus_sigma_px_out"]) * (rng.random() < 0.6)),
        motion_len_out=float(rng.uniform(*cam["motion_len_px_out"])) if motion else 0.0,
        motion_angle_deg=float(rng.uniform(0, 180)),
        exposure=float(1.0 + rng.uniform(-1, 1) * cam["exposure_jitter"]),
        wb=tuple(float(1.0 + rng.uniform(-1, 1) * cam["wb_jitter"]) for _ in range(3)),
        jpeg_quality=int(rng.integers(q[0], q[1] + 1)),
    )


def _rot3(axis: np.ndarray, angle: float) -> np.ndarray:
    axis = axis / np.linalg.norm(axis)
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + math.sin(angle) * K + (1 - math.cos(angle)) * (K @ K)


def design_to_render(cam: CameraParams, render_size: int) -> np.ndarray:
    """Homography mapping design-frame px → render-image px."""
    k = render_size / CANON
    c = CANON / 2
    T_c = np.array([[1, 0, -c], [0, 1, -c], [0, 0, 1]], dtype=np.float64)
    th = math.radians(cam.rotation_deg)
    A = np.array([[cam.scale * math.cos(th), -cam.scale * math.sin(th), cam.tx_frac * CANON],
                  [cam.scale * math.sin(th), cam.scale * math.cos(th), cam.ty_frac * CANON],
                  [0, 0, 1]], dtype=np.float64)
    f = cam.focal_frac * CANON
    ax = math.radians(cam.tilt_axis_deg)
    R = _rot3(np.array([math.cos(ax), math.sin(ax), 0.0]), math.radians(cam.tilt_deg))
    H_cam = np.diag([f, f, 1.0]) @ np.column_stack([R[:, 0], R[:, 1], np.array([0.0, 0.0, f])])
    T_r = np.array([[k, 0, c * k], [0, k, c * k], [0, 0, 1]], dtype=np.float64)
    H = T_r @ H_cam @ A @ T_c
    return H / H[2, 2]


def render_to_output(supersample: int = 2) -> np.ndarray:
    """Downsampling by ``supersample`` with INTER_AREA: output pixel i is centred on render pixel s·i + (s-1)/2."""
    s = float(supersample)
    off = (s - 1) / 2.0
    return np.array([[1 / s, 0, -off / s], [0, 1 / s, -off / s], [0, 0, 1]], dtype=np.float64)


def plane_to_canvas(k: float, pad: float) -> np.ndarray:
    """Design px → canvas px for a canvas covering design coordinates [-pad, CANON + pad] at k px/design px."""
    return np.array([[k, 0, pad * k], [0, k, pad * k], [0, 0, 1]], dtype=np.float64)


def motion_kernel(length: float, angle_deg: float) -> np.ndarray:
    n = max(3, int(round(length)) | 1)
    k = np.zeros((n, n), np.float32)
    c = n // 2
    dx, dy = math.cos(math.radians(angle_deg)), math.sin(math.radians(angle_deg))
    for t in np.linspace(-length / 2, length / 2, n * 3):
        x, y = int(round(c + t * dx)), int(round(c + t * dy))
        if 0 <= x < n and 0 <= y < n:
            k[y, x] = 1.0
    return k / k.sum()


def apply_optics(img: np.ndarray, cam: CameraParams, supersample: int) -> np.ndarray:
    """Lens effects in render space (float BGR): defocus and motion blur happen before the sensor."""
    out = img
    sig = cam.defocus_sigma_out * supersample
    if sig > 0.15:
        out = cv2.GaussianBlur(out, (0, 0), sig)
    if cam.motion_len_out > 0.5:
        out = cv2.filter2D(out, -1, motion_kernel(cam.motion_len_out * supersample, cam.motion_angle_deg))
    return out


def apply_sensor(img: np.ndarray, cam: CameraParams, lighting: dict, rng: np.random.Generator) -> np.ndarray:
    """Sensor effects at OUTPUT resolution (noise belongs to the final pixels):
    exposure and white balance gains, then signal-dependent noise, then clipping."""
    gains = (np.array(lighting["wb"], np.float32) * np.array(cam.wb, np.float32)
             * np.float32(lighting["exposure"] * cam.exposure))
    out = (img * gains[None, None, :]).astype(np.float32)
    noise = float(lighting["noise"])
    if noise > 0:
        # photon noise grows with the square root of the signal
        n = rng.standard_normal(out.shape, dtype=np.float32)
        out += n * cv2.sqrt(np.maximum(out, np.float32(0.02))) * np.float32(noise)
    np.clip(out, 0.0, 1.0, out=out)
    return out

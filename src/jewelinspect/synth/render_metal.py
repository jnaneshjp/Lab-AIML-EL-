"""Metal shading for JewelSynth.

How it works (explainable in a viva):
1. The metal *mask* says where metal is.
2. A pseudo *height map* comes from the distance to the mask edge (a rounded profile) plus
   raised rims around each stone seat and bumps for prongs.
3. Surface normals come from the height-map gradient.
4. Shading = albedo × (ambient + diffuse·max(0, n·l)) + specular·max(0, r·v)^shininess
   (the classic Phong model), summed over the lights of the lighting preset.
5. Brushed texture (directionally blurred noise) and edge darkening add realism.
"""

from __future__ import annotations

import math

import cv2
import numpy as np


def hex_to_bgr(hexstr: str) -> np.ndarray:
    """'#RRGGBB' → float32 BGR in [0, 1] (OpenCV uses BGR order)."""
    h = hexstr.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return np.array([b, g, r], dtype=np.float32) / 255.0


def light_vectors(lights: list[list[float]], rng: np.random.Generator) -> list[tuple[np.ndarray, float]]:
    """Convert [azimuth, elevation, weight] triples into unit vectors (x right, y down, z to camera)."""
    out = []
    for az, el, w in lights:
        if az < 0:
            az = float(rng.uniform(0, 360))
        a, e = math.radians(az), math.radians(el)
        v = np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)], dtype=np.float32)
        out.append((v / np.linalg.norm(v), float(w)))
    return out


def smoothstep(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def brushed_texture(shape: tuple[int, int], rng: np.random.Generator, length: int = 15,
                    angle_deg: float | None = None) -> np.ndarray:
    """Zero-mean, unit-ish noise blurred along one direction: looks like polishing marks."""
    h, w = shape
    noise = rng.standard_normal((h, w)).astype(np.float32)
    ang = float(rng.uniform(0, 180)) if angle_deg is None else angle_deg
    k = np.zeros((length, length), np.float32)
    c = length // 2
    dx, dy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    for t in np.linspace(-c, c, length * 2):
        x, y = int(round(c + t * dx)), int(round(c + t * dy))
        if 0 <= x < length and 0 <= y < length:
            k[y, x] = 1.0
    k /= k.sum()
    tex = cv2.filter2D(noise, -1, k, borderType=cv2.BORDER_REFLECT)
    return tex / (tex.std() + 1e-6)


def height_from_mask(mask01: np.ndarray, edge_px: float) -> tuple[np.ndarray, np.ndarray]:
    """Rounded height profile from the distance transform; returns (height, distance)."""
    binary = (mask01 > 0.5).astype(np.uint8)
    dist = cv2.distanceTransform(binary, cv2.DIST_L2, 5)
    h = np.sqrt(np.clip(dist / max(edge_px, 1.0), 0.0, 1.0))
    return h.astype(np.float32), dist


def shade(height: np.ndarray, alpha: np.ndarray, albedo: np.ndarray, spec_tint: np.ndarray,
          lights: list[tuple[np.ndarray, float]], ambient: float, diffuse: float, specular: float,
          shininess: float, relief: float, texture: np.ndarray | None = None, tex_amp: float = 0.05,
          edge_dist: np.ndarray | None = None, edge_px: float = 10.0) -> np.ndarray:
    """Phong-shade a height map. Returns float32 BGR (H, W, 3), premultiplied by ``alpha``,
    not clipped (glare may exceed 1). Only pixels with alpha > 0 are computed (speed)."""
    out = np.zeros(height.shape + (3,), np.float32)
    idx = np.nonzero(alpha > 0)
    if idx[0].size == 0:
        return out
    gy, gx = np.gradient(height.astype(np.float32) * np.float32(relief))
    nx, ny = -gx[idx], -gy[idx]
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + 1.0)
    nx, ny, nz = nx * inv, ny * inv, inv
    diff = np.zeros_like(nx)
    spec = np.zeros_like(nx)
    for lvec, w in lights:
        ndotl = nx * lvec[0] + ny * lvec[1] + nz * lvec[2]
        diff += w * np.maximum(ndotl, 0.0)
        # reflection of the light about the normal, compared with the view direction (0, 0, 1)
        rz = np.maximum(2 * ndotl * nz - lvec[2], 1e-6)
        spec += w * np.exp(np.float32(shininess) * np.log(rz))
    shade_v = (ambient + diffuse * diff)[:, None] * albedo[None, :]
    if texture is not None:
        shade_v *= (1.0 + tex_amp * texture[idx])[:, None]
    col = shade_v + (specular * spec)[:, None] * spec_tint[None, :]
    if edge_dist is not None:
        col *= (0.72 + 0.28 * smoothstep(edge_dist[idx] / max(edge_px, 1.0)))[:, None]
    out[idx] = (col * alpha[idx][:, None]).astype(np.float32)
    return out

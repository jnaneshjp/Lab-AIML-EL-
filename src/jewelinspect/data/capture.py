"""Capture helpers used by tools/capture_app.py (kept here so they can be unit-tested).

File naming (CAPTURE_PROTOCOL): ``P{piece}_S{state}_L{light}_V{view}_R{rep}.jpg``, e.g.
``P03_S2_L1_V2_R1.jpg`` = piece 3, state 2 (e.g. "stone H05 removed"), light L1, view V2 (~15°), repeat 1.
Every save appends one row to ``capture_metadata.csv`` with the live quality checks and a SHA-256.
"""

from __future__ import annotations

import csv
import hashlib
import re
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from jewelinspect.preprocess.aruco import tray_info

NAME_RE = re.compile(r"^P(?P<piece>[A-Za-z0-9]+)_S(?P<state>[A-Za-z0-9]+)_L(?P<light>[1-5])_V(?P<view>[1-3])_R(?P<rep>\d+)\.jpg$")
LIGHTS = {"L1": "diffuse lightbox", "L2": "ring light", "L3": "desk lamp (harsh)", "L4": "warm ambient"}
VIEWS = {"V1": "top (0°)", "V2": "~15°", "V3": "~30°"}
META_FIELDS = ["file", "piece_id", "state_id", "light", "view", "rep", "timestamp", "width", "height", "sha256",
               "blur_var", "clip_bright", "clip_dark", "aruco_ids", "mm_per_px", "checks_ok", "operator", "notes"]


def capture_name(piece: str, state: str, light: str, view: str, rep: int) -> str:
    p = re.sub(r"[^A-Za-z0-9]", "", str(piece))
    s = re.sub(r"[^A-Za-z0-9]", "", str(state))
    light = str(light).upper().lstrip("L")
    view = str(view).upper().lstrip("V")
    name = f"P{p}_S{s}_L{light}_V{view}_R{int(rep)}.jpg"
    if not NAME_RE.match(name):
        raise ValueError(f"invalid capture name {name}")
    return name


def parse_capture_name(name: str) -> dict | None:
    m = NAME_RE.match(Path(name).name)
    return m.groupdict() if m else None


def next_rep(folder: Path, piece: str, state: str, light: str, view: str) -> int:
    reps = [int(d["rep"]) for f in Path(folder).glob("*.jpg") if (d := parse_capture_name(f.name))
            and d["piece"] == str(piece) and d["state"] == str(state) and d["light"] == str(light).lstrip("L")
            and d["view"] == str(view).lstrip("V")]
    return max(reps, default=0) + 1


def live_checks(img: np.ndarray, frame_mm: float = 128.0, blur_min: float = 60.0, clip_max: float = 0.08) -> dict:
    """The checks shown before saving: tray markers, sharpness and exposure."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    info = tray_info(img, frame_mm)
    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    cb, cd = float((gray >= 253).mean()), float((gray <= 2).mean())
    problems = []
    if len(info.found_ids) < 3:
        problems.append(f"only {len(info.found_ids)} of 4 tray markers visible")
    if blur < blur_min:
        problems.append(f"blurry (sharpness {blur:.0f} < {blur_min:.0f})")
    if cb > clip_max:
        problems.append(f"over-exposed ({cb:.0%} clipped)")
    if cd > clip_max * 3:
        problems.append(f"under-exposed ({cd:.0%} black)")
    return {"aruco_ids": info.found_ids, "mm_per_px": info.mm_per_px, "blur_var": blur, "clip_bright": cb,
            "clip_dark": cd, "problems": problems, "ok": not problems}


def save_capture(img_bytes: bytes, folder: Path, piece: str, state: str, light: str, view: str,
                 operator: str = "", notes: str = "", frame_mm: float = 128.0) -> tuple[Path, dict]:
    """Decode, check, name and save one photo; append its metadata row. Returns (path, row)."""
    img = cv2.imdecode(np.frombuffer(img_bytes, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("the uploaded file is not a readable image")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    rep = next_rep(folder, piece, state, light, view)
    name = capture_name(piece, state, light, view, rep)
    ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 95])
    data = jpg.tobytes()
    (folder / name).write_bytes(data)
    chk = live_checks(img, frame_mm)
    row = {"file": name, "piece_id": f"P{piece}", "state_id": f"S{state}", "light": f"L{str(light).lstrip('L')}",
           "view": f"V{str(view).lstrip('V')}", "rep": rep, "timestamp": datetime.now().isoformat(timespec="seconds"),
           "width": img.shape[1], "height": img.shape[0], "sha256": hashlib.sha256(data).hexdigest(),
           "blur_var": round(chk["blur_var"], 1), "clip_bright": round(chk["clip_bright"], 4),
           "clip_dark": round(chk["clip_dark"], 4), "aruco_ids": " ".join(map(str, chk["aruco_ids"])),
           "mm_per_px": round(chk["mm_per_px"], 5) if chk["mm_per_px"] else "", "checks_ok": chk["ok"],
           "operator": operator, "notes": notes}
    meta = folder / "capture_metadata.csv"
    new = not meta.exists()
    with open(meta, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=META_FIELDS)
        if new:
            w.writeheader()
        w.writerow(row)
    return folder / name, row

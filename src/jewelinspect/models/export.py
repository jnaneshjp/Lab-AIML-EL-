"""Copy small demo weights into ``models/demo/`` (committed to git, ≤ 50 MB in total).

A fresh clone has no trained models (``models/`` is gitignored except ``models/demo/``). The loaders fall back to
these copies, so the offline demo works right after installation; the GUI still shows which model is in use.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from jewelinspect.config import get_paths

LIMIT_MB = 50.0


def export_demo() -> dict:
    from jewelinspect.models.detector import read_registry, resolve_model_path

    p = get_paths()
    demo = p.demo_models
    demo.mkdir(parents=True, exist_ok=True)
    reg = read_registry()
    copied = {}
    det = resolve_model_path(reg.get("detector", {}).get("path"))
    if det is not None:
        dst = demo / f"detector_{reg['detector'].get('model', 'yolo')}.pt"
        shutil.copy2(det, dst)
        copied["detector"] = dst
    s2 = resolve_model_path(reg.get("stage2", {}).get("path"))
    if s2 is not None and (s2 / "stage2.json").exists():
        meta = json.loads((s2 / "stage2.json").read_text(encoding="utf-8"))
        d = demo / "stage2"
        d.mkdir(exist_ok=True)
        for f in ["stage2.json", f"classical_{meta['best_classical']}.joblib", "cnn_mobilenetv3s.pt"]:
            if (s2 / f).exists():
                shutil.copy2(s2 / f, d / f)
        copied["stage2"] = d
    an = resolve_model_path(reg.get("anomaly", {}).get("path"))
    if an is not None:
        d = demo / "anomaly"
        d.mkdir(exist_ok=True)
        for f in list(an.glob("patchcore_*.pt")) + [an / "ssim.json"]:
            if f.exists():
                shutil.copy2(f, d / f.name)
        copied["anomaly"] = d
        from jewelinspect.models.patchcore import export_backbone

        export_backbone()  # without it a fresh clone would try to download ResNet-18
    write_readme(demo)
    size = sum(f.stat().st_size for f in demo.rglob("*") if f.is_file()) / 1e6
    if size > LIMIT_MB:
        raise RuntimeError(f"demo weights are {size:.1f} MB > {LIMIT_MB} MB")
    return {"copied": {k: str(v.relative_to(p.root)) for k, v in copied.items()}, "size_mb": round(size, 1)}


def write_readme(demo: Path) -> None:
    size = sum(f.stat().st_size for f in demo.rglob("*") if f.is_file() and f.name != "README.md") / 1e6
    (demo / "README.md").write_text(
        "# Demo weights (committed)\n\nSmall copies of the trained `--standard` models (synthetic training data) so the "
        "offline demo works right after `git clone`. Regenerate with `python -m jewelinspect demo export`.\n\n"
        f"Total size: {size:.1f} MB (limit {LIMIT_MB:.0f} MB). Sources: `models/registry.json` at export time.\n",
        encoding="utf-8")

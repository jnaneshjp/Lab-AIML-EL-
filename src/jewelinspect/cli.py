"""Command-line interface: ``python -m jewelinspect <command>``.

Why Typer: it turns plain type-hinted functions into a CLI with ``--help`` for free, which keeps
this file readable. Heavy libraries (torch, ultralytics) are imported *inside* commands so that
``--help`` and light commands stay fast.
"""

from __future__ import annotations

import logging
from pathlib import Path

import typer

from jewelinspect.config import get_paths, load_config, resolve_mode
from jewelinspect.log import setup_logging

app = typer.Typer(add_completion=False, no_args_is_help=True,
                  help="JewelInspect: design-aware AI for jewellery stone-setting defect inspection.")
data_app = typer.Typer(no_args_is_help=True, help="Validate, clean, import and featurise datasets.")
train_app = typer.Typer(no_args_is_help=True, help="Train the detector, stage-2 classifier and anomaly model.")
demo_app = typer.Typer(no_args_is_help=True, help="Seed or reset the simulated-demo database for the GUI.")
tools_app = typer.Typer(no_args_is_help=True, help="Helper tools for real-data capture.")
nb_app = typer.Typer(no_args_is_help=True, help="Execute the Jupyter notebooks top-to-bottom.")
app.add_typer(data_app, name="data")
app.add_typer(train_app, name="train")
app.add_typer(demo_app, name="demo")
app.add_typer(tools_app, name="tools")
app.add_typer(nb_app, name="notebooks")

log = logging.getLogger("jewelinspect")

QUICK = typer.Option(False, "--quick", help="Minutes on CPU; used by tests.")
STANDARD = typer.Option(False, "--standard", help="CPU-feasible run used for reported results.")
FULL = typer.Option(False, "--full", help="Large run for a GPU / Colab.")


def _init(log_name: str | None = None) -> None:
    cfg = load_config("default")
    log_file = get_paths().logs / f"{log_name}.log" if log_name else None
    setup_logging(cfg.get("log_level", "INFO"), log_file)


def _pending(phase: int) -> None:
    typer.secho(f"This command is implemented in Phase {phase}; see PROGRESS.md.", fg=typer.colors.YELLOW)
    raise typer.Exit(code=2)


# ---------------------------------------------------------------------------------------------
@app.command()
def env(out: Path = typer.Option(None, help="Output markdown path (default reports/environment.md).")) -> None:
    """Record OS, Python, CPU, RAM, disk, GPU, git and package versions."""
    _init()
    from jewelinspect.envinfo import write_report

    target = out or get_paths().reports / "environment.md"
    info = write_report(target, root=get_paths().root)
    typer.echo(f"wrote {target}")
    typer.echo(f"python {info['python']} | cpu {info['cpu']} | cuda {info['cuda_available']}")


@app.command()
def synth(quick: bool = QUICK, standard: bool = STANDARD, full: bool = FULL,
          seed: int | None = typer.Option(None, help="Override the generator seed."),
          out: Path | None = typer.Option(None, help="Output folder (default data/synth/<mode>)."),
          workers: int = typer.Option(1, help="Worker processes (output is identical for any number).")) -> None:
    """Generate the JewelSynth synthetic dataset (images, labels, masks, meta, manifest, datacard)."""
    mode = resolve_mode(quick, standard, full)
    _init(f"synth_{mode}")
    import shutil

    from jewelinspect.synth.generator import generate

    out_dir = generate(mode, seed=seed, out=out, workers=workers)
    if out is None:  # canonical dataset: publish contact sheets as report figures
        figs = get_paths().figures
        figs.mkdir(parents=True, exist_ok=True)
        for p in (out_dir / "contact_sheets").glob("*.jpg"):
            shutil.copy2(p, figs / f"{p.stem.replace('synth_', f'synth_{mode}_')}{p.suffix}")
    typer.echo(f"dataset written to {out_dir}")
    typer.echo((out_dir / "generation_stats.json").read_text(encoding="utf-8"))


@app.command()
def inspect(design: str = typer.Option(..., help="Design id, e.g. HALO-01."),
            image: Path = typer.Option(..., exists=False, help="Image to inspect."),
            out: Path | None = typer.Option(None, help="Output folder for JSON + overlay."),
            data_source: str = typer.Option("synthetic", help="synthetic | real | simulated-demo"),
            piece_id: str | None = typer.Option(None, help="Physical piece id (for history/reinspection)."),
            detector: str = typer.Option("auto", help="auto | yolo | classical")) -> None:
    """Inspect one image against a stored design spec; writes InspectionResult JSON and an overlay."""
    _init()
    import cv2

    from jewelinspect.inspect.factory import build_inspector
    from jewelinspect.viz.overlays import draw_overlay

    insp = build_inspector(design, detector=detector)
    res, art = insp.inspect_full(image, data_source=data_source, piece_id=piece_id, image_path=str(image))
    out_dir = out or get_paths().results / "inspections" / f"{Path(image).stem}"
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "inspection.json"
    json_path.write_text(res.model_dump_json(indent=2), encoding="utf-8")
    if art.image is not None:
        ov = draw_overlay(art.image, res, anomaly_map=art.anomaly_map)
        cv2.imwrite(str(out_dir / "overlay.png"), ov)
    typer.echo(f"design {res.design_id} v{res.design_version} | data source: {res.data_source}")
    typer.echo(f"decision: {res.decision} | quality {res.quality_score:.1f} | stones {res.found_count}/{res.expected_count}"
               f" | registration {res.registration.method} residual {res.registration.residual_norm:.3f} "
               f"inliers {res.registration.inlier_ratio:.0%}")
    for r in res.decision_reasons:
        typer.echo(f"  reason: {r}")
    for v in res.slots:
        if v.status != "ok" or v.uncertain:
            typer.echo(f"  slot {v.slot_id} ({v.role}): {v.status}{' [uncertain]' if v.uncertain else ''} — "
                       f"{'; '.join(v.reasons[:2])}")
    for a in res.actions:
        typer.echo(f"  action: {a}")
    typer.echo(f"latency ms: {res.latency_ms}")
    typer.echo(f"wrote {json_path} and overlay.png")


@app.command()
def calibrate(split: str = typer.Option("val", help="Split used for calibration (never test)."),
              dataset: Path | None = typer.Option(None)) -> None:
    """Choose REVIEW thresholds on val that keep the escape rate under target; write policy.yaml."""
    _pending(7)


@app.command()
def evaluate(all_: bool = typer.Option(False, "--all", help="Run every experiment E1–E9 + ablations."),
             exp: str | None = typer.Option(None, help="Run a single experiment, e.g. E2."),
             quick: bool = QUICK, standard: bool = STANDARD, full: bool = FULL) -> None:
    """Run experiments and regenerate results/, reports/results.md, figures and paper tables."""
    _pending(8)


@app.command()
def audit() -> None:
    """Honesty audit: every number in README and paper must trace to a file in results/."""
    _pending(10)


# ---------------------------------------------------------------------------------------------
@data_app.command("validate")
def data_validate(dataset: Path = typer.Option(..., help="Dataset folder."),
                  hashes: bool = typer.Option(True, help="Recompute SHA-256 of every file.")) -> None:
    """Validate images, labels, metadata and splits; report problems without changing anything."""
    _init()
    import json

    from jewelinspect.data.validate import summarise, validate_dataset

    report = validate_dataset(dataset, check_hashes=hashes)
    checked, failed = summarise(report)
    typer.echo(f"{'check':40s} {'checked':>8s} {'failed':>7s}")
    for name, v in sorted(report.items()):
        typer.echo(f"{name:40s} {v['checked']:8d} {len(v['failed']):7d}")
        for msg in v["failed"][:3]:
            typer.echo(f"    - {msg}")
    pass_rate = 100.0 * (checked - failed) / max(checked, 1)
    typer.echo(f"TOTAL {checked} checks, {failed} failed ({pass_rate:.2f}% pass)")
    out = get_paths().reports / f"validation_{Path(dataset).name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"dataset": str(dataset), "checked": checked, "failed": failed, "report": report},
                              indent=1), encoding="utf-8")
    typer.echo(f"report: {out}")
    if failed:
        raise typer.Exit(code=1)


@data_app.command("registration")
def data_registration(dataset: Path = typer.Option(..., help="Dataset folder (synthetic, with true homographies)."),
                      split: str = typer.Option("val", help="Comma-separated splits to evaluate."),
                      workers: int = typer.Option(3, help="Worker processes."),
                      limit: int | None = typer.Option(None, help="Evaluate only the first N images.")) -> None:
    """Evaluate registration Strategy A vs B vs auto against the true homographies (per lighting/view)."""
    _init("registration_eval")
    import json

    from jewelinspect.eval.registration_eval import run, summarise
    from jewelinspect.viz.figures import registration_figure

    splits = [s.strip() for s in split.split(",")]
    df = run(dataset, splits, workers=workers, limit=limit)
    name = f"registration_eval_{Path(dataset).name}_{'+'.join(splits)}"
    res_dir = get_paths().results
    res_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(res_dir / f"{name}.csv", index=False)
    summary = {"data_source": "synthetic", "dataset": Path(dataset).name, "splits": splits, "n_images": len(df),
               "fail_threshold_frac_diameter": 0.25}
    for by in ("lighting", "view_bin", "design"):
        summary[f"by_{by}"] = summarise(df, by).to_dict(orient="records")
    summary["overall"] = summarise(df.assign(all="all"), "all").to_dict(orient="records")
    (res_dir / f"{name}.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    fig = registration_figure(df, get_paths().figures / "registration_eval.png", title_suffix=f"{Path(dataset).name} {split}")
    typer.echo(summarise(df.assign(all="all"), "all").to_string(index=False))
    typer.echo(f"wrote results/{name}.csv/.json and {fig}")


@data_app.command("clean")
def data_clean(dataset: Path = typer.Option(..., help="Dataset folder.")) -> None:
    """Run the 8 cleansing checks and write reports/cleaning_report.md with before/after counts."""
    _pending(4)


@data_app.command("features")
def data_features(dataset: Path = typer.Option(..., help="Dataset folder.")) -> None:
    """Build stone_features.csv (one row per expected slot per image)."""
    _pending(4)


# ---------------------------------------------------------------------------------------------
@train_app.command("detector")
def train_detector(quick: bool = QUICK, standard: bool = STANDARD, full: bool = FULL) -> None:
    """Train YOLO26n (and YOLO11n for comparison) on the synthetic training split."""
    resolve_mode(quick, standard, full)
    _pending(6)


@train_app.command("stone-clf")
def train_stone_clf(quick: bool = QUICK, standard: bool = STANDARD, full: bool = FULL) -> None:
    """Train the stage-2 stone-condition classifiers (classical + CNN + fusion)."""
    resolve_mode(quick, standard, full)
    _pending(6)


@train_app.command("anomaly")
def train_anomaly(quick: bool = QUICK, standard: bool = STANDARD, full: bool = FULL) -> None:
    """Fit PatchCore memory banks on defect-free training images."""
    resolve_mode(quick, standard, full)
    _pending(6)


# ---------------------------------------------------------------------------------------------
@demo_app.command("seed")
def demo_seed() -> None:
    """Create simulated-demo batches, review items and a reinspection pair in the GUI database."""
    _pending(9)


@demo_app.command("reset")
def demo_reset() -> None:
    """Remove every simulated-demo record from the GUI database."""
    _pending(9)


@tools_app.command("tray")
def tools_tray(out: Path | None = typer.Option(None, help="Output PDF path.")) -> None:
    """Generate the printable A4 ArUco capture tray (DICT_4X4_50, 4 markers, 50 mm scale bar)."""
    _init()
    from jewelinspect.data.tray import write_tray_pdf

    path = write_tray_pdf(out or get_paths().root / "tools" / "aruco_tray_A4.pdf")
    typer.echo(f"wrote {path} (and a PNG preview next to it). Print at 100% / actual size.")


@data_app.command("import")
def data_import(src: Path = typer.Option(..., help="Annotation file (LS JSON / COCO JSON) or YOLO label folder."),
                fmt: str = typer.Option(..., "--format", help="labelstudio | coco | yolo"),
                images: Path | None = typer.Option(None, help="Image folder (needed for YOLO to read sizes)."),
                out: Path | None = typer.Option(None, help="Output JSON (default data/real/annotations/imported.json).")) -> None:
    """Convert annotations from Label Studio / COCO / YOLO into the internal JSON format."""
    _init()
    import json

    import cv2

    from jewelinspect.data.importers import read_coco, read_labelstudio, read_yolo

    if fmt == "labelstudio":
        anns = read_labelstudio(src)
    elif fmt == "coco":
        anns = read_coco(src)
    elif fmt == "yolo":
        if images is None:
            raise typer.BadParameter("--images is required for YOLO (image sizes)")
        anns = []
        for img_path in sorted(Path(images).glob("*.jpg")):
            im = cv2.imread(str(img_path))
            anns.append(read_yolo(Path(src) / f"{img_path.stem}.txt", img_path.name, im.shape[1], im.shape[0]))
    else:
        raise typer.BadParameter("format must be labelstudio, coco or yolo")
    target = out or get_paths().real / "annotations" / "imported.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps([a.to_dict() for a in anns], indent=1), encoding="utf-8")
    typer.echo(f"imported {len(anns)} images, {sum(len(a.boxes) for a in anns)} boxes → {target}")


@data_app.command("prelabel")
def data_prelabel(design: str = typer.Option(..., help="Design id of the photographed piece."),
                  images: Path = typer.Option(..., help="Folder with P*_S*_L*_V*_R*.jpg photos."),
                  defect_log: Path | None = typer.Option(None, help="defect_log.csv (piece_id,state_id,slot_id,defect_type)."),
                  mode: str = typer.Option("spec", help="spec (design-aware) | model (detector boxes)"),
                  out: Path | None = typer.Option(None, help="Label Studio tasks JSON to import as predictions.")) -> None:
    """Draft annotations for Label Studio: projected spec slots (+ defect log) or detector boxes."""
    _init()
    import cv2

    from jewelinspect.data.capture import parse_capture_name
    from jewelinspect.data.importers import write_labelstudio
    from jewelinspect.data.prelabel import model_prelabel, read_defect_log, spec_prelabel, statuses_from_log
    from jewelinspect.designs.spec_io import load_spec
    from jewelinspect.inspect.factory import build_inspector

    spec = load_spec(design)
    log_rows = read_defect_log(defect_log) if defect_log else []
    det = build_inspector(design, stage2="none", anomaly="none").detector
    anns = []
    for img_path in sorted(Path(images).glob("*.jpg")):
        img = cv2.imread(str(img_path))
        if img is None:
            continue
        meta = parse_capture_name(img_path.name) or {}
        if mode == "spec":
            st = statuses_from_log(log_rows, f"P{meta.get('piece', '')}", f"S{meta.get('state', '')}")
            ann, info = spec_prelabel(img, spec, img_path.name, st, det)
        else:
            ann = model_prelabel(img, spec, img_path.name, det)
        anns.append(ann)
    target = out or get_paths().real / "annotations" / f"prelabel_{mode}_{design}.json"
    write_labelstudio(anns, target, as_predictions=True, model_version=f"{mode}:{det.name}")
    typer.echo(f"{len(anns)} images pre-labelled ({mode}) → {target}")


@nb_app.command("run")
def notebooks_run(only: str | None = typer.Option(None, help="Run only notebooks whose name contains this.")) -> None:
    """Execute notebooks 01–04 top-to-bottom in place."""
    _pending(4)


def main() -> None:  # pragma: no cover - thin wrapper
    app()


if __name__ == "__main__":  # pragma: no cover
    main()

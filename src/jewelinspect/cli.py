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
    import sys

    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252, which cannot print Δ or ×
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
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
              dataset: Path | None = typer.Option(None, help="Dataset folder (default data/synth/standard)."),
              workers: int = typer.Option(3, help="Worker processes."),
              limit: int | None = typer.Option(None, help="Only the first N images (quick check).")) -> None:
    """Choose REVIEW thresholds on val that keep the escape rate under target; write policy.yaml."""
    _init("calibrate")
    from jewelinspect.inspect.calibrate import calibrate as run_cal

    ds = dataset or get_paths().synth / "standard"
    s = run_cal(ds, split, workers=workers, limit=limit)
    c = s["chosen"]
    typer.echo(f"data source: {s['data_source']} | {s['dataset']}/{split} | {s['n_images']} images | "
               f"{len(s['grid'])} grid points | {s['seconds']:.0f} s")
    typer.echo(f"status: {s['status']}")
    typer.echo(f"chosen: {c['overrides']}")
    typer.echo(f"val: escape {c['escape_rate']:.1%} | review {c['review_rate']:.1%} | false reject "
               f"{c['false_reject_rate']:.1%} | accuracy on auto-decided {c['accuracy_auto']:.1%} | "
               f"cost/piece {c['cost_per_piece']:.3f}")
    typer.echo(f"wrote configs/policy.yaml (calibrated:) and results/calibration_{split}.json")


@app.command()
def batch(dataset: Path = typer.Option(None, help="Dataset folder (default data/synth/standard)."),
          split: str = typer.Option("test", help="Comma-separated splits."),
          variant: str = typer.Option("full", help="full | no_stage2 | sahi | no_registration | reg_A | reg_B | "
                                                   "no_glare | no_clahe | no_empty_class | classical_detector | agnostic"),
          workers: int = typer.Option(3, help="Worker processes."),
          limit: int | None = typer.Option(None, help="Only N images.")) -> None:
    """Batch-inspect a dataset split; writes results/runs/<ds>__<variant>__<split>.csv.gz."""
    _init(f"batch_{variant}")
    from jewelinspect.inspect.batch import run_variant

    ds = dataset or get_paths().synth / "standard"
    df = run_variant(ds, [x.strip() for x in split.split(",")], variant, workers=workers, limit=limit)
    typer.echo(f"data source: {', '.join(map(str, df['data_source'].unique()))} | {len(df)} images | variant {variant}")
    typer.echo(df["decision"].value_counts().to_string())
    if "wall_s" in df:
        typer.echo(f"median wall time per image: {df['wall_s'].median():.2f} s")


@app.command()
def evaluate(all_: bool = typer.Option(False, "--all", help="Run every experiment E1–E9 + ablations."),
             exp: str | None = typer.Option(None, help="Run a single experiment, e.g. E2."),
             quick: bool = QUICK, standard: bool = STANDARD, full: bool = FULL,
             workers: int = typer.Option(3, help="Worker processes for batch inspection."),
             fresh: bool = typer.Option(False, help="Re-run batch inspections even if run files exist.")) -> None:
    """Run experiments and regenerate results/, reports/results.md, figures and paper tables."""
    mode = resolve_mode(quick, standard, full, default="standard")
    _init(f"evaluate_{mode}")
    from jewelinspect.eval.experiments import evaluate_all

    if not all_ and not exp:
        raise typer.BadParameter("use --all or --exp E1..E9|ABL")
    only = None if all_ else [e.strip().upper() for e in exp.split(",")]
    out = evaluate_all(mode, only=only, workers=workers, reuse=not fresh)
    for k, v in out.items():
        status = v.get("status") or v.get("error") or "ok"
        typer.echo(f"{k:28s} {status}")
    hy = out.get("hypotheses", {})
    for k, v in hy.items():
        typer.echo(f"{k}: {v['outcome']}")
    typer.echo("wrote results/*.json, reports/results.md, reports/error_analysis.md, paper/tables/*.tex "
               "(quick mode: results/quick_eval/)")


@app.command()
def serve(port: int = typer.Option(8000, help="Port on this computer."),
          browser: bool = typer.Option(True, help="Open the app in the browser.")) -> None:
    """Start the web app and its API on this computer only (http://127.0.0.1:<port>)."""
    _init("serve")
    import threading

    _ensure_designs()
    from jewelinspect.api.app import engine

    threading.Thread(target=engine.warm_up, daemon=True).start()  # the page is usable while the models load
    _serve(port, "/" if browser else None)


def _serve(port: int, page: str | None) -> None:
    """Serve the app on this computer only, and open ``page`` in the browser."""
    import threading
    import webbrowser

    import uvicorn

    if page is not None:
        threading.Timer(2.0, webbrowser.open, [f"http://127.0.0.1:{port}{page}"]).start()
    uvicorn.run("jewelinspect.api.app:app", host="127.0.0.1", port=port, log_level="warning")


@app.command()
def audit() -> None:
    """Honesty audit: every number in README and paper must trace to a file in results/."""
    _init("audit")
    import json

    from jewelinspect.eval.audit import audit as run_audit

    rep = run_audit(get_paths().root)
    for f, v in rep["files"].items():
        typer.echo(f"{f:45s} traced to results: {v['results']:4d} | to configs: {v['config']:3d} | untraced: {len(v['untraced'])}")
    for u in rep["untraced"][:40]:
        typer.echo(f"  UNTRACED {u}")
    out = get_paths().results / "audit.json"
    out.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    typer.echo(f"{rep['n_checked']} result-like numbers checked: {rep['n_results']} traced to results/, "
               f"{rep['n_config']} to configs/, {len(rep['untraced'])} untraced → {'PASS' if rep['passed'] else 'FAIL'}")
    if not rep["passed"]:
        raise typer.Exit(code=1)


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
def data_clean(dataset: list[Path] = typer.Option(..., help="Dataset folder(s); repeat the option for several."),
               workers: int = typer.Option(3, help="Worker processes."),
               selftest: bool = typer.Option(True, help="Also run the fault-injection self-test.")) -> None:
    """Run the 8 cleansing checks and write reports/cleaning_report.md with before/after counts."""
    _init("data_clean")
    from jewelinspect.data.clean import clean_dataset, fault_injection_selftest, write_cleaning_report

    results = []
    for ds in dataset:
        res = clean_dataset(ds, workers=workers)
        if selftest and not results:
            res.selftest = fault_injection_selftest(ds, get_paths().processed / "_selftest")
            typer.echo(f"fault-injection self-test: {res.selftest['n_caught']}/{res.selftest['n_injected']} caught, "
                       f"false drops {len(res.selftest['false_drops'])}")
        results.append(res)
        typer.echo(f"{Path(ds).name}: {res.n_before} images -> {res.n_after} kept")
        for st in res.steps:
            typer.echo(f"  {st['check']:42s} before {st['before']:5d} flagged {st['flagged']:5d} "
                       f"dropped {st['dropped']:4d} after {st['after']:5d}")
    path = write_cleaning_report(results, get_paths().reports / "cleaning_report.md")
    typer.echo(f"wrote {path}")


@data_app.command("features")
def data_features(dataset: Path = typer.Option(..., help="Dataset folder."),
                  split: str | None = typer.Option(None, help="Comma-separated splits (default: all)."),
                  detector: str = typer.Option("auto", help="auto | yolo | classical"),
                  workers: int = typer.Option(3, help="Worker processes."),
                  limit: int | None = typer.Option(None, help="Only the first N images.")) -> None:
    """Build stone_features.csv (one row per expected slot per image, plus unassigned detections)."""
    _init("data_features")
    import json

    from jewelinspect.features.build import build_features

    splits = [s.strip() for s in split.split(",")] if split else None
    out = build_features(dataset, splits=splits, detector=detector, workers=workers, limit=limit)
    typer.echo(f"wrote {out}")
    summ = get_paths().results / f"features_{Path(dataset).name}.json"
    typer.echo(json.dumps(json.loads(summ.read_text(encoding="utf-8")), indent=1))


# ---------------------------------------------------------------------------------------------
@train_app.command("detector")
def train_detector(quick: bool = QUICK, standard: bool = STANDARD, full: bool = FULL,
                   model: str = typer.Option("all", help="yolo26n | yolo11n | all (the models in configs/train_detector.yaml)."),
                   demo: bool = typer.Option(True, help="Copy the primary model's weights to models/demo/.")) -> None:
    """Train YOLO26n (and YOLO11n for comparison) on the synthetic training split."""
    mode = resolve_mode(quick, standard, full)
    _init(f"train_detector_{mode}")
    from jewelinspect.models.detector import register_detector, train_yolo

    cfg = load_config("train_detector", mode)
    models = cfg["models"] if model == "all" else [model]
    for m in models:
        s = train_yolo(m, mode)
        vm = s["final_val_metrics"]
        typer.echo(f"{m} {mode}: {s['epochs']} epochs, imgsz {s['imgsz']}, {s['train_seconds']:.0f} s | val "
                   f"mAP50 {vm.get('metrics/mAP50(B)', float('nan')):.3f} mAP50-95 {vm.get('metrics/mAP50-95(B)', float('nan')):.3f}"
                   f" | weights {s['weights']}")
        if m == cfg["primary"]:
            register_detector(s, demo=demo)
            typer.echo(f"registered {m} as the default detector{' (+ demo copy)' if demo else ''}")


@train_app.command("stone-clf")
def train_stone_clf(quick: bool = QUICK, standard: bool = STANDARD, full: bool = FULL) -> None:
    """Train the stage-2 stone-condition classifiers (classical + CNN + fusion)."""
    mode = resolve_mode(quick, standard, full)
    _init(f"train_stage2_{mode}")
    from jewelinspect.models.stage2 import train_stage2

    s = train_stage2(mode)
    typer.echo(f"data source: {s['data_source']} | dataset {s['dataset']} | train rows {s['n_train_rows']} "
               f"(excluded for bad registration: {s['n_train_excluded_bad_registration']}) | val rows {s['n_val_rows']}")
    typer.echo(f"{'model':16s} {'CV macro-F1':>14s} {'val macro-F1':>13s} {'fit s':>8s} {'ms/slot':>8s}")
    for k, v in s["classical"].items():
        typer.echo(f"{k:16s} {v['cv_macro_f1_mean']:8.3f}±{v['cv_macro_f1_std']:.3f} {v['val']['macro_f1']:13.3f} "
                   f"{v['fit_seconds']:8.1f} {v['predict_ms_per_slot']:8.4f}")
    if "val" in s.get("cnn", {}):
        c = s["cnn"]
        typer.echo(f"{'cnn_mobilenetv3s':16s} {'-':>14s} {c['val']['macro_f1']:13.3f} {c['fit_seconds']:8.1f} "
                   f"{c['predict_ms_per_slot']:8.4f}  (best epoch {c['best_epoch']}, T={c['temperature']:.2f})")
    if "fusion" in s:
        typer.echo(f"{'fusion':16s} {'-':>14s} {s['fusion']['val']['macro_f1']:13.3f}  "
                   f"(weight on {s['best_classical']}: {s['fusion']['weight_classical']:.1f})")
    typer.echo("top permutation importances: " + ", ".join(
        f"{r['feature']} {r['importance_mean']:.3f}" for r in s["permutation_importance"][:6]))


@train_app.command("anomaly")
def train_anomaly(quick: bool = QUICK, standard: bool = STANDARD, full: bool = FULL) -> None:
    """Fit PatchCore memory banks on defect-free training images (+ calibrate the SSIM baseline)."""
    mode = resolve_mode(quick, standard, full)
    _init(f"train_anomaly_{mode}")
    from jewelinspect.models.patchcore import fit_patchcore

    s = fit_patchcore(mode)
    typer.echo(f"data source: {s['data_source']} | backbone {s['backbone']} | input {s['input_size']} px | "
               f"{s['train_seconds']:.0f} s")
    for d, v in s["per_design"].items():
        typer.echo(f"  {d:9s} good train {v['n_train_good']:3d} | bank {v['bank_size']:6d} of {v['n_patches']:7d} patches"
                   f" | thr image {v['thr_image']:.3f} pixel {v['thr_pixel']:.3f}")
    if "shared" in s:
        typer.echo(f"  shared    bank {s['shared']['bank_size']} (coreset of {s['shared']['from_union']} per-design patches)")
    typer.echo(f"  SSIM baseline thresholds: image {s['ssim']['thr_image']:.3f} pixel {s['ssim']['thr_pixel']:.3f}")


# ---------------------------------------------------------------------------------------------
def _ensure_designs() -> None:
    """A fresh clone has no designs; drawing them takes a few seconds and needs no network."""
    from jewelinspect.designs.spec_io import list_design_ids

    if not list_design_ids():
        from jewelinspect.synth.generator import build_designs

        typer.echo("creating the design library …")
        build_designs(load_config("synth", "quick"))


@demo_app.command("start")
def demo_start(port: int = typer.Option(8000, help="Port on this computer; the next free one is used if it is taken."),
               check: bool = typer.Option(False, "--check", help="Only run the checks, do not start the app."),
               browser: bool = typer.Option(True, help="Open the guided demo in the browser.")) -> None:
    """Check everything the talk needs, then open the guided demo."""
    _init("demo_start")
    _ensure_designs()
    from jewelinspect.preflight import free_port, run_checks

    typer.echo("Checking the demo. This takes about a minute, or a few minutes the first time.\n")
    failed = 0
    for c in run_checks(progress=lambda text: typer.echo(f"         {text}")):
        failed += not c.ok
        mark = typer.style("  OK   ", fg="green", bold=True) if c.ok else typer.style(" FAIL  ", fg="red", bold=True)
        typer.echo(f"{mark}  {c.name}: {c.detail}")
    typer.echo(typer.style("\nReady for the demo." if not failed else f"\n{failed} check(s) failed. Read the lines marked FAIL.",
                           fg="red" if failed else "green", bold=True))
    if check:
        raise typer.Exit(code=1 if failed else 0)
    chosen = free_port(port)
    if chosen != port:
        typer.echo(f"Port {port} is already used by another program, so this one uses {chosen}.")
    typer.echo(f"Guided demo:     http://127.0.0.1:{chosen}/demo\nPresenter notes: http://127.0.0.1:{chosen}/presenter\n"
               "Keep this window open. Press Ctrl+C here to stop the app after the talk.")
    _serve(chosen, "/demo" if browser else None)


@demo_app.command("record")
def demo_record(port: int = typer.Option(8010, help="Port for the recording."),
                out: Path | None = typer.Option(None, help="Output file (default: docs/demo/guided_demo.webm).")) -> None:
    """Play the guided demo in a hidden browser and save it as a film, the backup for the talk."""
    _init("demo_record")
    _ensure_designs()
    from jewelinspect.demo_record import record
    from jewelinspect.preflight import free_port

    path = record(free_port(port), out or get_paths().docs / "demo" / "guided_demo.webm", typer.echo)
    typer.echo(f"saved {path} ({path.stat().st_size / 1e6:.1f} MB)")


@demo_app.command("seed")
def demo_seed(batches: int = typer.Option(10, help="Number of simulated-demo batches (previous 14 days)."),
              pieces: int = typer.Option(6, help="Pieces per batch.")) -> None:
    """Create simulated-demo batches, review items and a reinspection pair in the GUI database."""
    _init("demo_seed")
    _ensure_designs()
    import time

    from jewelinspect.store.demo import reset_demo, seed_demo

    t0 = time.time()
    removed = reset_demo()  # idempotent: re-seeding replaces the previous demo data
    if any(removed.values()):
        typer.echo(f"removed previous simulated-demo rows: {removed}")
    c = seed_demo(batches, pieces, progress=lambda f, msg: typer.echo(f"  {f:4.0%} {msg}"))
    typer.echo(f"seeded (data source: simulated-demo): {c} in {time.time() - t0:.0f} s")
    typer.echo("start the GUI with: streamlit run app/Home.py")


@demo_app.command("cases")
def demo_cases() -> None:
    """Render the committed sample gallery (data/demo_cases)."""
    _init()
    from jewelinspect.synth.demo_cases import cases_dir, write_cases

    typer.echo(f"{len(write_cases())} sample cases written to {cases_dir()}")


@demo_app.command("export")
def demo_export() -> None:
    """Copy the registered models into models/demo/ (committed, ≤ 50 MB) for the offline demo."""
    _init()
    from jewelinspect.models.export import export_demo

    typer.echo(export_demo())


@demo_app.command("reset")
def demo_reset() -> None:
    """Remove every simulated-demo record from the GUI database."""
    _init()
    from jewelinspect.store.demo import reset_demo

    typer.echo(f"removed simulated-demo rows: {reset_demo()}")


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
    """Rebuild notebooks 01–05 and execute 01–04 top-to-bottom in place (05 runs on Colab)."""
    _init("notebooks_run")
    from jewelinspect.notebooks import run

    for r in run([only] if only else None):
        typer.echo(f"{r['notebook']:40s} {r['status']:28s} {r['seconds']:8.1f} s")


def main() -> None:  # pragma: no cover - thin wrapper
    app()


if __name__ == "__main__":  # pragma: no cover
    main()

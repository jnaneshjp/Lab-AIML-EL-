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
          workers: int = typer.Option(1, help="Worker processes (1 = deterministic single process).")) -> None:
    """Generate the JewelSynth synthetic dataset (images, labels, masks, meta, manifest, datacard)."""
    _pending(1)


@app.command()
def inspect(design: str = typer.Option(..., help="Design id, e.g. HALO-01."),
            image: Path = typer.Option(..., exists=False, help="Image to inspect."),
            out: Path | None = typer.Option(None, help="Output folder for JSON + overlay."),
            data_source: str = typer.Option("synthetic", help="synthetic | real | simulated-demo")) -> None:
    """Inspect one image against a stored design spec; writes InspectionResult JSON and an overlay."""
    _pending(2)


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
def data_validate(dataset: Path = typer.Option(..., help="Dataset folder.")) -> None:
    """Validate images, labels, metadata and splits; report problems without changing anything."""
    _pending(4)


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
    _pending(3)


@nb_app.command("run")
def notebooks_run(only: str | None = typer.Option(None, help="Run only notebooks whose name contains this.")) -> None:
    """Execute notebooks 01–04 top-to-bottom in place."""
    _pending(4)


def main() -> None:  # pragma: no cover - thin wrapper
    app()


if __name__ == "__main__":  # pragma: no cover
    main()

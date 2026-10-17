"""Static matplotlib figures for reports, notebooks and the paper.

Every figure title carries its data source (synthetic / real / simulated-demo), as the rules require.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

STRATEGY_COLOURS = {"A": "#4C72B0", "B": "#DD8452", "auto": "#55A868"}


def registration_figure(df: pd.DataFrame, path: Path, title_suffix: str = "", source: str = "synthetic") -> Path:
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.2))
    for ax, by in zip(axes, ("lighting", "view_bin", "design")):
        keys = sorted(df[by].unique())
        x = np.arange(len(keys))
        for i, s in enumerate(("A", "B", "auto")):
            rates = [df.loc[df[by] == k, f"{s}_fail"].mean() for k in keys]
            ax.bar(x + (i - 1) * 0.27, rates, 0.27, label=f"Strategy {s}", color=STRATEGY_COLOURS[s])
        ax.set_xticks(x)
        ax.set_xticklabels(keys, rotation=45 if by == "design" else 0, ha="right" if by == "design" else "center")
        ax.set_ylim(0, 1)
        ax.set_ylabel("failure rate (error > 0.25 × diameter)")
        ax.set_title(f"by {by}")
        ax.grid(axis="y", alpha=0.3)
    axes[0].legend()
    fig.suptitle(f"Registration failure rate — data: {source} ({title_suffix}, n={len(df)} images)")
    fig.tight_layout()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path

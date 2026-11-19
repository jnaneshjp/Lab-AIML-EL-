"""Statistical process control for the production-line simulator (always labelled SIMULATION).

- p-chart: the share of defective pieces per subgroup of ``n`` pieces, with centre line p̄ from a baseline
  period and 3σ limits p̄ ± 3·sqrt(p̄(1−p̄)/n). A point above the upper limit means the process changed.
- Per-slot drift monitor: for each slot, compare its defect count in the last ``window`` pieces with its
  baseline rate using a one-sided binomial test. The alert *names* the slot — the useful part for a
  workshop ("the setter for slot H07 is drifting").
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import numpy as np


@dataclass
class PChart:
    subgroup: int = 5
    baseline_pieces: int = 15
    history: list[int] = field(default_factory=list)  # 1 = defective piece

    def add(self, defective: bool) -> None:
        self.history.append(int(defective))

    @property
    def p_bar(self) -> float | None:
        if len(self.history) < self.baseline_pieces:
            return None
        return float(np.mean(self.history[: self.baseline_pieces]))

    def limits(self) -> tuple[float, float, float] | None:
        p = self.p_bar
        if p is None:
            return None
        # floor p̄ so that a perfect baseline still gives a non-zero sigma (otherwise any defect "alarms")
        pp = max(p, 0.5 / self.baseline_pieces)
        s = np.sqrt(pp * (1 - pp) / self.subgroup)
        return p, max(0.0, p - 3 * s), min(1.0, p + 3 * s)

    def points(self) -> list[dict]:
        out = []
        lim = self.limits()
        for i in range(0, len(self.history) // self.subgroup):
            g = self.history[i * self.subgroup:(i + 1) * self.subgroup]
            p = float(np.mean(g))
            out.append({"subgroup": i + 1, "end_piece": (i + 1) * self.subgroup, "p": p,
                        "out_of_control": bool(lim is not None and (i + 1) * self.subgroup > self.baseline_pieces
                                               and p > lim[2])})
        return out


@dataclass
class SlotDriftMonitor:
    window: int = 15
    baseline_pieces: int = 15
    alpha: float = 0.01
    min_count: int = 3
    counts: dict[str, list[int]] = field(default_factory=dict)
    recent: deque = field(default_factory=lambda: deque())

    def add(self, slot_bad: dict[str, bool]) -> None:
        for s, b in slot_bad.items():
            self.counts.setdefault(s, []).append(int(b))

    def check(self) -> list[dict]:
        """Slots whose recent defect count is improbably high given their baseline rate."""
        from scipy.stats import binom

        alerts = []
        for s, h in self.counts.items():
            if len(h) <= self.baseline_pieces:
                continue
            base = h[: self.baseline_pieces]
            rec = h[-self.window:]
            # Laplace-smoothed baseline rate: a slot never defective in the baseline is not "impossible"
            p0 = (sum(base) + 0.5) / (len(base) + 1.0)
            k = sum(rec)
            pval = float(binom.sf(k - 1, len(rec), p0))
            if k >= self.min_count and pval < self.alpha:
                alerts.append({"slot_id": s, "recent_defects": int(k), "window": len(rec), "baseline_rate": p0,
                               "p_value": pval})
        return sorted(alerts, key=lambda a: a["p_value"])

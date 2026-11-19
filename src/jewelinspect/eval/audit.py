"""Honesty audit (``python -m jewelinspect audit``): every reported number must be traceable.

What is checked: README.md, paper/*.tex (text and generated tables), reports/results.md and docs/MODEL_CARD_*.md.
Which numbers: *result-like* tokens — decimals (``0.486``) and percentages (``7.3%``). Plain integers (years,
counts of designs, section numbers, citation numbers) are not results and are skipped.

A number is *traced* when the same value (allowing the rounding shown) appears in a file in ``results/``
(JSON/CSV, including percentages stored as fractions). Parameters may instead trace to ``configs/*.yaml``
(they are settings, not results) — reported separately. Anything else is listed as UNTRACED and the audit fails.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

NUM = re.compile(r"(?<![\w.])(\d+\.\d+|\d+)(\s*\\?%)?")
SKIP_BLOCKS = [re.compile(r"```.*?```", re.S), re.compile(r"\\cite\{[^}]*\}"), re.compile(r"\[\d+(?:[,–-]\s*\d+)*\]"),
               re.compile(r"https?://\S+"), re.compile(r"`[^`]*`"), re.compile(r"\\(?:label|ref|includegraphics|input)\{[^}]*\}"),
               re.compile(r"arXiv:\d+\.\d+"), re.compile(r"\b(?:19|20)\d\d\b"), re.compile(r"\b[A-Z]{1,6}-?\d+(?:\.\d+)?\b"),
               # software versions are not results: "Python 3.12", "py -3.12", "4.14.0.94", "v8.4.0", "OpenCV 4.x"
               re.compile(r"(?i)(?:python|py\s*-|opencv|torch|version|v)\s*\d+(?:\.\d+)+"),
               re.compile(r"\d+\.\d+\.\d+(?:\.\d+)?"), re.compile(r"\d+\.x\b")]


def _values_from_obj(o, out: set[float]) -> None:
    if isinstance(o, bool):
        return
    if isinstance(o, (int, float)):
        out.add(float(o))
    elif isinstance(o, dict):
        for v in o.values():
            _values_from_obj(v, out)
    elif isinstance(o, (list, tuple)):
        for v in o:
            _values_from_obj(v, out)
    elif isinstance(o, str):
        for m in re.findall(r"-?\d+\.\d+|-?\d+", o):
            try:
                out.add(float(m))
            except ValueError:
                pass


def collect_values(folder: Path, patterns=("*.json", "*.csv", "*.yaml")) -> set[float]:
    vals: set[float] = set()
    for pat in patterns:
        for p in folder.rglob(pat):
            if p.stat().st_size > 30_000_000:
                continue
            try:
                txt = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if p.suffix == ".json":
                try:
                    _values_from_obj(json.loads(txt), vals)
                    continue
                except ValueError:
                    pass
            _values_from_obj(txt, vals)
    return vals


def _matches(token: str, is_pct: bool, vals: set[float]) -> bool:
    x = float(token)
    nd = len(token.split(".")[1]) if "." in token else 0
    tol = 0.5 * 10 ** (-nd) + 1e-9
    cands = [x / 100.0] if is_pct else [x]
    if is_pct:
        tol = tol / 100.0
    for c in cands:
        for v in vals:
            if abs(v - c) <= tol:
                return True
    return False


def audit(root: Path) -> dict:
    root = Path(root)
    res_vals = collect_values(root / "results")
    cfg_vals = collect_values(root / "configs", ("*.yaml",))
    files = [root / "README.md", root / "reports" / "results.md"] + sorted((root / "paper").glob("**/*.tex")) + \
        sorted((root / "docs").glob("MODEL_CARD_*.md"))
    report = {"files": {}, "n_checked": 0, "n_results": 0, "n_config": 0, "untraced": []}
    for f in files:
        if not f.exists():
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        for rx in SKIP_BLOCKS:
            text = rx.sub(" ", text)
        found = {"results": 0, "config": 0, "untraced": []}
        for m in NUM.finditer(text):
            tok, pct = m.group(1), bool(m.group(2))
            if "." not in tok and not pct:
                continue  # plain integers are not results
            report["n_checked"] += 1
            if _matches(tok, pct, res_vals):
                found["results"] += 1
                report["n_results"] += 1
            elif _matches(tok, pct, cfg_vals):
                found["config"] += 1
                report["n_config"] += 1
            else:
                ctx = text[max(0, m.start() - 40):m.end() + 20].replace("\n", " ")
                found["untraced"].append(f"{tok}{'%' if pct else ''} … {ctx.strip()}")
        report["files"][str(f.relative_to(root))] = found
        report["untraced"] += [f"{f.relative_to(root)}: {u}" for u in found["untraced"]]
    report["passed"] = not report["untraced"]
    return report

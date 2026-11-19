"""PDF reports with ReportLab (spec §10): one per inspected piece, one per batch.

Every report prints its data source in the header (synthetic / real / simulated-demo), the model versions
and the config hash, so a printed sheet can always be traced back to the exact settings that produced it.
"""

from __future__ import annotations

import io
from pathlib import Path

import cv2
import numpy as np

from jewelinspect.schemas import InspectionResult


def _rl_image(img_bgr: np.ndarray, width_cm: float):
    from reportlab.lib.units import cm
    from reportlab.platypus import Image

    ok, buf = cv2.imencode(".jpg", img_bgr, [cv2.IMWRITE_JPEG_QUALITY, 88])
    h, w = img_bgr.shape[:2]
    return Image(io.BytesIO(buf.tobytes()), width=width_cm * cm, height=width_cm * cm * h / w)


def _styles():
    from reportlab.lib.styles import getSampleStyleSheet

    ss = getSampleStyleSheet()
    return ss["Title"], ss["Heading2"], ss["BodyText"], ss["Normal"]


def _table(rows: list[list[str]], col_widths=None, header: bool = True):
    from reportlab.lib import colors
    from reportlab.platypus import Table, TableStyle

    t = Table(rows, colWidths=col_widths, repeatRows=1 if header else 0)
    style = [("FONTSIZE", (0, 0), (-1, -1), 7.5), ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
             ("VALIGN", (0, 0), (-1, -1), "TOP")]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8E8F0")))
    t.setStyle(TableStyle(style))
    return t


DECISION_HEX = {"PASS": "#3CA03C", "REVIEW": "#FFB000", "REWORK": "#1E6EC8", "REJECT": "#D22828"}


def piece_report(res: InspectionResult, out: Path, image: np.ndarray | None = None, overlay: np.ndarray | None = None,
                 heatmap: np.ndarray | None = None, reviewer: dict | None = None) -> Path:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    from reportlab.platypus import Table as RLTable

    title, h2, body, small = _styles()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=1.4 * cm, rightMargin=1.4 * cm, topMargin=1.2 * cm,
                            bottomMargin=1.2 * cm, title=f"JewelInspect {res.inspection_id}")
    col = DECISION_HEX.get(res.decision, "#555555")
    el = [Paragraph("JewelInspect — piece inspection report", title),
          Paragraph(f"<b>Data source: {res.data_source}</b> &nbsp;|&nbsp; inspection {res.inspection_id} &nbsp;|&nbsp; "
                    f"{res.timestamp}", small),
          Paragraph(f"Design <b>{res.design_id}</b> v{res.design_version} &nbsp;|&nbsp; piece {res.piece_id or '—'} "
                    f"&nbsp;|&nbsp; batch {res.batch_id or '—'}"
                    + (f" &nbsp;|&nbsp; reinspection of {res.parent_inspection_id}" if res.parent_inspection_id else ""), small),
          Spacer(1, 6),
          Paragraph(f"<font color='{col}' size='16'><b>{res.decision}</b></font> &nbsp; quality score "
                    f"<b>{res.quality_score:.0f}</b>/100 &nbsp; stones {res.found_count}/{res.expected_count}", body),
          Spacer(1, 6)]
    imgs = [x for x in (image, overlay, heatmap) if x is not None]
    if imgs:
        w = 17.5 / len(imgs) - 0.3
        el.append(RLTable([[_rl_image(x, w) for x in imgs]]))
        el.append(Paragraph(" · ".join(n for n, x in (("original", image), ("overlay", overlay), ("anomaly heatmap", heatmap))
                                       if x is not None), small))
    el += [Paragraph("Why this decision", h2)] + [Paragraph(f"• {r}", small) for r in res.decision_reasons[:10]]
    if res.actions:
        el += [Paragraph("Corrective actions", h2)] + [Paragraph(f"• {a}", small) for a in res.actions[:10]]
    bad = [v for v in res.slots if v.status != "ok" or v.uncertain]
    el.append(Paragraph(f"Slot summary ({sum(v.status == 'ok' for v in res.slots)} ok of {len(res.slots)})", h2))
    if bad:
        rows = [["slot", "role", "status", "uncertain", "offset/d", "size ratio", "evidence"]]
        for v in bad[:30]:
            rows.append([v.slot_id, v.role, v.status, "yes" if v.uncertain else "", f"{v.offset_norm:.2f}" if v.offset_norm is not None else "",
                         f"{v.diam_ratio:.2f}" if v.diam_ratio is not None else "", Paragraph("; ".join(v.reasons[:2])[:160], small)])
        el.append(_table(rows, [1.2 * cm, 1.4 * cm, 2 * cm, 1.5 * cm, 1.5 * cm, 1.6 * cm, 8.3 * cm]))
    else:
        el.append(Paragraph("All slots ok, no uncertainty.", small))
    el.append(Paragraph("Defects", h2))
    if res.defects:
        rows = [["id", "type", "slot / zone", "level", "severity", "uncertain", "source"]]
        rows += [[d.defect_id, d.type, d.slot_id or d.zone_id or "", d.level, f"{d.severity:.2f}", "yes" if d.uncertain else "",
                  d.source_module] for d in res.defects[:40]]
        el.append(_table(rows))
    else:
        el.append(Paragraph("None.", small))
    notes = res.uncertainty.triggers + res.uncertainty.notes
    if notes:
        el += [Paragraph("Uncertainty", h2)] + [Paragraph(f"• {n}", small) for n in notes[:10]]
    el.append(Paragraph("Reviewer", h2))
    rv = reviewer or {}
    el.append(_table([["reviewer", "final decision", "note", "date / signature"],
                      [rv.get("reviewer", ""), rv.get("final_decision", ""), rv.get("note", ""), rv.get("timestamp", "")]],
                     [4 * cm, 3 * cm, 7 * cm, 3.5 * cm]))
    el += [Spacer(1, 6), Paragraph(f"Model versions: {res.model_versions} &nbsp;|&nbsp; config hash {res.config_hash} "
                                   f"&nbsp;|&nbsp; latency {res.latency_ms.get('total', 0):.0f} ms", small),
           Paragraph("A still image cannot prove a stone is loose; 'tilted' is a visible proxy only.", small)]
    doc.build(el)
    return out


def _bar_png(labels: list[str], values: list[float], title: str, cumulative: bool = False) -> np.ndarray:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6, 2.6))
    ax.bar(labels, values, color="#4C72B0")
    if cumulative and sum(values):
        c = np.cumsum(values) / sum(values)
        ax2 = ax.twinx()
        ax2.plot(labels, c, color="#D22828", marker="o")
        ax2.set_ylim(0, 1.05)
    ax.set_title(title, fontsize=9)
    ax.tick_params(axis="x", rotation=30, labelsize=7)
    fig.tight_layout()
    fig.canvas.draw()
    img = np.asarray(fig.canvas.buffer_rgba())[:, :, :3][:, :, ::-1].copy()
    plt.close(fig)
    return img


def batch_report(batch_id: str, out: Path, db: Path | None = None) -> Path:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    from jewelinspect.store.db import inspections, query, slot_defect_rates

    title, h2, body, small = _styles()
    df = inspections(db, batch=batch_id)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=1.4 * cm, rightMargin=1.4 * cm, topMargin=1.2 * cm,
                            bottomMargin=1.2 * cm, title=f"JewelInspect batch {batch_id}")
    sources = ", ".join(sorted(df["data_source"].unique())) if len(df) else "—"
    el = [Paragraph("JewelInspect — batch report", title),
          Paragraph(f"<b>Data source: {sources}</b> &nbsp;|&nbsp; batch {batch_id} &nbsp;|&nbsp; {len(df)} inspections", small),
          Spacer(1, 6)]
    if df.empty:
        el.append(Paragraph("No inspections in this batch.", body))
        doc.build(el)
        return out
    first = df[df["parent_inspection_id"].isna()]
    mix = df["decision"].value_counts()
    el.append(_table([["inspections", "first-pass yield", "review rate", "PASS", "REVIEW", "REWORK", "REJECT"],
                      [str(len(df)), f"{(first['decision'] == 'PASS').mean():.1%}", f"{(df['decision'] == 'REVIEW').mean():.1%}",
                       *[str(int(mix.get(k, 0))) for k in ("PASS", "REVIEW", "REWORK", "REJECT")]]]))
    d = query("SELECT d.type FROM defects d JOIN inspections i USING(inspection_id) WHERE i.batch_id=? AND d.uncertain=0",
              (batch_id,), db)
    if len(d):
        vc = d["type"].value_counts()
        el += [Paragraph("Defect Pareto", h2), _rl_image(_bar_png(list(vc.index), list(vc.values), "defects (cumulative share in red)", True), 15)]
    for design in df["design_id"].unique()[:3]:
        r = slot_defect_rates(design, db, batch_id)
        if len(r):
            el += [Paragraph(f"Per-slot defect rate — {design}", h2),
                   _rl_image(_bar_png(list(r["slot_id"]), list(r["defect_rate"]), f"{design}: share of inspections with a defective slot"), 15)]
    bad = df[df["decision"] != "PASS"]
    el.append(Paragraph(f"Non-PASS pieces ({len(bad)})", h2))
    rows = [["inspection", "time", "design", "piece", "decision", "quality"]]
    rows += [[r.inspection_id, r.timestamp[:16], r.design_id, r.piece_id or "", r.decision, f"{r.quality_score:.0f}"]
             for r in bad.head(60).itertuples()]
    el.append(_table(rows))
    doc.build(el)
    return out

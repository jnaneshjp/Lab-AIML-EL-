"""SQLite inspection store (spec §10): designs, batches, pieces, inspections, slot_results, defects, reviews.

Why SQLite: a single file, no server, works offline, ships with Python. Images and overlays are files under
``data/app_store/`` referenced by *relative* paths, so the folder can be moved or zipped as a whole.
Every row carries ``data_source`` (synthetic | real | simulated-demo) so the GUI can label every number.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from jewelinspect.config import get_paths
from jewelinspect.schemas import DesignSpec, InspectionResult, ReviewRecord

SCHEMA = """
CREATE TABLE IF NOT EXISTS designs (
  design_id TEXT, version INTEGER, name TEXT, source TEXT, spec_json TEXT, created_at TEXT, data_source TEXT,
  PRIMARY KEY (design_id, version));
CREATE TABLE IF NOT EXISTS batches (
  batch_id TEXT PRIMARY KEY, name TEXT, design_id TEXT, created_at TEXT, data_source TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS pieces (
  piece_id TEXT PRIMARY KEY, design_id TEXT, created_at TEXT, data_source TEXT);
CREATE TABLE IF NOT EXISTS inspections (
  inspection_id TEXT PRIMARY KEY, timestamp TEXT, design_id TEXT, design_version INTEGER, piece_id TEXT,
  batch_id TEXT, parent_inspection_id TEXT, data_source TEXT, decision TEXT, quality_score REAL,
  expected_count INTEGER, found_count INTEGER, config_hash TEXT, model_versions TEXT, latency TEXT,
  image_path TEXT, overlay_path TEXT, heatmap_path TEXT, result_json TEXT);
CREATE TABLE IF NOT EXISTS slot_results (
  inspection_id TEXT, slot_id TEXT, role TEXT, status TEXT, uncertain INTEGER, offset_norm REAL,
  diam_ratio REAL, delta_e REAL, data_source TEXT);
CREATE TABLE IF NOT EXISTS defects (
  inspection_id TEXT, defect_id TEXT, type TEXT, slot_id TEXT, zone_id TEXT, role TEXT, level TEXT,
  severity REAL, uncertain INTEGER, confidence REAL, data_source TEXT);
CREATE TABLE IF NOT EXISTS reviews (
  review_id TEXT PRIMARY KEY, inspection_id TEXT, reviewer TEXT, original_decision TEXT, final_decision TEXT,
  note TEXT, timestamp TEXT, data_source TEXT);
CREATE TABLE IF NOT EXISTS review_requests (
  inspection_id TEXT PRIMARY KEY, requested_at TEXT, reason TEXT, data_source TEXT);
CREATE INDEX IF NOT EXISTS ix_insp_time ON inspections(timestamp);
CREATE INDEX IF NOT EXISTS ix_insp_batch ON inspections(batch_id);
CREATE INDEX IF NOT EXISTS ix_slot_insp ON slot_results(inspection_id);
CREATE INDEX IF NOT EXISTS ix_def_insp ON defects(inspection_id);
"""


def db_path() -> Path:
    return get_paths().app_store / "jewelinspect.db"


@contextmanager
def connect(path: Path | None = None):
    p = Path(path) if path else db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(p))
    con.row_factory = sqlite3.Row
    try:
        con.executescript(SCHEMA)
        yield con
        con.commit()
    finally:
        con.close()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _store_image(img: np.ndarray | None, rel: str) -> str | None:
    if img is None:
        return None
    p = get_paths().app_store / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    ok, buf = cv2.imencode(p.suffix, img)
    if ok:
        p.write_bytes(buf.tobytes())
        return rel
    return None


def abs_path(rel: str | None) -> Path | None:
    return None if not rel else get_paths().app_store / rel


# ------------------------------------------------------------------------------------------------
def upsert_design(spec: DesignSpec, data_source: str = "synthetic", path: Path | None = None) -> None:
    with connect(path) as con:
        con.execute("INSERT OR REPLACE INTO designs VALUES (?,?,?,?,?,?,?)",
                    (spec.design_id, spec.version, spec.name, spec.source, spec.model_dump_json(), _now(), data_source))


def create_batch(batch_id: str, name: str, design_id: str | None, data_source: str, notes: str = "",
                 created_at: str | None = None, path: Path | None = None) -> str:
    with connect(path) as con:
        con.execute("INSERT OR REPLACE INTO batches VALUES (?,?,?,?,?,?)",
                    (batch_id, name, design_id, created_at or _now(), data_source, notes))
    return batch_id


def save_inspection(res: InspectionResult, image: np.ndarray | None = None, overlay: np.ndarray | None = None,
                    heatmap: np.ndarray | None = None, path: Path | None = None) -> str:
    """Store an inspection (+ images) and its slot results and defects. Returns the inspection id."""
    iid = res.inspection_id
    day = res.timestamp[:10]
    img_rel = _store_image(image, f"images/{day}/{iid}.jpg")
    ov_rel = _store_image(overlay, f"overlays/{day}/{iid}.jpg")
    hm_rel = _store_image(heatmap, f"overlays/{day}/{iid}_heat.jpg")
    if img_rel:
        res.overlay_paths["image"] = img_rel
    if ov_rel:
        res.overlay_paths["overlay"] = ov_rel
    if hm_rel:
        res.overlay_paths["heatmap"] = hm_rel
    with connect(path) as con:
        if res.piece_id:
            con.execute("INSERT OR IGNORE INTO pieces VALUES (?,?,?,?)", (res.piece_id, res.design_id, res.timestamp,
                                                                          res.data_source))
        con.execute("INSERT OR REPLACE INTO inspections VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (iid, res.timestamp, res.design_id, res.design_version, res.piece_id, res.batch_id,
                     res.parent_inspection_id, res.data_source, res.decision, res.quality_score, res.expected_count,
                     res.found_count, res.config_hash, json.dumps(res.model_versions), json.dumps(res.latency_ms),
                     img_rel, ov_rel, hm_rel, res.model_dump_json()))
        con.execute("DELETE FROM slot_results WHERE inspection_id=?", (iid,))
        con.execute("DELETE FROM defects WHERE inspection_id=?", (iid,))
        con.executemany("INSERT INTO slot_results VALUES (?,?,?,?,?,?,?,?,?)",
                        [(iid, v.slot_id, v.role, v.status, int(v.uncertain), v.offset_norm, v.diam_ratio, v.delta_e,
                          res.data_source) for v in res.slots])
        con.executemany("INSERT INTO defects VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        [(iid, d.defect_id, d.type, d.slot_id, d.zone_id, d.role, d.level, d.severity, int(d.uncertain),
                          d.confidence, res.data_source) for d in res.defects])
    return iid


def save_review(rev: ReviewRecord, path: Path | None = None) -> str:
    with connect(path) as con:
        con.execute("INSERT OR REPLACE INTO reviews VALUES (?,?,?,?,?,?,?,?)",
                    (rev.review_id, rev.inspection_id, rev.reviewer, rev.original_decision, rev.final_decision,
                     rev.note, rev.timestamp, rev.data_source))
    return rev.review_id


# ------------------------------------------------------------------------------------------------
def query(sql: str, params: tuple = (), path: Path | None = None) -> pd.DataFrame:
    with connect(path) as con:
        return pd.read_sql_query(sql, con, params=params)


def inspections(path: Path | None = None, design: str | None = None, batch: str | None = None,
                decision: str | None = None, source: str | None = None, since: str | None = None) -> pd.DataFrame:
    sql = ("SELECT inspection_id, timestamp, design_id, design_version, piece_id, batch_id, parent_inspection_id, "
           "data_source, decision, quality_score, expected_count, found_count FROM inspections WHERE 1=1")
    params: list = []
    for col, val in (("design_id", design), ("batch_id", batch), ("decision", decision), ("data_source", source)):
        if val:
            sql += f" AND {col}=?"
            params.append(val)
    if since:
        sql += " AND timestamp>=?"
        params.append(since)
    return query(sql + " ORDER BY timestamp DESC", tuple(params), path)


def get_result(inspection_id: str, path: Path | None = None) -> InspectionResult | None:
    df = query("SELECT result_json FROM inspections WHERE inspection_id=?", (inspection_id,), path)
    return None if df.empty else InspectionResult.model_validate_json(df.iloc[0]["result_json"])


def request_review(inspection_id: str, reason: str, data_source: str, path: Path | None = None) -> None:
    """An operator sends an inspection to the queue; the system's own decision is NOT changed."""
    with connect(path) as con:
        con.execute("INSERT OR REPLACE INTO review_requests VALUES (?,?,?,?)", (inspection_id, _now(), reason, data_source))


def pending_reviews(path: Path | None = None) -> pd.DataFrame:
    """REVIEW decisions and operator requests that no reviewer has closed yet."""
    return query("SELECT i.inspection_id, i.timestamp, i.design_id, i.piece_id, i.batch_id, i.data_source, i.decision, "
                 "i.quality_score, COALESCE(q.reason, 'system decision REVIEW') AS why FROM inspections i "
                 "LEFT JOIN reviews r ON r.inspection_id = i.inspection_id "
                 "LEFT JOIN review_requests q ON q.inspection_id = i.inspection_id "
                 "WHERE (i.decision='REVIEW' OR q.inspection_id IS NOT NULL) AND r.review_id IS NULL "
                 "ORDER BY i.timestamp", path=path)


def review_stats(path: Path | None = None) -> dict:
    r = query("SELECT * FROM reviews", path=path)
    if r.empty:
        return {"n_reviews": 0}
    from_review = r[r["original_decision"] == "REVIEW"]
    overrides = r[(r["original_decision"] != "REVIEW") & (r["original_decision"] != r["final_decision"])]
    out = {"n_reviews": int(len(r)), "n_from_review_queue": int(len(from_review)),
           "n_overrides_of_auto_decisions": int(len(overrides)),
           "override_rate": float(len(overrides) / max(len(r) - len(from_review), 1)) if len(r) > len(from_review) else 0.0,
           "final_mix_of_reviewed": from_review["final_decision"].value_counts().to_dict(),
           "data_sources": sorted(r["data_source"].unique().tolist())}
    return out


def kpis(path: Path | None = None, source: str | None = None) -> dict:
    df = inspections(path, source=source)
    if df.empty:
        return {"inspections": 0}
    first = df[df["parent_inspection_id"].isna()]
    d = query("SELECT d.type, d.uncertain, i.data_source FROM defects d JOIN inspections i USING(inspection_id)"
              + (" WHERE i.data_source=?" if source else ""), (source,) if source else (), path)
    d = d[d["uncertain"] == 0]
    return {"inspections": int(len(df)), "first_pass_yield": float((first["decision"] == "PASS").mean()) if len(first) else 0.0,
            "review_rate": float((df["decision"] == "REVIEW").mean()),
            "top_defect": d["type"].value_counts().index[0] if len(d) else "—",
            "decision_mix": df["decision"].value_counts().to_dict(),
            "data_sources": sorted(df["data_source"].unique().tolist())}


def slot_defect_rates(design_id: str, path: Path | None = None, batch: str | None = None) -> pd.DataFrame:
    sql = ("SELECT s.slot_id, s.role, AVG(CASE WHEN s.status!='ok' THEN 1.0 ELSE 0.0 END) AS defect_rate, COUNT(*) AS n "
           "FROM slot_results s JOIN inspections i USING(inspection_id) WHERE i.design_id=?")
    params: list = [design_id]
    if batch:
        sql += " AND i.batch_id=?"
        params.append(batch)
    return query(sql + " GROUP BY s.slot_id, s.role ORDER BY s.slot_id", tuple(params), path)


def delete_source(source: str, path: Path | None = None) -> dict:
    """Remove every row (and stored image) tagged with ``source`` — used by ``demo reset``."""
    counts = {}
    with connect(path) as con:
        rows = con.execute("SELECT image_path, overlay_path, heatmap_path FROM inspections WHERE data_source=?",
                           (source,)).fetchall()
        for r in rows:
            for rel in r:
                p = abs_path(rel)
                if p is not None and p.exists():
                    p.unlink()
        for table in ("reviews", "review_requests", "defects", "slot_results", "inspections", "pieces", "batches",
                      "designs"):
            cur = con.execute(f"DELETE FROM {table} WHERE data_source=?", (source,))
            counts[table] = cur.rowcount
    return counts


def compare(before: InspectionResult, after: InspectionResult) -> dict:
    """Reinspection comparison: which slot-level problems were resolved, remain, or are new."""
    def problems(r: InspectionResult) -> dict[str, str]:
        out = {v.slot_id: v.status for v in r.slots if v.status != "ok"}
        out.update({f"{d.type}@{d.zone_id or d.slot_id}": d.type for d in r.defects if d.slot_id is None and not d.uncertain})
        return out

    b, a = problems(before), problems(after)
    return {"resolved": sorted(set(b) - set(a)), "remaining": sorted(set(b) & set(a)), "new": sorted(set(a) - set(b)),
            "before": b, "after": a}

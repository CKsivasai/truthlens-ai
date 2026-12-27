from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "truthlens.db"

DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS investigations (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                input_type TEXT NOT NULL,
                title TEXT NOT NULL,
                main_claim TEXT NOT NULL,
                verdict TEXT NOT NULL,
                confidence_score INTEGER NOT NULL,
                risk_score INTEGER NOT NULL,
                independent_source_count INTEGER NOT NULL DEFAULT 0,
                source_url TEXT,
                source_platform TEXT,
                image_url TEXT,
                verification_mode TEXT NOT NULL DEFAULT 'live-free-sources',
                report_json TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_inv_created_at ON investigations(created_at DESC)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_inv_verdict ON investigations(verdict)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_inv_type ON investigations(input_type)"
        )
        conn.commit()


def save_investigation(report: dict[str, Any]) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO investigations (
                id, created_at, input_type, title, main_claim, verdict,
                confidence_score, risk_score, independent_source_count,
                source_url, source_platform, image_url, verification_mode, report_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                report["id"],
                report["created_at"],
                report["input_type"],
                report["title"],
                report["main_claim"],
                report["verdict"],
                int(report["confidence_score"]),
                int(report["risk_score"]),
                int(report.get("independent_source_count", 0)),
                report.get("source_url"),
                report.get("source_platform"),
                report.get("image_url"),
                report.get("verification_mode", "live-free-sources"),
                json.dumps(report, ensure_ascii=False),
            ),
        )
        conn.commit()


def list_investigations(
    search: Optional[str] = None,
    verdict: Optional[str] = None,
    input_type: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    clauses: list[str] = []
    params: list[Any] = []

    if search and search.strip():
        q = f"%{search.strip()}%"
        clauses.append("(title LIKE ? OR main_claim LIKE ? OR report_json LIKE ?)")
        params.extend([q, q, q])
    if verdict and verdict.strip() and verdict != "All":
        clauses.append("verdict = ?")
        params.append(verdict.strip())
    if input_type and input_type.strip() and input_type != "all":
        clauses.append("input_type = ?")
        params.append(input_type.strip())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    with get_connection() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM investigations {where_sql}", params
        ).fetchone()["cnt"]
        rows = conn.execute(
            f"""
            SELECT id, created_at, input_type, title, main_claim, verdict,
                   confidence_score, risk_score, independent_source_count,
                   source_url, source_platform, image_url, verification_mode
            FROM investigations
            {where_sql}
            ORDER BY created_at DESC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()

    return {
        "total": int(total),
        "items": [dict(r) for r in rows],
    }


def get_investigation(investigation_id: str) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT report_json FROM investigations WHERE id = ?",
            (investigation_id,),
        ).fetchone()
    if not row:
        return None
    return json.loads(row["report_json"])


def delete_investigation(investigation_id: str) -> bool:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT image_url FROM investigations WHERE id = ?",
            (investigation_id,),
        ).fetchone()
        if not row:
            return False
        image_url = row["image_url"]
        conn.execute("DELETE FROM investigations WHERE id = ?", (investigation_id,))
        conn.commit()

    if image_url and image_url.startswith("/api/uploads/"):
        fname = image_url.split("/api/uploads/", 1)[1]
        safe_path = (UPLOADS_DIR / fname).resolve()
        if safe_path.parent == UPLOADS_DIR.resolve() and safe_path.exists():
            # Only delete if no other investigation references it
            with get_connection() as conn:
                still_used = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM investigations WHERE image_url = ?",
                    (image_url,),
                ).fetchone()["cnt"]
            if still_used == 0:
                try:
                    safe_path.unlink()
                except OSError:
                    pass
    return True


def get_dashboard_stats() -> dict[str, Any]:
    verdicts_order = [
        "Supported",
        "Refuted",
        "Partially Supported",
        "Misleading",
        "Outdated Information",
        "Insufficient Evidence",
    ]
    with get_connection() as conn:
        total = conn.execute("SELECT COUNT(*) AS cnt FROM investigations").fetchone()["cnt"]
        verdict_rows = conn.execute(
            "SELECT verdict, COUNT(*) AS cnt FROM investigations GROUP BY verdict"
        ).fetchall()
        type_rows = conn.execute(
            "SELECT input_type, COUNT(*) AS cnt FROM investigations GROUP BY input_type"
        ).fetchall()
        avg_row = conn.execute(
            """
            SELECT
                COALESCE(AVG(confidence_score), 0) AS avg_conf,
                COALESCE(AVG(independent_source_count), 0) AS avg_sources
            FROM investigations
            """
        ).fetchone()
        recent_rows = conn.execute(
            """
            SELECT id, created_at, input_type, title, main_claim, verdict,
                   confidence_score, risk_score, independent_source_count,
                   source_platform, image_url
            FROM investigations
            ORDER BY created_at DESC
            LIMIT 8
            """
        ).fetchall()
        all_dates = conn.execute(
            "SELECT created_at, verdict FROM investigations ORDER BY created_at ASC"
        ).fetchall()

    verdict_counts = {v: 0 for v in verdicts_order}
    for r in verdict_rows:
        verdict_counts[r["verdict"]] = int(r["cnt"])

    input_type_counts = {"screenshot": 0, "text": 0, "url": 0}
    for r in type_rows:
        input_type_counts[r["input_type"]] = int(r["cnt"])

    # Last 7 days activity timeline
    now_utc = datetime.now(timezone.utc).date()
    day_buckets: dict[str, dict[str, Any]] = {}
    for offset in range(6, -1, -1):
        d = now_utc - timedelta(days=offset)
        key = d.isoformat()
        day_buckets[key] = {"date": key, "label": d.strftime("%b %d"), "count": 0, "flagged": 0}

    for r in all_dates:
        day_key = str(r["created_at"])[:10]
        if day_key in day_buckets:
            day_buckets[day_key]["count"] += 1
            if r["verdict"] in ("Refuted", "Misleading", "Outdated Information"):
                day_buckets[day_key]["flagged"] += 1

    return {
        "total_investigations": int(total),
        "supported_count": verdict_counts.get("Supported", 0),
        "refuted_count": verdict_counts.get("Refuted", 0),
        "misleading_count": verdict_counts.get("Misleading", 0),
        "partially_supported_count": verdict_counts.get("Partially Supported", 0),
        "outdated_count": verdict_counts.get("Outdated Information", 0),
        "insufficient_evidence_count": verdict_counts.get("Insufficient Evidence", 0),
        "avg_confidence": round(float(avg_row["avg_conf"] or 0), 1),
        "avg_independent_sources": round(float(avg_row["avg_sources"] or 0), 1),
        "verdict_breakdown": verdict_counts,
        "input_type_breakdown": input_type_counts,
        "activity_timeline": list(day_buckets.values()),
        "recent_activity": [dict(r) for r in recent_rows],
    }

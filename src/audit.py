"""Modul pencatatan Audit Log persisten berbasis SQLite (FR-06, 5.3 Desain Data, 6.1 Auditor)."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

WIB = timezone(timedelta(hours=7))


class AuditLogger:
    """Pencatat rekam jejak analisis data, interaksi agen, guardrail, dan ekspor laporan."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        if db_path is None:
            root = Path(__file__).resolve().parent.parent
            db_path = root / "data" / "siperan_audit.db"
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_logs (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    waktu_wib TEXT NOT NULL,
                    aktor TEXT NOT NULL,
                    jenis_kejadian TEXT NOT NULL,
                    ringkasan TEXT NOT NULL,
                    metadata_json TEXT
                )
                """
            )
            conn.commit()

    def record(
        self,
        jenis_kejadian: str,
        ringkasan: str,
        aktor: str = "Pengguna",
        metadata: dict[str, object] | None = None,
    ) -> int:
        waktu = datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")
        meta_str = json.dumps(metadata or {}, ensure_ascii=False)
        with sqlite3.connect(self.db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO audit_logs (waktu_wib, aktor, jenis_kejadian, ringkasan, metadata_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (waktu, aktor, jenis_kejadian, ringkasan, meta_str),
            )
            conn.commit()
            return int(cur.lastrowid or 0)

    def fetch_recent(self, limit: int = 100) -> pd.DataFrame:
        with sqlite3.connect(self.db_path) as conn:
            df = pd.read_sql_query(
                """
                SELECT
                    event_id AS "ID",
                    waktu_wib AS "Waktu (WIB)",
                    aktor AS "Peran/Aktor",
                    jenis_kejadian AS "Jenis Aktivitas",
                    ringkasan AS "Ringkasan",
                    metadata_json AS "Metadata"
                FROM audit_logs
                ORDER BY event_id DESC
                LIMIT ?
                """,
                conn,
                params=(limit,),
            )
        return df

    def fetch_records(self) -> list[dict]:
        """Seluruh catatan audit mentah (terbaru lebih dulu) untuk halaman Detail Audit Log."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.execute("SELECT * FROM audit_logs ORDER BY event_id DESC")
            return [dict(r) for r in cur.fetchall()]

    def count_events(self) -> int:
        with sqlite3.connect(self.db_path) as conn:
            cur = conn.execute("SELECT COUNT(*) FROM audit_logs")
            row = cur.fetchone()
            return int(row[0]) if row else 0

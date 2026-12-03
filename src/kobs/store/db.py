"""SQLite persistence for Lab Notebook entries, segmentation gold annotations, and app state."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class AppDB:
    """SQLite database wrapper for Lab Notebook and sentence-segmentation annotations."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS notebook_entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    view TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT '',
                    params_json TEXT NOT NULL,
                    config_hash TEXT NOT NULL,
                    observation TEXT NOT NULL DEFAULT '',
                    inference TEXT NOT NULL DEFAULT '',
                    tags_json TEXT NOT NULL DEFAULT '[]',
                    rubric_step TEXT DEFAULT NULL,
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    created_by TEXT NOT NULL DEFAULT 'team',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS seg_candidates (
                    candidate_id TEXT PRIMARY KEY,
                    domain TEXT NOT NULL,
                    doc_id TEXT NOT NULL,
                    terminator_type TEXT NOT NULL,
                    difficulty TEXT NOT NULL,
                    text TEXT NOT NULL,
                    candidate_offsets_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS seg_annotations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    candidate_id TEXT NOT NULL,
                    annotator TEXT NOT NULL,
                    gold_offsets_json TEXT NOT NULL,
                    adjudicated INTEGER NOT NULL DEFAULT 0,
                    notes TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL,
                    UNIQUE(candidate_id, annotator)
                );
                """
            )

    # --- Lab Notebook ---
    def list_notebook_entries(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM notebook_entries ORDER BY sort_order ASC, id ASC"
            ).fetchall()
        return [self._row_to_entry(r) for r in rows]

    def create_notebook_entry(self, data: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            max_order = conn.execute(
                "SELECT COALESCE(MAX(sort_order), 0) FROM notebook_entries"
            ).fetchone()[0]
            cur = conn.execute(
                """
                INSERT INTO notebook_entries
                (view, title, params_json, config_hash, observation, inference, tags_json, rubric_step, sort_order, created_by, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data.get("view", ""),
                    data.get("title", ""),
                    json.dumps(data.get("params", {})),
                    data.get("config_hash", ""),
                    data.get("observation", ""),
                    data.get("inference", ""),
                    json.dumps(data.get("tags", [])),
                    data.get("rubric_step"),
                    int(data.get("sort_order", max_order + 1)),
                    data.get("created_by", "team"),
                    now,
                    now,
                ),
            )
            entry_id = cur.lastrowid
            row = conn.execute(
                "SELECT * FROM notebook_entries WHERE id = ?", (entry_id,)
            ).fetchone()
        return self._row_to_entry(row)

    def update_notebook_entry(self, entry_id: int, data: dict[str, Any]) -> dict[str, Any] | None:
        now = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM notebook_entries WHERE id = ?", (entry_id,)
            ).fetchone()
            if existing is None:
                return None
            conn.execute(
                """
                UPDATE notebook_entries
                SET title = ?, observation = ?, inference = ?, tags_json = ?, rubric_step = ?, sort_order = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    data.get("title", existing["title"]),
                    data.get("observation", existing["observation"]),
                    data.get("inference", existing["inference"]),
                    json.dumps(data.get("tags", json.loads(existing["tags_json"]))),
                    data.get("rubric_step", existing["rubric_step"]),
                    data.get("sort_order", existing["sort_order"]),
                    now,
                    entry_id,
                ),
            )
            row = conn.execute(
                "SELECT * FROM notebook_entries WHERE id = ?", (entry_id,)
            ).fetchone()
        return self._row_to_entry(row)

    def delete_notebook_entry(self, entry_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM notebook_entries WHERE id = ?", (entry_id,))
        return cur.rowcount > 0

    @staticmethod
    def _row_to_entry(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "view": row["view"],
            "title": row["title"],
            "params": json.loads(row["params_json"]),
            "config_hash": row["config_hash"],
            "observation": row["observation"],
            "inference": row["inference"],
            "tags": json.loads(row["tags_json"]),
            "rubric_step": row["rubric_step"],
            "sort_order": row["sort_order"],
            "created_by": row["created_by"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    # --- Segmentation Gold Candidates & Annotations ---
    def upsert_seg_candidates(self, candidates: list[dict[str, Any]]) -> None:
        now = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            for c in candidates:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO seg_candidates
                    (candidate_id, domain, doc_id, terminator_type, difficulty, text, candidate_offsets_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        c["candidate_id"],
                        c["domain"],
                        c["doc_id"],
                        c["terminator_type"],
                        c["difficulty"],
                        c["text"],
                        json.dumps(c["candidate_offsets"]),
                        now,
                    ),
                )

    def list_seg_candidates(
        self, domain: str | None = None, difficulty: str | None = None, limit: int = 500
    ) -> list[dict[str, Any]]:
        query = "SELECT * FROM seg_candidates WHERE 1=1"
        params: list[Any] = []
        if domain:
            query += " AND domain = ?"
            params.append(domain)
        if difficulty:
            query += " AND difficulty = ?"
            params.append(difficulty)
        query += " ORDER BY candidate_id ASC LIMIT ?"
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [
            {
                "candidate_id": r["candidate_id"],
                "domain": r["domain"],
                "doc_id": r["doc_id"],
                "terminator_type": r["terminator_type"],
                "difficulty": r["difficulty"],
                "text": r["text"],
                "candidate_offsets": json.loads(r["candidate_offsets_json"]),
            }
            for r in rows
        ]

    def save_seg_annotation(
        self,
        candidate_id: str,
        annotator: str,
        gold_offsets: list[int],
        adjudicated: bool = False,
        notes: str = "",
    ) -> None:
        now = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO seg_annotations
                (candidate_id, annotator, gold_offsets_json, adjudicated, notes, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (candidate_id, annotator, json.dumps(sorted(set(gold_offsets))), int(adjudicated), notes, now),
            )

    def list_seg_annotations(self, annotator: str | None = None, adjudicated_only: bool = False) -> list[dict[str, Any]]:
        query = "SELECT * FROM seg_annotations WHERE 1=1"
        params: list[Any] = []
        if annotator:
            query += " AND annotator = ?"
            params.append(annotator)
        if adjudicated_only:
            query += " AND adjudicated = 1"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [
            {
                "candidate_id": r["candidate_id"],
                "annotator": r["annotator"],
                "gold_offsets": json.loads(r["gold_offsets_json"]),
                "adjudicated": bool(r["adjudicated"]),
                "notes": r["notes"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import threading
from typing import Any
import uuid

DEFAULT_MODEL_ID = "Qwen/Qwen3-ASR-0.6B"
DEFAULT_LANGUAGE: str | None = "English"
DEFAULT_CHUNK_SIZE_SEC = 4.0
DEFAULT_OVERLAP_SEC = 0.5
DEFAULT_STEP_MS = 200
DEFAULT_TEAM_COLOR = "#38bdf8"

_UNSET: Any = object()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def resolve_effective_language(override: str | None, default: str | None) -> str | None:
    """Resolve 3-state language override:
    - None: inherit global default
    - "": explicit auto-detect override
    - non-empty string: explicit language override
    """
    if override is None:
        return default.strip() if isinstance(default, str) and default.strip() else None
    if override == "":
        return None
    stripped = override.strip()
    return stripped if stripped else None


def resolve_effective_config(
    driver: dict[str, Any],
    settings: dict[str, Any],
) -> dict[str, Any]:
    return {
        "model_id": (driver["model_id"] if driver.get("model_id") is not None else settings["model_id"]),
        "language": resolve_effective_language(driver.get("language"), settings.get("language")),
        "chunk_size_sec": float(
            driver["chunk_size_sec"]
            if driver.get("chunk_size_sec") is not None
            else settings["chunk_size_sec"]
        ),
        "overlap_sec": float(
            driver["overlap_sec"]
            if driver.get("overlap_sec") is not None
            else settings["overlap_sec"]
        ),
        "step_ms": int(
            driver["step_ms"] if driver.get("step_ms") is not None else settings["step_ms"]
        ),
    }


def has_driver_overrides(driver: dict[str, Any]) -> bool:
    return any(
        driver.get(field) is not None
        for field in ("model_id", "language", "chunk_size_sec", "overlap_sec", "step_ms")
    )


class AudioLabStore:
    """Thread-safe SQLite persistence for settings, teams, driver streams, and chunks."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode = WAL")
            self._conn.execute("PRAGMA foreign_keys = ON")
            self._init_schema()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS global_settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                model_id TEXT NOT NULL DEFAULT 'Qwen/Qwen3-ASR-0.6B',
                language TEXT DEFAULT 'English',
                chunk_size_sec REAL NOT NULL DEFAULT 4.0,
                overlap_sec REAL NOT NULL DEFAULT 0.5,
                step_ms INTEGER NOT NULL DEFAULT 200,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS teams (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                color TEXT NOT NULL DEFAULT '#38bdf8',
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS driver_streams (
                id TEXT PRIMARY KEY,
                team_id TEXT NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
                slot INTEGER NOT NULL CHECK (slot IN (1, 2)),
                name TEXT NOT NULL,
                car_number TEXT,
                hls_url TEXT,
                model_id TEXT,
                language TEXT,
                chunk_size_sec REAL,
                overlap_sec REAL,
                step_ms INTEGER,
                UNIQUE (team_id, slot)
            );

            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                stream_id TEXT NOT NULL REFERENCES driver_streams(id) ON DELETE CASCADE,
                chunk_index INTEGER NOT NULL,
                text TEXT NOT NULL,
                language TEXT,
                timestamp TEXT NOT NULL,
                duration_sec REAL NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_chunks_stream_index
                ON chunks(stream_id, chunk_index);
            """
        )
        now = _utc_now_iso()
        self._conn.execute(
            """
            INSERT OR IGNORE INTO global_settings
                (id, model_id, language, chunk_size_sec, overlap_sec, step_ms, updated_at)
            VALUES (1, ?, ?, ?, ?, ?, ?)
            """,
            (
                DEFAULT_MODEL_ID,
                DEFAULT_LANGUAGE,
                DEFAULT_CHUNK_SIZE_SEC,
                DEFAULT_OVERLAP_SEC,
                DEFAULT_STEP_MS,
                now,
            ),
        )
        self._conn.commit()

    @staticmethod
    def _row_to_settings(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "model_id": row["model_id"],
            "language": row["language"],
            "chunk_size_sec": float(row["chunk_size_sec"]),
            "overlap_sec": float(row["overlap_sec"]),
            "step_ms": int(row["step_ms"]),
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _row_to_chunk(row: sqlite3.Row, team_id: str) -> dict[str, Any]:
        return {
            "id": str(row["id"]),
            "stream_id": row["stream_id"],
            "team_id": team_id,
            "index": int(row["chunk_index"]),
            "text": row["text"],
            "language": row["language"],
            "timestamp": row["timestamp"],
            "duration_sec": float(row["duration_sec"]),
        }

    @staticmethod
    def _row_to_driver(row: sqlite3.Row, chunks: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        driver: dict[str, Any] = {
            "id": row["id"],
            "team_id": row["team_id"],
            "slot": int(row["slot"]),
            "name": row["name"],
            "car_number": row["car_number"],
            "hls_url": row["hls_url"],
            "model_id": row["model_id"],
            "language": row["language"],
            "chunk_size_sec": float(row["chunk_size_sec"]) if row["chunk_size_sec"] is not None else None,
            "overlap_sec": float(row["overlap_sec"]) if row["overlap_sec"] is not None else None,
            "step_ms": int(row["step_ms"]) if row["step_ms"] is not None else None,
        }
        if chunks is not None:
            driver["chunks"] = chunks
        return driver

    def get_global_settings(self) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute("SELECT * FROM global_settings WHERE id = 1").fetchone()
            assert row is not None
            return self._row_to_settings(row)

    def update_global_settings(
        self,
        *,
        model_id: Any = _UNSET,
        language: Any = _UNSET,
        chunk_size_sec: Any = _UNSET,
        overlap_sec: Any = _UNSET,
        step_ms: Any = _UNSET,
    ) -> dict[str, Any]:
        with self._lock:
            current = self.get_global_settings()
            next_model = current["model_id"] if model_id is _UNSET or model_id is None else model_id
            next_lang = current["language"] if language is _UNSET else language
            next_chunk = (
                current["chunk_size_sec"]
                if chunk_size_sec is _UNSET or chunk_size_sec is None
                else float(chunk_size_sec)
            )
            next_overlap = (
                current["overlap_sec"]
                if overlap_sec is _UNSET or overlap_sec is None
                else float(overlap_sec)
            )
            next_step = (
                current["step_ms"] if step_ms is _UNSET or step_ms is None else int(step_ms)
            )
            now = _utc_now_iso()
            self._conn.execute(
                """
                UPDATE global_settings
                SET model_id = ?, language = ?, chunk_size_sec = ?, overlap_sec = ?, step_ms = ?, updated_at = ?
                WHERE id = 1
                """,
                (next_model, next_lang, next_chunk, next_overlap, next_step, now),
            )
            self._conn.commit()
            return self.get_global_settings()

    def _fetch_chunks_by_stream(self, stream_ids: list[str], stream_to_team: dict[str, str]) -> dict[str, list[dict[str, Any]]]:
        result: dict[str, list[dict[str, Any]]] = {sid: [] for sid in stream_ids}
        if not stream_ids:
            return result
        placeholders = ",".join("?" for _ in stream_ids)
        rows = self._conn.execute(
            f"""
            SELECT * FROM chunks
            WHERE stream_id IN ({placeholders})
            ORDER BY stream_id, chunk_index, id
            """,
            stream_ids,
        ).fetchall()
        for row in rows:
            sid = row["stream_id"]
            result[sid].append(self._row_to_chunk(row, stream_to_team[sid]))
        return result

    def list_teams(self, include_chunks: bool = True) -> list[dict[str, Any]]:
        with self._lock:
            team_rows = self._conn.execute(
                "SELECT * FROM teams ORDER BY sort_order ASC, created_at ASC"
            ).fetchall()
            if not team_rows:
                return []

            driver_rows = self._conn.execute(
                "SELECT * FROM driver_streams ORDER BY team_id, slot ASC"
            ).fetchall()
            stream_to_team = {row["id"]: row["team_id"] for row in driver_rows}
            chunks_map: dict[str, list[dict[str, Any]]] = {}
            if include_chunks:
                chunks_map = self._fetch_chunks_by_stream(list(stream_to_team.keys()), stream_to_team)

            drivers_by_team: dict[str, list[dict[str, Any]]] = {}
            for drow in driver_rows:
                chunks = chunks_map.get(drow["id"], []) if include_chunks else None
                drivers_by_team.setdefault(drow["team_id"], []).append(
                    self._row_to_driver(drow, chunks=chunks)
                )

            teams: list[dict[str, Any]] = []
            for trow in team_rows:
                teams.append(
                    {
                        "id": trow["id"],
                        "name": trow["name"],
                        "color": trow["color"],
                        "sort_order": int(trow["sort_order"]),
                        "created_at": trow["created_at"],
                        "drivers": drivers_by_team.get(trow["id"], []),
                    }
                )
            return teams

    def get_team(self, team_id: str, include_chunks: bool = True) -> dict[str, Any] | None:
        with self._lock:
            trow = self._conn.execute("SELECT * FROM teams WHERE id = ?", (team_id,)).fetchone()
            if trow is None:
                return None
            driver_rows = self._conn.execute(
                "SELECT * FROM driver_streams WHERE team_id = ? ORDER BY slot ASC",
                (team_id,),
            ).fetchall()
            stream_ids = [r["id"] for r in driver_rows]
            stream_to_team = {sid: team_id for sid in stream_ids}
            chunks_map: dict[str, list[dict[str, Any]]] = {}
            if include_chunks:
                chunks_map = self._fetch_chunks_by_stream(stream_ids, stream_to_team)
            drivers = [
                self._row_to_driver(
                    drow,
                    chunks=chunks_map.get(drow["id"], []) if include_chunks else None,
                )
                for drow in driver_rows
            ]
            return {
                "id": trow["id"],
                "name": trow["name"],
                "color": trow["color"],
                "sort_order": int(trow["sort_order"]),
                "created_at": trow["created_at"],
                "drivers": drivers,
            }

    def get_driver_stream(self, stream_id: str, include_chunks: bool = True) -> dict[str, Any] | None:
        with self._lock:
            drow = self._conn.execute(
                "SELECT * FROM driver_streams WHERE id = ?", (stream_id,)
            ).fetchone()
            if drow is None:
                return None
            chunks: list[dict[str, Any]] | None = None
            if include_chunks:
                chunk_rows = self._conn.execute(
                    "SELECT * FROM chunks WHERE stream_id = ? ORDER BY chunk_index, id",
                    (stream_id,),
                ).fetchall()
                chunks = [self._row_to_chunk(r, drow["team_id"]) for r in chunk_rows]
            return self._row_to_driver(drow, chunks=chunks)

    def create_team(
        self,
        *,
        name: str,
        color: str,
        driver1: dict[str, Any],
        driver2: dict[str, Any],
    ) -> dict[str, Any]:
        with self._lock:
            team_id = str(uuid.uuid4())
            now = _utc_now_iso()
            max_order_row = self._conn.execute(
                "SELECT COALESCE(MAX(sort_order), -1) AS max_order FROM teams"
            ).fetchone()
            sort_order = int(max_order_row["max_order"]) + 1 if max_order_row else 0

            with self._conn:
                self._conn.execute(
                    "INSERT INTO teams (id, name, color, sort_order, created_at) VALUES (?, ?, ?, ?, ?)",
                    (team_id, name, color, sort_order, now),
                )
                for slot, payload in ((1, driver1), (2, driver2)):
                    stream_id = str(uuid.uuid4())
                    self._conn.execute(
                        """
                        INSERT INTO driver_streams (
                            id, team_id, slot, name, car_number, hls_url,
                            model_id, language, chunk_size_sec, overlap_sec, step_ms
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            stream_id,
                            team_id,
                            slot,
                            payload["name"],
                            payload.get("car_number"),
                            payload.get("hls_url"),
                            payload.get("model_id"),
                            payload.get("language"),
                            payload.get("chunk_size_sec"),
                            payload.get("overlap_sec"),
                            payload.get("step_ms"),
                        ),
                    )
            team = self.get_team(team_id, include_chunks=True)
            assert team is not None
            return team

    def update_team(
        self,
        team_id: str,
        *,
        name: Any = _UNSET,
        color: Any = _UNSET,
    ) -> dict[str, Any] | None:
        with self._lock:
            existing = self._conn.execute("SELECT * FROM teams WHERE id = ?", (team_id,)).fetchone()
            if existing is None:
                return None
            next_name = existing["name"] if name is _UNSET or name is None else name
            next_color = existing["color"] if color is _UNSET or color is None else color
            self._conn.execute(
                "UPDATE teams SET name = ?, color = ? WHERE id = ?",
                (next_name, next_color, team_id),
            )
            self._conn.commit()
            return self.get_team(team_id, include_chunks=True)

    def delete_team(self, team_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM teams WHERE id = ?", (team_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def update_driver_stream(
        self,
        stream_id: str,
        *,
        name: Any = _UNSET,
        car_number: Any = _UNSET,
        hls_url: Any = _UNSET,
        model_id: Any = _UNSET,
        language: Any = _UNSET,
        chunk_size_sec: Any = _UNSET,
        overlap_sec: Any = _UNSET,
        step_ms: Any = _UNSET,
        clear_overrides: bool = False,
    ) -> dict[str, Any] | None:
        with self._lock:
            existing = self._conn.execute(
                "SELECT * FROM driver_streams WHERE id = ?", (stream_id,)
            ).fetchone()
            if existing is None:
                return None

            next_name = existing["name"] if name is _UNSET or name is None else name
            next_car = existing["car_number"] if car_number is _UNSET else car_number
            next_url = existing["hls_url"] if hls_url is _UNSET else hls_url

            if clear_overrides:
                next_model = None
                next_lang = None
                next_chunk = None
                next_overlap = None
                next_step = None
            else:
                next_model = existing["model_id"] if model_id is _UNSET else model_id
                next_lang = existing["language"] if language is _UNSET else language
                next_chunk = existing["chunk_size_sec"] if chunk_size_sec is _UNSET else chunk_size_sec
                next_overlap = existing["overlap_sec"] if overlap_sec is _UNSET else overlap_sec
                next_step = existing["step_ms"] if step_ms is _UNSET else step_ms

            self._conn.execute(
                """
                UPDATE driver_streams
                SET name = ?, car_number = ?, hls_url = ?,
                    model_id = ?, language = ?, chunk_size_sec = ?, overlap_sec = ?, step_ms = ?
                WHERE id = ?
                """,
                (
                    next_name,
                    next_car,
                    next_url,
                    next_model,
                    next_lang,
                    next_chunk,
                    next_overlap,
                    next_step,
                    stream_id,
                ),
            )
            self._conn.commit()
            return self.get_driver_stream(stream_id, include_chunks=True)

    def get_next_chunk_index(self, stream_id: str) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COALESCE(MAX(chunk_index), 0) AS max_idx FROM chunks WHERE stream_id = ?",
                (stream_id,),
            ).fetchone()
            return int(row["max_idx"]) if row else 0

    def append_chunk(
        self,
        *,
        stream_id: str,
        team_id: str,
        chunk_index: int,
        text: str,
        language: str | None,
        timestamp: str,
        duration_sec: float,
    ) -> dict[str, Any]:
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO chunks (stream_id, chunk_index, text, language, timestamp, duration_sec)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (stream_id, chunk_index, text, language, timestamp, duration_sec),
            )
            self._conn.commit()
            chunk_id = cur.lastrowid
            return {
                "id": str(chunk_id),
                "stream_id": stream_id,
                "team_id": team_id,
                "index": int(chunk_index),
                "text": text,
                "language": language,
                "timestamp": timestamp,
                "duration_sec": float(duration_sec),
            }

    def clear_stream_chunks(self, stream_id: str) -> int:
        with self._lock:
            cur = self._conn.execute("DELETE FROM chunks WHERE stream_id = ?", (stream_id,))
            self._conn.commit()
            return cur.rowcount

    def clear_team_chunks(self, team_id: str) -> int:
        with self._lock:
            cur = self._conn.execute(
                """
                DELETE FROM chunks
                WHERE stream_id IN (SELECT id FROM driver_streams WHERE team_id = ?)
                """,
                (team_id,),
            )
            self._conn.commit()
            return cur.rowcount

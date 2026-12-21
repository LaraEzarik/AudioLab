from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass
from enum import Enum
import os
from pathlib import Path
import re
import subprocess
import threading
import time
from typing import TYPE_CHECKING, Any, AsyncGenerator, Callable

from ariadne import (
    EnumType,
    MutationType,
    QueryType,
    SubscriptionType,
    load_schema_from_path,
    make_executable_schema,
)
from ariadne.asgi import GraphQL
from ariadne.asgi.handlers import GraphQLTransportWSHandler
from ariadne.explorer import ExplorerGraphiQL
from graphql import GraphQLError
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route, WebSocketRoute
from starlette.staticfiles import StaticFiles

from main import iter_transcribe_hls_stream
from storage import (
    _UNSET,
    AudioLabStore,
    DEFAULT_TEAM_COLOR,
    has_driver_overrides,
    resolve_effective_config,
)

if TYPE_CHECKING:
    from mlx_qwen3_asr import Session

BASE_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = BASE_DIR / "schema.graphql"
FRONTEND_DIST_DIR = BASE_DIR / "frontend" / "dist"
DEFAULT_DB_PATH = BASE_DIR / "audiolab.db"

_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


class SessionStatus(str, Enum):
    IDLE = "IDLE"
    LOADING_MODEL = "LOADING_MODEL"
    STREAMING = "STREAMING"
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"
    ERROR = "ERROR"


def _normalize_color(color: str | None) -> str:
    if not color:
        return DEFAULT_TEAM_COLOR
    cleaned = color.strip()
    if not _HEX_COLOR_RE.match(cleaned):
        raise GraphQLError("Team color must be a 6-digit hex code like #38bdf8.")
    return cleaned.lower()


def _normalize_optional_text(value: Any) -> str | None:
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned if cleaned else None


def _normalize_language_override(value: Any) -> str | None:
    """3-state language override:
    - None -> inherit global default
    - "" (or whitespace) -> explicit auto-detect override
    - non-empty -> explicit language override
    """
    if value is None:
        return None
    return str(value).strip()


def _normalize_global_language(value: Any) -> str | None:
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned if cleaned else None


def _validate_stream_params(
    *,
    model_id: str,
    chunk_size_sec: float,
    overlap_sec: float,
    step_ms: int,
) -> None:
    if not model_id.strip():
        raise GraphQLError("Model ID is required.")
    if chunk_size_sec <= 0:
        raise GraphQLError("Chunk size must be greater than 0 seconds.")
    if overlap_sec < 0 or overlap_sec >= chunk_size_sec:
        raise GraphQLError("Overlap must be >= 0 and less than chunk size.")
    if step_ms < 50:
        raise GraphQLError("Step size must be at least 50 ms.")


def _validate_override_values(
    *,
    model_id: Any,
    chunk_size_sec: Any,
    overlap_sec: Any,
    step_ms: Any,
) -> None:
    if model_id is not _UNSET and model_id is not None and not str(model_id).strip():
        raise GraphQLError("Model ID override cannot be empty.")
    if chunk_size_sec is not _UNSET and chunk_size_sec is not None and float(chunk_size_sec) <= 0:
        raise GraphQLError("Chunk size override must be greater than 0 seconds.")
    if overlap_sec is not _UNSET and overlap_sec is not None and float(overlap_sec) < 0:
        raise GraphQLError("Overlap override must be >= 0 seconds.")
    if step_ms is not _UNSET and step_ms is not None and int(step_ms) < 50:
        raise GraphQLError("Step size override must be at least 50 ms.")


def _extract_driver_create_payload(raw: dict[str, Any], label: str) -> dict[str, Any]:
    name = str(raw.get("name") or "").strip()
    if not name:
        raise GraphQLError(f"{label} name is required.")

    raw_model = _normalize_optional_text(raw.get("model_id")) if "model_id" in raw else None
    raw_lang = _normalize_language_override(raw.get("language")) if "language" in raw else None
    raw_chunk = float(raw["chunk_size_sec"]) if raw.get("chunk_size_sec") is not None else None
    raw_overlap = float(raw["overlap_sec"]) if raw.get("overlap_sec") is not None else None
    raw_step = int(raw["step_ms"]) if raw.get("step_ms") is not None else None

    _validate_override_values(
        model_id=raw_model if raw_model is not None else _UNSET,
        chunk_size_sec=raw_chunk if raw_chunk is not None else _UNSET,
        overlap_sec=raw_overlap if raw_overlap is not None else _UNSET,
        step_ms=raw_step if raw_step is not None else _UNSET,
    )
    if raw_chunk is not None and raw_overlap is not None and raw_overlap >= raw_chunk:
        raise GraphQLError(f"{label} overlap override must be less than chunk size override.")

    return {
        "name": name,
        "car_number": _normalize_optional_text(raw.get("car_number")),
        "hls_url": _normalize_optional_text(raw.get("hls_url")),
        "model_id": raw_model,
        "language": raw_lang,
        "chunk_size_sec": raw_chunk,
        "overlap_sec": raw_overlap,
        "step_ms": raw_step,
    }


def _extract_driver_update_kwargs(raw: dict[str, Any]) -> dict[str, Any]:
    kwargs: dict[str, Any] = {}
    if "name" in raw:
        if raw["name"] is None or not str(raw["name"]).strip():
            raise GraphQLError("Driver name cannot be empty.")
        kwargs["name"] = str(raw["name"]).strip()
    if "car_number" in raw:
        kwargs["car_number"] = _normalize_optional_text(raw["car_number"])
    if "hls_url" in raw:
        kwargs["hls_url"] = _normalize_optional_text(raw["hls_url"])

    clear_overrides = bool(raw.get("clear_overrides", False))
    kwargs["clear_overrides"] = clear_overrides

    if not clear_overrides:
        if "model_id" in raw:
            kwargs["model_id"] = _normalize_optional_text(raw["model_id"])
        if "language" in raw:
            kwargs["language"] = _normalize_language_override(raw["language"])
        if "chunk_size_sec" in raw:
            kwargs["chunk_size_sec"] = (
                float(raw["chunk_size_sec"]) if raw["chunk_size_sec"] is not None else None
            )
        if "overlap_sec" in raw:
            kwargs["overlap_sec"] = (
                float(raw["overlap_sec"]) if raw["overlap_sec"] is not None else None
            )
        if "step_ms" in raw:
            kwargs["step_ms"] = int(raw["step_ms"]) if raw["step_ms"] is not None else None

        _validate_override_values(
            model_id=kwargs.get("model_id", _UNSET),
            chunk_size_sec=kwargs.get("chunk_size_sec", _UNSET),
            overlap_sec=kwargs.get("overlap_sec", _UNSET),
            step_ms=kwargs.get("step_ms", _UNSET),
        )

    return kwargs


class SharedASRExecutor:
    """Single-thread executor owning MLX model loading and inference.

    mlx_qwen3_asr.Session recommends constructing and invoking Session on a single
    dedicated thread so Metal command buffers stay safe under concurrent streams.
    """

    def __init__(
        self,
        *,
        model_loader: Callable[[str], Any] | None = None,
        transcribe_backend: Callable[[Any, str, str | None], tuple[str, str | None]] | None = None,
    ) -> None:
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="audiolab-mlx")
        self._model_cache: dict[str, Any] = {}
        self._model_loader = model_loader
        self._transcribe_backend = transcribe_backend
        self._queue_lock = threading.Lock()
        self._queue_depth = 0
        self._closed = False

    @property
    def queue_depth(self) -> int:
        with self._queue_lock:
            return self._queue_depth

    def _get_or_load_model_on_thread(self, model_id: str) -> Any:
        cached = self._model_cache.get(model_id)
        if cached is not None:
            return cached
        if self._model_loader is not None:
            loaded = self._model_loader(model_id)
        else:
            from mlx_qwen3_asr import Session

            loaded = Session(model=model_id)
        self._model_cache[model_id] = loaded
        return loaded

    def ensure_model(self, model_id: str) -> None:
        future = self._executor.submit(self._get_or_load_model_on_thread, model_id)
        future.result()

    def transcribe(
        self,
        model_id: str,
        wav_path: str,
        language: str | None,
    ) -> tuple[str, str | None, float]:
        with self._queue_lock:
            if self._closed:
                raise RuntimeError("ASR executor is shut down.")
            self._queue_depth += 1

        def _run() -> tuple[str, str | None, float]:
            try:
                session = self._get_or_load_model_on_thread(model_id)
                started = time.perf_counter()
                if self._transcribe_backend is not None:
                    text, detected_lang = self._transcribe_backend(session, wav_path, language)
                else:
                    result = session.transcribe(wav_path, language=language)
                    text = result.text or ""
                    detected_lang = result.language or language
                elapsed = time.perf_counter() - started
                return text, detected_lang, elapsed
            finally:
                with self._queue_lock:
                    self._queue_depth = max(0, self._queue_depth - 1)

        future = self._executor.submit(_run)
        return future.result()

    def shutdown(self) -> None:
        with self._queue_lock:
            self._closed = True
        self._executor.shutdown(wait=True, cancel_futures=False)


@dataclass
class StreamRuntime:
    status: SessionStatus = SessionStatus.IDLE
    error: str | None = None
    stop_event: threading.Event | None = None
    active_process: subprocess.Popen | None = None
    worker_thread: threading.Thread | None = None
    deleted: bool = False


@dataclass(frozen=True)
class _FilteredSubscription:
    queue: asyncio.Queue[dict[str, Any]]
    team_id: str | None
    stream_id: str | None

    def matches(self, payload: dict[str, Any]) -> bool:
        if self.team_id is not None and payload.get("team_id") != self.team_id:
            return False
        if self.stream_id is not None and payload.get("stream_id") != self.stream_id:
            return False
        return True


class MultiStreamManager:
    """Thread-safe coordinator for multi-team, dual-driver concurrent transcription."""

    def __init__(
        self,
        store: AudioLabStore,
        executor: SharedASRExecutor | None = None,
        *,
        stream_iter_fn: Callable[..., Any] = iter_transcribe_hls_stream,
    ) -> None:
        self.store = store
        self.executor = executor or SharedASRExecutor()
        self._stream_iter_fn = stream_iter_fn

        self._lock = threading.RLock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._runtimes: dict[str, StreamRuntime] = {}

        self._chunk_subscribers: set[_FilteredSubscription] = set()
        self._status_subscribers: set[_FilteredSubscription] = set()
        self._teams_subscribers: set[asyncio.Queue[list[dict[str, Any]]]] = set()
        self._settings_subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        with self._lock:
            self._loop = loop

    def _runtime_locked(self, stream_id: str) -> StreamRuntime:
        rt = self._runtimes.get(stream_id)
        if rt is None:
            rt = StreamRuntime()
            self._runtimes[stream_id] = rt
        return rt

    @staticmethod
    def _is_running(rt: StreamRuntime | None) -> bool:
        return rt is not None and rt.worker_thread is not None and rt.worker_thread.is_alive()

    def _active_stream_count_locked(self) -> int:
        return sum(1 for rt in self._runtimes.values() if self._is_running(rt))

    def _enrich_driver(
        self,
        driver: dict[str, Any],
        settings: dict[str, Any],
    ) -> dict[str, Any]:
        stream_id = driver["id"]
        with self._lock:
            rt = self._runtimes.get(stream_id)
            is_running = self._is_running(rt)
            status = rt.status if rt is not None else SessionStatus.IDLE
            error = rt.error if rt is not None else None
        chunks = driver.get("chunks", [])
        return {
            **driver,
            "has_overrides": has_driver_overrides(driver),
            "effective_config": resolve_effective_config(driver, settings),
            "is_running": is_running,
            "status": status,
            "error": error,
            "chunks": chunks,
            "full_text": " ".join(c["text"] for c in chunks),
        }

    def _enrich_team(self, team: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
        drivers = [self._enrich_driver(d, settings) for d in team.get("drivers", [])]
        active_count = sum(1 for d in drivers if d["is_running"])
        chunk_count = sum(len(d["chunks"]) for d in drivers)
        return {
            **team,
            "drivers": drivers,
            "active_count": active_count,
            "chunk_count": chunk_count,
        }

    def _broadcast_filtered(
        self,
        subscribers: set[_FilteredSubscription],
        payload: dict[str, Any],
    ) -> None:
        with self._lock:
            loop = self._loop
            targets = [sub.queue for sub in subscribers if sub.matches(payload)]
        if loop is None or loop.is_closed() or not targets:
            return

        def _enqueue() -> None:
            for queue in targets:
                queue.put_nowait(payload)

        loop.call_soon_threadsafe(_enqueue)

    def _broadcast_raw(
        self,
        subscribers: set[asyncio.Queue[Any]],
        payload: Any,
    ) -> None:
        with self._lock:
            loop = self._loop
            targets = list(subscribers)
        if loop is None or loop.is_closed() or not targets:
            return

        def _enqueue() -> None:
            for queue in targets:
                queue.put_nowait(payload)

        loop.call_soon_threadsafe(_enqueue)

    def _build_status_event(self, team_id: str, stream_id: str) -> dict[str, Any]:
        with self._lock:
            rt = self._runtimes.get(stream_id)
            return {
                "stream_id": stream_id,
                "team_id": team_id,
                "is_running": self._is_running(rt),
                "status": rt.status if rt is not None else SessionStatus.IDLE,
                "error": rt.error if rt is not None else None,
                "active_stream_count": self._active_stream_count_locked(),
                "inference_queue_depth": self.executor.queue_depth,
            }

    def _broadcast_status(self, team_id: str, stream_id: str) -> None:
        self._broadcast_filtered(
            self._status_subscribers,
            self._build_status_event(team_id, stream_id),
        )

    def _broadcast_teams(self) -> None:
        self._broadcast_raw(self._teams_subscribers, self.list_teams())

    def _broadcast_settings(self, settings: dict[str, Any]) -> None:
        self._broadcast_raw(self._settings_subscribers, settings)

    # ---- Queries ----

    def get_settings(self) -> dict[str, Any]:
        return self.store.get_global_settings()

    def list_teams(self) -> list[dict[str, Any]]:
        settings = self.store.get_global_settings()
        return [self._enrich_team(t, settings) for t in self.store.list_teams(include_chunks=True)]

    def get_team(self, team_id: str) -> dict[str, Any] | None:
        team = self.store.get_team(team_id, include_chunks=True)
        if team is None:
            return None
        settings = self.store.get_global_settings()
        return self._enrich_team(team, settings)

    def get_driver_stream(self, stream_id: str) -> dict[str, Any] | None:
        driver = self.store.get_driver_stream(stream_id, include_chunks=True)
        if driver is None:
            return None
        settings = self.store.get_global_settings()
        return self._enrich_driver(driver, settings)

    def get_health_snapshot(self) -> dict[str, Any]:
        teams = self.store.list_teams(include_chunks=False)
        total_streams = sum(len(t["drivers"]) for t in teams)
        with self._lock:
            active_streams = self._active_stream_count_locked()
        return {
            "ok": True,
            "teams": len(teams),
            "total_streams": total_streams,
            "active_streams": active_streams,
            "inference_queue_depth": self.executor.queue_depth,
        }

    # ---- Settings & Team/Driver CRUD ----

    def update_settings(self, raw_input: dict[str, Any]) -> dict[str, Any]:
        current = self.store.get_global_settings()
        next_model = (
            str(raw_input["model_id"]).strip()
            if "model_id" in raw_input and raw_input["model_id"] is not None
            else current["model_id"]
        )
        next_lang = (
            _normalize_global_language(raw_input["language"])
            if "language" in raw_input
            else current["language"]
        )
        next_chunk = (
            float(raw_input["chunk_size_sec"])
            if "chunk_size_sec" in raw_input and raw_input["chunk_size_sec"] is not None
            else current["chunk_size_sec"]
        )
        next_overlap = (
            float(raw_input["overlap_sec"])
            if "overlap_sec" in raw_input and raw_input["overlap_sec"] is not None
            else current["overlap_sec"]
        )
        next_step = (
            int(raw_input["step_ms"])
            if "step_ms" in raw_input and raw_input["step_ms"] is not None
            else current["step_ms"]
        )
        _validate_stream_params(
            model_id=next_model,
            chunk_size_sec=next_chunk,
            overlap_sec=next_overlap,
            step_ms=next_step,
        )
        updated = self.store.update_global_settings(
            model_id=next_model,
            language=next_lang,
            chunk_size_sec=next_chunk,
            overlap_sec=next_overlap,
            step_ms=next_step,
        )
        self._broadcast_settings(updated)
        self._broadcast_teams()
        return updated

    def create_team(self, raw_input: dict[str, Any]) -> dict[str, Any]:
        name = str(raw_input.get("name") or "").strip()
        if not name:
            raise GraphQLError("Team name is required.")
        color = _normalize_color(raw_input.get("color"))
        d1_raw = raw_input["driver_1"] if "driver_1" in raw_input else raw_input.get("driver1")
        d2_raw = raw_input["driver_2"] if "driver_2" in raw_input else raw_input.get("driver2")
        driver1 = _extract_driver_create_payload(d1_raw or {}, "Driver 1")
        driver2 = _extract_driver_create_payload(d2_raw or {}, "Driver 2")

        team = self.store.create_team(
            name=name,
            color=color,
            driver1=driver1,
            driver2=driver2,
        )
        settings = self.store.get_global_settings()
        enriched = self._enrich_team(team, settings)
        self._broadcast_teams()
        return enriched

    def update_team(self, team_id: str, raw_input: dict[str, Any]) -> dict[str, Any]:
        existing = self.store.get_team(team_id, include_chunks=False)
        if existing is None:
            raise GraphQLError("Team not found.")

        update_name: Any = _UNSET
        update_color: Any = _UNSET
        if "name" in raw_input:
            if raw_input["name"] is None or not str(raw_input["name"]).strip():
                raise GraphQLError("Team name cannot be empty.")
            update_name = str(raw_input["name"]).strip()
        if "color" in raw_input:
            update_color = _normalize_color(raw_input["color"])

        if update_name is not _UNSET or update_color is not _UNSET:
            self.store.update_team(team_id, name=update_name, color=update_color)

        drivers_by_slot = {d["slot"]: d for d in existing["drivers"]}
        for slot, keys in ((1, ("driver_1", "driver1")), (2, ("driver_2", "driver2"))):
            matched_key = next((k for k in keys if k in raw_input), None)
            if matched_key is not None and raw_input[matched_key] is not None:
                driver = drivers_by_slot.get(slot)
                if driver is not None:
                    self._apply_driver_update(driver["id"], raw_input[matched_key])

        updated = self.get_team(team_id)
        assert updated is not None
        self._broadcast_teams()
        return updated

    def _apply_driver_update(self, stream_id: str, raw_input: dict[str, Any]) -> dict[str, Any]:
        existing = self.store.get_driver_stream(stream_id, include_chunks=False)
        if existing is None:
            raise GraphQLError("Driver stream not found.")
        kwargs = _extract_driver_update_kwargs(raw_input)

        # Validate merged effective config if overrides changed
        if not kwargs.get("clear_overrides"):
            merged = {**existing}
            for field in ("model_id", "language", "chunk_size_sec", "overlap_sec", "step_ms"):
                if field in kwargs:
                    merged[field] = kwargs[field]
            settings = self.store.get_global_settings()
            effective = resolve_effective_config(merged, settings)
            _validate_stream_params(
                model_id=effective["model_id"],
                chunk_size_sec=effective["chunk_size_sec"],
                overlap_sec=effective["overlap_sec"],
                step_ms=effective["step_ms"],
            )

        updated = self.store.update_driver_stream(stream_id, **kwargs)
        assert updated is not None
        return updated

    def update_driver_stream(self, stream_id: str, raw_input: dict[str, Any]) -> dict[str, Any]:
        self._apply_driver_update(stream_id, raw_input)
        enriched = self.get_driver_stream(stream_id)
        assert enriched is not None
        self._broadcast_teams()
        return enriched

    def delete_team(self, team_id: str) -> bool:
        existing = self.store.get_team(team_id, include_chunks=False)
        if existing is None:
            return False

        workers_to_join: list[threading.Thread] = []
        procs_to_terminate: list[subprocess.Popen] = []

        with self._lock:
            for driver in existing["drivers"]:
                sid = driver["id"]
                rt = self._runtime_locked(sid)
                rt.deleted = True
                if rt.stop_event is not None:
                    rt.stop_event.set()
                if rt.active_process is not None and rt.active_process.poll() is None:
                    procs_to_terminate.append(rt.active_process)
                if rt.worker_thread is not None and rt.worker_thread.is_alive():
                    workers_to_join.append(rt.worker_thread)

        for proc in procs_to_terminate:
            try:
                proc.terminate()
            except OSError:
                pass

        deadline = time.monotonic() + 6.0
        for worker in workers_to_join:
            remaining = max(0.05, deadline - time.monotonic())
            worker.join(timeout=remaining)

        with self._lock:
            for driver in existing["drivers"]:
                self._runtimes.pop(driver["id"], None)

        deleted = self.store.delete_team(team_id)
        self._broadcast_teams()
        return deleted

    # ---- Playback controls ----

    def _start_driver_internal(self, driver: dict[str, Any], settings: dict[str, Any]) -> None:
        stream_id = driver["id"]
        team_id = driver["team_id"]
        hls_url = (driver.get("hls_url") or "").strip()
        if not hls_url:
            raise GraphQLError(f"No HLS URL configured for {driver['name']}.")

        effective = resolve_effective_config(driver, settings)
        _validate_stream_params(
            model_id=effective["model_id"],
            chunk_size_sec=effective["chunk_size_sec"],
            overlap_sec=effective["overlap_sec"],
            step_ms=effective["step_ms"],
        )

        with self._lock:
            rt = self._runtime_locked(stream_id)
            if self._is_running(rt):
                raise GraphQLError(f"Stream '{driver['name']}' is already running.")

            stop_event = threading.Event()
            rt.deleted = False
            rt.stop_event = stop_event
            rt.active_process = None
            rt.error = None
            rt.status = SessionStatus.LOADING_MODEL

            worker = threading.Thread(
                target=self._run_worker,
                args=(team_id, stream_id, hls_url, effective, stop_event),
                daemon=True,
                name=f"audiolab-stream-{stream_id[:8]}",
            )
            rt.worker_thread = worker
            worker.start()

        self._broadcast_status(team_id, stream_id)

    def _run_worker(
        self,
        team_id: str,
        stream_id: str,
        hls_url: str,
        effective: dict[str, Any],
        stop_event: threading.Event,
    ) -> None:
        final_status = SessionStatus.STOPPED
        error_message: str | None = None
        model_id = effective["model_id"]

        def _set_process(proc: subprocess.Popen | None) -> None:
            with self._lock:
                rt = self._runtimes.get(stream_id)
                if rt is not None:
                    rt.active_process = proc
                stop_requested = stop_event.is_set() or (rt is not None and rt.deleted)
            if proc is not None and stop_requested and proc.poll() is None:
                try:
                    proc.terminate()
                except OSError:
                    pass

        def _on_ready() -> None:
            with self._lock:
                rt = self._runtimes.get(stream_id)
                if rt is None or rt.deleted or stop_event.is_set():
                    return
                rt.status = SessionStatus.STREAMING
            self._broadcast_status(team_id, stream_id)

        def _transcribe_fn(wav_path: str, language: str | None) -> tuple[str, str | None, float]:
            return self.executor.transcribe(model_id, wav_path, language)

        try:
            self.executor.ensure_model(model_id)
            if stop_event.is_set():
                final_status = SessionStatus.STOPPED
            else:
                start_index = self.store.get_next_chunk_index(stream_id)
                for chunk in self._stream_iter_fn(
                    hls_url=hls_url,
                    model_id=model_id,
                    chunk_size_sec=effective["chunk_size_sec"],
                    overlap_sec=effective["overlap_sec"],
                    step_ms=effective["step_ms"],
                    language=effective["language"],
                    transcribe_fn=_transcribe_fn,
                    start_index=start_index,
                    stop_event=stop_event,
                    on_process=_set_process,
                    on_ready=_on_ready,
                ):
                    with self._lock:
                        rt = self._runtimes.get(stream_id)
                        if rt is None or rt.deleted or stop_event.is_set():
                            break
                    saved = self.store.append_chunk(
                        stream_id=stream_id,
                        team_id=team_id,
                        chunk_index=chunk.index,
                        text=chunk.text,
                        language=chunk.language,
                        timestamp=chunk.timestamp,
                        duration_sec=chunk.duration_sec,
                    )
                    self._broadcast_filtered(self._chunk_subscribers, saved)
                final_status = SessionStatus.STOPPED
        except Exception as exc:
            with self._lock:
                rt = self._runtimes.get(stream_id)
                was_deleted = rt is None or rt.deleted
            if stop_event.is_set() or was_deleted:
                final_status = SessionStatus.STOPPED
            else:
                final_status = SessionStatus.ERROR
                error_message = str(exc) or exc.__class__.__name__
        finally:
            should_broadcast = False
            with self._lock:
                rt = self._runtimes.get(stream_id)
                if rt is not None and not rt.deleted:
                    rt.active_process = None
                    rt.worker_thread = None
                    rt.stop_event = None
                    rt.status = final_status
                    rt.error = error_message
                    should_broadcast = True
            if should_broadcast:
                self._broadcast_status(team_id, stream_id)

    def start_driver_stream(self, stream_id: str) -> dict[str, Any]:
        driver = self.store.get_driver_stream(stream_id, include_chunks=False)
        if driver is None:
            raise GraphQLError("Driver stream not found.")
        settings = self.store.get_global_settings()
        self._start_driver_internal(driver, settings)
        enriched = self.get_driver_stream(stream_id)
        assert enriched is not None
        return enriched

    def _signal_stop(self, stream_ids: list[str]) -> tuple[list[threading.Thread], list[subprocess.Popen], list[tuple[str, str]]]:
        workers: list[threading.Thread] = []
        procs: list[subprocess.Popen] = []
        to_broadcast: list[tuple[str, str]] = []

        with self._lock:
            for sid in stream_ids:
                rt = self._runtimes.get(sid)
                if rt is None:
                    continue
                if rt.stop_event is not None:
                    rt.stop_event.set()
                if rt.active_process is not None and rt.active_process.poll() is None:
                    procs.append(rt.active_process)
                if rt.worker_thread is not None and rt.worker_thread.is_alive():
                    rt.status = SessionStatus.STOPPING
                    workers.append(rt.worker_thread)
                    driver = self.store.get_driver_stream(sid, include_chunks=False)
                    if driver is not None:
                        to_broadcast.append((driver["team_id"], sid))

        for proc in procs:
            try:
                proc.terminate()
            except OSError:
                pass

        return workers, procs, to_broadcast

    def stop_driver_stream(self, stream_id: str, wait: bool = False) -> dict[str, Any]:
        driver = self.store.get_driver_stream(stream_id, include_chunks=False)
        if driver is None:
            raise GraphQLError("Driver stream not found.")

        workers, _, to_broadcast = self._signal_stop([stream_id])
        for team_id, sid in to_broadcast:
            self._broadcast_status(team_id, sid)
        if wait:
            for worker in workers:
                worker.join(timeout=6.0)

        enriched = self.get_driver_stream(stream_id)
        assert enriched is not None
        return enriched

    def start_team(self, team_id: str) -> dict[str, Any]:
        team = self.store.get_team(team_id, include_chunks=False)
        if team is None:
            raise GraphQLError("Team not found.")
        settings = self.store.get_global_settings()

        candidates = [d for d in team["drivers"] if (d.get("hls_url") or "").strip()]
        if not candidates:
            raise GraphQLError(f"Team '{team['name']}' has no driver HLS URLs configured.")

        for driver in candidates:
            with self._lock:
                already_running = self._is_running(self._runtimes.get(driver["id"]))
            if not already_running:
                self._start_driver_internal(driver, settings)

        enriched = self.get_team(team_id)
        assert enriched is not None
        return enriched

    def stop_team(self, team_id: str, wait: bool = False) -> dict[str, Any]:
        team = self.store.get_team(team_id, include_chunks=False)
        if team is None:
            raise GraphQLError("Team not found.")
        stream_ids = [d["id"] for d in team["drivers"]]
        workers, _, to_broadcast = self._signal_stop(stream_ids)
        for tid, sid in to_broadcast:
            self._broadcast_status(tid, sid)
        if wait:
            deadline = time.monotonic() + 6.0
            for worker in workers:
                worker.join(timeout=max(0.05, deadline - time.monotonic()))
        enriched = self.get_team(team_id)
        assert enriched is not None
        return enriched

    def start_all(self) -> list[dict[str, Any]]:
        teams = self.store.list_teams(include_chunks=False)
        settings = self.store.get_global_settings()
        for team in teams:
            for driver in team["drivers"]:
                if not (driver.get("hls_url") or "").strip():
                    continue
                with self._lock:
                    already_running = self._is_running(self._runtimes.get(driver["id"]))
                if not already_running:
                    self._start_driver_internal(driver, settings)
        return self.list_teams()

    def stop_all(self, wait: bool = False) -> list[dict[str, Any]]:
        with self._lock:
            stream_ids = list(self._runtimes.keys())
        workers, _, to_broadcast = self._signal_stop(stream_ids)
        for tid, sid in to_broadcast:
            self._broadcast_status(tid, sid)
        if wait:
            deadline = time.monotonic() + 6.0
            for worker in workers:
                worker.join(timeout=max(0.05, deadline - time.monotonic()))
        return self.list_teams()

    def shutdown(self) -> None:
        self.stop_all(wait=True)
        self.executor.shutdown()

    # ---- Clear transcripts ----

    def clear_driver_chunks(self, stream_id: str) -> dict[str, Any]:
        driver = self.store.get_driver_stream(stream_id, include_chunks=False)
        if driver is None:
            raise GraphQLError("Driver stream not found.")
        self.store.clear_stream_chunks(stream_id)
        with self._lock:
            rt = self._runtimes.get(stream_id)
            if rt is not None and not self._is_running(rt) and rt.status in (
                SessionStatus.STOPPED,
                SessionStatus.ERROR,
            ):
                rt.status = SessionStatus.IDLE
                rt.error = None
        enriched = self.get_driver_stream(stream_id)
        assert enriched is not None
        self._broadcast_status(driver["team_id"], stream_id)
        self._broadcast_teams()
        return enriched

    def clear_team_chunks(self, team_id: str) -> dict[str, Any]:
        team = self.store.get_team(team_id, include_chunks=False)
        if team is None:
            raise GraphQLError("Team not found.")
        self.store.clear_team_chunks(team_id)
        with self._lock:
            for driver in team["drivers"]:
                rt = self._runtimes.get(driver["id"])
                if rt is not None and not self._is_running(rt) and rt.status in (
                    SessionStatus.STOPPED,
                    SessionStatus.ERROR,
                ):
                    rt.status = SessionStatus.IDLE
                    rt.error = None
        enriched = self.get_team(team_id)
        assert enriched is not None
        for driver in team["drivers"]:
            self._broadcast_status(team_id, driver["id"])
        self._broadcast_teams()
        return enriched

    # ---- Subscriptions ----

    async def subscribe_chunks(
        self,
        *,
        team_id: str | None = None,
        stream_id: str | None = None,
    ) -> AsyncGenerator[dict[str, Any], None]:
        loop = asyncio.get_running_loop()
        sub = _FilteredSubscription(queue=asyncio.Queue(), team_id=team_id, stream_id=stream_id)
        with self._lock:
            self._loop = loop
            self._chunk_subscribers.add(sub)
        try:
            while True:
                yield await sub.queue.get()
        finally:
            with self._lock:
                self._chunk_subscribers.discard(sub)

    async def subscribe_status(
        self,
        *,
        team_id: str | None = None,
        stream_id: str | None = None,
    ) -> AsyncGenerator[dict[str, Any], None]:
        loop = asyncio.get_running_loop()
        sub = _FilteredSubscription(queue=asyncio.Queue(), team_id=team_id, stream_id=stream_id)
        with self._lock:
            self._loop = loop
            self._status_subscribers.add(sub)
        try:
            while True:
                yield await sub.queue.get()
        finally:
            with self._lock:
                self._status_subscribers.discard(sub)

    async def subscribe_teams(self) -> AsyncGenerator[list[dict[str, Any]], None]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[list[dict[str, Any]]] = asyncio.Queue()
        with self._lock:
            self._loop = loop
            self._teams_subscribers.add(queue)
        try:
            yield self.list_teams()
            while True:
                yield await queue.get()
        finally:
            with self._lock:
                self._teams_subscribers.discard(queue)

    async def subscribe_settings(self) -> AsyncGenerator[dict[str, Any], None]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        with self._lock:
            self._loop = loop
            self._settings_subscribers.add(queue)
        try:
            yield self.get_settings()
            while True:
                yield await queue.get()
        finally:
            with self._lock:
                self._settings_subscribers.discard(queue)


def _create_default_manager() -> MultiStreamManager:
    db_path = Path(os.environ.get("AUDIOLAB_DB_PATH", str(DEFAULT_DB_PATH)))
    return MultiStreamManager(store=AudioLabStore(db_path))


manager = _create_default_manager()

query = QueryType()
mutation = MutationType()
subscription = SubscriptionType()
session_status_enum = EnumType("SessionStatus", SessionStatus)


@query.field("teams")
def resolve_teams(*_args: Any) -> list[dict[str, Any]]:
    return manager.list_teams()


@query.field("team")
def resolve_team(*_args: Any, id: str) -> dict[str, Any] | None:
    return manager.get_team(id)


@query.field("driverStream")
def resolve_driver_stream(*_args: Any, id: str) -> dict[str, Any] | None:
    return manager.get_driver_stream(id)


@query.field("settings")
def resolve_settings(*_args: Any) -> dict[str, Any]:
    return manager.get_settings()


@query.field("inferenceQueueDepth")
def resolve_inference_queue_depth(*_args: Any) -> int:
    return manager.executor.queue_depth


@mutation.field("updateSettings")
def resolve_update_settings(*_args: Any, input: dict[str, Any]) -> dict[str, Any]:
    return manager.update_settings(input)


@mutation.field("createTeam")
def resolve_create_team(*_args: Any, input: dict[str, Any]) -> dict[str, Any]:
    return manager.create_team(input)


@mutation.field("updateTeam")
def resolve_update_team(*_args: Any, id: str, input: dict[str, Any]) -> dict[str, Any]:
    return manager.update_team(id, input)


@mutation.field("deleteTeam")
def resolve_delete_team(*_args: Any, id: str) -> bool:
    return manager.delete_team(id)


@mutation.field("updateDriverStream")
def resolve_update_driver_stream(*_args: Any, id: str, input: dict[str, Any]) -> dict[str, Any]:
    return manager.update_driver_stream(id, input)


@mutation.field("startDriverStream")
def resolve_start_driver_stream(*_args: Any, id: str) -> dict[str, Any]:
    return manager.start_driver_stream(id)


@mutation.field("stopDriverStream")
def resolve_stop_driver_stream(*_args: Any, id: str) -> dict[str, Any]:
    return manager.stop_driver_stream(id)


@mutation.field("startTeam")
def resolve_start_team(*_args: Any, id: str) -> dict[str, Any]:
    return manager.start_team(id)


@mutation.field("stopTeam")
def resolve_stop_team(*_args: Any, id: str) -> dict[str, Any]:
    return manager.stop_team(id)


@mutation.field("startAll")
def resolve_start_all(*_args: Any) -> list[dict[str, Any]]:
    return manager.start_all()


@mutation.field("stopAll")
def resolve_stop_all(*_args: Any) -> list[dict[str, Any]]:
    return manager.stop_all()


@mutation.field("clearDriverChunks")
def resolve_clear_driver_chunks(*_args: Any, id: str) -> dict[str, Any]:
    return manager.clear_driver_chunks(id)


@mutation.field("clearTeamChunks")
def resolve_clear_team_chunks(*_args: Any, id: str) -> dict[str, Any]:
    return manager.clear_team_chunks(id)


@subscription.source("chunkAdded")
async def chunk_added_source(
    *_args: Any,
    team_id: str | None = None,
    stream_id: str | None = None,
) -> AsyncGenerator[dict[str, Any], None]:
    async for chunk in manager.subscribe_chunks(team_id=team_id, stream_id=stream_id):
        yield chunk


@subscription.field("chunkAdded")
def resolve_chunk_added(chunk: dict[str, Any], *_args: Any, **_kwargs: Any) -> dict[str, Any]:
    return chunk


@subscription.source("streamStatusUpdated")
async def stream_status_updated_source(
    *_args: Any,
    team_id: str | None = None,
    stream_id: str | None = None,
) -> AsyncGenerator[dict[str, Any], None]:
    async for event in manager.subscribe_status(team_id=team_id, stream_id=stream_id):
        yield event


@subscription.field("streamStatusUpdated")
def resolve_stream_status_updated(
    event: dict[str, Any],
    *_args: Any,
    **_kwargs: Any,
) -> dict[str, Any]:
    return event


@subscription.source("teamsChanged")
async def teams_changed_source(*_args: Any) -> AsyncGenerator[list[dict[str, Any]], None]:
    async for teams in manager.subscribe_teams():
        yield teams


@subscription.field("teamsChanged")
def resolve_teams_changed(teams: list[dict[str, Any]], *_args: Any) -> list[dict[str, Any]]:
    return teams


@subscription.source("settingsUpdated")
async def settings_updated_source(*_args: Any) -> AsyncGenerator[dict[str, Any], None]:
    async for settings in manager.subscribe_settings():
        yield settings


@subscription.field("settingsUpdated")
def resolve_settings_updated(settings: dict[str, Any], *_args: Any) -> dict[str, Any]:
    return settings


type_defs = load_schema_from_path(str(SCHEMA_PATH))
schema = make_executable_schema(
    type_defs,
    query,
    mutation,
    subscription,
    session_status_enum,
    convert_names_case=True,
)

graphql_app = GraphQL(
    schema,
    debug=False,
    explorer=ExplorerGraphiQL(title="AudioLab GraphQL"),
    websocket_handler=GraphQLTransportWSHandler(),
)


async def health(_request: Any) -> JSONResponse:
    return JSONResponse(manager.get_health_snapshot())


@asynccontextmanager
async def lifespan(_app: Starlette) -> AsyncGenerator[None, None]:
    manager.set_loop(asyncio.get_running_loop())
    try:
        yield
    finally:
        manager.shutdown()


routes: list[Any] = [
    Route("/health", health, methods=["GET"]),
    Route("/graphql", graphql_app.handle_request, methods=["GET", "POST", "OPTIONS"]),
    WebSocketRoute("/graphql", graphql_app.handle_websocket),
]

if FRONTEND_DIST_DIR.exists():
    routes.append(Mount("/", app=StaticFiles(directory=str(FRONTEND_DIST_DIR), html=True)))

app = Starlette(
    routes=routes,
    middleware=[
        Middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["*"],
        )
    ],
    lifespan=lifespan,
)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("server:app", host="127.0.0.1", port=8000, reload=False)

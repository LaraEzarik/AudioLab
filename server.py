from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import asdict
from enum import Enum
from pathlib import Path
import subprocess
import threading
from typing import TYPE_CHECKING, Any, AsyncGenerator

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

from main import TranscriptionChunk, iter_transcribe_hls_stream

if TYPE_CHECKING:
    from mlx_qwen3_asr import Session

BASE_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = BASE_DIR / "schema.graphql"
FRONTEND_DIST_DIR = BASE_DIR / "frontend" / "dist"


class SessionStatus(str, Enum):
    IDLE = "IDLE"
    LOADING_MODEL = "LOADING_MODEL"
    STREAMING = "STREAMING"
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"
    ERROR = "ERROR"


class TranscriptionManager:
    """Thread-safe bridge between main.py's blocking stream generator and Ariadne subscriptions."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._chunk_subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self._session_subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

        self._status: SessionStatus = SessionStatus.IDLE
        self._hls_url: str | None = None
        self._model_id: str = "Qwen/Qwen3-ASR-0.6B"
        self._language: str | None = "English"
        self._chunk_size_sec: float = 4.0
        self._overlap_sec: float = 0.5
        self._step_ms: int = 200
        self._error: str | None = None
        self._chunks: list[dict[str, Any]] = []

        self._stop_event: threading.Event | None = None
        self._active_process: subprocess.Popen | None = None
        self._worker_thread: threading.Thread | None = None
        self._model_cache: dict[str, Session] = {}
        self._model_lock = threading.Lock()

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        with self._lock:
            self._loop = loop

    def _is_running_locked(self) -> bool:
        return self._worker_thread is not None and self._worker_thread.is_alive()

    def _snapshot_locked(self) -> dict[str, Any]:
        chunks_copy = [dict(c) for c in self._chunks]
        return {
            "is_running": self._is_running_locked(),
            "status": self._status,
            "hls_url": self._hls_url,
            "model_id": self._model_id,
            "language": self._language,
            "chunk_size_sec": self._chunk_size_sec,
            "overlap_sec": self._overlap_sec,
            "step_ms": self._step_ms,
            "error": self._error,
            "chunks": chunks_copy,
            "full_text": " ".join(c["text"] for c in chunks_copy),
        }

    def get_session(self) -> dict[str, Any]:
        with self._lock:
            return self._snapshot_locked()

    def get_chunks(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(c) for c in self._chunks]

    def _broadcast(
        self,
        subscribers: set[asyncio.Queue[dict[str, Any]]],
        payload: dict[str, Any],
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

    def _broadcast_session(self) -> None:
        self._broadcast(self._session_subscribers, self.get_session())

    def _set_process(self, proc: subprocess.Popen | None) -> None:
        with self._lock:
            self._active_process = proc
            stop_requested = self._stop_event is not None and self._stop_event.is_set()
        if proc is not None and stop_requested and proc.poll() is None:
            proc.terminate()

    def _get_or_load_model(self, model_id: str) -> Session:
        with self._model_lock:
            cached = self._model_cache.get(model_id)
            if cached is not None:
                return cached
            from mlx_qwen3_asr import Session

            loaded = Session(model=model_id)
            self._model_cache[model_id] = loaded
            return loaded

    def start(
        self,
        hls_url: str,
        model_id: str = "Qwen/Qwen3-ASR-0.6B",
        chunk_size_sec: float = 4.0,
        overlap_sec: float = 0.5,
        step_ms: int = 200,
        language: str | None = "English",
    ) -> dict[str, Any]:
        clean_url = hls_url.strip()
        if not clean_url:
            raise GraphQLError("HLS URL is required.")
        clean_model = model_id.strip()
        if not clean_model:
            raise GraphQLError("Model ID is required.")
        if chunk_size_sec <= 0:
            raise GraphQLError("Chunk size must be greater than 0 seconds.")
        if overlap_sec < 0 or overlap_sec >= chunk_size_sec:
            raise GraphQLError("Overlap must be >= 0 and less than chunk size.")
        if step_ms < 50:
            raise GraphQLError("Step size must be at least 50 ms.")

        clean_language = language.strip() if language else None
        if clean_language == "":
            clean_language = None

        with self._lock:
            if self._is_running_locked():
                raise GraphQLError("A transcription session is already running. Stop it first.")

            stop_event = threading.Event()
            self._stop_event = stop_event
            self._hls_url = clean_url
            self._model_id = clean_model
            self._language = clean_language
            self._chunk_size_sec = float(chunk_size_sec)
            self._overlap_sec = float(overlap_sec)
            self._step_ms = int(step_ms)
            self._error = None
            self._chunks = []
            self._status = SessionStatus.LOADING_MODEL

            worker = threading.Thread(
                target=self._run_worker,
                args=(
                    clean_url,
                    clean_model,
                    float(chunk_size_sec),
                    float(overlap_sec),
                    int(step_ms),
                    clean_language,
                    stop_event,
                ),
                daemon=True,
                name="audiolab-transcriber",
            )
            self._worker_thread = worker
            worker.start()
            snapshot = self._snapshot_locked()

        self._broadcast(self._session_subscribers, snapshot)
        return snapshot

    def _run_worker(
        self,
        hls_url: str,
        model_id: str,
        chunk_size_sec: float,
        overlap_sec: float,
        step_ms: int,
        language: str | None,
        stop_event: threading.Event,
    ) -> None:
        final_status = SessionStatus.STOPPED
        error_message: str | None = None

        def _on_ready() -> None:
            with self._lock:
                if stop_event.is_set():
                    return
                self._status = SessionStatus.STREAMING
            self._broadcast_session()

        try:
            asr_session = self._get_or_load_model(model_id)
            if stop_event.is_set():
                final_status = SessionStatus.STOPPED
            else:
                for chunk in iter_transcribe_hls_stream(
                    hls_url=hls_url,
                    model_id=model_id,
                    chunk_size_sec=chunk_size_sec,
                    overlap_sec=overlap_sec,
                    step_ms=step_ms,
                    language=language,
                    session=asr_session,
                    stop_event=stop_event,
                    on_process=self._set_process,
                    on_ready=_on_ready,
                ):
                    payload = self._serialize_chunk(chunk)
                    with self._lock:
                        self._chunks.append(payload)
                        session_snapshot = self._snapshot_locked()
                    self._broadcast(self._chunk_subscribers, payload)
                    self._broadcast(self._session_subscribers, session_snapshot)
                final_status = SessionStatus.STOPPED
        except Exception as exc:
            if stop_event.is_set():
                final_status = SessionStatus.STOPPED
            else:
                final_status = SessionStatus.ERROR
                error_message = str(exc) or exc.__class__.__name__
        finally:
            with self._lock:
                self._active_process = None
                self._worker_thread = None
                self._stop_event = None
                self._status = final_status
                self._error = error_message
                snapshot = self._snapshot_locked()
            self._broadcast(self._session_subscribers, snapshot)

    @staticmethod
    def _serialize_chunk(chunk: TranscriptionChunk) -> dict[str, Any]:
        return asdict(chunk)

    def stop(self, wait: bool = False) -> dict[str, Any]:
        with self._lock:
            worker = self._worker_thread
            stop_event = self._stop_event
            proc = self._active_process
            if stop_event is not None:
                stop_event.set()
            if worker is not None and worker.is_alive():
                self._status = SessionStatus.STOPPING
            snapshot = self._snapshot_locked()

        if proc is not None and proc.poll() is None:
            proc.terminate()

        if wait and worker is not None and worker.is_alive():
            worker.join(timeout=6)
            return self.get_session()

        self._broadcast(self._session_subscribers, snapshot)
        return snapshot

    def clear_chunks(self) -> dict[str, Any]:
        with self._lock:
            self._chunks = []
            if not self._is_running_locked() and self._status in (
                SessionStatus.STOPPED,
                SessionStatus.ERROR,
            ):
                self._status = SessionStatus.IDLE
                self._error = None
            snapshot = self._snapshot_locked()

        self._broadcast(self._session_subscribers, snapshot)
        return snapshot

    async def subscribe_chunks(self) -> AsyncGenerator[dict[str, Any], None]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        with self._lock:
            self._loop = loop
            self._chunk_subscribers.add(queue)
        try:
            while True:
                yield await queue.get()
        finally:
            with self._lock:
                self._chunk_subscribers.discard(queue)

    async def subscribe_session(self) -> AsyncGenerator[dict[str, Any], None]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        with self._lock:
            self._loop = loop
            self._session_subscribers.add(queue)
        try:
            yield self.get_session()
            while True:
                yield await queue.get()
        finally:
            with self._lock:
                self._session_subscribers.discard(queue)


manager = TranscriptionManager()

query = QueryType()
mutation = MutationType()
subscription = SubscriptionType()
session_status_enum = EnumType("SessionStatus", SessionStatus)


@query.field("session")
def resolve_session(*_args: Any) -> dict[str, Any]:
    return manager.get_session()


@query.field("chunks")
def resolve_chunks(*_args: Any) -> list[dict[str, Any]]:
    return manager.get_chunks()


@mutation.field("startTranscription")
def resolve_start_transcription(
    *_args: Any,
    hls_url: str,
    model_id: str = "Qwen/Qwen3-ASR-0.6B",
    chunk_size_sec: float = 4.0,
    overlap_sec: float = 0.5,
    step_ms: int = 200,
    language: str | None = "English",
) -> dict[str, Any]:
    return manager.start(
        hls_url=hls_url,
        model_id=model_id,
        chunk_size_sec=chunk_size_sec,
        overlap_sec=overlap_sec,
        step_ms=step_ms,
        language=language,
    )


@mutation.field("stopTranscription")
def resolve_stop_transcription(*_args: Any) -> dict[str, Any]:
    return manager.stop(wait=False)


@mutation.field("clearChunks")
def resolve_clear_chunks(*_args: Any) -> dict[str, Any]:
    return manager.clear_chunks()


@subscription.source("chunkAdded")
async def chunk_added_source(*_args: Any) -> AsyncGenerator[dict[str, Any], None]:
    async for chunk in manager.subscribe_chunks():
        yield chunk


@subscription.field("chunkAdded")
def resolve_chunk_added(chunk: dict[str, Any], *_args: Any) -> dict[str, Any]:
    return chunk


@subscription.source("sessionUpdated")
async def session_updated_source(*_args: Any) -> AsyncGenerator[dict[str, Any], None]:
    async for session_state in manager.subscribe_session():
        yield session_state


@subscription.field("sessionUpdated")
def resolve_session_updated(session_state: dict[str, Any], *_args: Any) -> dict[str, Any]:
    return session_state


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
    session_state = manager.get_session()
    return JSONResponse(
        {
            "ok": True,
            "status": session_state["status"].value,
            "chunks": len(session_state["chunks"]),
        }
    )


@asynccontextmanager
async def lifespan(_app: Starlette) -> AsyncGenerator[None, None]:
    manager.set_loop(asyncio.get_running_loop())
    try:
        yield
    finally:
        manager.stop(wait=True)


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

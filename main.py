from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import subprocess
import tempfile
import threading
import time
from typing import TYPE_CHECKING, Callable, Iterator
import wave
import numpy as np

if TYPE_CHECKING:
    from mlx_qwen3_asr import Session  # pip install mlx-qwen3-asr

SAMPLE_RATE = 16000
BYTES_PER_SAMPLE = 2  # int16 / s16le


@dataclass(frozen=True)
class TranscriptionChunk:
    index: int
    text: str
    language: str | None
    timestamp: str
    duration_sec: float


def hls_pcm_chunks(
    hls_url: str,
    step_ms: int = 200,
    stop_event: threading.Event | None = None,
    on_process: Callable[[subprocess.Popen | None], None] | None = None,
) -> Iterator[bytes]:
    """Demux/decode an HLS (.m3u8) stream via ffmpeg into 16kHz mono s16le PCM chunks."""
    clean_url = hls_url.replace("%22", "")
    chunk_bytes = int(SAMPLE_RATE * (step_ms / 1000.0)) * BYTES_PER_SAMPLE

    cmd = [
        "ffmpeg",
        "-nostdin",
        "-loglevel", "error",
        "-re",
        "-i", clean_url,
        "-vn",
        "-ac", "1",
        "-ar", str(SAMPLE_RATE),
        "-f", "s16le",
        "pipe:1",
    ]

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        bufsize=chunk_bytes * 4,
    )
    if on_process is not None:
        on_process(proc)

    try:
        assert proc.stdout is not None
        while True:
            if stop_event is not None and stop_event.is_set():
                break
            data = proc.stdout.read(chunk_bytes)
            if not data:
                break
            yield data
    finally:
        was_stopped = stop_event is not None and stop_event.is_set()
        if proc.poll() is None:
            proc.terminate()
        if proc.stdout:
            proc.stdout.close()
        stderr_out = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        try:
            rc = proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            rc = proc.wait()
        if on_process is not None:
            on_process(None)
        if not was_stopped and rc not in (0, -15, 255):
            detail = stderr_out.strip()
            print(f"\n[ffmpeg warning/error rc={rc}]: {detail}")
            if detail:
                raise RuntimeError(f"ffmpeg exited with code {rc}: {detail}")


def pcm_bytes_to_16k_mono_float32(pcm_bytes: bytes) -> np.ndarray:
    samples = np.frombuffer(pcm_bytes, dtype=np.int16)
    return (samples.astype(np.float32) / 32768.0).clip(-1.0, 1.0)


def _write_wav_temp(samples_f32: np.ndarray, path: str) -> None:
    pcm_i16 = (samples_f32 * 32767.0).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(BYTES_PER_SAMPLE)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm_i16.tobytes())


def iter_transcribe_hls_stream(
    hls_url: str,
    model_id: str = "Qwen/Qwen3-ASR-0.6B",
    chunk_size_sec: float = 4.0,
    overlap_sec: float = 0.5,
    step_ms: int = 200,
    language: str | None = "English",
    *,
    session: Session | None = None,
    transcribe_fn: Callable[[str, str | None], tuple[str, str | None, float]] | None = None,
    start_index: int = 0,
    stop_event: threading.Event | None = None,
    on_process: Callable[[subprocess.Popen | None], None] | None = None,
    on_ready: Callable[[], None] | None = None,
) -> Iterator[TranscriptionChunk]:
    """Yield live transcription chunks from an HLS stream."""
    asr_session: Session | None = None
    if transcribe_fn is None:
        if session is None:
            from mlx_qwen3_asr import Session  # lazy import so Metal loads only when transcribing

            asr_session = Session(model=model_id)  # keeps weights loaded in MLX memory
        else:
            asr_session = session
    if on_ready is not None:
        on_ready()

    target_len = int(SAMPLE_RATE * chunk_size_sec)
    overlap_len = int(SAMPLE_RATE * overlap_sec)
    buffer = np.empty(0, dtype=np.float32)
    chunk_index = start_index

    with tempfile.NamedTemporaryFile(suffix=".wav") as tmp_wav:
        for raw_pcm in hls_pcm_chunks(
            hls_url,
            step_ms=step_ms,
            stop_event=stop_event,
            on_process=on_process,
        ):
            if stop_event is not None and stop_event.is_set():
                break
            wav_16k = pcm_bytes_to_16k_mono_float32(raw_pcm)
            buffer = np.concatenate([buffer, wav_16k])

            if len(buffer) >= target_len:
                _write_wav_temp(buffer, tmp_wav.name)
                if transcribe_fn is not None:
                    raw_text, detected_lang, elapsed = transcribe_fn(tmp_wav.name, language)
                    text = (raw_text or "").strip()
                    out_language = detected_lang or language
                else:
                    assert asr_session is not None
                    started = time.perf_counter()
                    result = asr_session.transcribe(tmp_wav.name, language=language)
                    elapsed = time.perf_counter() - started
                    text = (result.text or "").strip()
                    out_language = result.language or language
                if stop_event is not None and stop_event.is_set():
                    break
                if text:
                    chunk_index += 1
                    yield TranscriptionChunk(
                        index=chunk_index,
                        text=text,
                        language=out_language,
                        timestamp=datetime.now(timezone.utc).isoformat(),
                        duration_sec=round(elapsed, 3),
                    )
                buffer = buffer[-overlap_len:] if overlap_len > 0 else np.empty(0, dtype=np.float32)


def transcribe_hls_stream(
    hls_url: str,
    model_id: str = "Qwen/Qwen3-ASR-0.6B",
    chunk_size_sec: float = 4.0,
    overlap_sec: float = 0.5,
    step_ms: int = 200,
    language: str | None = "English",
) -> str:
    transcript_parts: list[str] = []

    try:
        for chunk in iter_transcribe_hls_stream(
            hls_url=hls_url,
            model_id=model_id,
            chunk_size_sec=chunk_size_sec,
            overlap_sec=overlap_sec,
            step_ms=step_ms,
            language=language,
        ):
            transcript_parts.append(chunk.text)
            print(f"\r[chunk] ({chunk.language or 'auto'}) {chunk.text}", flush=True)
    except KeyboardInterrupt:
        print("\n[stopped by user]")

    full_text = " ".join(transcript_parts)
    print(f"\n[final] {full_text}")
    return full_text


if __name__ == "__main__":
    HLS_URL = "https://example.com/media.m3u8"
    transcribe_hls_stream(HLS_URL)
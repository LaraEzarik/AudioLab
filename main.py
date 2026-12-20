import subprocess
import tempfile
import wave
import numpy as np
from mlx_qwen3_asr import Session  # pip install mlx-qwen3-asr

SAMPLE_RATE = 16000
BYTES_PER_SAMPLE = 2  # int16 / s16le


def hls_pcm_chunks(hls_url: str, step_ms: int = 200):
    """Demux/decode an HLS (.m3u8) stream via ffmpeg into 16kHz mono s16le PCM chunks."""
    clean_url = hls_url.replace("%22", "")
    chunk_bytes = int(SAMPLE_RATE * (step_ms / 1000.0)) * BYTES_PER_SAMPLE

    cmd = [
        "ffmpeg",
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

    try:
        assert proc.stdout is not None
        while True:
            data = proc.stdout.read(chunk_bytes)
            if not data:
                break
            yield data
    finally:
        if proc.stdout:
            proc.stdout.close()
        stderr_out = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        rc = proc.wait()
        if rc not in (0, -15, 255) and stderr_out.strip():
            print(f"\n[ffmpeg warning/error rc={rc}]: {stderr_out.strip()}")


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


def transcribe_hls_stream(
    hls_url: str,
    model_id: str = "Qwen/Qwen3-ASR-0.6B",
    chunk_size_sec: float = 4.0,
    overlap_sec: float = 0.5,
    step_ms: int = 200,
    language: str | None = "English",
) -> str:
    session = Session(model=model_id)  # keeps weights loaded in MLX memory

    target_len = int(SAMPLE_RATE * chunk_size_sec)
    overlap_len = int(SAMPLE_RATE * overlap_sec)
    buffer = np.empty(0, dtype=np.float32)
    transcript_parts: list[str] = []

    try:
        with tempfile.NamedTemporaryFile(suffix=".wav") as tmp_wav:
            for raw_pcm in hls_pcm_chunks(hls_url, step_ms=step_ms):
                wav_16k = pcm_bytes_to_16k_mono_float32(raw_pcm)
                buffer = np.concatenate([buffer, wav_16k])

                if len(buffer) >= target_len:
                    _write_wav_temp(buffer, tmp_wav.name)
                    result = session.transcribe(tmp_wav.name, language=language)
                    text = (result.text or "").strip()
                    if text:
                        transcript_parts.append(text)
                        print(f"\r[chunk] ({result.language or language or 'auto'}) {text}", flush=True)
                    buffer = buffer[-overlap_len:] if overlap_len > 0 else np.empty(0, dtype=np.float32)
    except KeyboardInterrupt:
        print("\n[stopped by user]")

    full_text = " ".join(transcript_parts)
    print(f"\n[final] {full_text}")
    return full_text


if __name__ == "__main__":
    HLS_URL = "https://example.com/media.m3u8"
    transcribe_hls_stream(HLS_URL)
import asyncio

async def stream_hls_pcm(hls_url: str, chunk_bytes: int = 32000):  # 1s @ 16kHz mono s16le
    cmd = [
        "ffmpeg", "-nostdin", "-loglevel", "error",
        "-i", hls_url,
        "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1",
    ]
    proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE)
    try:
        while True:
            data = await proc.stdout.read(chunk_bytes)
            if not data:
                break
            yield data
    finally:
        proc.kill()
        await proc.wait()

async def main(hls_url: str):
    async for pcm_chunk in stream_hls_pcm(hls_url):
        # Send `pcm_chunk` to your WebSocket (qwen-audio-3.1-asr-flash-streaming)
        # or append to your local Qwen3-ASR streaming buffer.
        _ = pcm_chunk
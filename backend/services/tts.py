import base64
import os
import threading

import dashscope
from dashscope.audio.qwen_tts_realtime import AudioFormat, QwenTtsRealtime, QwenTtsRealtimeCallback


def _get_api_key() -> str:
    return os.environ.get("DASHSCOPE_API_KEY", "")


class _Collector(QwenTtsRealtimeCallback):
    """Collects streamed PCM chunks and signals completion via an Event."""

    def __init__(self):
        self._chunks: list[bytes] = []
        self._done = threading.Event()
        self._error: Exception | None = None

    def on_open(self) -> None:
        pass

    def on_close(self, close_status_code, close_msg) -> None:
        # Ensure we unblock wait() if session.finished never arrives.
        self._done.set()

    def on_event(self, response: dict) -> None:
        try:
            t = response.get("type", "")
            if t == "response.audio.delta":
                self._chunks.append(base64.b64decode(response["delta"]))
            elif t == "session.finished":
                self._done.set()
        except Exception as e:
            self._error = e
            self._done.set()

    def wait(self, timeout: float = 30.0) -> bytes:
        if not self._done.wait(timeout=timeout):
            raise TimeoutError("TTS synthesis timed out")
        if self._error:
            raise self._error
        return b"".join(self._chunks)


def synthesize(text: str, voice: str = "Cherry") -> bytes:
    """Return raw PCM bytes (24 kHz, 16-bit, mono) for *text*.

    Raises RuntimeError if the API key is missing.
    Raises TimeoutError if synthesis takes longer than 30 seconds.
    """
    api_key = _get_api_key()
    if not api_key:
        raise RuntimeError("DASHSCOPE_API_KEY not set")

    dashscope.api_key = api_key

    collector = _Collector()
    client = QwenTtsRealtime(
        model="qwen3-tts-instruct-flash-realtime-2026-01-22",
        callback=collector,
    )
    client.connect()
    client.update_session(
        voice=voice,
        response_format=AudioFormat.PCM_24000HZ_MONO_16BIT,
        mode="server_commit",
    )
    client.append_text(text)
    client.finish()
    return collector.wait()

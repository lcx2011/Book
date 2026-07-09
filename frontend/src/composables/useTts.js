// Shared AudioContext — reuse across calls to avoid browser limits.
// 24 kHz matches the PCM_24000HZ_MONO_16BIT format from DashScope.
let _ctx = null;

function getCtx() {
  if (!_ctx || _ctx.state === "closed") {
    _ctx = new AudioContext({ sampleRate: 24000 });
  }
  return _ctx;
}

// Track the in-flight source so we can cancel it on the next speak() call.
let _currentSource = null;

function stopCurrent() {
  if (_currentSource) {
    try { _currentSource.stop(); } catch (_) { /* already stopped */ }
    _currentSource = null;
  }
}

/**
 * useTts — composable that calls the backend TTS endpoint and plays the
 * returned raw PCM audio through the Web Audio API.
 *
 * TTS is an optional enhancement: all errors are swallowed silently so a
 * missing API key or network failure never breaks the quiz flow.
 */
export function useTts() {
  /**
   * Speak *text* aloud.  Cancels any currently playing utterance first.
   * Returns a Promise that resolves when playback starts (not when it ends).
   */
  async function speak(text) {
    if (!text?.trim()) return;

    let arrayBuffer;
    try {
      const res = await fetch("/api/tts/synthesize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      if (!res.ok) return; // e.g. API key not set — fail silently
      arrayBuffer = await res.arrayBuffer();
    } catch {
      return; // network error — fail silently
    }

    if (!arrayBuffer || arrayBuffer.byteLength === 0) return;

    // Convert raw 16-bit little-endian PCM → Float32 samples.
    const int16 = new Int16Array(arrayBuffer);
    const float32 = new Float32Array(int16.length);
    for (let i = 0; i < int16.length; i++) {
      float32[i] = int16[i] / 32768.0;
    }

    const ctx = getCtx();
    if (ctx.state === "suspended") {
      try { await ctx.resume(); } catch { return; }
    }

    const buffer = ctx.createBuffer(1, float32.length, 24000);
    buffer.copyToChannel(float32, 0);

    const source = ctx.createBufferSource();
    source.buffer = buffer;
    source.connect(ctx.destination);
    source.onended = () => {
      if (_currentSource === source) _currentSource = null;
    };

    // Stop any in-flight audio right before starting the new one.
    stopCurrent();
    _currentSource = source;
    source.start();
  }

  /** Stop any currently playing TTS immediately. */
  function stop() {
    stopCurrent();
  }

  return { speak, stop };
}

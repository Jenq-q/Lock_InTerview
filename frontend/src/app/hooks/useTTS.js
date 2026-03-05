// useTTS.js  —  drop-in hook that replaces SpeechSynthesisUtterance
// Fetches WAV from /tts/synthesize and plays via Web Audio API

import { useCallback, useRef } from "react";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export function useTTS() {
  const sourceRef = useRef(null);
  const ctxRef    = useRef(null);

  // Stop any currently playing audio
  const cancel = useCallback(() => {
    try { sourceRef.current?.stop(); } catch(e) {}
    sourceRef.current = null;
  }, []);

  // Speak text — returns a Promise that resolves when audio finishes
  const speak = useCallback((text, voice = null, speed = null) => {
    return new Promise(async (resolve) => {
      cancel();

      try {
        const body = { text };
        if (voice) body.voice = voice;
        if (speed) body.speed = speed;

        const res = await fetch(`${API}/tts/synthesize`, {
          method:  "POST",
          headers: { "Content-Type": "application/json" },
          body:    JSON.stringify(body),
        });

        if (!res.ok) {
          console.error("TTS request failed:", res.status);
          resolve(); return;
        }

        const arrayBuffer = await res.arrayBuffer();

        // Lazy-init AudioContext (must be created after user gesture)
        if (!ctxRef.current || ctxRef.current.state === "closed") {
          ctxRef.current = new (window.AudioContext || window.webkitAudioContext)();
        }
        const ctx = ctxRef.current;
        if (ctx.state === "suspended") await ctx.resume();

        const audioBuffer = await ctx.decodeAudioData(arrayBuffer);
        const source      = ctx.createBufferSource();
        source.buffer     = audioBuffer;
        source.connect(ctx.destination);
        sourceRef.current = source;

        source.onended = () => { sourceRef.current = null; resolve(); };
        source.start(0);

      } catch (err) {
        console.error("TTS playback error:", err);
        resolve();   // never hang the interview flow
      }
    });
  }, [cancel]);

  return { speak, cancel };
}
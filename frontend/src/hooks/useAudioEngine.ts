import { useCallback, useEffect, useRef, useState } from "react";
import { fetchSpeech, type SpeechEngine } from "../services/api";

/**
 * Motor de áudio do JARVIS.
 *
 *  • Fala: divide a resposta em frases, sintetiza no backend (voz neural
 *    online, com reserva na voz neural local) e toca uma frase enquanto já
 *    prepara a próxima. Assim ele começa a falar rápido e com pausas
 *    naturais. O áudio passa por um AnalyserNode para o orbe reagir à voz.
 *    A voz do navegador (robótica) só é usada se o backend não responder.
 *  • Microfone: AnalyserNode para o orbe reagir à sua voz. O áudio é
 *    analisado só no navegador; nada é gravado ou enviado.
 */

export interface SpeakOptions {
  voice: string;
  localVoice: string;
  rate: number;
  pitch: number;
  engine: "auto" | "edge" | "piper";
  volume: number;
  onEnd?: () => void;
}

/** Divide em blocos por frase. O primeiro é curto para o JARVIS começar a falar logo. */
export function splitForSpeech(text: string, maxLen = 260): string[] {
  const sentences = text.replace(/\s+/g, " ").match(/[^.!?…]+(?:[.!?…]+["”')\]]*|$)\s*/g) ?? [text];
  const chunks: string[] = [];
  let cur = "";
  for (const raw of sentences) {
    const s = raw.trim();
    if (!s) continue;
    const limit = chunks.length === 0 ? 140 : maxLen;
    if (cur && (cur + " " + s).length > limit) {
      chunks.push(cur);
      cur = s;
    } else {
      cur = cur ? `${cur} ${s}` : s;
    }
  }
  if (cur) chunks.push(cur);
  return chunks;
}

function pickBrowserVoice(): SpeechSynthesisVoice | null {
  const voices = window.speechSynthesis?.getVoices() ?? [];
  const pt = voices.filter((v) => v.lang.toLowerCase().replace("_", "-").startsWith("pt-br"));
  return (
    pt.find((v) => /natural|online|neural/i.test(v.name)) ??
    pt.find((v) => /google/i.test(v.name)) ??
    pt.find((v) => /francisca|antonio|thalita/i.test(v.name)) ??
    pt[0] ??
    null
  );
}

export function useAudioEngine() {
  const ctxRef = useRef<AudioContext | null>(null);
  const audioElRef = useRef<HTMLAudioElement | null>(null);
  const ttsGainRef = useRef<GainNode | null>(null);
  const micStreamRef = useRef<MediaStream | null>(null);
  const genRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);
  const urlRef = useRef<string | null>(null);
  const endRef = useRef<(() => void) | undefined>(undefined);
  const releaseRef = useRef<(() => void) | null>(null);

  const [ttsAnalyser, setTtsAnalyser] = useState<AnalyserNode | null>(null);
  const [micAnalyser, setMicAnalyser] = useState<AnalyserNode | null>(null);
  const [speaking, setSpeaking] = useState(false);
  const [needsUnlock, setNeedsUnlock] = useState(false);
  const [lastError, setLastError] = useState<string | null>(null);
  const [engine, setEngine] = useState<SpeechEngine | null>(null);

  /** Cria o grafo de áudio. Deve ser chamado após um gesto do usuário. */
  const ensureContext = useCallback(() => {
    if (!ctxRef.current) {
      const ctx = new AudioContext();
      const el = new Audio();
      const src = ctx.createMediaElementSource(el);
      const gain = ctx.createGain();
      const an = ctx.createAnalyser();
      an.fftSize = 512;
      an.smoothingTimeConstant = 0.7;
      an.minDecibels = -85;
      an.maxDecibels = -10;
      src.connect(gain);
      gain.connect(an);
      an.connect(ctx.destination);
      ctxRef.current = ctx;
      audioElRef.current = el;
      ttsGainRef.current = gain;
      setTtsAnalyser(an);
    }
    return ctxRef.current;
  }, []);

  const unlock = useCallback(async () => {
    const ctx = ensureContext();
    if (ctx.state === "suspended") {
      try {
        await ctx.resume();
      } catch {
        /* precisa de gesto */
      }
    }
    setNeedsUnlock(ctx.state !== "running");
  }, [ensureContext]);

  // Qualquer clique ou tecla libera o áudio (política de reprodução automática dos navegadores).
  useEffect(() => {
    const handler = () => void unlock();
    window.addEventListener("pointerdown", handler);
    window.addEventListener("keydown", handler);
    return () => {
      window.removeEventListener("pointerdown", handler);
      window.removeEventListener("keydown", handler);
    };
  }, [unlock]);

  const finish = useCallback((gen: number) => {
    if (gen !== genRef.current) return;
    setSpeaking(false);
    const cb = endRef.current;
    endRef.current = undefined;
    cb?.();
  }, []);

  // ---------------------------------------------------------------- fila de fala
  // Frases entram na fila (inclusive enquanto a IA ainda está gerando o resto) e são
  // tocadas em ordem; a próxima já é sintetizada enquanto a atual toca.
  const queueRef = useRef<string[]>([]);
  const runningRef = useRef(false);
  const holdRef = useRef(false);
  const optsRef = useRef<SpeakOptions | null>(null);
  const wakeRef = useRef<(() => void) | null>(null);

  const wake = () => {
    wakeRef.current?.();
    wakeRef.current = null;
  };

  const stopSpeaking = useCallback(() => {
    genRef.current += 1;
    queueRef.current = [];
    holdRef.current = false;
    abortRef.current?.abort();
    const el = audioElRef.current;
    if (el) {
      el.pause();
      el.removeAttribute("src");
    }
    releaseRef.current?.();
    releaseRef.current = null;
    wake();
    window.speechSynthesis?.cancel();
    endRef.current = undefined;
    setSpeaking(false);
  }, []);

  /** Toca um bloco e resolve quando terminar (ou for interrompido). */
  const playBlob = useCallback((blob: Blob, volume: number) => new Promise<void>((resolve) => {
    if (urlRef.current) URL.revokeObjectURL(urlRef.current);
    const url = URL.createObjectURL(blob);
    urlRef.current = url;
    const el = audioElRef.current!;
    ttsGainRef.current!.gain.value = volume;
    const done = () => {
      el.onended = null;
      el.onerror = null;
      releaseRef.current = null;
      resolve();
    };
    releaseRef.current = done;
    el.onended = done;
    el.onerror = done;
    el.src = url;
    el.play().catch(done);
  }), []);

  /** Fala com a voz do navegador e resolve ao terminar (reserva quando as vozes neurais falham). */
  const speakBrowser = useCallback((text: string, opts: SpeakOptions) => new Promise<void>((resolve) => {
    const synth = window.speechSynthesis;
    if (!synth) return resolve();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = "pt-BR";
    const v = pickBrowserVoice();
    if (v) u.voice = v;
    u.rate = Math.max(0.5, Math.min(1.5, 1 + opts.rate / 100));
    u.volume = opts.volume;
    u.onend = () => resolve();
    u.onerror = () => resolve();
    releaseRef.current = () => resolve();
    setEngine("browser");
    synth.speak(u);
  }), []);

  const run = useCallback(async (gen: number) => {
    runningRef.current = true;
    setSpeaking(true);
    const ctx = ensureContext();
    if (ctx.state === "suspended") {
      try {
        await ctx.resume();
      } catch {
        /* sem gesto do usuário */
      }
    }
    const neural = ctx.state === "running";
    if (!neural) setNeedsUnlock(true);

    const controller = new AbortController();
    abortRef.current = controller;
    let prefetched: { text: string; promise: Promise<Awaited<ReturnType<typeof fetchSpeech>>> } | null = null;
    const load = (text: string) => {
      const o = optsRef.current!;
      const promise = fetchSpeech(text, o, controller.signal);
      promise.catch(() => undefined);
      return promise;
    };

    try {
      while (gen === genRef.current) {
        const text = queueRef.current.shift();
        if (text === undefined) {
          if (!holdRef.current) break;
          // A IA ainda está gerando: espera a próxima frase chegar.
          await new Promise<void>((resolve) => {
            wakeRef.current = resolve;
          });
          continue;
        }
        const o = optsRef.current!;
        if (!neural) {
          await speakBrowser(text, o);
          continue;
        }
        let result: Awaited<ReturnType<typeof fetchSpeech>>;
        try {
          result = await (prefetched && prefetched.text === text ? prefetched.promise : load(text));
        } catch (e) {
          if (gen !== genRef.current || (e as DOMException)?.name === "AbortError") return;
          setLastError(`Voz neural indisponível (${(e as Error).message}). Usando a voz do navegador.`);
          await speakBrowser(text, o);
          prefetched = null;
          continue;
        }
        if (gen !== genRef.current) return;
        const nextText = queueRef.current[0];
        prefetched = nextText ? { text: nextText, promise: load(nextText) } : null;
        if (!result) continue;
        setEngine(result.engine);
        await playBlob(result.blob, o.volume);
      }
    } finally {
      runningRef.current = false;
    }
    if (gen === genRef.current) finish(gen);
  }, [ensureContext, finish, playBlob, speakBrowser]);

  /** Adiciona texto à fala atual, sem interromper o que já está tocando. */
  const enqueue = useCallback((text: string, opts: SpeakOptions) => {
    const clean = text.trim();
    optsRef.current = opts;
    if (opts.onEnd) endRef.current = opts.onEnd;
    if (clean) {
      setLastError(null);
      queueRef.current.push(...splitForSpeech(clean));
    }
    wake();
    if (!runningRef.current && (clean || holdRef.current)) void run(genRef.current);
  }, [run]);

  /** Fala um texto do zero (interrompe o que estiver falando). */
  const speak = useCallback(async (text: string, opts: SpeakOptions) => {
    stopSpeaking();
    enqueue(text, opts);
  }, [enqueue, stopSpeaking]);

  /** Mantém a fala "aberta" enquanto a IA gera a resposta em partes. */
  const holdOpen = useCallback(() => {
    holdRef.current = true;
  }, []);

  /** A resposta terminou: fala o que resta na fila e encerra. */
  const release = useCallback(() => {
    holdRef.current = false;
    wake();
  }, []);

  const startMic = useCallback(async () => {
    if (micStreamRef.current) return true;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      const ctx = ensureContext();
      const src = ctx.createMediaStreamSource(stream);
      const an = ctx.createAnalyser();
      an.fftSize = 512;
      an.smoothingTimeConstant = 0.72;
      an.minDecibels = -90;
      an.maxDecibels = -15;
      src.connect(an); // sem ligar à saída: nada de eco
      micStreamRef.current = stream;
      setMicAnalyser(an);
      return true;
    } catch (e) {
      const name = (e as DOMException)?.name;
      setLastError(name === "NotAllowedError" ? "Permissão do microfone negada. Libere no cadeado da barra de endereço." : "Não foi possível acessar o microfone.");
      return false;
    }
  }, [ensureContext]);

  const stopMic = useCallback(() => {
    micStreamRef.current?.getTracks().forEach((t) => t.stop());
    micStreamRef.current = null;
    setMicAnalyser(null);
  }, []);

  useEffect(() => () => {
    stopSpeaking();
    stopMic();
    ctxRef.current?.close().catch(() => undefined);
  }, [stopMic, stopSpeaking]);

  return {
    speak, enqueue, holdOpen, release, stopSpeaking, speaking, ttsAnalyser, micAnalyser, startMic, stopMic,
    needsUnlock, unlock, lastError, engine,
  };
}

export type AudioEngine = ReturnType<typeof useAudioEngine>;

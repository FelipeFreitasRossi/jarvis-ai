import { useEffect, useRef } from "react";
import type { AssistantState } from "../types";

/**
 * Núcleo do JARVIS: orbe de voz reativo desenhado em canvas.
 *
 * Camadas (de trás para frente):
 *  1. Brilho ambiente difuso com troca suave de cor (hue shift)
 *  2. Ondas concêntricas, como o cone de um alto-falante, disparadas pelos graves
 *  3. Anel HUD de marcações e arcos girando conforme o estado
 *  4. Espectro radial: barras de frequência em volta do orbe
 *  5. Onda sonora circular (forma de onda no domínio do tempo)
 *  6. Esfera de plasma deformada pelo espectro
 *  7. Núcleo luminoso central
 *
 * Com um AnalyserNode (microfone ativo) todas as camadas reagem ao áudio
 * real. Sem ele, o orbe usa uma animação própria de cada estado.
 */

interface Props {
  state: AssistantState;
  analyser: AnalyserNode | null;
}

interface Profile {
  amp: number;        // energia da animação própria
  speed: number;      // velocidade do padrão
  hueSpeed: number;   // velocidade da troca de cor
  ripple: number;     // segundos entre ondas automáticas (0 = nenhuma)
  rot: number;        // rotação do HUD (voltas por segundo)
  sat: number;        // saturação
  hue?: number;       // cor fixa (alerta)
}

const PROFILES: Record<AssistantState, Profile> = {
  online:    { amp: 0.18, speed: 1.1, hueSpeed: 0.07, ripple: 3.2, rot: 0.02, sat: 92 },
  listening: { amp: 0.32, speed: 2.6, hueSpeed: 0.14, ripple: 1.3, rot: 0.05, sat: 96 },
  thinking:  { amp: 0.26, speed: 5.5, hueSpeed: 0.38, ripple: 0.9, rot: 0.35, sat: 96 },
  executing: { amp: 0.3,  speed: 3.8, hueSpeed: 0.22, ripple: 1.0, rot: 0.18, sat: 96 },
  speaking:  { amp: 0.5,  speed: 4.5, hueSpeed: 0.18, ripple: 0.55, rot: 0.06, sat: 98 },
  error:     { amp: 0.12, speed: 1.4, hueSpeed: 0,    ripple: 2.0, rot: 0.02, sat: 95, hue: 32 },
  offline:   { amp: 0.035, speed: 0.4, hueSpeed: 0.02, ripple: 0,  rot: 0.005, sat: 12 },
};

const BANDS = 64;          // bandas de frequência (espelhadas = 128 barras)
const WAVE_POINTS = 128;
const BLOB_POINTS = 96;
const TAU = Math.PI * 2;

/** Posição no círculo (0–1) → índice de banda, com simetria em 4 eixos. */
function bandAt(u: number): number {
  const tri = 1 - Math.abs(((u * 4) % 2) - 1);
  return Math.min(BANDS - 1, Math.round(tri * (BANDS - 1)));
}

interface Ripple { r: number; a: number; hue: number }

export function VoiceOrb({ state, analyser }: Props) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const stateRef = useRef(state);
  const analyserRef = useRef(analyser);
  stateRef.current = state;
  analyserRef.current = analyser;

  useEffect(() => {
    const canvas = canvasRef.current!;
    const wrap = wrapRef.current!;
    const ctx = canvas.getContext("2d")!;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    let size = 0;
    let dpr = 1;
    const resize = () => {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      size = Math.max(160, Math.floor(Math.min(wrap.clientWidth, wrap.clientHeight)));
      canvas.width = size * dpr;
      canvas.height = size * dpr;
      canvas.style.width = `${size}px`;
      canvas.style.height = `${size}px`;
    };
    const ro = new ResizeObserver(resize);
    ro.observe(wrap);
    resize();

    const freq = new Uint8Array(256);
    const wave = new Uint8Array(512);
    const bands = new Float32Array(BANDS);
    const waveSmooth = new Float32Array(WAVE_POINTS);
    const ripples: Ripple[] = [];

    // Parâmetros interpolados para transições suaves entre estados.
    const cur = { ...PROFILES.online };
    let hueBase = 190;
    let hueClock = 0;
    let rotA = 0;
    let rotB = 0;
    let level = 0;
    let bass = 0;
    let bassAvg = 0;
    let lastRipple = 0;
    let lastHueSync = 0;
    let last = performance.now();
    let raf = 0;

    const lerp = (a: number, b: number, k: number) => a + (b - a) * k;

    const frame = (now: number) => {
      raf = requestAnimationFrame(frame);
      const dt = Math.min((now - last) / 1000, 0.05) * (reduced ? 0.35 : 1);
      last = now;
      const t = now / 1000;

      // ---------------------------------------------- transição de estado
      const target = PROFILES[stateRef.current];
      const k = 1 - Math.pow(0.02, dt);
      cur.amp = lerp(cur.amp, target.amp, k);
      cur.speed = lerp(cur.speed, target.speed, k);
      cur.hueSpeed = lerp(cur.hueSpeed, target.hueSpeed, k);
      cur.rot = lerp(cur.rot, target.rot, k);
      cur.sat = lerp(cur.sat, target.sat, k);
      cur.ripple = target.ripple;

      // ------------------------------------------------- dados de áudio
      const an = analyserRef.current;
      let hasAudio = false;
      if (an) {
        an.getByteFrequencyData(freq);
        an.getByteTimeDomainData(wave);
        hasAudio = true;
      }

      const sp = cur.speed;
      const speech = stateRef.current === "speaking" ? Math.abs(Math.sin(t * 6.5) * Math.sin(t * 2.1)) * 0.8 + 0.2 : 1;
      let sum = 0;
      let bassSum = 0;
      for (let i = 0; i < BANDS; i++) {
        let v: number;
        if (hasAudio) {
          // A voz ocupa a parte baixa do espectro; escala levemente logarítmica.
          // Voz fica abaixo de ~6 kHz: usa só essa faixa, com escala levemente logarítmica.
          const x = i / BANDS;
          const lo = Math.floor(Math.pow(x, 1.35) * freq.length * 0.26);
          const hi = Math.max(lo + 1, Math.floor(Math.pow((i + 1) / BANDS, 1.35) * freq.length * 0.26));
          let acc = 0;
          for (let j = lo; j < hi; j++) acc += freq[j];
          v = (acc / (hi - lo) / 255) * (1 + x * 1.4); // agudos são naturalmente mais fracos
          v = Math.max(Math.min(v, 1), 0.03);
        } else {
          const x = i / BANDS;
          v = cur.amp * speech * (
            0.55 +
            0.25 * Math.sin(x * 9 + t * sp) +
            0.2 * Math.sin(x * 23 - t * sp * 1.7) +
            0.15 * Math.sin(x * 4 + t * sp * 0.6)
          ) * (1 - x * 0.45);
          v = Math.max(v, 0.01);
        }
        const prev = bands[i];
        bands[i] = v > prev ? lerp(prev, v, 0.45) : lerp(prev, v, 0.09);
        sum += bands[i];
        if (i < 8) bassSum += bands[i];
      }
      level = lerp(level, sum / BANDS, 0.2);
      bass = bassSum / 8;
      bassAvg = lerp(bassAvg, bass, 0.02);

      for (let i = 0; i < WAVE_POINTS; i++) {
        let w: number;
        if (hasAudio) {
          const half = WAVE_POINTS / 2;
          const j = i < half ? i : WAVE_POINTS - 1 - i; // espelhado: o círculo fecha sem emenda
          const step = wave.length / half;
          let acc = 0;
          for (let q = 0; q < step; q++) acc += wave[Math.floor(j * step + q)];
          w = (acc / step - 128) / 128 * 1.6;
        } else {
          const a = (i / WAVE_POINTS) * TAU;
          w = cur.amp * speech * (0.5 * Math.sin(a * 6 + t * sp * 1.3) + 0.3 * Math.sin(a * 11 - t * sp * 2.1));
        }
        waveSmooth[i] = lerp(waveSmooth[i], w, 0.35);
      }

      // ------------------------------------------------------------ cor
      hueClock += dt * cur.hueSpeed * (1 + level * 2);
      const fixedHue = target.hue;
      // Percorre ciano → azul → violeta → magenta e volta.
      const cycle = 0.5 - 0.5 * Math.cos(hueClock * TAU * 0.5);
      const freeHue = 186 + cycle * 110 + Math.sin(hueClock * 1.7) * 12;
      hueBase = lerp(hueBase, fixedHue ?? freeHue, fixedHue != null ? 0.08 : 0.5);
      const h = hueBase;
      const s = cur.sat;

      if (now - lastHueSync > 120) {
        document.documentElement.style.setProperty("--hue", h.toFixed(0));
        document.documentElement.style.setProperty("--sat", `${s.toFixed(0)}%`);
        lastHueSync = now;
      }

      // ---------------------------------------------------------- desenho
      const S = size;
      const c = S / 2;
      const R = S * 0.17;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, S, S);
      ctx.globalCompositeOperation = "lighter";

      // 1. Brilho ambiente
      const glowR = R * (3.1 + level * 1.6);
      const g = ctx.createRadialGradient(c, c, R * 0.4, c, c, glowR);
      g.addColorStop(0, `hsla(${h}, ${s}%, 55%, ${0.26 + level * 0.3})`);
      g.addColorStop(0.45, `hsla(${h + 40}, ${s}%, 45%, ${0.08 + level * 0.12})`);
      g.addColorStop(1, "hsla(0, 0%, 0%, 0)");
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, S, S);

      // 2. Ondas concêntricas (cone de alto-falante)
      if (!reduced) {
        const beat = hasAudio && bass > bassAvg * 1.35 + 0.06 && now - lastRipple > 140;
        const auto = cur.ripple > 0 && now - lastRipple > cur.ripple * 1000;
        if (beat || auto) {
          ripples.push({ r: R * 1.05, a: beat ? Math.min(0.9, 0.35 + bass) : 0.4, hue: h });
          lastRipple = now;
        }
      }
      for (let i = ripples.length - 1; i >= 0; i--) {
        const rp = ripples[i];
        rp.r += dt * S * (0.12 + level * 0.35);
        rp.a *= Math.pow(0.28, dt);
        if (rp.a < 0.015 || rp.r > S * 0.5) {
          ripples.splice(i, 1);
          continue;
        }
        ctx.strokeStyle = `hsla(${rp.hue}, ${s}%, 65%, ${rp.a})`;
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        ctx.arc(c, c, rp.r, 0, TAU);
        ctx.stroke();
      }

      // 3. Anel HUD
      rotA += dt * cur.rot * TAU;
      rotB -= dt * cur.rot * TAU * 1.6;
      ctx.save();
      ctx.translate(c, c);
      ctx.rotate(rotA);
      for (let i = 0; i < 120; i++) {
        const a = (i / 120) * TAU;
        const long = i % 10 === 0;
        const r1 = R * 2.42;
        const r2 = r1 - (long ? R * 0.1 : R * 0.045);
        ctx.strokeStyle = `hsla(${h}, ${s}%, 70%, ${long ? 0.55 : 0.2})`;
        ctx.lineWidth = long ? 1.4 : 1;
        ctx.beginPath();
        ctx.moveTo(Math.cos(a) * r1, Math.sin(a) * r1);
        ctx.lineTo(Math.cos(a) * r2, Math.sin(a) * r2);
        ctx.stroke();
      }
      ctx.rotate(rotB - rotA);
      ctx.lineWidth = 2.5;
      ctx.lineCap = "round";
      for (let i = 0; i < 3; i++) {
        const st = (i / 3) * TAU;
        ctx.strokeStyle = `hsla(${h + 30}, ${s}%, 65%, 0.5)`;
        ctx.beginPath();
        ctx.arc(0, 0, R * 2.2, st, st + TAU / 3 - 0.5);
        ctx.stroke();
      }
      ctx.restore();

      // Progresso de execução
      if (stateRef.current === "executing") {
        const p = (t * 0.6) % 1;
        ctx.strokeStyle = `hsla(${h}, ${s}%, 70%, 0.85)`;
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.arc(c, c, R * 2.05, -Math.PI / 2 + p * TAU, -Math.PI / 2 + p * TAU + TAU * (0.2 + 0.15 * Math.sin(t * 3)));
        ctx.stroke();
      }

      // 4. Espectro radial (espelhado para simetria)
      const inner = R * 1.32;
      const maxLen = R * 0.85;
      ctx.lineCap = "round";
      for (let pass = 0; pass < 2; pass++) {
        ctx.lineWidth = pass === 0 ? 6 : 2;
        for (let i = 0; i < BANDS * 2; i++) {
          const bi = bandAt(i / (BANDS * 2));
          const v = bands[bi];
          const a = (i / (BANDS * 2)) * TAU - Math.PI / 2 + rotA * 0.15;
          const len = 3 + v * maxLen;
          const hue = h + (bi / BANDS) * 70;
          ctx.strokeStyle = pass === 0
            ? `hsla(${hue}, ${s}%, 55%, ${0.07 + v * 0.2})`
            : `hsla(${hue}, ${s}%, ${62 + v * 25}%, ${0.55 + v * 0.45})`;
          ctx.beginPath();
          ctx.moveTo(c + Math.cos(a) * inner, c + Math.sin(a) * inner);
          ctx.lineTo(c + Math.cos(a) * (inner + len), c + Math.sin(a) * (inner + len));
          ctx.stroke();
        }
      }

      // 5. Onda sonora circular
      const wr = R * 1.16;
      ctx.lineWidth = 1.6;
      ctx.strokeStyle = `hsla(${h + 55}, ${s}%, 72%, ${0.45 + level * 0.5})`;
      ctx.beginPath();
      for (let i = 0; i <= WAVE_POINTS; i++) {
        const idx = i % WAVE_POINTS;
        const a = (idx / WAVE_POINTS) * TAU;
        const r = wr + waveSmooth[idx] * R * 0.32;
        const x = c + Math.cos(a) * r;
        const y = c + Math.sin(a) * r;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();

      // 6. Esfera de plasma: três camadas deformadas com fases e cores diferentes
      for (let layer = 0; layer < 3; layer++) {
        const phase = layer * 2.1;
        const lh = h + layer * 28;
        const baseR = R * (0.92 - layer * 0.12) * (1 + level * 0.28 + bass * 0.12);
        ctx.beginPath();
        for (let i = 0; i <= BLOB_POINTS; i++) {
          const idx = i % BLOB_POINTS;
          const a = (idx / BLOB_POINTS) * TAU;
          const bi = bandAt(idx / BLOB_POINTS);
          const v = (bands[Math.max(0, bi - 1)] + bands[bi] + bands[Math.min(BANDS - 1, bi + 1)]) / 3;
          const wobble =
            Math.sin(a * 3 + t * (1.1 + layer * 0.4) + phase) * 0.045 +
            Math.sin(a * 5 - t * (0.8 + layer * 0.3) + phase) * 0.03;
          const r = baseR * (1 + wobble * (1 + level * 3) + v * 0.22);
          const x = c + Math.cos(a) * r;
          const y = c + Math.sin(a) * r;
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.closePath();
        const fg = ctx.createRadialGradient(c, c, 0, c, c, baseR * 1.15);
        fg.addColorStop(0, `hsla(${lh + 20}, ${s}%, 82%, ${0.5 - layer * 0.1})`);
        fg.addColorStop(0.55, `hsla(${lh}, ${s}%, 55%, ${0.3 - layer * 0.05})`);
        fg.addColorStop(1, `hsla(${lh + 50}, ${s}%, 45%, 0.06)`);
        ctx.fillStyle = fg;
        ctx.fill();
        ctx.strokeStyle = `hsla(${lh}, ${s}%, 75%, ${0.35 + level * 0.4})`;
        ctx.lineWidth = 1;
        ctx.stroke();
      }

      // 7. Núcleo luminoso
      const coreR = R * (0.32 + bass * 0.25 + level * 0.1);
      const cg = ctx.createRadialGradient(c, c, 0, c, c, coreR);
      cg.addColorStop(0, `hsla(${h}, 100%, 97%, 0.95)`);
      cg.addColorStop(0.4, `hsla(${h}, ${s}%, 80%, 0.55)`);
      cg.addColorStop(1, `hsla(${h}, ${s}%, 60%, 0)`);
      ctx.fillStyle = cg;
      ctx.beginPath();
      ctx.arc(c, c, coreR, 0, TAU);
      ctx.fill();

      ctx.globalCompositeOperation = "source-over";
    };

    raf = requestAnimationFrame(frame);
    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
    };
  }, []);

  return (
    <div ref={wrapRef} className="voice-orb" role="img" aria-label={`Núcleo do JARVIS: ${state}`}>
      <canvas ref={canvasRef} />
    </div>
  );
}

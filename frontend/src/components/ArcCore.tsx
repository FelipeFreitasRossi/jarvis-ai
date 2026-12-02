import { motion } from "framer-motion";
import { useMemo, type CSSProperties } from "react";
import type { AssistantState } from "../types";
import "../styles/core.css";

interface Props {
  state: AssistantState;
  /** 0–1: intensidade extra (ex.: carga de CPU) que modula o brilho. */
  intensity?: number;
  size?: number;
}

const SPEED: Record<AssistantState, number> = {
  online: 40,
  listening: 18,
  thinking: 4,
  executing: 8,
  speaking: 14,
  error: 60,
  offline: 120,
};

const C = 200; // centro do viewBox 400x400

function polar(r: number, angleDeg: number) {
  const a = ((angleDeg - 90) * Math.PI) / 180;
  return { x: C + r * Math.cos(a), y: C + r * Math.sin(a) };
}

function arcPath(r: number, start: number, end: number) {
  const s = polar(r, start);
  const e = polar(r, end);
  const large = end - start > 180 ? 1 : 0;
  return `M ${s.x} ${s.y} A ${r} ${r} 0 ${large} 1 ${e.x} ${e.y}`;
}

export function ArcCore({ state, intensity = 0, size = 380 }: Props) {
  const speed = SPEED[state];
  const active = state === "listening" || state === "speaking";

  const ticks = useMemo(
    () =>
      Array.from({ length: 120 }, (_, i) => {
        const long = i % 10 === 0;
        const a = polar(186, i * 3);
        const b = polar(long ? 174 : 180, i * 3);
        return <line key={i} x1={a.x} y1={a.y} x2={b.x} y2={b.y} className={long ? "tick tick--long" : "tick"} />;
      }),
    [],
  );

  const segments = useMemo(
    () =>
      Array.from({ length: 12 }, (_, i) => (
        <path key={i} d={arcPath(158, i * 30 + 3, i * 30 + 24)} className="segment" />
      )),
    [],
  );

  const bars = useMemo(() => Array.from({ length: 48 }, (_, i) => i), []);

  return (
    <div className={`arc-core arc-core--${state}`} style={{ width: size, height: size, "--intensity": intensity } as CSSProperties}>
      <svg viewBox="0 0 400 400" role="img" aria-label={`Núcleo JARVIS: ${state}`}>
        <defs>
          <radialGradient id="coreGlow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="var(--core-hot)" stopOpacity="0.95" />
            <stop offset="35%" stopColor="var(--core)" stopOpacity="0.55" />
            <stop offset="70%" stopColor="var(--core)" stopOpacity="0.08" />
            <stop offset="100%" stopColor="var(--core)" stopOpacity="0" />
          </radialGradient>
          <filter id="blur6"><feGaussianBlur stdDeviation="6" /></filter>
        </defs>

        {/* Anel externo de marcações */}
        <motion.g
          style={{ originX: "200px", originY: "200px" }}
          animate={{ rotate: 360 }}
          transition={{ duration: speed * 2, repeat: Infinity, ease: "linear" }}
        >
          {ticks}
        </motion.g>

        {/* Anel segmentado, contra-rotação */}
        <motion.g
          style={{ originX: "200px", originY: "200px" }}
          animate={{ rotate: -360 }}
          transition={{ duration: speed, repeat: Infinity, ease: "linear" }}
        >
          {segments}
        </motion.g>

        {/* Arcos de raciocínio */}
        {state === "thinking" &&
          [132, 118, 104].map((r, i) => (
            <motion.path
              key={r}
              d={arcPath(r, 0, 110 + i * 40)}
              className="thinking-arc"
              style={{ originX: "200px", originY: "200px" }}
              animate={{ rotate: i % 2 ? -360 : 360 }}
              transition={{ duration: 1.4 + i * 0.5, repeat: Infinity, ease: "linear" }}
            />
          ))}

        {/* Indicador de progresso de execução */}
        {state === "executing" && (
          <>
            <circle cx={C} cy={C} r={126} className="track" />
            <motion.circle
              cx={C}
              cy={C}
              r={126}
              className="progress"
              initial={{ pathLength: 0, rotate: -90 }}
              animate={{ pathLength: [0, 1, 0], rotate: [-90, 270, 630] }}
              style={{ originX: "200px", originY: "200px" }}
              transition={{ duration: 2.2, repeat: Infinity, ease: "easeInOut" }}
            />
          </>
        )}

        {/* Barras de áudio (escutando / falando) */}
        {active &&
          bars.map((i) => {
            const angle = i * 7.5;
            const a = polar(96, angle);
            const b = polar(118, angle);
            return (
              <motion.line
                key={i}
                x1={a.x}
                y1={a.y}
                x2={b.x}
                y2={b.y}
                className="audio-bar"
                style={{ originX: `${a.x}px`, originY: `${a.y}px` }}
                animate={{ scale: [0.3, 1, 0.5, 0.9, 0.3] }}
                transition={{ duration: 0.9 + (i % 5) * 0.13, repeat: Infinity, ease: "easeInOut", delay: (i % 8) * 0.06 }}
              />
            );
          })}

        {/* Anel interno tracejado */}
        <motion.circle
          cx={C}
          cy={C}
          r={88}
          className="inner-dash"
          style={{ originX: "200px", originY: "200px" }}
          animate={{ rotate: 360 }}
          transition={{ duration: speed / 2, repeat: Infinity, ease: "linear" }}
        />

        {/* Núcleo luminoso */}
        <motion.circle
          cx={C}
          cy={C}
          r={80}
          fill="url(#coreGlow)"
          filter="url(#blur6)"
          animate={{ opacity: active ? [0.7, 1, 0.7] : [0.55, 0.8, 0.55], scale: active ? [0.95, 1.08, 0.95] : [0.98, 1.02, 0.98] }}
          style={{ originX: "200px", originY: "200px" }}
          transition={{ duration: active ? 0.8 : 3.2, repeat: Infinity, ease: "easeInOut" }}
        />
        <circle cx={C} cy={C} r={46} className="core-ring" />
        <circle cx={C} cy={C} r={22} className="core-center" />
      </svg>
    </div>
  );
}

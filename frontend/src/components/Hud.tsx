import type { ReactNode } from "react";
import type { AssistantState } from "../types";

/** Painel do dashboard. */
export function HudPanel({ title, right, children, className = "" }: { title?: string; right?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`hud-panel ${className}`}>
      {title && (
        <header className="hud-panel__header">
          <h3>{title}</h3>
          {right}
        </header>
      )}
      <div className="hud-panel__body">{children}</div>
    </section>
  );
}

const LABEL: Record<AssistantState, string> = {
  online: "Pronto",
  listening: "Ouvindo",
  thinking: "Pensando",
  executing: "Executando",
  speaking: "Falando",
  error: "Atenção",
  offline: "Desconectado",
};

export function StatusBadge({ state, detail }: { state: AssistantState; detail?: string }) {
  return (
    <div className={`status-badge status-badge--${state}`} role="status" aria-live="polite">
      <span className="status-badge__dot" />
      <span className="status-badge__label">{LABEL[state]}</span>
      {detail && state !== "online" && <span className="status-badge__detail">{detail}</span>}
    </div>
  );
}

/** Gauge circular compacto. */
export function Gauge({ label, value, sub }: { label: string; value: number | null | undefined; sub?: string }) {
  const v = Math.max(0, Math.min(100, value ?? 0));
  const r = 34;
  const circ = 2 * Math.PI * r;
  const level = v >= 90 ? "crit" : v >= 75 ? "warn" : "ok";
  return (
    <div className={`gauge gauge--${level}`}>
      <svg viewBox="0 0 84 84">
        <circle cx="42" cy="42" r={r} className="gauge__track" />
        <circle
          cx="42"
          cy="42"
          r={r}
          className="gauge__value"
          strokeDasharray={circ}
          strokeDashoffset={circ * (1 - v / 100)}
          transform="rotate(-90 42 42)"
        />
      </svg>
      <div className="gauge__center">
        <strong>{value == null ? "--" : Math.round(v)}</strong>
        <small>%</small>
      </div>
      <div className="gauge__label">{label}</div>
      {sub && <div className="gauge__sub">{sub}</div>}
    </div>
  );
}

/** Mini gráfico de linha. */
export function Sparkline({ values, max = 100, height = 36 }: { values: number[]; max?: number; height?: number }) {
  const w = 200;
  if (values.length < 2) return <svg className="sparkline" viewBox={`0 0 ${w} ${height}`} />;
  const top = Math.max(max, ...values, 1);
  const step = w / (values.length - 1);
  const pts = values.map((v, i) => `${(i * step).toFixed(1)},${(height - (v / top) * (height - 2) - 1).toFixed(1)}`);
  return (
    <svg className="sparkline" viewBox={`0 0 ${w} ${height}`} preserveAspectRatio="none">
      <polyline points={`0,${height} ${pts.join(" ")} ${w},${height}`} className="sparkline__area" />
      <polyline points={pts.join(" ")} className="sparkline__line" />
    </svg>
  );
}

/** Aviso honesto para módulos que ainda não foram implementados. */
export function ModulePending({ title, stage, description }: { title: string; stage: number; description: string }) {
  return (
    <div className="page">
      <h1 className="page__title">{title}</h1>
      <HudPanel>
        <div className="pending">
          <div className="pending__stage">Etapa {stage}</div>
          <p>{description}</p>
          <p className="muted">
            Este módulo ainda não está implementado. Nenhuma funcionalidade é simulada nesta tela; ela será ativada quando a
            Etapa {stage} for concluída e testada.
          </p>
        </div>
      </HudPanel>
    </div>
  );
}

import { Check, RefreshCw } from "lucide-react";
import type React from "react";
import { useEffect, useState } from "react";
import { HudPanel } from "../components/Hud";
import { DEFAULT_NAME, saveAssistantName, useAssistantName } from "../hooks/useAssistant";
import type { AudioEngine } from "../hooks/useAudioEngine";
import type { JarvisApi } from "../hooks/useJarvis";
import type { VoiceSettingsApi } from "../hooks/useVoiceSettings";
import { api } from "../services/api";
import type { ActionLogEntry, AgentInfo, ProcessInfo, SystemStatus, ToolInfo } from "../types";
import { AIPanel } from "./AIPanel";
import { DiagnosticsPanel, VoicePanel } from "./VoiceAndDiagnostics";

const IMPLEMENTED_STAGE = 2;

export function Agents() {
  const [agents, setAgents] = useState<AgentInfo[]>([]);
  const [tools, setTools] = useState<ToolInfo[]>([]);
  useEffect(() => {
    api.agents().then((r) => setAgents(Array.isArray(r) ? r : [])).catch(() => undefined);
    api.tools().then((r) => setTools(Array.isArray(r) ? r : [])).catch(() => undefined);
  }, []);

  return (
    <div className="page">
      <div className="card-grid">
        {agents.map((a) => {
          const own = tools.filter((t) => t.agent === a.id);
          const operational = a.stage <= IMPLEMENTED_STAGE || own.length > 0;
          return (
            <HudPanel key={a.id} title={a.name} right={<span className={`pill ${operational ? "pill--ok" : ""}`}>{operational ? "Ativo" : `Etapa ${a.stage}`}</span>}>
              <p>{a.role}</p>
              {own.length > 0 ? (
                <ul className="tool-list">
                  {own.map((t) => (
                    <li key={t.name}>
                      <code>{t.name}</code>
                      <span className={`pill pill--${t.level}`}>{t.level}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted small">Nenhuma ferramenta registrada ainda.</p>
              )}
            </HudPanel>
          );
        })}
      </div>
    </div>
  );
}

/** Nome do assistente: muda a tela, a voz e a palavra que o chama. */
function NamePanel() {
  const name = useAssistantName();
  const [draft, setDraft] = useState(name);
  const [state, setState] = useState<{ kind: "idle" | "saving" | "saved" | "error"; msg?: string }>({ kind: "idle" });
  useEffect(() => setDraft(name), [name]);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setState({ kind: "saving" });
    try {
      const saved = await saveAssistantName(draft);
      setState({ kind: "saved", msg: `Pronto. Agora é só dizer “${saved}”.` });
    } catch (err) {
      setState({ kind: "error", msg: (err as Error).message.replace(/^\d+: /, "") });
    }
  };

  return (
    <HudPanel title="Nome do assistente">
      <form className="form" onSubmit={save}>
        <label className="form__row">
          <span>Como ele se chama</span>
          <input className="name-input" value={draft} maxLength={20} onChange={(e) => setDraft(e.target.value)} placeholder={DEFAULT_NAME} />
        </label>
        <p className="muted small">
          É também a palavra que o chama pelo microfone. Ele entende as pronúncias mais comuns do nome e continua atendendo por “Jarvis”.
        </p>
        <button className="btn" disabled={state.kind === "saving" || !draft.trim() || draft.trim() === name}>
          <Check size={14} /> Salvar nome
        </button>
        {state.kind === "saved" && <div className="note-ok">{state.msg}</div>}
        {state.kind === "error" && <div className="toast-warn">{state.msg}</div>}
      </form>
    </HudPanel>
  );
}

export function Settings({ j, voice, audio }: { j: JarvisApi; voice: VoiceSettingsApi; audio: AudioEngine }) {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  useEffect(() => {
    api.status().then(setStatus).catch(() => undefined);
  }, [j.connected]);

  return (
    <div className="page">
      <div className="card-grid">
        <NamePanel />
        <VoicePanel voice={voice} audio={audio} />
        <DiagnosticsPanel j={j} />
        <AIPanel />
        <HudPanel title="Diretórios permitidos">
          <ul className="path-list">
            {(status?.allowed_dirs ?? []).map((d) => <li key={d}><code>{d}</code></li>)}
          </ul>
          <p className="muted small">Defina em <code>JARVIS_ALLOWED_DIRS</code> (separados por “;”).</p>
        </HudPanel>
        <HudPanel title="Módulos">
          <ul className="module-list">
            {status?.modules &&
              Object.entries(status.modules)
                .sort((a, b) => a[1].stage - b[1].stage)
                .map(([name, mod]) => (
                  <li key={name}>
                    <span>{name}</span>
                    <span className={`pill ${mod.available ? "pill--ok" : ""}`}>{mod.available ? "Ativo" : `Etapa ${mod.stage}`}</span>
                  </li>
                ))}
          </ul>
        </HudPanel>
      </div>
    </div>
  );
}

export function Logs() {
  const [logs, setLogs] = useState<ActionLogEntry[]>([]);
  const [procs, setProcs] = useState<ProcessInfo[]>([]);
  const [sort, setSort] = useState<"cpu" | "memory">("cpu");

  const load = () => {
    api.actionLogs().then((r) => setLogs(Array.isArray(r) ? r : [])).catch(() => undefined);
    api.processes(sort).then((r) => setProcs(Array.isArray(r) ? r : [])).catch(() => undefined);
  };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(load, [sort]);

  return (
    <div className="page">
      <div className="card-grid card-grid--2">
        <HudPanel title="Ações registradas" right={<button className="icon-btn" onClick={load} title="Atualizar"><RefreshCw size={14} /></button>}>
          <table className="table">
            <thead>
              <tr><th>Quando</th><th>Ferramenta</th><th>Nível</th><th>Status</th><th>ms</th></tr>
            </thead>
            <tbody>
              {logs.map((l) => (
                <tr key={l.id} title={l.result_summary}>
                  <td>{new Date(l.created_at).toLocaleTimeString("pt-BR")}</td>
                  <td><code>{l.tool}</code></td>
                  <td><span className={`pill pill--${l.level}`}>{l.level}</span></td>
                  <td className={`status-${l.status}`}>{l.status}</td>
                  <td>{l.duration_ms}</td>
                </tr>
              ))}
              {logs.length === 0 && <tr><td colSpan={5} className="muted">Nenhuma ação registrada.</td></tr>}
            </tbody>
          </table>
        </HudPanel>
        <HudPanel
          title="Processos"
          right={
            <div className="seg">
              <button className={sort === "cpu" ? "is-active" : ""} onClick={() => setSort("cpu")}>CPU</button>
              <button className={sort === "memory" ? "is-active" : ""} onClick={() => setSort("memory")}>RAM</button>
            </div>
          }
        >
          <table className="table">
            <thead><tr><th>PID</th><th>Nome</th><th>CPU %</th><th>RAM MB</th></tr></thead>
            <tbody>
              {procs.map((p) => (
                <tr key={p.pid}><td>{p.pid}</td><td>{p.name}</td><td>{p.cpu_percent}</td><td>{p.memory_mb}</td></tr>
              ))}
            </tbody>
          </table>
        </HudPanel>
      </div>
    </div>
  );
}

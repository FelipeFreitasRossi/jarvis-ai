import { AlertTriangle, CheckCircle2, Download, Loader2, Play, RefreshCw, XCircle } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { HudPanel } from "../components/Hud";
import { useAssistantName } from "../hooks/useAssistant";
import type { AudioEngine } from "../hooks/useAudioEngine";
import type { JarvisApi } from "../hooks/useJarvis";
import type { VoiceSettingsApi } from "../hooks/useVoiceSettings";
import { api, type TTSStatus } from "../services/api";
import type { DiagnosticCheck, LocalVoiceOption, VoiceOption } from "../types";
import { APP_VERSION } from "../version";

// Usada se o backend não responder: assim o seletor nunca fica com uma voz só.
const FALLBACK_VOICES: VoiceOption[] = [
  { id: "pt-BR-AntonioNeural", name: "Antonio", gender: "masculina", note: "Brasileira, grave e calma (padrão)" },
  { id: "pt-BR-FranciscaNeural", name: "Francisca", gender: "feminina", note: "Brasileira, natural e expressiva" },
  { id: "pt-BR-ThalitaMultilingualNeural", name: "Thalita", gender: "feminina", note: "Brasileira, multilíngue e muito fluida" },
  { id: "en-US-AndrewMultilingualNeural", name: "Andrew", gender: "masculina", note: "Multilíngue, calorosa; leve sotaque" },
  { id: "en-US-BrianMultilingualNeural", name: "Brian", gender: "masculina", note: "Multilíngue, descontraída; leve sotaque" },
  { id: "en-US-AvaMultilingualNeural", name: "Ava", gender: "feminina", note: "Multilíngue, expressiva; leve sotaque" },
  { id: "en-US-EmmaMultilingualNeural", name: "Emma", gender: "feminina", note: "Multilíngue, clara; leve sotaque" },
];

const ENGINE_LABEL: Record<string, string> = {
  edge: "Neural online (Edge TTS)",
  piper: "Neural local (Piper)",
  browser: "Voz do navegador (robótica)",
};

const sample = (name: string) => `Olá. Eu sou ${name}. Todos os sistemas estão operacionais, e estou à sua disposição.`;

export function VoicePanel({ voice, audio }: { voice: VoiceSettingsApi; audio: AudioEngine }) {
  const name = useAssistantName();
  const [online, setOnline] = useState<VoiceOption[]>(FALLBACK_VOICES);
  const [local, setLocal] = useState<LocalVoiceOption[]>([]);
  const [status, setStatus] = useState<TTSStatus | null>(null);
  const { settings: v, update } = voice;

  const loadVoices = useCallback(() => {
    api.voices()
      .then((r) => {
        if (Array.isArray(r.voices) && r.voices.length) setOnline(r.voices);
        if (Array.isArray(r.local_voices)) setLocal(r.local_voices);
      })
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    loadVoices();
    const load = () => api.ttsStatus().then(setStatus).catch(() => undefined);
    load();
    const t = window.setInterval(load, 4000);
    return () => window.clearInterval(t);
  }, [loadVoices]);

  // Enquanto houver download em andamento, atualiza o progresso.
  const downloading = local.some((l) => l.download?.state === "downloading");
  useEffect(() => {
    if (!downloading) return;
    const t = window.setInterval(loadVoices, 1000);
    return () => window.clearInterval(t);
  }, [downloading, loadVoices]);

  const speakTest = (overrides: Partial<typeof v> = {}) => {
    const s = { ...v, ...overrides };
    void audio.unlock();
    void audio.speak(sample(name), { voice: s.voice, localVoice: s.localVoice, rate: s.rate, pitch: s.pitch, engine: s.engine, volume: s.volume });
  };

  const download = async (id: string) => {
    try {
      await api.downloadLocalVoice(id);
    } finally {
      loadVoices();
    }
  };

  const current = audio.engine ?? status?.last_engine ?? null;
  const brazilian = online.filter((o) => o.id.startsWith("pt-BR"));
  const multilingual = online.filter((o) => !o.id.startsWith("pt-BR"));
  const installedLocal = local.filter((l) => l.installed);

  return (
    <HudPanel title="Voz">
      <div className="form">
        <label className="form__row">
          <span>Voz online <small className="muted">({online.length} disponíveis)</small></span>
          <select value={v.voice} onChange={(e) => update({ voice: e.target.value })}>
            <optgroup label="Brasileiras">
              {brazilian.map((o) => (
                <option key={o.id} value={o.id}>{o.name} ({o.gender}) — {o.note}</option>
              ))}
            </optgroup>
            {multilingual.length > 0 && (
              <optgroup label="Multilíngues (falam português)">
                {multilingual.map((o) => (
                  <option key={o.id} value={o.id}>{o.name} ({o.gender}) — {o.note}</option>
                ))}
              </optgroup>
            )}
          </select>
        </label>

        <div className="form__row">
          <span>Vozes locais <small className="muted">(funcionam sem internet)</small></span>
          <ul className="local-voices">
            {local.map((l) => (
              <li key={l.id} className={v.localVoice === l.id ? "is-active" : ""}>
                <label>
                  <input
                    type="radio"
                    name="local-voice"
                    disabled={!l.installed}
                    checked={v.localVoice === l.id}
                    onChange={() => update({ localVoice: l.id })}
                  />
                  <span><strong>{l.name}</strong> <small className="muted">{l.gender} · {l.note}</small></span>
                </label>
                {l.installed ? (
                  <button className="btn-mini" onClick={() => speakTest({ engine: "piper", localVoice: l.id })} title="Ouvir esta voz">
                    <Play size={12} /> Ouvir
                  </button>
                ) : l.download?.state === "downloading" ? (
                  <span className="muted small"><Loader2 size={12} className="spin" /> {Math.round(l.download.progress * 100)}%</span>
                ) : (
                  <button className="btn-mini" onClick={() => download(l.id)} title="Baixar (~63 MB)">
                    <Download size={12} /> {l.download?.state === "error" ? "Tentar de novo" : "Baixar"}
                  </button>
                )}
              </li>
            ))}
            {local.length === 0 && <li className="muted small">Lista indisponível: o backend não respondeu.</li>}
          </ul>
        </div>

        <label className="form__row">
          <span>Motor de voz</span>
          <select value={v.engine} onChange={(e) => update({ engine: e.target.value as "auto" | "edge" | "piper" })}>
            <option value="auto">Automático: online, com reserva local (recomendado)</option>
            <option value="edge">Somente online (mais natural)</option>
            <option value="piper" disabled={installedLocal.length === 0}>Somente local (sem internet)</option>
          </select>
        </label>

        <div className="voice-status">
          <div>
            <span className="muted">Em uso:</span>{" "}
            <strong className={current === "browser" ? "warn-text" : current ? "ok-text" : "muted"}>
              {current ? ENGINE_LABEL[current] : "ainda não falou"}
            </strong>
          </div>
          {status?.edge?.cooling_down && <div className="warn-text">O serviço online limitou o uso; usando a voz local por alguns minutos.</div>}
        </div>

        <label className="form__row">
          <span>Velocidade <em>{v.rate > 0 ? "+" : ""}{v.rate}%</em></span>
          <input type="range" min={-30} max={30} step={2} value={v.rate} onChange={(e) => update({ rate: Number(e.target.value) })} />
        </label>
        <label className="form__row">
          <span>Tom <em>{v.pitch > 0 ? "+" : ""}{v.pitch} Hz</em> <small className="muted">(mais grave à esquerda; voz online)</small></span>
          <input type="range" min={-12} max={8} step={1} value={v.pitch} onChange={(e) => update({ pitch: Number(e.target.value) })} />
        </label>
        <label className="form__row">
          <span>Volume <em>{Math.round(v.volume * 100)}%</em></span>
          <input type="range" min={0.1} max={1} step={0.05} value={v.volume} onChange={(e) => update({ volume: Number(e.target.value) })} />
        </label>
        <label className="form__row">
          <span>Modo conversa <em>{v.followUpSeconds}s</em></span>
          <input type="range" min={0} max={20} step={1} value={v.followUpSeconds} onChange={(e) => update({ followUpSeconds: Number(e.target.value) })} />
        </label>
        <label className="form__check">
          <input type="checkbox" checked={v.speak} onChange={(e) => update({ speak: e.target.checked })} />
          {name} responde falando
        </label>
        <label className="form__check">
          <input type="checkbox" checked={v.listen} onChange={(e) => update({ listen: e.target.checked })} />
          Escuta contínua com a palavra “{name}”
        </label>
        <button className="btn" onClick={() => speakTest()}><Play size={14} /> Testar voz</button>
        {current === "browser" && (
          <div className="toast-warn">
            As vozes neurais não responderam e foi usada a voz do navegador. Veja o Diagnóstico ao lado para corrigir.
          </div>
        )}
      </div>
    </HudPanel>
  );
}

// ------------------------------------------------------------------ diagnóstico

async function clientChecks(): Promise<DiagnosticCheck[]> {
  const checks: DiagnosticCheck[] = [];
  const w = window as unknown as { SpeechRecognition?: unknown; webkitSpeechRecognition?: unknown };
  const hasSR = !!(w.SpeechRecognition ?? w.webkitSpeechRecognition);
  checks.push(
    hasSR
      ? { id: "sr", label: "Reconhecimento de fala", status: "ok", detail: "Navegador compatível.", fix: null }
      : { id: "sr", label: "Reconhecimento de fala", status: "error", detail: "Este navegador não reconhece fala.", fix: "Abra esta página no Google Chrome ou no Microsoft Edge." },
  );
  try {
    const perm = await navigator.permissions.query({ name: "microphone" as PermissionName });
    checks.push(
      perm.state === "granted"
        ? { id: "mic", label: "Microfone", status: "ok", detail: "Permissão concedida.", fix: null }
        : perm.state === "denied"
          ? { id: "mic", label: "Microfone", status: "error", detail: "Permissão negada para este site.", fix: "Clique no cadeado ao lado do endereço → Microfone → Permitir, e recarregue a página." }
          : { id: "mic", label: "Microfone", status: "warn", detail: "Permissão ainda não solicitada.", fix: "Clique no botão do microfone na tela principal e aceite o pedido do navegador." },
    );
  } catch {
    /* navegador sem Permissions API */
  }
  return checks;
}

const ICON = {
  ok: <CheckCircle2 size={16} className="ok-text" />,
  warn: <AlertTriangle size={16} className="warn-text" />,
  error: <XCircle size={16} className="err-text" />,
};

export function DiagnosticsPanel({ j }: { j: JarvisApi }) {
  const [checks, setChecks] = useState<DiagnosticCheck[] | null>(null);
  const [busy, setBusy] = useState(false);

  const run = useCallback(async (deep: boolean) => {
    setBusy(true);
    const local = await clientChecks();
    let server: DiagnosticCheck[];
    try {
      const r = await api.diagnostics(deep);
      server = Array.isArray(r.checks) ? r.checks : [];
      if (r.version !== APP_VERSION) {
        server.unshift({ id: "version", label: "Versão", status: "error", detail: `Backend ${r.version}, interface ${APP_VERSION}.`, fix: "Extraia de novo a pasta backend do zip mais recente, rode install.bat e reinicie." });
      }
    } catch {
      server = [
        j.connected
          ? { id: "backend", label: "Backend", status: "error", detail: "O backend está desatualizado (não tem diagnóstico).", fix: "Extraia de novo a pasta backend do zip mais recente (mantendo backend\\.env), rode install.bat e reinicie com stop.bat e start.bat." }
          : { id: "backend", label: "Backend", status: "error", detail: "O backend não está rodando.", fix: "Rode start.bat. Se ele não subir, veja data\\logs\\backend.err.log." },
      ];
    }
    setChecks([...server, ...local]);
    setBusy(false);
  }, [j.connected]);

  useEffect(() => {
    void run(false);
  }, [run]);

  const problems = checks?.filter((c) => c.status !== "ok").length ?? 0;

  return (
    <HudPanel
      title="Diagnóstico"
      right={
        <button className="btn-mini" onClick={() => run(true)} disabled={busy} title="Testa também a conexão com a voz online">
          {busy ? <Loader2 size={12} className="spin" /> : <RefreshCw size={12} />} Verificar de novo
        </button>
      }
    >
      {checks == null ? (
        <div className="muted small">Verificando…</div>
      ) : (
        <>
          <div className={problems ? "warn-text small" : "ok-text small"} style={{ marginBottom: 10 }}>
            {problems ? `${problems} item(ns) precisam de atenção.` : "Tudo funcionando."}
          </div>
          <ul className="diag-list">
            {checks.map((c) => (
              <li key={c.id} className={`diag diag--${c.status}`}>
                {ICON[c.status]}
                <div>
                  <strong>{c.label}</strong>
                  <div className="small">{c.detail}</div>
                  {c.fix && c.status !== "ok" && <div className="diag__fix small">Como resolver: {c.fix}</div>}
                </div>
              </li>
            ))}
          </ul>
        </>
      )}
    </HudPanel>
  );
}

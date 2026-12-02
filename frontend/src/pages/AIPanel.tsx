import { Cpu, Download, ExternalLink, FolderDown, Loader2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { HudPanel } from "../components/Hud";
import { api } from "../services/api";
import type { AIModelOption, AiStatus } from "../types";

/** IA embutida: escolha e download do modelo (gratuito, roda dentro do JARVIS). */
export function AIPanel() {
  const [provider, setProvider] = useState<string | null>(null);
  const [status, setStatus] = useState<AiStatus | null>(null);
  const [models, setModels] = useState<AIModelOption[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [importMsg, setImportMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const load = useCallback(() => {
    api.aiModels()
      .then((r) => {
        setProvider(r.provider);
        setStatus(r.status);
        setModels(Array.isArray(r.models) ? r.models : []);
        setError(null);
      })
      .catch(() => setError("O backend não respondeu. Confira se ele está rodando e atualizado."));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const rt = status?.runtime_install;
  const busy = models.some((m) => m.download?.state === "downloading") || status?.loading || rt?.state === "downloading";
  useEffect(() => {
    if (!busy) return;
    const t = window.setInterval(load, 1500);
    return () => window.clearInterval(t);
  }, [busy, load]);

  const download = async (id: string) => {
    await api.downloadAiModel(id).catch(() => undefined);
    load();
  };
  const importFromDownloads = async () => {
    try {
      await api.importAiModel();
      setImportMsg({ ok: true, text: "Modelo importado. A IA está sendo carregada." });
    } catch (e) {
      setImportMsg({ ok: false, text: (e as Error).message.replace(/^\d+:\s*/, "") });
    }
    load();
  };
  const installRuntime = async () => {
    await api.installAiRuntime().catch(() => undefined);
    load();
  };
  const runtimeMissing = provider === "embedded" && status?.package === false;
  const failed = models.find((m) => m.download?.state === "error");
  const downloading = models.find((m) => m.download?.state === "downloading");
  const missing = models.every((m) => !m.installed);

  const select = async (id: string) => {
    await api.selectAiModel(id).catch(() => undefined);
    load();
  };

  return (
    <HudPanel title="Inteligência artificial">
      {error && <div className="toast-warn">{error}</div>}
      {status && (
        <dl className="kv">
          <dt>Tipo</dt>
          <dd>{provider === "embedded" ? "Embutida (grátis, offline)" : status.provider}</dd>
          <dt>Modelo</dt>
          <dd>{status.model}</dd>
          <dt>Status</dt>
          <dd className={status.available ? "ok-text" : "warn-text"}>
            {status.loading ? "Carregando…" : status.available ? "Pronta" : status.package === false ? "Aguardando motor" : "Aguardando modelo"}
          </dd>
        </dl>
      )}
      {runtimeMissing && (
        <div className="plan-b">
          <strong className="small">1º passo: instalar o motor de IA</strong>
          <p className="small muted" style={{ margin: "4px 0 8px" }}>
            Motor oficial do llama.cpp (gratuito, ~30 MB), compatível com qualquer processador. Roda escondido; nada para abrir.
          </p>
          {rt?.state === "downloading" ? (
            <span className="small muted"><Loader2 size={12} className="spin" /> Instalando… {Math.round((rt.progress ?? 0) * 100)}%</span>
          ) : (
            <button className="btn-mini" onClick={installRuntime}>
              <Cpu size={12} /> {rt?.state === "error" ? "Tentar de novo" : "Instalar motor"}
            </button>
          )}
          {rt?.state === "error" && rt.error && <div className="toast-warn" style={{ marginTop: 8 }}>{rt.error}</div>}
        </div>
      )}
      {provider === "embedded" && (
        <ul className="local-voices" style={{ marginTop: 12 }}>
          {models.map((m) => (
            <li key={m.id} className={m.active ? "is-active" : ""}>
              <label>
                <input type="radio" name="ai-model" disabled={!m.installed} checked={m.active} onChange={() => select(m.id)} />
                <span>
                  <strong>{m.name}</strong> <small className="muted">{m.size_gb} GB · {m.note}</small>
                </span>
              </label>
              {m.installed ? (
                <span className="ok-text small">{m.active ? "Em uso" : "Baixado"}</span>
              ) : m.download?.state === "downloading" ? (
                <span className="muted small" title={m.download.last_error ?? undefined}>
                  <Loader2 size={12} className="spin" /> {Math.round(m.download.progress * 100)}%
                  {m.download.attempt && m.download.attempt > 1 ? ` · tentativa ${m.download.attempt}` : ""}
                </span>
              ) : (
                <button className="btn-mini" onClick={() => download(m.id)}>
                  <Download size={12} /> {m.download?.state === "error" ? "Tentar de novo" : "Baixar"}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      {downloading?.download?.attempt && downloading.download.attempt > 1 && (
        <div className="toast-warn" style={{ marginTop: 10 }}>
          A conexão caiu, mas o download continua de onde parou (tentativa {downloading.download.attempt} de 8).
        </div>
      )}
      {failed?.download?.error && (
        <div className="toast-warn" style={{ marginTop: 10 }}>
          {failed.download.error}
        </div>
      )}
      {provider === "embedded" && missing && (
        <div className="plan-b">
          <strong className="small">Não consegue baixar por aqui?</strong>
          <ol className="small">
            <li>
              Baixe pelo navegador:{" "}
              {models.map((m) => (
                <a key={m.id} href={m.url} target="_blank" rel="noreferrer" className="btn-mini" style={{ marginRight: 6 }}>
                  <ExternalLink size={12} /> {m.name} ({m.size_gb} GB)
                </a>
              ))}
            </li>
            <li>Quando terminar, clique em:{" "}
              <button className="btn-mini" onClick={importFromDownloads}><FolderDown size={12} /> Importar do Downloads</button>
            </li>
          </ol>
          {importMsg && <div className={importMsg.ok ? "note-ok" : "toast-warn"}>{importMsg.text}</div>}
        </div>
      )}
      {status && !status.available && status.reason && provider === "embedded" && !busy && !failed && (
        <p className="small warn-text" style={{ marginTop: 10 }}>{status.reason}</p>
      )}
      <p className="muted small" style={{ marginTop: 10 }}>
        A IA roda no seu computador com o motor oficial do llama.cpp (licença MIT), gerenciado pelo próprio assistente, e modelos
        Qwen2.5 (licença Apache 2.0).
        Nada é pago, nenhum programa externo é necessário e, depois de baixada, funciona sem internet. Comandos como
        “abrir Spotify” funcionam mesmo antes de o modelo ser baixado.
      </p>
    </HudPanel>
  );
}

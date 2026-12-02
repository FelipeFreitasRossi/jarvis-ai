import { Maximize2, Minimize2, Power, RefreshCw, Rocket, Search, Skull, Target } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { HudPanel } from "../components/Hud";
import { api } from "../services/api";
import type { AppInfo, WindowInfo } from "../types";

export function Apps() {
  const [query, setQuery] = useState("");
  const [apps, setApps] = useState<AppInfo[]>([]);
  const [wins, setWins] = useState<WindowInfo[]>([]);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [winError, setWinError] = useState<string | null>(null);

  const loadWindows = useCallback(() => {
    api.windows().then((w) => { setWins(Array.isArray(w) ? w : []); setWinError(null); }).catch((e: Error) => setWinError(e.message));
  }, []);

  useEffect(() => {
    const t = window.setTimeout(() => {
      api.apps(query).then((r) => setApps(Array.isArray(r) ? r : [])).catch((e: Error) => setMsg({ ok: false, text: e.message }));
    }, 180);
    return () => window.clearTimeout(t);
  }, [query]);

  useEffect(() => {
    loadWindows();
    const t = window.setInterval(loadWindows, 5000);
    return () => window.clearInterval(t);
  }, [loadWindows]);

  const open = async (a: AppInfo) => {
    setMsg({ ok: true, text: `Abrindo ${a.name}…` });
    try {
      const r = (await api.openApp(a.id)) as { verified?: boolean; note?: string };
      setMsg(r.verified ? { ok: true, text: `${a.name} aberto e verificado.` } : { ok: true, text: r.note ?? `Comando enviado para ${a.name}.` });
      window.setTimeout(loadWindows, 1500);
    } catch (e) {
      setMsg({ ok: false, text: (e as Error).message });
    }
  };

  const act = async (w: WindowInfo, action: "focus" | "minimize" | "maximize" | "close" | "force_close") => {
    const name = w.process.replace(/\.exe$/i, "");
    try {
      await api.windowAction(action === "force_close" ? name : w.title, action);
      if (action === "close" || action === "force_close") setMsg({ ok: true, text: `Solicitado fechamento de ${w.title}.` });
    } catch (e) {
      setMsg({ ok: false, text: (e as Error).message });
    }
    window.setTimeout(loadWindows, 800);
  };

  return (
    <div className="card-grid card-grid--2">
      <HudPanel title="Aplicativos instalados">
        <label className="search">
          <Search size={15} />
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Pesquisar (ex.: chrome, vs code, spotify)" />
        </label>
        {msg && <div className={msg.ok ? "note-ok" : "toast-error"}>{msg.text}</div>}
        <ul className="app-list">
          {apps.map((a) => (
            <li key={a.id}>
              <span>{a.name}</span>
              <button className="btn-mini" onClick={() => open(a)} title={`Abrir ${a.name}`}>
                <Rocket size={13} /> Abrir
              </button>
            </li>
          ))}
          {apps.length === 0 && <li className="muted small">Nenhum aplicativo encontrado.</li>}
        </ul>
        <p className="muted small">Terminais, editores de registro e desinstaladores não aparecem aqui por segurança.</p>
      </HudPanel>

      <HudPanel title="Janelas abertas" right={<button className="icon-btn" onClick={loadWindows} title="Atualizar"><RefreshCw size={14} /></button>}>
        {winError ? (
          <div className="toast-error">{winError}</div>
        ) : (
          <ul className="win-list">
            {wins.map((w) => (
              <li key={w.hwnd}>
                <div className="win-list__info">
                  <strong title={w.title}>{w.title}</strong>
                  <small>{w.process} · {w.memory_mb} MB{w.minimized ? " · minimizada" : ""}</small>
                </div>
                <div className="win-list__actions">
                  <button className="icon-btn" onClick={() => act(w, "focus")} title="Alternar para"><Target size={13} /></button>
                  <button className="icon-btn" onClick={() => act(w, "minimize")} title="Minimizar"><Minimize2 size={13} /></button>
                  <button className="icon-btn" onClick={() => act(w, "maximize")} title="Maximizar"><Maximize2 size={13} /></button>
                  <button className="icon-btn" onClick={() => act(w, "close")} title="Fechar"><Power size={13} /></button>
                  <button className="icon-btn icon-btn--danger" onClick={() => act(w, "force_close")} title="Forçar encerramento (pede confirmação)"><Skull size={13} /></button>
                </div>
              </li>
            ))}
            {wins.length === 0 && <li className="muted small">Nenhuma janela listada.</li>}
          </ul>
        )}
      </HudPanel>
    </div>
  );
}

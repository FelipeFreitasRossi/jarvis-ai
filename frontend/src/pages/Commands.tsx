import { AppWindow, Bot, Clock, Cpu, Folder, Globe, LayoutGrid, MessageCircle, Music, Play, Search, Timer } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { HudPanel } from "../components/Hud";
import { useAssistantName } from "../hooks/useAssistant";
import type { JarvisApi } from "../hooks/useJarvis";
import { api } from "../services/api";
import type { CommandCategory } from "../types";

const ICONS: Record<string, typeof Bot> = {
  app: AppWindow, music: Music, timer: Timer, globe: Globe, folder: Folder, cpu: Cpu, clock: Clock, chat: MessageCircle, panel: LayoutGrid,
};

/** Repertório: todas as frases que o JARVIS entende, com botão para experimentar. */
export function Commands({ j }: { j: JarvisApi }) {
  const name = useAssistantName();
  const [cats, setCats] = useState<CommandCategory[]>([]);
  const [query, setQuery] = useState("");
  const [sent, setSent] = useState<string | null>(null);

  useEffect(() => {
    api.commands().then((r) => setCats(Array.isArray(r) ? r : [])).catch(() => undefined);
  }, []);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return cats;
    return cats
      .map((c) => ({ ...c, examples: c.examples.filter((e) => e.toLowerCase().includes(q) || c.category.toLowerCase().includes(q)) }))
      .filter((c) => c.examples.length);
  }, [cats, query]);

  const tryIt = (phrase: string) => {
    const text = phrase.replace(/\s*\(.*\)\s*$/, "");
    if (j.sendChat(text, "text")) {
      setSent(text);
      window.setTimeout(() => setSent(null), 3000);
    }
  };

  const total = cats.reduce((n, c) => n + c.examples.length, 0);

  return (
    <div className="page">
      <div className="commands-head">
        <p className="muted">
          Fale <strong>“{name},”</strong> seguido de qualquer frase abaixo (ou variações dela). São {total} exemplos; os comandos
          diretos respondem na hora, e o que não estiver aqui vai para a IA, que entende conversa livre.
        </p>
        <label className="search">
          <Search size={15} />
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Procurar comando (ex.: volume, lembrete)" />
        </label>
        {sent && <div className="note-ok">Enviado: “{sent}”</div>}
      </div>
      <div className="card-grid">
        {filtered.map((c) => {
          const Icon = ICONS[c.icon] ?? Bot;
          return (
            <HudPanel key={c.category} title={c.category} right={<Icon size={15} />}>
              <ul className="cmd-list">
                {c.examples.map((e) => (
                  <li key={e}>
                    <span>{e}</span>
                    <button className="icon-btn" onClick={() => tryIt(e)} title="Experimentar agora">
                      <Play size={12} />
                    </button>
                  </li>
                ))}
              </ul>
            </HudPanel>
          );
        })}
        {cats.length === 0 && <div className="muted">Carregando… (se não aparecer, o backend está desatualizado: extraia o zip completo).</div>}
      </div>
    </div>
  );
}

import { Plus, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { CommandBar, MessageList } from "../components/ChatPanel";
import { HudPanel } from "../components/Hud";
import type { JarvisApi } from "../hooks/useJarvis";
import { api } from "../services/api";
import type { ConversationSummary } from "../types";

export function Conversations({ j }: { j: JarvisApi }) {
  const [list, setList] = useState<ConversationSummary[]>([]);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(() => {
    api.conversations().then((r) => setList(Array.isArray(r) ? r : [])).catch((e: Error) => setError(e.message));
  }, []);

  useEffect(refresh, [refresh, j.messages.length]);

  const remove = async (id: number) => {
    if (!window.confirm("Excluir esta conversa definitivamente?")) return;
    await api.deleteConversation(id);
    if (j.conversationId === id) await j.openConversation(null);
    refresh();
  };

  return (
    <div className="page page--split">
      <HudPanel
        title="Conversas"
        right={
          <button className="icon-btn" onClick={() => j.openConversation(null)} title="Nova conversa">
            <Plus size={16} />
          </button>
        }
      >
        {error && <div className="toast-error">{error}</div>}
        <ul className="conv-list">
          {list.map((c) => (
            <li key={c.id} className={c.id === j.conversationId ? "is-active" : ""}>
              <button onClick={() => j.openConversation(c.id)}>
                <span>{c.title}</span>
                <small>{new Date(c.updated_at).toLocaleString("pt-BR")}</small>
              </button>
              <button className="icon-btn" onClick={() => remove(c.id)} aria-label="Excluir conversa">
                <Trash2 size={14} />
              </button>
            </li>
          ))}
          {list.length === 0 && <li className="muted small">Nenhuma conversa registrada.</li>}
        </ul>
      </HudPanel>
      <HudPanel title={j.conversationId ? `Conversa #${j.conversationId}` : "Nova conversa"} className="grow">
        <div className="chat-full">
          <MessageList messages={j.messages} />
          <CommandBar state={j.state} connected={j.connected} onSend={j.sendChat} onCancel={j.cancel} />
        </div>
      </HudPanel>
    </div>
  );
}

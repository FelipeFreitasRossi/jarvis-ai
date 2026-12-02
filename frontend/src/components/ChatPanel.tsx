import { AnimatePresence, motion } from "framer-motion";
import { CheckCircle2, Loader2, Mic, MicOff, Send, Square, XCircle } from "lucide-react";
import type React from "react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useAssistantName } from "../hooks/useAssistant";
import type { AssistantState, ChatMessage, ToolActivity } from "../types";

function time(iso: string | null) {
  if (!iso) return "";
  return new Date(iso).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
}

export function MessageList({ messages, compact = false }: { messages: ChatMessage[]; compact?: boolean }) {
  const name = useAssistantName();
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // Em navegadores recentes scrollIntoView retorna uma Promise; não pode ser retornada ao React.
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length]);

  if (messages.length === 0) {
    return <div className="messages messages--empty">Diga “Bom dia, {name}” para começar.</div>;
  }
  return (
    <div className={`messages ${compact ? "messages--compact" : ""}`}>
      <AnimatePresence initial={false}>
        {messages.map((m) => (
          <motion.div
            key={m.id}
            className={`msg msg--${m.role}`}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.25 }}
          >
            <div className="msg__meta">
              <span>{m.role === "user" ? "Você" : name}</span>
              <span>{time(m.created_at)}</span>
            </div>
            <div className="msg__body">{m.content}</div>
          </motion.div>
        ))}
      </AnimatePresence>
      <div ref={endRef} />
    </div>
  );
}

export function ToolFeed({ tools }: { tools: ToolActivity[] }) {
  if (tools.length === 0) return <div className="muted small">Nenhuma ferramenta executada nesta sessão.</div>;
  return (
    <ul className="tool-feed">
      {tools.slice(0, 6).map((t) => (
        <li key={t.id} className={`tool-feed__item tool-feed__item--${t.status}`} title={t.error ?? undefined}>
          {t.status === "running" ? <Loader2 size={14} className="spin" /> : t.status === "ok" ? <CheckCircle2 size={14} /> : <XCircle size={14} />}
          <code>{t.name}</code>
        </li>
      ))}
    </ul>
  );
}

export interface MicControl {
  on: boolean;
  supported: boolean;
  toggle: () => void;
}

export function CommandBar({
  state,
  connected,
  onSend,
  onCancel,
  mic,
  inputRef,
  listening = false,
}: {
  state: AssistantState;
  connected: boolean;
  onSend: (text: string) => boolean;
  onCancel: () => void;
  mic?: MicControl;
  inputRef?: React.RefObject<HTMLInputElement>;
  /** Escuta acordada (ouvindo o pedido agora). */
  listening?: boolean;
}) {
  const name = useAssistantName();
  const [text, setText] = useState("");
  const busy = state === "thinking" || state === "executing";

  const submit = (e: FormEvent) => {
    e.preventDefault();
    // Pode enviar mesmo com a IA pensando: comandos diretos respondem na hora.
    if (!text.trim()) return;
    if (onSend(text.trim())) setText("");
  };

  return (
    <form className="command-bar" onSubmit={submit}>
      <button
        type="button"
        className={`command-bar__mic ${mic?.on ? "is-on" : ""} ${listening ? "is-awake" : ""}`}
        disabled={!mic || !mic.supported}
        onClick={mic?.toggle}
        title={
          !mic?.supported
            ? "Seu navegador não tem reconhecimento de fala. Use o Chrome ou o Edge."
            : mic.on
              ? `Escuta ligada: diga “${name}” e o seu pedido. Clique para desligar.`
              : "Ligar a escuta por voz"
        }
        aria-pressed={mic?.on ?? false}
        aria-label="Escuta por voz"
      >
        {mic?.on ? <Mic size={20} /> : <MicOff size={20} />}
      </button>
      <input
        ref={inputRef}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => e.key === "Escape" && (e.target as HTMLInputElement).blur()}
        placeholder={connected ? `Fale “${name}…” ou escreva aqui` : "Aguardando conexão com o backend…"}
        disabled={!connected}
        aria-label="Comando"
        maxLength={8000}
      />
      {busy && !text.trim() ? (
        <button type="button" className="command-bar__send command-bar__send--cancel" onClick={onCancel} aria-label="Cancelar">
          <Square size={16} />
        </button>
      ) : (
        <button type="submit" className="command-bar__send" disabled={!connected || !text.trim()} aria-label="Enviar">
          <Send size={16} />
        </button>
      )}
    </form>
  );
}

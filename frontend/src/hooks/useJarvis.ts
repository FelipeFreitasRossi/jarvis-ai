import { useCallback, useEffect, useRef, useState } from "react";
import { api, wsUrl } from "../services/api";
import { APP_VERSION } from "../version";
import type {
  AiStatus,
  AssistantState,
  ChatMessage,
  ConfirmationRequest,
  LiveStream,
  Metrics,
  ServerEvent,
  ToolActivity,
} from "../types";

const HISTORY_POINTS = 60;
const CONV_KEY = "jarvis.conversationId";

function loadConversationId(): number | null {
  try {
    const raw = localStorage.getItem(CONV_KEY);
    return raw ? Number(raw) : null;
  } catch {
    return null;
  }
}

function saveConversationId(id: number | null) {
  try {
    if (id == null) localStorage.removeItem(CONV_KEY);
    else localStorage.setItem(CONV_KEY, String(id));
  } catch {
    /* armazenamento indisponível */
  }
}

export interface JarvisApi {
  connected: boolean;
  state: AssistantState;
  stateDetail: string;
  ai: AiStatus | null;
  messages: ChatMessage[];
  metrics: Metrics | null;
  history: Metrics[];
  tools: ToolActivity[];
  confirmations: ConfirmationRequest[];
  lastError: string | null;
  conversationId: number | null;
  /** Última resposta do JARVIS recebida ao vivo (não inclui histórico carregado). */
  incoming: ChatMessage | null;
  /** Resposta da IA chegando em partes (para falar e mostrar enquanto é gerada). */
  stream: LiveStream | null;
  /** Texto explicando incompatibilidade de versão entre frontend e backend, se houver. */
  versionProblem: string | null;
  sendChat: (text: string, source?: "text" | "voice") => boolean;
  confirm: (id: string, approved: boolean) => void;
  cancel: () => void;
  openConversation: (id: number | null) => Promise<void>;
}

export function useJarvis(): JarvisApi {
  const [connected, setConnected] = useState(false);
  const [state, setState] = useState<AssistantState>("offline");
  const [stateDetail, setStateDetail] = useState("");
  const [ai, setAi] = useState<AiStatus | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [history, setHistory] = useState<Metrics[]>([]);
  const [tools, setTools] = useState<ToolActivity[]>([]);
  const [confirmations, setConfirmations] = useState<ConfirmationRequest[]>([]);
  const [lastError, setLastError] = useState<string | null>(null);
  const [conversationId, setConversationId] = useState<number | null>(loadConversationId);
  const [incoming, setIncoming] = useState<ChatMessage | null>(null);
  const [versionProblem, setVersionProblem] = useState<string | null>(null);
  const [stream, setStream] = useState<LiveStream | null>(null);
  const streamedRef = useRef(false);

  const wsRef = useRef<WebSocket | null>(null);
  const convRef = useRef<number | null>(conversationId);
  const retryRef = useRef(0);

  useEffect(() => {
    convRef.current = conversationId;
    saveConversationId(conversationId);
  }, [conversationId]);

  const handleEvent = useCallback((evt: ServerEvent) => {
    switch (evt.type) {
      case "hello":
        setState(evt.payload.state);
        setAi(evt.payload.ai);
        setConfirmations(evt.payload.pending_confirmations);
        break;
      case "state":
        setState(evt.payload.state);
        setStateDetail(evt.payload.detail);
        break;
      case "message": {
        const msg = evt.payload;
        // Só exibe mensagens da conversa ativa (ou adota a nova conversa criada).
        if (convRef.current == null || convRef.current === msg.conversation_id) {
          if (convRef.current == null) {
            convRef.current = msg.conversation_id;
            setConversationId(msg.conversation_id);
          }
          setMessages((prev) => (prev.some((m) => m.id === msg.id) ? prev : [...prev, msg]));
        }
        if (msg.role === "assistant") {
          const final = { ...msg, streamed: streamedRef.current };
          streamedRef.current = false;
          // Mantém o stream (já marcado como encerrado) para o App falar o trecho final antes de liberar a fala.
          setIncoming(final);
        }
        break;
      }
      case "tool_started":
        setTools((prev) => [
          { id: evt.payload.id, name: evt.payload.name, status: "running" as const, startedAt: Date.now() },
          ...prev.filter((t) => t.id !== evt.payload.id),
        ].slice(0, 12));
        break;
      case "tool_finished":
        setTools((prev) =>
          prev.map((t) =>
            t.id === evt.payload.id ? { ...t, status: evt.payload.ok ? "ok" : "error", error: evt.payload.error } : t,
          ),
        );
        break;
      case "confirmation_request":
        setConfirmations((prev) => [...prev.filter((c) => c.id !== evt.payload.id), evt.payload]);
        break;
      case "confirmation_resolved":
        setConfirmations((prev) => prev.filter((c) => c.tool !== evt.payload.tool));
        break;
      case "metrics":
        setMetrics(evt.payload);
        setHistory((prev) => [...prev, evt.payload].slice(-HISTORY_POINTS));
        break;
      case "delta": {
        const { stream_id, segment, text } = evt.payload;
        setStream((prev) =>
          prev && prev.id === stream_id && prev.segment === segment
            ? { ...prev, text: prev.text + text }
            : { id: stream_id, segment, text, ended: false },
        );
        break;
      }
      case "delta_end":
        streamedRef.current = true;
        setStream((prev) => (prev && prev.id === evt.payload.stream_id ? { ...prev, ended: true } : prev));
        break;
      case "notification": {
        // Lembretes/timers: entram na conversa e são falados como uma resposta do JARVIS.
        const msg: ChatMessage = {
          id: -Date.now(),
          conversation_id: convRef.current ?? 0,
          role: "assistant",
          content: evt.payload.message,
          source: "text",
          created_at: new Date().toISOString(),
        };
        setMessages((prev) => [...prev, msg]);
        setIncoming(msg);
        break;
      }
      case "info":
      case "error":
        setLastError(evt.payload.message);
        window.setTimeout(() => setLastError(null), 5000);
        break;
      default:
        break;
    }
  }, []);

  useEffect(() => {
    let disposed = false;
    let timer: number | undefined;
    let ping: number | undefined;

    const connect = () => {
      const ws = new WebSocket(wsUrl());
      wsRef.current = ws;

      ws.onopen = () => {
        retryRef.current = 0;
        setConnected(true);
        api.status().then((s) => setAi(s.ai)).catch(() => undefined);
        api.health()
          .then((h) =>
            setVersionProblem(
              h.version === APP_VERSION
                ? null
                : `O backend está em outra versão (${h.version ?? "antiga"}; a interface é ${APP_VERSION}).`,
            ),
          )
          .catch(() => undefined);
        ping = window.setInterval(() => ws.readyState === WebSocket.OPEN && ws.send('{"type":"ping"}'), 25000);
      };
      ws.onmessage = (e) => {
        try {
          handleEvent(JSON.parse(e.data) as ServerEvent);
        } catch {
          /* evento malformado: ignora */
        }
      };
      ws.onclose = () => {
        window.clearInterval(ping);
        setConnected(false);
        setState("offline");
        if (disposed) return;
        const delay = Math.min(1000 * 2 ** retryRef.current, 10000);
        retryRef.current += 1;
        timer = window.setTimeout(connect, delay);
      };
      ws.onerror = () => ws.close();
    };

    // Conecta no próximo ciclo: no modo de desenvolvimento o React monta e desmonta
    // o componente uma vez antes do uso real; assim nenhuma conexão é aberta e
    // abortada à toa (o que gerava "ws proxy socket error: ECONNABORTED" no Vite).
    timer = window.setTimeout(connect, 0);
    return () => {
      disposed = true;
      window.clearTimeout(timer);
      window.clearInterval(ping);
      const ws = wsRef.current;
      if (ws) {
        ws.onclose = null;
        ws.onerror = null;
        if (ws.readyState === WebSocket.CONNECTING) ws.onopen = () => ws.close();
        else ws.close();
      }
    };
  }, [handleEvent]);

  // Carrega o histórico da conversa persistida ao iniciar.
  useEffect(() => {
    if (conversationId != null && messages.length === 0) {
      api.messages(conversationId).then(setMessages).catch(() => setConversationId(null));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const sendChat = useCallback((text: string, source: "text" | "voice" = "text") => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN || !text.trim()) return false;
    ws.send(JSON.stringify({ type: "chat", text, conversation_id: convRef.current, source }));
    return true;
  }, []);

  const confirm = useCallback((id: string, approved: boolean) => {
    wsRef.current?.send(JSON.stringify({ type: "confirm", id, approved }));
    setConfirmations((prev) => prev.filter((c) => c.id !== id));
  }, []);

  const cancel = useCallback(() => {
    wsRef.current?.send(JSON.stringify({ type: "cancel" }));
  }, []);

  const openConversation = useCallback(async (id: number | null) => {
    setConversationId(id);
    convRef.current = id;
    setMessages(id == null ? [] : await api.messages(id));
  }, []);

  return {
    connected, state, stateDetail, ai, messages, metrics, history, tools, confirmations,
    lastError, conversationId, incoming, stream, versionProblem, sendChat, confirm, cancel, openConversation,
  };
}

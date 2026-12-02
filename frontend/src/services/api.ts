import type {
  AIModelOption,
  CommandCategory,
  AiStatus,
  ActionLogEntry,
  DiagnosticCheck,
  LocalVoiceOption,
  AgentInfo,
  AppInfo,
  VoiceOption,
  WindowInfo,
  ChatMessage,
  ConversationSummary,
  ProcessInfo,
  SystemStatus,
  ToolInfo,
} from "../types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      /* corpo não-JSON */
    }
    throw new Error(`${res.status}: ${detail}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  status: () => request<SystemStatus>("/api/status"),
  conversations: () => request<ConversationSummary[]>("/api/conversations"),
  messages: (id: number) => request<ChatMessage[]>(`/api/conversations/${id}/messages`),
  deleteConversation: (id: number) => request<{ deleted: number }>(`/api/conversations/${id}`, { method: "DELETE" }),
  processes: (sortBy: "cpu" | "memory" = "cpu", limit = 12) =>
    request<ProcessInfo[]>(`/api/system/processes?sort_by=${sortBy}&limit=${limit}`),
  tools: () => request<ToolInfo[]>("/api/tools"),
  agents: () => request<AgentInfo[]>("/api/agents"),
  actionLogs: (limit = 100) => request<ActionLogEntry[]>(`/api/logs/actions?limit=${limit}`),
  commands: () => request<CommandCategory[]>("/api/commands"),
  aiModels: () => request<{ provider: string; status: AiStatus; models: AIModelOption[] }>("/api/ai/models"),
  downloadAiModel: (id: string) => request<Record<string, unknown>>(`/api/ai/models/${id}/download`, { method: "POST" }),
  installAiRuntime: () => request<Record<string, unknown>>("/api/ai/runtime/install", { method: "POST" }),
  importAiModel: () => request<{ imported: string }>("/api/ai/models/import", { method: "POST" }),
  selectAiModel: (id: string) => request<AiStatus>(`/api/ai/models/${id}/select`, { method: "POST" }),
  health: () => request<{ status: string; version?: string; name?: string }>("/api/health"),
  assistant: () => request<{ name: string; default: string; wake_words: string[] }>("/api/assistant"),
  setAssistant: (name: string) =>
    request<{ name: string; wake_words: string[] }>("/api/assistant", { method: "PUT", body: JSON.stringify({ name }) }),
  diagnostics: (deep = false) => request<{ version: string; checks: DiagnosticCheck[] }>(`/api/diagnostics${deep ? "?deep=true" : ""}`),
  voices: () => request<{ voices: VoiceOption[]; local_voices?: LocalVoiceOption[]; default: string; default_local?: string }>("/api/tts/voices"),
  downloadLocalVoice: (id: string) => request<Record<string, unknown>>(`/api/tts/local-voices/${id}/download`, { method: "POST" }),
  ttsStatus: () => request<TTSStatus>("/api/tts/status"),
  apps: (query = "") => request<AppInfo[]>(`/api/apps?query=${encodeURIComponent(query)}`),
  openApp: (id: string) => request<Record<string, unknown>>("/api/apps/open", { method: "POST", body: JSON.stringify({ id }) }),
  windows: () => request<WindowInfo[]>("/api/apps/windows"),
  windowAction: (app: string, action: "focus" | "minimize" | "maximize" | "restore" | "close" | "force_close") =>
    request<Record<string, unknown>>("/api/apps/window", { method: "POST", body: JSON.stringify({ app, action }) }),
};

export type SpeechEngine = "edge" | "piper" | "browser";

/** Sintetiza fala no backend (Edge TTS online ou Piper local). Lança erro se nenhum motor funcionar. */
export async function fetchSpeech(
  text: string,
  opts: { voice: string; localVoice: string; rate: number; pitch: number; engine: "auto" | "edge" | "piper" },
  signal?: AbortSignal,
): Promise<{ blob: Blob; engine: SpeechEngine } | null> {
  const res = await fetch("/api/tts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, voice: opts.voice, local_voice: opts.localVoice, rate: opts.rate, pitch: opts.pitch, engine: opts.engine }),
    signal,
  });
  if (res.status === 204) return null;
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* ignora */
    }
    throw new Error(detail);
  }
  const engine = (res.headers.get("X-TTS-Engine") as SpeechEngine | null) ?? "edge";
  return { blob: await res.blob(), engine };
}

export interface TTSStatus {
  engine: "auto" | "edge" | "piper";
  last_engine: string | null;
  last_error: string | null;
  edge: { cooling_down: boolean };
  piper: { available: boolean; model: string; reason: string | null; installed?: string[]; package?: boolean };
}

export function wsUrl(): string {
  // Conexão direta com o backend (configurada no vite.config.ts).
  if (typeof __JARVIS_WS_URL__ === "string" && __JARVIS_WS_URL__) return __JARVIS_WS_URL__;
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${window.location.host}/ws`;
}

export type AssistantState =
  | "online"
  | "listening"
  | "thinking"
  | "executing"
  | "speaking"
  | "error"
  | "offline";

export interface ChatMessage {
  id: number;
  conversation_id: number;
  role: "user" | "assistant" | "system";
  content: string;
  source: "text" | "voice";
  created_at: string | null;
  /** A resposta já foi falada aos poucos enquanto era gerada. */
  streamed?: boolean;
}

export interface LiveStream {
  id: string;
  segment: number;
  text: string;
  ended: boolean;
}

export interface Metrics {
  timestamp: number;
  cpu: { percent: number; cores_logical: number; cores_physical: number | null; freq_mhz: number | null };
  memory: { percent: number; used_gb: number; total_gb: number; available_gb: number };
  disk: { mount: string; percent: number; used_gb: number; total_gb: number; free_gb: number };
  network: { upload_kbps: number; download_kbps: number };
  uptime_seconds: number;
}

export interface AiStatus {
  available: boolean;
  provider: string;
  model: string;
  reason: string | null;
  loading?: boolean;
  package?: boolean;
  runtime?: string;
  runtime_install?: { state: "downloading" | "done" | "error"; progress: number; error: string | null; version?: string } | null;
}

export interface ModuleStatus {
  available: boolean;
  stage: number;
  note?: string;
}

export interface SystemStatus {
  state: AssistantState;
  ai: AiStatus;
  modules: Record<string, ModuleStatus>;
  allowed_dirs: string[];
}

export interface ConfirmationRequest {
  id: string;
  tool: string;
  summary: string;
  arguments: Record<string, unknown>;
  level: "safe" | "controlled" | "sensitive";
  created_at: number;
}

export interface ToolActivity {
  id: string;
  name: string;
  status: "running" | "ok" | "error";
  error?: string | null;
  startedAt: number;
}

export interface ConversationSummary {
  id: number;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ProcessInfo {
  pid: number;
  name: string;
  cpu_percent: number;
  memory_mb: number;
  status: string;
}

export interface ToolInfo {
  name: string;
  description: string;
  level: "safe" | "controlled" | "sensitive";
  agent: string;
  enabled: boolean;
}

export interface AgentInfo {
  id: string;
  name: string;
  role: string;
  stage: number;
  enabled: boolean;
}

export interface ActionLogEntry {
  id: number;
  tool: string;
  agent: string;
  level: string;
  arguments: Record<string, unknown> | null;
  status: "ok" | "error" | "denied" | "timeout" | "blocked";
  result_summary: string;
  duration_ms: number;
  conversation_id: number | null;
  created_at: string;
}

export type ServerEvent =
  | { type: "hello"; payload: { state: AssistantState; ai: AiStatus; pending_confirmations: ConfirmationRequest[] } }
  | { type: "state"; payload: { state: AssistantState; detail: string } }
  | { type: "message"; payload: ChatMessage }
  | { type: "tool_started"; payload: { id: string; name: string; conversation_id: number } }
  | { type: "tool_finished"; payload: { id: string; name: string; ok: boolean; error: string | null; conversation_id: number } }
  | { type: "confirmation_request"; payload: ConfirmationRequest }
  | { type: "confirmation_resolved"; payload: { tool: string; approved: boolean } }
  | { type: "metrics"; payload: Metrics }
  | { type: "error"; payload: { message: string } }
  | { type: "info"; payload: { message: string } }
  | { type: "delta"; payload: { stream_id: string; segment: number; text: string; conversation_id: number } }
  | { type: "delta_end"; payload: { stream_id: string; segment: number; conversation_id: number } }
  | { type: "notification"; payload: { id: string; kind: string; text: string; message: string } }
  | { type: "pong"; payload: Record<string, never> };

export interface CommandCategory {
  category: string;
  icon: string;
  examples: string[];
}

export type PageId =
  | "commands"
  | "overview"
  | "conversations"
  | "automations"
  | "apps"
  | "files"
  | "vision"
  | "memory"
  | "agents"
  | "settings"
  | "logs";

export interface AppInfo {
  id: string;
  name: string;
  source: "start_menu" | "builtin";
}

export interface WindowInfo {
  hwnd: number;
  title: string;
  pid: number;
  process: string;
  memory_mb: number;
  minimized: boolean;
  responding: boolean;
}

export interface LocalVoiceOption {
  id: string;
  name: string;
  gender: string;
  note: string;
  installed: boolean;
  download: { state: "downloading" | "done" | "error"; progress: number; error: string | null } | null;
}

export interface AIModelOption {
  id: string;
  name: string;
  file: string;
  size_gb: number;
  ram_gb: number;
  note: string;
  url: string;
  installed: boolean;
  active: boolean;
  download: {
    state: "downloading" | "done" | "error";
    progress: number;
    error: string | null;
    attempt?: number;
    last_error?: string;
    done?: number;
    total?: number;
  } | null;
}

export interface DiagnosticCheck {
  id: string;
  label: string;
  status: "ok" | "warn" | "error";
  detail: string;
  fix: string | null;
}

export interface VoiceOption {
  id: string;
  name: string;
  gender: string;
  note: string;
}

export type DashboardTab = Exclude<PageId, "overview"> | "overview";

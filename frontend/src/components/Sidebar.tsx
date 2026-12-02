import {
  Activity,
  AppWindow,
  Bot,
  Brain,
  Eye,
  FolderOpen,
  LayoutDashboard,
  MessagesSquare,
  ScrollText,
  Settings,
  Workflow,
} from "lucide-react";
import type { PageId } from "../types";

const ITEMS: { id: PageId; label: string; icon: typeof Activity; stage?: number }[] = [
  { id: "overview", label: "Visão geral", icon: LayoutDashboard },
  { id: "conversations", label: "Conversas", icon: MessagesSquare },
  { id: "automations", label: "Automações", icon: Workflow, stage: 10 },
  { id: "apps", label: "Aplicativos", icon: AppWindow, stage: 5 },
  { id: "files", label: "Arquivos", icon: FolderOpen, stage: 5 },
  { id: "vision", label: "Visão computacional", icon: Eye, stage: 9 },
  { id: "memory", label: "Memória", icon: Brain, stage: 6 },
  { id: "agents", label: "Agentes", icon: Bot },
  { id: "settings", label: "Configurações", icon: Settings },
  { id: "logs", label: "Logs", icon: ScrollText },
];

export function Sidebar({ page, onChange, connected }: { page: PageId; onChange: (p: PageId) => void; connected: boolean }) {
  return (
    <nav className="sidebar" aria-label="Navegação principal">
      <div className="sidebar__brand">
        <div className="sidebar__logo" aria-hidden>
          <span />
        </div>
        <div>
          <div className="sidebar__name">J.A.R.V.I.S.</div>
          <div className="sidebar__tag">{connected ? "link estabelecido" : "sem conexão"}</div>
        </div>
      </div>
      <ul>
        {ITEMS.map(({ id, label, icon: Icon, stage }) => (
          <li key={id}>
            <button
              className={`sidebar__item ${page === id ? "is-active" : ""}`}
              onClick={() => onChange(id)}
              title={stage ? `${label} — disponível na Etapa ${stage}` : label}
            >
              <Icon size={18} strokeWidth={1.6} />
              <span>{label}</span>
              {stage && <em className="sidebar__soon">E{stage}</em>}
            </button>
          </li>
        ))}
      </ul>
      <div className="sidebar__footer">v0.2 · Etapas 1–2</div>
    </nav>
  );
}

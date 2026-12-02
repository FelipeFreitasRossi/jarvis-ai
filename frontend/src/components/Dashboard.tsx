import { motion } from "framer-motion";
import { X } from "lucide-react";
import { useAssistantName } from "../hooks/useAssistant";
import type { JarvisApi } from "../hooks/useJarvis";
import type { AudioEngine } from "../hooks/useAudioEngine";
import type { VoiceSettingsApi } from "../hooks/useVoiceSettings";
import { Apps } from "../pages/Apps";
import { Commands } from "../pages/Commands";
import { Conversations } from "../pages/Conversations";
import { Agents, Logs, Settings } from "../pages/Info";
import { Overview } from "../pages/Overview";
import type { PageId } from "../types";
import { Emblem } from "./Emblem";
import { ModulePending } from "./Hud";

const TABS: { id: PageId; label: string; stage?: number }[] = [
  { id: "overview", label: "Visão geral" },
  { id: "commands", label: "Comandos" },
  { id: "conversations", label: "Conversas" },
  { id: "apps", label: "Aplicativos" },
  { id: "agents", label: "Agentes" },
  { id: "settings", label: "Configurações" },
  { id: "logs", label: "Logs" },
  { id: "automations", label: "Automações", stage: 10 },
  { id: "files", label: "Arquivos", stage: 5 },
  { id: "memory", label: "Memória", stage: 6 },
  { id: "vision", label: "Visão", stage: 9 },
];

interface Props {
  j: JarvisApi;
  tab: PageId;
  onTab: (t: PageId) => void;
  onClose: () => void;
  voice: VoiceSettingsApi;
  audio: AudioEngine;
}

/** Painel completo, exibido sobre o núcleo com a tecla A ou por voz. */
export function Dashboard({ j, tab, onTab, onClose, voice, audio }: Props) {
  const name = useAssistantName();
  const content = (() => {
    switch (tab) {
      case "overview":
        return <Overview j={j} />;
      case "commands":
        return <Commands j={j} />;
      case "conversations":
        return <Conversations j={j} />;
      case "apps":
        return <Apps />;
      case "agents":
        return <Agents />;
      case "settings":
        return <Settings j={j} voice={voice} audio={audio} />;
      case "logs":
        return <Logs />;
      case "automations":
        return <ModulePending title="Automações" stage={10} description="Rotinas de trabalho, estudos e encerramento configuráveis, com editor para ativar, editar e desativar." />;
      case "files":
        return <ModulePending title="Arquivos" stage={5} description="Criar, mover, copiar, renomear e pesquisar arquivos dentro dos diretórios permitidos. Abrir pastas já funciona por comando." />;
      case "vision":
        return <ModulePending title="Visão computacional" stage={9} description="Captura de tela sob demanda e interpretação de erros e elementos de interface. Webcam desligada por padrão." />;
      case "memory":
        return <ModulePending title="Memória" stage={6} description="Memória de longo prazo com visualização, pesquisa, edição, exclusão e histórico de alterações." />;
    }
  })();

  return (
    <motion.div
      className="dashboard"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.25 }}
    >
      <motion.div
        className="dashboard__inner"
        initial={{ y: 24, opacity: 0, scale: 0.985 }}
        animate={{ y: 0, opacity: 1, scale: 1 }}
        exit={{ y: 16, opacity: 0 }}
        transition={{ duration: 0.3, ease: [0.2, 0.8, 0.2, 1] }}
      >
        <header className="dashboard__head">
          <div className="dashboard__brand">
            <Emblem name={name} size={28} />
            <span className="dashboard__name">{name}</span>
          </div>
          <nav className="dashboard__tabs" aria-label="Seções">
            {TABS.map((t) => (
              <button
                key={t.id}
                className={`dashboard__tab ${tab === t.id ? "is-active" : ""} ${t.stage ? "is-pending" : ""}`}
                onClick={() => onTab(t.id)}
                title={t.stage ? `Disponível na Etapa ${t.stage}` : t.label}
              >
                {t.label}
                {tab === t.id && <motion.span layoutId="tab-underline" className="dashboard__underline" />}
              </button>
            ))}
          </nav>
          <button className="dashboard__close" onClick={onClose} title="Fechar (A ou Esc)">
            <kbd>Esc</kbd>
            <X size={16} />
          </button>
        </header>
        <div className="dashboard__body">{content}</div>
      </motion.div>
    </motion.div>
  );
}

import { AnimatePresence, motion } from "framer-motion";
import { LayoutGrid, Volume2, VolumeX } from "lucide-react";
import { useEffect, useState, type RefObject } from "react";
import { useAssistantName } from "../hooks/useAssistant";
import type { AssistantState, ChatMessage } from "../types";
import { CommandBar, type MicControl } from "./ChatPanel";
import { Emblem } from "./Emblem";
import { StatusBadge } from "./Hud";
import { VoiceOrb } from "./VoiceOrb";

interface Props {
  orbState: AssistantState;
  analyser: AnalyserNode | null;
  stateDetail: string;
  connected: boolean;
  aiLabel: string | null;
  backendState: AssistantState;
  lastReply: ChatMessage | null;
  /** Texto da resposta sendo gerada agora (legenda ao vivo). */
  live: string | null;
  heard: string;
  interim: string;
  awake: boolean;
  mic: MicControl;
  speakOn: boolean;
  onToggleSpeak: () => void;
  onOpenPanel: () => void;
  onSend: (text: string) => boolean;
  onCancel: () => void;
  inputRef: RefObject<HTMLInputElement>;
  notice: string | null;
}

function Clock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(t);
  }, []);
  return (
    <div className="stage__clock">
      <time className="stage__time">{now.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}</time>
      <span className="stage__date">{now.toLocaleDateString("pt-BR", { weekday: "long", day: "numeric", month: "long" })}</span>
    </div>
  );
}

/** Tela principal: o núcleo, as legendas e a barra de comando. */
export function Stage(p: Props) {
  const name = useAssistantName();
  // Legenda: o que está sendo ouvido agora, senão a última resposta por alguns segundos.
  const [caption, setCaption] = useState<{ who: "you" | "assistant"; text: string } | null>(null);

  useEffect(() => {
    if (p.interim) setCaption({ who: "you", text: p.interim });
  }, [p.interim]);
  useEffect(() => {
    if (p.heard) setCaption({ who: "you", text: p.heard });
  }, [p.heard]);
  useEffect(() => {
    if (p.live) setCaption({ who: "assistant", text: p.live });
  }, [p.live]);
  useEffect(() => {
    if (!p.lastReply) return;
    setCaption({ who: "assistant", text: p.lastReply.content });
    const t = window.setTimeout(() => setCaption(null), Math.min(25000, 6000 + p.lastReply.content.length * 60));
    return () => window.clearTimeout(t);
  }, [p.lastReply]);

  const h = new Date().getHours();
  const period = h >= 5 && h < 12 ? "Bom dia" : h >= 12 && h < 18 ? "Boa tarde" : "Boa noite";
  const idle = !caption && (p.orbState === "online" || p.orbState === "offline");

  const hint = !p.mic.on
    ? `Ligue o microfone para falar com ${name}`
    : p.awake
      ? "Pode falar, estou ouvindo"
      : `Diga “${name}, abrir Spotify” ou “${name}, mostrar painel”`;

  return (
    <div className="stage">
      <header className="stage__top">
        <div className="stage__brand">
          <Emblem name={name} size={36} />
          <span className={`stage__name ${idle ? "is-hidden" : ""}`}>{name}</span>
          <span
            className={`stage__link ${p.connected ? "is-on" : ""}`}
            title={p.connected ? "Conectado ao computador" : "Sem conexão com o backend"}
          />
        </div>
        <Clock />
      </header>

      <div className="stage__orb">
        <VoiceOrb state={p.orbState} analyser={p.analyser} />
      </div>

      <div className="stage__status">
        {!idle && <StatusBadge state={p.orbState} detail={p.orbState === p.backendState ? p.stateDetail : ""} />}
        <AnimatePresence mode="wait">
          {idle && (
            <motion.div
              key="wordmark"
              className="stage__wordmark"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.4 }}
            >
              <h1 className="stage__hero">{name}</h1>
              <p className="stage__greet">
                {p.connected ? `${period}. Em que posso ajudar?` : "Aguardando o backend para começar."}
              </p>
            </motion.div>
          )}
          {caption && (
            <motion.p
              key={caption.who + caption.text.slice(0, 24)}
              className={`stage__caption stage__caption--${caption.who}`}
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.3 }}
            >
              {caption.who === "you" && <span className="stage__who">Você</span>}
              {caption.text}
            </motion.p>
          )}
        </AnimatePresence>
      </div>

      <footer className="stage__bottom">
        {p.notice && <div className="stage__notice">{p.notice}</div>}
        <div className="stage__dock">
          <CommandBar
            state={p.backendState}
            connected={p.connected}
            onSend={p.onSend}
            onCancel={p.onCancel}
            mic={p.mic}
            inputRef={p.inputRef}
            listening={p.awake}
          />
          <div className="stage__tools">
            <button
              className={`ghost-btn ${p.speakOn ? "is-on" : ""}`}
              onClick={p.onToggleSpeak}
              title={p.speakOn ? `${name} responde falando (clique para silenciar)` : `${name} em silêncio (clique para ativar a voz)`}
              aria-pressed={p.speakOn}
              aria-label="Voz das respostas"
            >
              {p.speakOn ? <Volume2 size={18} /> : <VolumeX size={18} />}
            </button>
            <button className="ghost-btn" onClick={p.onOpenPanel} title="Abrir painel (tecla A)" aria-label="Abrir painel">
              <LayoutGrid size={18} />
            </button>
          </div>
        </div>
        <div className="stage__hint">
          <span>{hint}</span>
          <span className="stage__hint-keys"><kbd>A</kbd> painel</span>
          {p.aiLabel && <span className="stage__hint-ai">{p.aiLabel}</span>}
        </div>
      </footer>
    </div>
  );
}

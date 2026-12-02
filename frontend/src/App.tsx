import { AnimatePresence, MotionConfig } from "framer-motion";
import { useCallback, useEffect, useRef, useState } from "react";
import { ConfirmationDialog } from "./components/ConfirmationDialog";
import { Dashboard } from "./components/Dashboard";
import { Stage } from "./components/Stage";
import { loadAssistantName } from "./hooks/useAssistant";
import { useAudioEngine } from "./hooks/useAudioEngine";
import { useJarvis } from "./hooks/useJarvis";
import { useVoiceCommands } from "./hooks/useVoiceCommands";
import { useVoiceSettings } from "./hooks/useVoiceSettings";
import type { AssistantState, PageId } from "./types";

const WAKE_REPLIES = ["À sua disposição.", "Pois não?", "Estou ouvindo.", "Sim?"];
const FILLERS = ["Um momento.", "Deixa eu pensar.", "Só um instante."];

function isTyping(target: EventTarget | null) {
  const el = target as HTMLElement | null;
  return !!el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT" || el.isContentEditable);
}

export default function App() {
  const j = useJarvis();

  // Nome do assistente (Jarvis por padrão): recarrega sempre que o backend conecta.
  useEffect(() => {
    void loadAssistantName();
  }, [j.connected]);
  const voice = useVoiceSettings();
  const audio = useAudioEngine();
  const [panelOpen, setPanelOpen] = useState(false);
  const [tab, setTab] = useState<PageId>("overview");
  const inputRef = useRef<HTMLInputElement>(null);
  const v = voice.settings;

  const speakingRef = useRef(false);
  speakingRef.current = audio.speaking;

  // Fala uma frase e, ao terminar, abre a janela de conversa (sem precisar repetir "Jarvis").
  const followUpRef = useRef<(s: number) => void>(() => undefined);
  const speakOpts = useCallback(() => ({
    voice: v.voice,
    localVoice: v.localVoice,
    rate: v.rate,
    pitch: v.pitch,
    engine: v.engine,
    volume: v.volume,
    onEnd: () => {
      if (v.listen && v.followUpSeconds > 0) followUpRef.current(v.followUpSeconds);
    },
  }), [v.voice, v.localVoice, v.rate, v.pitch, v.engine, v.volume, v.listen, v.followUpSeconds]);

  const say = useCallback((text: string) => {
    if (!v.speak) return;
    void audio.speak(text, speakOpts());
  }, [audio, v.speak, speakOpts]);

  // Pedido por voz que vai demorar: avisa "Um momento" para você saber que foi ouvido.
  const voiceAskAtRef = useRef(0);

  const listener = useVoiceCommands({
    enabled: v.listen,
    isSpeaking: () => speakingRef.current,
    onCommand: (text) => {
      if (!j.sendChat(text, "voice")) say("Estou sem conexão com o meu núcleo no momento.");
      else voiceAskAtRef.current = Date.now();
    },
    onWake: () => say(WAKE_REPLIES[Math.floor(Math.random() * WAKE_REPLIES.length)]),
    onLocal: (action) => {
      if (action === "show_panel") {
        setPanelOpen(true);
        say("Painel exibido.");
      } else if (action === "hide_panel") {
        setPanelOpen(false);
        say("Painel recolhido.");
      } else {
        audio.stopSpeaking();
        j.cancel();
      }
    },
    onBargeIn: () => audio.stopSpeaking(),
  });
  followUpRef.current = listener.openFollowUp;

  // Microfone para o orbe reagir à sua voz enquanto a escuta estiver ligada.
  useEffect(() => {
    if (v.listen) void audio.startMic();
    else audio.stopMic();
  }, [v.listen, audio.startMic, audio.stopMic]); // eslint-disable-line react-hooks/exhaustive-deps

  // Resposta da IA chegando em partes: fala cada frase assim que ela termina de ser gerada.
  const streamPosRef = useRef({ key: "", id: "", spoken: 0 });
  useEffect(() => {
    const s = j.stream;
    if (!s || !v.speak) return;
    voiceAskAtRef.current = 0;
    const key = `${s.id}:${s.segment}`;
    if (streamPosRef.current.key !== key) {
      if (streamPosRef.current.id !== s.id) audio.holdOpen();   // nova resposta: mantém a fala aberta até o fim
      streamPosRef.current = { key, id: s.id, spoken: 0 };
    }
    const pos = streamPosRef.current;
    const rest = s.text.slice(pos.spoken);
    const upTo = rest.match(/^[\s\S]*[.!?…:;](?=\s)/);       // até a última frase completa
    if (upTo && upTo[0].trim()) {
      audio.enqueue(upTo[0], speakOpts());
      pos.spoken += upTo[0].length;
    }
    if (s.ended) {
      const tail = s.text.slice(pos.spoken);
      if (tail.trim()) audio.enqueue(tail, speakOpts());
      pos.spoken = s.text.length;
    }
  }, [j.stream, v.speak, audio, speakOpts]);

  // Respostas novas do JARVIS são faladas (as que vieram em partes já foram faladas acima).
  const lastSpokenRef = useRef<number | null>(null);
  useEffect(() => {
    const msg = j.incoming;
    if (!msg || msg.id === lastSpokenRef.current) return;
    lastSpokenRef.current = msg.id;
    voiceAskAtRef.current = 0;
    if (msg.streamed && v.speak) {
      audio.release();
      return;
    }
    say(msg.content);
  }, [j.incoming, say, v.speak, audio]);

  // "Um momento." se um pedido por voz levar mais de 2,5 s para começar a ser respondido.
  useEffect(() => {
    if (j.state !== "thinking" || !voiceAskAtRef.current || !v.speak) return;
    const t = window.setTimeout(() => {
      if (voiceAskAtRef.current && Date.now() - voiceAskAtRef.current >= 2400 && !audio.speaking) {
        voiceAskAtRef.current = 0;
        audio.holdOpen();
        audio.enqueue(FILLERS[Math.floor(Math.random() * FILLERS.length)], speakOpts());
      }
    }, 2500);
    return () => window.clearTimeout(t);
  }, [j.state, v.speak, audio, speakOpts]);

  // Atalhos: A abre/fecha o painel, Esc fecha, Enter ou / foca o campo de comando.
  // Registrado uma única vez; lê o estado atual por refs.
  const panelOpenRef = useRef(panelOpen);
  panelOpenRef.current = panelOpen;
  const stopSpeakingRef = useRef(audio.stopSpeaking);
  stopSpeakingRef.current = audio.stopSpeaking;
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || isTyping(e.target)) return;
      if (e.key === "a" || e.key === "A") {
        e.preventDefault();
        setPanelOpen((o) => !o);
      } else if (e.key === "Escape") {
        setPanelOpen(false);
        stopSpeakingRef.current();
      } else if ((e.key === "Enter" || e.key === "/") && !panelOpenRef.current) {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // Estado visual do núcleo: falando > processando/executando/erro > escutando > estado do backend.
  const busy: AssistantState[] = ["thinking", "executing", "error", "offline"];
  const orbState: AssistantState = audio.speaking
    ? "speaking"
    : busy.includes(j.state)
      ? j.state
      : listener.awake || listener.interim
        ? "listening"
        : j.state;
  const analyser = audio.speaking ? audio.ttsAnalyser : audio.micAnalyser;

  const notice =
    (j.versionProblem
      ? `${j.versionProblem} Extraia de novo a pasta backend do zip mais recente (mantendo backend\\.env), rode install.bat e reinicie com stop.bat e start.bat.`
      : null) ??
    listener.error ??
    (audio.lastError && /microfone/i.test(audio.lastError) ? audio.lastError : null) ??
    (audio.needsUnlock && v.speak ? "Clique em qualquer lugar da tela para liberar o som." : null) ??
    (audio.engine === "browser" && v.speak
      ? "Voz neural indisponível: usando a voz do navegador. Veja Painel → Configurações → Voz."
      : null) ??
    j.lastError;

  const aiLabel = j.ai == null ? null : j.ai.available ? `IA ${j.ai.model}` : "IA: baixe o modelo em Configurações (tecla A)";

  return (
    <MotionConfig reducedMotion="user">
      <div className="app">
        <Stage
          orbState={orbState}
          analyser={analyser}
          stateDetail={j.stateDetail}
          connected={j.connected}
          aiLabel={aiLabel}
          backendState={j.state}
          lastReply={j.incoming}
          live={j.stream?.text ?? null}
          heard={listener.heard}
          interim={listener.interim}
          awake={listener.awake}
          mic={{ on: v.listen, supported: listener.supported, toggle: () => voice.update({ listen: !v.listen }) }}
          speakOn={v.speak}
          onToggleSpeak={() => {
            if (v.speak) audio.stopSpeaking();
            voice.update({ speak: !v.speak });
          }}
          onOpenPanel={() => setPanelOpen(true)}
          onSend={(text) => j.sendChat(text, "text")}
          onCancel={() => {
            j.cancel();
            audio.stopSpeaking();
          }}
          inputRef={inputRef}
          notice={notice}
        />
        <AnimatePresence>
          {panelOpen && (
            <Dashboard j={j} tab={tab} onTab={setTab} onClose={() => setPanelOpen(false)} voice={voice} audio={audio} />
          )}
        </AnimatePresence>
        <ConfirmationDialog
          requests={j.confirmations}
          onResolve={(id, ok) => {
            j.confirm(id, ok);
          }}
        />
      </div>
    </MotionConfig>
  );
}

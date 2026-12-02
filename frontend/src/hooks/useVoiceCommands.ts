import { wakeRegex } from "./useAssistant";
import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Escuta contínua com a palavra de ativação (o nome do assistente; "Jarvis" também vale).
 *
 * Usa o reconhecimento de fala do navegador (Web Speech API): é gratuito e
 * entende português muito bem. Atenção à privacidade: no Chrome e no Edge o
 * áudio é transcrito pelos servidores do Google/Microsoft. Não funciona no
 * Firefox.
 *
 * Fluxo:
 *  "Jarvis"                       → acorda e aguarda o comando por alguns segundos
 *  "Jarvis, abra o Chrome"        → envia o comando direto
 *  Depois que o JARVIS responde   → segue ouvindo por alguns segundos sem precisar
 *                                    repetir "Jarvis" (modo conversa)
 *  "Jarvis" enquanto ele fala     → interrompe a fala
 */

type LocalAction = "show_panel" | "hide_panel" | "stop";

interface Options {
  enabled: boolean;
  isSpeaking: () => boolean;
  onCommand: (text: string) => void;
  onWake: () => void;
  onLocal: (action: LocalAction) => void;
  onBargeIn: () => void;
}

/** Remove acentos letra a letra (mantém as posições do texto original). */
function deaccent(text: string) {
  return text.replace(/[^\u0000-\u007f]/g, (c) => c.normalize("NFD")[0] ?? c);
}

/** Procura a palavra de ativação (nome atual, variações faladas ou "Jarvis"). */
function findWake(text: string) {
  return wakeRegex().exec(deaccent(text));
}

const LOCAL: [RegExp, LocalAction][] = [
  [/^(aparecer|aparece|mostrar|mostra|exibir|exibe|abrir|abre|ativar|ativa)\s+(o\s+)?(seu\s+)?(painel|dashboard|hud)\b/, "show_panel"],
  [/^(esconder|esconde|ocultar|oculta|fechar|fecha|sumir|some|desativar|desativa)\s+(o\s+)?(seu\s+)?(painel|dashboard|hud)\b/, "hide_panel"],
  [/^(para|pare|parar|silencio|chega|stop|cancela|cancelar)$/, "stop"],
];

function norm(text: string) {
  return text.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[.,!?;:]+/g, " ").replace(/\s+/g, " ").trim();
}

type SR = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  abort: () => void;
  onresult: ((e: { resultIndex: number; results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  onstart: (() => void) | null;
};

function getRecognitionCtor(): (new () => SR) | null {
  const w = window as unknown as { SpeechRecognition?: new () => SR; webkitSpeechRecognition?: new () => SR };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export function useVoiceCommands(opts: Options) {
  const supported = getRecognitionCtor() != null;
  const [active, setActive] = useState(false);
  const [awake, setAwake] = useState(false);
  const [interim, setInterim] = useState("");
  const [heard, setHeard] = useState("");
  const [error, setError] = useState<string | null>(null);

  const optsRef = useRef(opts);
  optsRef.current = opts;
  const awakeUntilRef = useRef(0);
  const awakeTimerRef = useRef<number | undefined>(undefined);

  const setAwakeFor = useCallback((ms: number) => {
    awakeUntilRef.current = ms > 0 ? Date.now() + ms : 0;
    setAwake(ms > 0);
    window.clearTimeout(awakeTimerRef.current);
    if (ms > 0) awakeTimerRef.current = window.setTimeout(() => setAwake(false), ms);
  }, []);

  /** Chamado quando o JARVIS termina de falar: abre a janela de conversa. */
  const openFollowUp = useCallback((seconds: number) => setAwakeFor(seconds * 1000), [setAwakeFor]);

  const dispatch = useCallback((raw: string) => {
    const text = raw.trim().replace(/^[,.\s-]+/, "");
    if (!text) return;
    const n = norm(text);
    for (const [re, action] of LOCAL) {
      if (re.test(n)) {
        optsRef.current.onLocal(action);
        setAwakeFor(0);
        return;
      }
    }
    setHeard(text);
    setAwakeFor(0);
    optsRef.current.onCommand(text);
  }, [setAwakeFor]);

  const handleFinal = useCallback((transcript: string) => {
    const text = transcript.trim();
    if (!text) return;
    const match = findWake(text);
    const speaking = optsRef.current.isSpeaking();

    if (match) {
      if (speaking) optsRef.current.onBargeIn();
      const command = text.slice(match.index + match[0].length).trim();
      if (command) dispatch(command);
      else {
        setAwakeFor(8000);
        optsRef.current.onWake();
      }
      return;
    }
    // Sem a palavra de ativação: ignora a própria voz do JARVIS saindo nas caixas de som.
    if (speaking) return;
    if (Date.now() < awakeUntilRef.current) dispatch(text);
  }, [dispatch, setAwakeFor]);

  useEffect(() => {
    if (!opts.enabled || !supported) {
      setActive(false);
      return;
    }
    const Ctor = getRecognitionCtor()!;
    let rec: SR | null = null;
    let stopped = false;
    let failures = 0;
    let restartTimer: number | undefined;

    const start = () => {
      if (stopped) return;
      rec = new Ctor();
      rec.lang = "pt-BR";
      rec.continuous = true;
      rec.interimResults = true;
      rec.maxAlternatives = 1;
      rec.onstart = () => {
        setActive(true);
        setError(null);
      };
      rec.onresult = (e) => {
        failures = 0;
        let partial = "";
        for (let i = e.resultIndex; i < e.results.length; i++) {
          const r = e.results[i];
          const t = r[0].transcript;
          if (r.isFinal) {
            setInterim("");
            handleFinal(t);
          } else {
            partial += t;
          }
        }
        if (partial) {
          setInterim(partial);
          // Interrompe a fala assim que ouvir "Jarvis", sem esperar o fim da frase.
          if (findWake(partial) && optsRef.current.isSpeaking()) optsRef.current.onBargeIn();
        }
      };
      rec.onerror = (e) => {
        if (e.error === "no-speech" || e.error === "aborted") return;
        failures += 1;
        if (e.error === "not-allowed" || e.error === "service-not-allowed") {
          stopped = true;
          setError("Permissão do microfone negada. Libere no cadeado da barra de endereço.");
        } else if (e.error === "network") {
          setError("O reconhecimento de fala do navegador precisa de internet.");
        } else if (e.error === "audio-capture") {
          setError("Nenhum microfone encontrado.");
        } else {
          setError(`Reconhecimento de fala: ${e.error}`);
        }
      };
      rec.onend = () => {
        setActive(false);
        setInterim("");
        if (stopped) return;
        // O navegador encerra a escuta periodicamente; reinicia com espera crescente em caso de erro.
        const delay = failures ? Math.min(500 * 2 ** failures, 15000) : 250;
        restartTimer = window.setTimeout(start, delay);
      };
      try {
        rec.start();
      } catch {
        restartTimer = window.setTimeout(start, 1000);
      }
    };

    start();
    return () => {
      stopped = true;
      window.clearTimeout(restartTimer);
      try {
        rec?.abort();
      } catch {
        /* já parado */
      }
      setActive(false);
    };
  }, [opts.enabled, supported, handleFinal]);

  return { supported, active, awake, interim, heard, error, openFollowUp };
}

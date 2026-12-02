import { useCallback, useEffect, useState } from "react";

export interface VoiceSettings {
  /** JARVIS responde falando */
  speak: boolean;
  /** Escuta contínua com a palavra "Jarvis" */
  listen: boolean;
  voice: string;
  /** Voz local (Piper) usada quando a online falha ou no modo local */
  localVoice: string;
  /** Velocidade da fala, -50 a 50 (%) */
  rate: number;
  /** Tom da voz em Hz, -20 a 20 (só na voz online) */
  pitch: number;
  /** auto = online com reserva local; edge = só online; piper = só local */
  engine: "auto" | "edge" | "piper";
  /** Volume 0–1 */
  volume: number;
  /** Segundos em que ele continua ouvindo sem precisar dizer "Jarvis" após responder */
  followUpSeconds: number;
}

const KEY = "jarvis.voice";
const DEFAULTS: VoiceSettings = {
  speak: true,
  listen: false,
  voice: "pt-BR-AntonioNeural",
  localVoice: "faber",
  rate: -4,
  pitch: -2,
  engine: "auto",
  volume: 0.9,
  followUpSeconds: 8,
};

function load(): VoiceSettings {
  try {
    const raw = localStorage.getItem(KEY);
    return raw ? { ...DEFAULTS, ...JSON.parse(raw) } : DEFAULTS;
  } catch {
    return DEFAULTS;
  }
}

export function useVoiceSettings() {
  const [settings, setSettings] = useState<VoiceSettings>(load);

  useEffect(() => {
    try {
      localStorage.setItem(KEY, JSON.stringify(settings));
    } catch {
      /* armazenamento indisponível */
    }
  }, [settings]);

  const update = useCallback((patch: Partial<VoiceSettings>) => setSettings((s) => ({ ...s, ...patch })), []);
  return { settings, update };
}

export type VoiceSettingsApi = ReturnType<typeof useVoiceSettings>;

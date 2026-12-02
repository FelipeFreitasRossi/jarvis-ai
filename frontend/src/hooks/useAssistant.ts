import { useSyncExternalStore } from "react";
import { api } from "../services/api";

/**
 * Nome do assistente (padrão "Jarvis"), compartilhado por toda a interface.
 * Vem do backend (/api/assistant) e fica em cache no navegador para a tela
 * já abrir com o nome certo. Trocar o nome muda também a palavra de ativação.
 */
export const DEFAULT_NAME = "Jarvis";
const KEY = "assistant.name";

// Como o reconhecimento de fala costuma escrever alguns nomes em português.
const SPOKEN: Record<string, string[]> = {
  orion: ["orion", "orium", "oriom", "orian", "o rion", "ori on", "órion"],
  atlas: ["atlas", "atla"],
  nexus: ["nexus", "nexos", "nexo"],
  vega: ["vega", "vegas", "veiga"],
};
const JARVIS = ["jarvis", "jarves", "jarvas", "jarbas", "djarvis", "jarvi", "jervis", "jarviz", "jarvisse"];

function readCache(): string {
  try {
    return localStorage.getItem(KEY) || DEFAULT_NAME;
  } catch {
    return DEFAULT_NAME;
  }
}

let current = readCache();
const listeners = new Set<() => void>();

function publish(name: string) {
  if (!name || name === current) return;
  current = name;
  try {
    localStorage.setItem(KEY, name);
  } catch {
    /* sem armazenamento: segue só em memória */
  }
  document.title = name;
  listeners.forEach((l) => l());
}

export function getAssistantName() {
  return current;
}

export async function loadAssistantName() {
  document.title = current;
  try {
    const r = await api.assistant();
    publish(r.name);
  } catch {
    /* backend fora do ar: mantém o nome em cache */
  }
}

export async function saveAssistantName(name: string) {
  const r = await api.setAssistant(name.trim());
  publish(r.name);
  return r.name;
}

export function useAssistantName() {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => current,
  );
}

function plain(s: string) {
  return s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
}

/** Palavras que chamam o assistente: o nome atual, as variações faladas e "Jarvis". */
export function wakeWords(name = current): string[] {
  const base = plain(name);
  const words = new Set([base, ...(SPOKEN[base] ?? []).map(plain), ...JARVIS]);
  return [...words].filter(Boolean).sort((a, b) => b.length - a.length);
}

/** Regex da palavra de ativação para o texto já normalizado (sem acentos). */
export function wakeRegex(name = current): RegExp {
  const alts = wakeWords(name).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/ /g, "\\s+"));
  return new RegExp(`(?:^|\\s)(${alts.join("|")})(?=$|[\\s,.!?:-])[\\s,.!?:-]*`, "i");
}

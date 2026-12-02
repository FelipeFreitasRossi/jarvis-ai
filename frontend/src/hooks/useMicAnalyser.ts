import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Captura o microfone e expõe um AnalyserNode (Web Audio API) para o orbe.
 *
 * O áudio é analisado apenas dentro do navegador para gerar a animação:
 * nada é gravado nem enviado ao backend ou à internet. Comandos de voz
 * (transcrição) são outra coisa e entram na Etapa 3.
 */
export function useMicAnalyser() {
  const [analyser, setAnalyser] = useState<AnalyserNode | null>(null);
  const [error, setError] = useState<string | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const ctxRef = useRef<AudioContext | null>(null);

  const stop = useCallback(() => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    ctxRef.current?.close().catch(() => undefined);
    ctxRef.current = null;
    setAnalyser(null);
  }, []);

  const start = useCallback(async () => {
    setError(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setError("Este navegador não permite acesso ao microfone.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      const ctx = new AudioContext();
      const source = ctx.createMediaStreamSource(stream);
      const node = ctx.createAnalyser();
      node.fftSize = 512;
      node.smoothingTimeConstant = 0.72;
      node.minDecibels = -90;
      node.maxDecibels = -15;
      source.connect(node); // não conecta à saída: sem eco nos alto-falantes
      streamRef.current = stream;
      ctxRef.current = ctx;
      setAnalyser(node);
    } catch (e) {
      const name = (e as DOMException)?.name;
      setError(
        name === "NotAllowedError"
          ? "Permissão do microfone negada. Libere no cadeado da barra de endereço."
          : name === "NotFoundError"
            ? "Nenhum microfone encontrado."
            : "Não foi possível acessar o microfone.",
      );
    }
  }, []);

  const toggle = useCallback(() => (analyser ? stop() : void start()), [analyser, start, stop]);

  useEffect(() => stop, [stop]);

  return { analyser, active: analyser != null, error, toggle };
}

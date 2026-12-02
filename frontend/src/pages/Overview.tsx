import { ArrowDown, ArrowUp, Clock, Cpu, HardDrive, MemoryStick, Wifi } from "lucide-react";
import { useEffect, useState } from "react";
import { MessageList, ToolFeed } from "../components/ChatPanel";
import { Gauge, HudPanel, Sparkline } from "../components/Hud";
import type { JarvisApi } from "../hooks/useJarvis";
import { api } from "../services/api";
import type { ProcessInfo } from "../types";

function uptime(s?: number) {
  if (!s) return "—";
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  return d ? `${d}d ${h}h` : `${h}h ${m}m`;
}

function rate(kbps?: number) {
  if (kbps == null) return "—";
  return kbps >= 1024 ? `${(kbps / 1024).toFixed(1)} MB/s` : `${kbps.toFixed(0)} KB/s`;
}

/** Visão geral do painel: telemetria em tempo real, conversa e atividade. */
export function Overview({ j }: { j: JarvisApi }) {
  const m = j.metrics;
  const cpuHist = j.history.map((h) => h.cpu.percent);
  const ramHist = j.history.map((h) => h.memory.percent);
  const netHist = j.history.map((h) => h.network.download_kbps + h.network.upload_kbps);
  const [procs, setProcs] = useState<ProcessInfo[]>([]);

  useEffect(() => {
    const load = () => api.processes("cpu", 6).then((r) => setProcs(Array.isArray(r) ? r : [])).catch(() => undefined);
    load();
    const t = window.setInterval(load, 5000);
    return () => window.clearInterval(t);
  }, []);

  return (
    <div className="dash-grid">
      <HudPanel title="Telemetria" right={<span className="live-dot">ao vivo</span>} className="area-tele">
        <div className="gauges">
          <Gauge label="CPU" value={m?.cpu.percent} sub={m ? `${m.cpu.cores_logical} núcleos` : undefined} />
          <Gauge label="RAM" value={m?.memory.percent} sub={m ? `${m.memory.used_gb}/${m.memory.total_gb} GB` : undefined} />
          <Gauge label="Disco" value={m?.disk.percent} sub={m ? `${m.disk.free_gb} GB livres` : undefined} />
        </div>
      </HudPanel>

      <HudPanel title="Histórico" className="area-hist">
        <div className="spark-row"><Cpu size={14} /><span>CPU</span><Sparkline values={cpuHist} /></div>
        <div className="spark-row"><MemoryStick size={14} /><span>RAM</span><Sparkline values={ramHist} /></div>
        <div className="spark-row"><Wifi size={14} /><span>Rede</span><Sparkline values={netHist} max={Math.max(...netHist, 64)} /></div>
      </HudPanel>

      <HudPanel title="Sistema" className="area-sys">
        <dl className="kv">
          <dt><ArrowDown size={13} /> Download</dt><dd>{rate(m?.network.download_kbps)}</dd>
          <dt><ArrowUp size={13} /> Upload</dt><dd>{rate(m?.network.upload_kbps)}</dd>
          <dt><HardDrive size={13} /> Unidade</dt><dd>{m?.disk.mount ?? "—"}</dd>
          <dt><Clock size={13} /> Ligado há</dt><dd>{uptime(m?.uptime_seconds)}</dd>
        </dl>
      </HudPanel>

      <HudPanel title="Processos mais pesados" className="area-proc">
        <table className="table">
          <thead><tr><th>Nome</th><th>CPU %</th><th>RAM MB</th></tr></thead>
          <tbody>
            {procs.map((p) => (
              <tr key={p.pid}><td>{p.name}</td><td>{p.cpu_percent}</td><td>{p.memory_mb}</td></tr>
            ))}
          </tbody>
        </table>
      </HudPanel>

      <HudPanel title="Conversa" className="area-chat">
        <MessageList messages={j.messages.slice(-40)} compact />
      </HudPanel>

      <HudPanel title="Atividade de ferramentas" className="area-tools">
        <ToolFeed tools={j.tools} />
      </HudPanel>
    </div>
  );
}

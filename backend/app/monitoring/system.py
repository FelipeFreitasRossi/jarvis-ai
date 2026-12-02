"""Coleta de métricas reais do sistema operacional via psutil."""
from __future__ import annotations

import os
import platform
import socket
import time
from dataclasses import dataclass
from typing import Any

import psutil


def _gb(value: float) -> float:
    return round(value / (1024 ** 3), 2)


@dataclass
class _NetSample:
    t: float
    sent: int
    recv: int


class SystemMonitor:
    """Mantém amostras anteriores para calcular taxas (rede, CPU por processo)."""

    def __init__(self) -> None:
        self._last_net: _NetSample | None = None
        psutil.cpu_percent(interval=None)  # inicializa a medição não bloqueante
        self._prime_processes()

    def _prime_processes(self) -> None:
        for p in psutil.process_iter():
            try:
                p.cpu_percent(None)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

    # ------------------------------------------------------------- snapshots
    def snapshot(self) -> dict[str, Any]:
        vm = psutil.virtual_memory()
        disk = self._disk_usage()
        net = self._network_rates()
        return {
            "timestamp": time.time(),
            "cpu": {
                "percent": psutil.cpu_percent(interval=None),
                "cores_logical": psutil.cpu_count(logical=True),
                "cores_physical": psutil.cpu_count(logical=False),
                "freq_mhz": _safe(lambda: round(psutil.cpu_freq().current)),
            },
            "memory": {
                "percent": vm.percent,
                "used_gb": _gb(vm.used),
                "total_gb": _gb(vm.total),
                "available_gb": _gb(vm.available),
            },
            "disk": disk,
            "network": net,
            "uptime_seconds": int(time.time() - psutil.boot_time()),
        }

    def _disk_usage(self) -> dict[str, Any]:
        root = os.environ.get("SystemDrive", "C:") + "\\" if os.name == "nt" else "/"
        u = psutil.disk_usage(root)
        return {"mount": root, "percent": u.percent, "used_gb": _gb(u.used), "total_gb": _gb(u.total), "free_gb": _gb(u.free)}

    def _network_rates(self) -> dict[str, Any]:
        c = psutil.net_io_counters()
        now = _NetSample(time.time(), c.bytes_sent, c.bytes_recv)
        up = down = 0.0
        if self._last_net is not None:
            dt = max(now.t - self._last_net.t, 1e-6)
            up = (now.sent - self._last_net.sent) / dt
            down = (now.recv - self._last_net.recv) / dt
        self._last_net = now
        return {"upload_kbps": round(up / 1024, 1), "download_kbps": round(down / 1024, 1)}

    # ------------------------------------------------------------- detalhes
    def all_disks(self) -> list[dict[str, Any]]:
        disks = []
        for part in psutil.disk_partitions(all=False):
            if os.name == "nt" and ("cdrom" in part.opts or part.fstype == ""):
                continue
            try:
                u = psutil.disk_usage(part.mountpoint)
            except (PermissionError, OSError):
                continue
            disks.append({
                "mount": part.mountpoint, "fstype": part.fstype, "percent": u.percent,
                "used_gb": _gb(u.used), "total_gb": _gb(u.total), "free_gb": _gb(u.free),
            })
        return disks

    def top_processes(self, limit: int = 10, sort_by: str = "cpu") -> list[dict[str, Any]]:
        procs = []
        ncpu = psutil.cpu_count(logical=True) or 1
        for p in psutil.process_iter(["pid", "name", "memory_info", "status"]):
            try:
                cpu = p.cpu_percent(None) / ncpu
                mem = p.info["memory_info"].rss if p.info["memory_info"] else 0
                procs.append({
                    "pid": p.info["pid"],
                    "name": p.info["name"] or "?",
                    "cpu_percent": round(cpu, 1),
                    "memory_mb": round(mem / (1024 ** 2), 1),
                    "status": p.info["status"],
                })
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        key = "cpu_percent" if sort_by == "cpu" else "memory_mb"
        procs = [p for p in procs if p["pid"] != 0 and p["name"].lower() not in {"system idle process", "idle"}]
        procs.sort(key=lambda x: x[key], reverse=True)
        return procs[:limit]

    def temperatures(self) -> dict[str, Any]:
        fn = getattr(psutil, "sensors_temperatures", None)
        if fn is None:
            return {
                "available": False,
                "reason": "O psutil não expõe sensores de temperatura no Windows. "
                          "Requer ferramenta do fabricante ou LibreHardwareMonitor (planejado).",
            }
        try:
            data = fn() or {}
        except Exception as exc:  # pragma: no cover
            return {"available": False, "reason": str(exc)}
        if not data:
            return {"available": False, "reason": "Nenhum sensor exposto pelo hardware."}
        return {
            "available": True,
            "sensors": {name: [{"label": e.label, "current": e.current} for e in entries] for name, entries in data.items()},
        }

    @staticmethod
    def connectivity(host: str = "1.1.1.1", port: int = 53, timeout: float = 2.0) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            with socket.create_connection((host, port), timeout=timeout):
                latency = (time.perf_counter() - started) * 1000
            online = True
        except OSError:
            latency, online = None, False
        interfaces = []
        for name, stats in psutil.net_if_stats().items():
            if stats.isup:
                interfaces.append({"name": name, "speed_mbps": stats.speed})
        return {"internet": online, "latency_ms": round(latency, 1) if latency else None, "interfaces_up": interfaces}

    @staticmethod
    def os_info() -> dict[str, Any]:
        return {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
            "hostname": platform.node(),
            "python": platform.python_version(),
        }


def _safe(fn):
    try:
        return fn()
    except Exception:
        return None


monitor = SystemMonitor()

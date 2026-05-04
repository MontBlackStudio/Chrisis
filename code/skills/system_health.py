#!/usr/bin/env python3
"""
Chrisis System Health v0.1

Lee estado básico del sistema:
- GPU temp / VRAM vía nvidia-smi
- RAM vía /proc/meminfo
- Disco vía shutil
- Uptime vía /proc/uptime
- Ollama activo vía systemctl/pgrep
- Telegram service activo vía systemctl --user

Guarda log en:
~/chrisis/workspace/04_LOGS/system/health-YYYY-MM-DD.md
"""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any


HOME = Path.home()
CHRISIS_ROOT = HOME / "chrisis"
WORKSPACE = CHRISIS_ROOT / "workspace"
SYSTEM_LOG_DIR = WORKSPACE / "04_LOGS" / "system"


def run_cmd(cmd: list[str], timeout: int = 5) -> tuple[int, str, str]:
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except Exception as e:
        return 999, "", str(e)


def get_gpu_health() -> dict[str, Any]:
    cmd = [
        "nvidia-smi",
        "--query-gpu=name,temperature.gpu,memory.used,memory.total,utilization.gpu,power.draw",
        "--format=csv,noheader,nounits",
    ]

    code, out, err = run_cmd(cmd)

    if code != 0 or not out:
        return {
            "available": False,
            "error": err or "nvidia-smi unavailable",
        }

    first = out.splitlines()[0]
    parts = [p.strip() for p in first.split(",")]

    try:
        name, temp, mem_used, mem_total, util, power = parts[:6]
        mem_used_i = int(float(mem_used))
        mem_total_i = int(float(mem_total))
        vram_percent = round((mem_used_i / mem_total_i) * 100, 1) if mem_total_i else None

        return {
            "available": True,
            "name": name,
            "temperature_c": int(float(temp)),
            "vram_used_mb": mem_used_i,
            "vram_total_mb": mem_total_i,
            "vram_percent": vram_percent,
            "gpu_util_percent": int(float(util)),
            "power_draw_w": float(power) if power not in ("[Not Supported]", "N/A") else None,
        }
    except Exception as e:
        return {
            "available": False,
            "raw": out,
            "error": f"parse_error: {e}",
        }


def get_ram_health() -> dict[str, Any]:
    meminfo = {}

    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                key, value = line.split(":", 1)
                meminfo[key] = int(value.strip().split()[0])  # kB

        total = meminfo.get("MemTotal", 0)
        available = meminfo.get("MemAvailable", 0)
        used = total - available
        percent = round((used / total) * 100, 1) if total else None

        return {
            "total_mb": round(total / 1024),
            "available_mb": round(available / 1024),
            "used_mb": round(used / 1024),
            "used_percent": percent,
        }
    except Exception as e:
        return {"error": str(e)}


def get_disk_health() -> dict[str, Any]:
    try:
        usage = shutil.disk_usage(str(WORKSPACE))
        total_gb = round(usage.total / (1024**3), 2)
        used_gb = round(usage.used / (1024**3), 2)
        free_gb = round(usage.free / (1024**3), 2)
        used_percent = round((usage.used / usage.total) * 100, 1) if usage.total else None

        return {
            "total_gb": total_gb,
            "used_gb": used_gb,
            "free_gb": free_gb,
            "used_percent": used_percent,
        }
    except Exception as e:
        return {"error": str(e)}


def get_uptime() -> dict[str, Any]:
    try:
        raw = Path("/proc/uptime").read_text(encoding="utf-8").split()[0]
        seconds = int(float(raw))
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60

        return {
            "seconds": seconds,
            "human": f"{hours}h {minutes}m",
        }
    except Exception as e:
        return {"error": str(e)}


def service_active_user(service_name: str) -> bool:
    code, out, _ = run_cmd(["systemctl", "--user", "is-active", service_name])
    return code == 0 and out == "active"


def process_running(name: str) -> bool:
    code, _, _ = run_cmd(["pgrep", "-f", name])
    return code == 0


def build_recommendation(health: dict[str, Any]) -> str:
    gpu = health.get("gpu", {})
    ram = health.get("ram", {})
    disk = health.get("disk", {})

    warnings = []

    if gpu.get("available"):
        temp = gpu.get("temperature_c")
        vram = gpu.get("vram_percent")

        if temp is not None and temp >= 75:
            warnings.append("GPU caliente: evitar tareas autónomas pesadas.")
        if vram is not None and vram >= 90:
            warnings.append("VRAM alta: evitar stream/conversación larga o generación pesada.")
    else:
        warnings.append("GPU no disponible o nvidia-smi falló.")

    if ram.get("used_percent") is not None and ram["used_percent"] >= 85:
        warnings.append("RAM alta: mantener tareas ligeras.")

    if disk.get("used_percent") is not None and disk["used_percent"] >= 90:
        warnings.append("Disco casi lleno: limpiar logs/backups antes de seguir.")

    if not health.get("services", {}).get("ollama_running"):
        warnings.append("Ollama no parece estar corriendo.")

    if not warnings:
        return "Sistema estable para tareas ligeras y operación normal."

    return " | ".join(warnings)


def collect_system_health(write_log: bool = True) -> dict[str, Any]:
    now = datetime.now()
    health = {
        "timestamp": now.isoformat(),
        "gpu": get_gpu_health(),
        "ram": get_ram_health(),
        "disk": get_disk_health(),
        "uptime": get_uptime(),
        "services": {
            "ollama_running": process_running("ollama"),
            "telegram_service_active": service_active_user("chrisis-telegram.service"),
        },
    }

    health["recommendation"] = build_recommendation(health)

    if write_log:
        write_health_log(health)

    return health


def write_health_log(health: dict[str, Any]) -> Path:
    SYSTEM_LOG_DIR.mkdir(parents=True, exist_ok=True)

    today = datetime.now().strftime("%Y-%m-%d")
    path = SYSTEM_LOG_DIR / f"health-{today}.md"

    timestamp = health.get("timestamp", "")
    gpu = health.get("gpu", {})
    ram = health.get("ram", {})
    disk = health.get("disk", {})
    services = health.get("services", {})

    lines = [
        f"\n## {timestamp}",
        "",
        "### GPU",
        f"- Available: `{gpu.get('available')}`",
        f"- Name: `{gpu.get('name', 'unknown')}`",
        f"- Temp C: `{gpu.get('temperature_c', 'unknown')}`",
        f"- VRAM: `{gpu.get('vram_used_mb', 'unknown')}/{gpu.get('vram_total_mb', 'unknown')} MB`",
        f"- VRAM %: `{gpu.get('vram_percent', 'unknown')}`",
        f"- Util %: `{gpu.get('gpu_util_percent', 'unknown')}`",
        "",
        "### RAM",
        f"- Used: `{ram.get('used_mb', 'unknown')}/{ram.get('total_mb', 'unknown')} MB`",
        f"- Used %: `{ram.get('used_percent', 'unknown')}`",
        "",
        "### Disk",
        f"- Used: `{disk.get('used_gb', 'unknown')}/{disk.get('total_gb', 'unknown')} GB`",
        f"- Free: `{disk.get('free_gb', 'unknown')} GB`",
        f"- Used %: `{disk.get('used_percent', 'unknown')}`",
        "",
        "### Services",
        f"- Ollama running: `{services.get('ollama_running')}`",
        f"- Telegram service active: `{services.get('telegram_service_active')}`",
        "",
        "### Recommendation",
        health.get("recommendation", "unknown"),
        "",
    ]

    with path.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines))

    return path


def format_health_for_chat(health: dict[str, Any]) -> str:
    gpu = health.get("gpu", {})
    ram = health.get("ram", {})
    disk = health.get("disk", {})
    uptime = health.get("uptime", {})
    services = health.get("services", {})

    return (
        "**System Health:**\n"
        f"- **GPU:** {gpu.get('name', 'unknown')} | temp `{gpu.get('temperature_c', 'unknown')}°C` | "
        f"VRAM `{gpu.get('vram_used_mb', 'unknown')}/{gpu.get('vram_total_mb', 'unknown')} MB` "
        f"({gpu.get('vram_percent', 'unknown')}%) | util `{gpu.get('gpu_util_percent', 'unknown')}%`\n"
        f"- **RAM:** `{ram.get('used_mb', 'unknown')}/{ram.get('total_mb', 'unknown')} MB` "
        f"({ram.get('used_percent', 'unknown')}%)\n"
        f"- **Disk:** `{disk.get('free_gb', 'unknown')} GB` free "
        f"({disk.get('used_percent', 'unknown')}% used)\n"
        f"- **Uptime:** `{uptime.get('human', 'unknown')}`\n"
        f"- **Ollama:** `{services.get('ollama_running')}`\n"
        f"- **Telegram service:** `{services.get('telegram_service_active')}`\n"
        f"- **Recommendation:** {health.get('recommendation', 'unknown')}"
    )


def main() -> None:
    health = collect_system_health(write_log=True)
    print(json.dumps(health, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

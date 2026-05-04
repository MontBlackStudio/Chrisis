#!/usr/bin/env python3
"""
Chrisis Stream v0.1

Pensamiento autónomo corto con guards.

Guards:
- Horario activo: 8am-11pm local
- Skip si GPU temp >= 75C
- Skip si VRAM >= 90%
- Skip si no hay cambios nuevos en logs/state
- Máximo pensamiento corto
- No inventar emociones ni estados no observados

Output:
~/chrisis/workspace/02_MEMORY/stream_log.md
~/chrisis/workspace/04_LOGS/transparency/stream-YYYY-MM-DD.md
"""

from __future__ import annotations

import argparse
import json
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path
from typing import Any

from config import WORKSPACE, OLLAMA_HOST, OLLAMA_MODEL, OLLAMA_BACKGROUND_MODEL, BACKGROUND_VRAM_SKIP_PERCENT
from skills.system_health import collect_system_health


CHRISIS_ROOT = Path.home() / "chrisis"
RUNTIME_LOGS = CHRISIS_ROOT / "logs"
CONVERSATIONS_DIR = RUNTIME_LOGS / "conversations"

MEMORY_DIR = WORKSPACE / "02_MEMORY"
TRANSPARENCY_DIR = WORKSPACE / "04_LOGS" / "transparency"

STATE_PATH = MEMORY_DIR / "chrisis_state.json"
MOOD_PATH = MEMORY_DIR / "mood.json"
CHRIS_CORE_PATH = MEMORY_DIR / "chris_core.md"
PRIORITIES_PATH = MEMORY_DIR / "active_priorities.md"
STREAM_LOG_PATH = MEMORY_DIR / "stream_log.md"
STREAM_STATE_PATH = MEMORY_DIR / "stream_state.json"

ACTIVE_START_HOUR = 0
ACTIVE_END_HOUR = 24
MAX_PROMPT_CHARS = 9000


def now_local() -> datetime:
    return datetime.now()


def read_text(path: Path, max_chars: int = 4000) -> str:
    try:
        if not path.exists():
            return ""
        text = path.read_text(encoding="utf-8")
        return text[-max_chars:]
    except Exception:
        return ""


def load_json(path: Path) -> dict[str, Any]:
    try:
        if not path.exists():
            return {}
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    tmp.replace(path)


def latest_conversation_text(max_chars: int = 3500) -> str:
    files = sorted(CONVERSATIONS_DIR.glob("*.jsonl")) if CONVERSATIONS_DIR.exists() else []
    if not files:
        return ""

    latest = files[-1]
    lines = []
    try:
        for raw in latest.read_text(encoding="utf-8").splitlines()[-24:]:
            try:
                data = json.loads(raw)
            except Exception:
                continue

            role = data.get("role") or data.get("speaker") or "unknown"
            content = data.get("content") or data.get("message") or data.get("text") or ""
            timestamp = data.get("timestamp") or data.get("time") or ""
            content = str(content).replace("\n", " ").strip()

            if content:
                if len(content) > 450:
                    content = content[:450] + "..."
                lines.append(f"[{timestamp}] {role}: {content}")
    except Exception:
        return ""

    text = "\n".join(lines)
    return text[-max_chars:]


def current_input_signature() -> dict[str, Any]:
    paths = [
        STATE_PATH,
        MOOD_PATH,
        CHRIS_CORE_PATH,
        PRIORITIES_PATH,
    ]

    files = sorted(CONVERSATIONS_DIR.glob("*.jsonl")) if CONVERSATIONS_DIR.exists() else []
    if files:
        paths.append(files[-1])

    signature = {}
    for path in paths:
        try:
            signature[str(path)] = {
                "mtime": path.stat().st_mtime,
                "size": path.stat().st_size,
            }
        except Exception:
            signature[str(path)] = None

    return signature


def has_new_inputs() -> bool:
    state = load_json(STREAM_STATE_PATH)
    previous = state.get("last_input_signature")
    current = current_input_signature()
    return previous != current


def in_active_hours() -> bool:
    hour = now_local().hour
    return ACTIVE_START_HOUR <= hour < ACTIVE_END_HOUR


def transparency_log(message: str) -> None:
    TRANSPARENCY_DIR.mkdir(parents=True, exist_ok=True)
    today = now_local().strftime("%Y-%m-%d")
    path = TRANSPARENCY_DIR / f"stream-{today}.md"
    timestamp = now_local().isoformat(timespec="seconds")

    with path.open("a", encoding="utf-8") as f:
        f.write(f"\n## {timestamp}\n\n{message}\n")


def append_stream(thought: str) -> None:
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = now_local().isoformat(timespec="seconds")

    with STREAM_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(f"\n## {timestamp}\n\n{thought.strip()}\n")


def check_guards(force: bool = False) -> tuple[bool, str, dict[str, Any]]:
    health = collect_system_health(write_log=False)

    if force:
        return True, "force=true; guards informativos solamente", health

    if not in_active_hours():
        return False, "skip: fuera de horario activo 8am-11pm", health

    gpu = health.get("gpu", {})
    temp = gpu.get("temperature_c")
    vram = gpu.get("vram_percent")

    if temp is not None and temp >= 75:
        return False, f"skip: GPU temp alta ({temp}C >= 75C)", health

    if vram is not None and vram >= BACKGROUND_VRAM_SKIP_PERCENT:
        return False, f"skip: VRAM alta ({vram}% >= {BACKGROUND_VRAM_SKIP_PERCENT}%)", health

    if not health.get("services", {}).get("ollama_running"):
        return False, "skip: Ollama no parece estar corriendo", health

    if not has_new_inputs():
        return False, "skip: no hay logs/state nuevos desde el último stream", health

    return True, "guards ok", health


def call_ollama(prompt: str) -> str:
    payload = {
        "model": OLLAMA_BACKGROUND_MODEL,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Eres Chrisis-X1 en modo stream interno. "
                    "Genera UN pensamiento operativo corto para ti mismo. "
                    "No hables como si tuvieras emociones reales. "
                    "No inventes estados de Chris. "
                    "Solo observa datos de logs/state y conecta con prioridades. "
                    "Máximo 120 palabras. Sin listas largas. "
                    "Responde SOLO con el pensamiento final, sin bloque de razonamiento."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "stream": False,
        "think": False,
        "options": {
            "num_predict": 180,
            "temperature": 0.35,
        },
    }

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{OLLAMA_HOST}/api/chat",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            raw = resp.read().decode("utf-8")
            result = json.loads(raw)

            msg = result.get("message", {}) if isinstance(result, dict) else {}

            content = (
                msg.get("content")
                or msg.get("thinking")
                or result.get("response")
                or result.get("thinking")
                or ""
            )

            content = str(content).strip()

            if not content:
                keys = list(result.keys()) if isinstance(result, dict) else []
                return (
                    "[error] Ollama devolvió contenido vacío. "
                    f"keys={keys} raw_preview={raw[:500]}"
                )

            # Si el modelo devuelve tags de thinking, intenta quedarte con lo final.
            if "</think>" in content:
                content = content.split("</think>", 1)[-1].strip()

            return content

    except urllib.error.URLError as e:
        return f"[error] Ollama request failed: {e}"
    except Exception as e:
        return f"[error] stream generation failed: {e}"


def build_prompt(health: dict[str, Any]) -> str:
    state = json.dumps(load_json(STATE_PATH), ensure_ascii=False, indent=2)
    mood = json.dumps(load_json(MOOD_PATH), ensure_ascii=False, indent=2)
    priorities = read_text(PRIORITIES_PATH, 2500)
    chris_core = read_text(CHRIS_CORE_PATH, 2500)
    recent = latest_conversation_text(3500)

    gpu = health.get("gpu", {})
    services = health.get("services", {})

    prompt = f"""
Genera un pensamiento interno breve de Chrisis.

CONTEXTO HARDWARE:
- GPU: {gpu.get('name', 'unknown')}
- Temp: {gpu.get('temperature_c', 'unknown')}C
- VRAM: {gpu.get('vram_percent', 'unknown')}%
- Ollama running: {services.get('ollama_running')}
- Telegram active: {services.get('telegram_service_active')}

CHRISIS_STATE:
{state}

MOOD_FUNCIONAL:
{mood}

ACTIVE_PRIORITIES:
{priorities}

CHRIS_CORE:
{chris_core}

CONVERSACIÓN RECIENTE:
{recent}

REGLAS:
- ACTIVE_PRIORITIES es la fuente de verdad principal.
- Nunca sugieras como pendiente algo que aparece cerrado en active_priorities.md.
- Un solo pensamiento.
- Máximo 120 palabras.
- Debe ser útil para continuidad operativa.
- No inventes emociones de Chris.
- No digas "siento"; usa "observo", "conviene", "parece según logs".
- Prohibido sugerir: validar update_state, crear state_update.py, configurar cron 3am, snapshot si update_state pasa prueba. Eso ya está cerrado.
- Estamos en observation mode: enfócate en revisar calidad de logs, detectar stale context, vigilar VRAM y no expandir.
- Si no hay algo útil, di que no hay señal suficiente y cuál sería el próximo chequeo.
"""
    return prompt[-MAX_PROMPT_CHARS:]



def stale_thought_guard(thought: str) -> str | None:
    """Rechaza pensamientos que arrastran tareas ya cerradas."""
    lowered = thought.lower()

    stale_phrases = [
        "validando update_state",
        "validar update_state",
        "validar `update_state`",
        "si update_state pasa prueba",
        "si `update_state` pasa prueba",
        "preparando snapshot/commit",
        "preparar snapshot/commit",
        "snapshot y commit si pasa",
        "tomar snapshot y commit si pasa",
        "crear state_update.py",
        "preparar state_update.py",
        "configurar cron de 3am",
        "configurar el cron de 3am",
        "antes de configurar el cron de 3am",
        "consolidation.py necesita ajustes",
        "reparar consolidation.py",
    ]

    hits = [phrase for phrase in stale_phrases if phrase in lowered]

    if hits:
        return (
            "stale_rejected: el pensamiento sugería tareas ya cerradas o contexto viejo. "
            f"Frases detectadas: {hits}. "
            "Acción correcta: usar active_priorities.md como fuente de verdad y mantener observation mode."
        )

    return None


def run_stream(force: bool = False) -> str:
    allowed, reason, health = check_guards(force=force)

    if not allowed:
        transparency_log(reason)
        print(f"[stream] {reason}")
        return reason

    prompt = build_prompt(health)
    thought = call_ollama(prompt)

    if not thought or thought.startswith("[error]"):
        transparency_log(f"error: {thought}")
        print(f"[stream] {thought}")
        return thought

    stale_rejection = stale_thought_guard(thought)

    stream_state = load_json(STREAM_STATE_PATH)
    stream_state["last_run_at"] = now_local().isoformat()
    stream_state["last_input_signature"] = current_input_signature()
    stream_state["last_guard_reason"] = reason

    if stale_rejection:
        stream_state["last_rejection"] = stale_rejection
        save_json(STREAM_STATE_PATH, stream_state)
        transparency_log(f"stale thought rejected\n\nReason: {reason}\n\n{stale_rejection}\n\nRejected preview:\n{thought[:500]}")
        print("[stream] stale thought rejected")
        print(stale_rejection)
        return stale_rejection

    append_stream(thought)

    stream_state["last_rejection"] = None
    save_json(STREAM_STATE_PATH, stream_state)

    transparency_log(f"thought written to `{STREAM_LOG_PATH}`\n\nReason: {reason}\n\nPreview:\n{thought[:500]}")

    print("[stream] thought written")
    print(thought)
    return thought


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Chrisis stream thought loop once.")
    parser.add_argument("--force", action="store_true", help="Bypass time/new-input guards for manual test.")
    args = parser.parse_args()

    run_stream(force=args.force)


if __name__ == "__main__":
    main()

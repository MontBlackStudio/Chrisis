#!/usr/bin/env python3
"""
Chrisis Proactive Draft v0.1

Modo draft:
- NO manda Telegram.
- NO interrumpe a Chris.
- Lee state, mood, active_priorities, chris_core, stream_log, consolidation y conversaciones recientes.
- Decide si habría algo útil que decir.
- Escribe candidatos auditables en:
  ~/chrisis/workspace/04_LOGS/transparency/proactive_candidates.md

Uso:
  python3 proactive.py
  python3 proactive.py --force
"""

from __future__ import annotations

import argparse
import json
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path
from typing import Any

from config import WORKSPACE, OLLAMA_HOST, OLLAMA_MODEL, OLLAMA_BACKGROUND_MODEL
from skills.system_health import collect_system_health


CHRISIS_ROOT = Path.home() / "chrisis"
RUNTIME_LOGS = CHRISIS_ROOT / "logs"
CONVERSATIONS_DIR = RUNTIME_LOGS / "conversations"

MEMORY_DIR = WORKSPACE / "02_MEMORY"
LOGS_DIR = WORKSPACE / "04_LOGS"
TRANSPARENCY_DIR = LOGS_DIR / "transparency"
CONSOLIDATION_DIR = LOGS_DIR / "consolidation"

STATE_PATH = MEMORY_DIR / "chrisis_state.json"
MOOD_PATH = MEMORY_DIR / "mood.json"
CHRIS_CORE_PATH = MEMORY_DIR / "chris_core.md"
PRIORITIES_PATH = MEMORY_DIR / "active_priorities.md"
STREAM_LOG_PATH = MEMORY_DIR / "stream_log.md"
PROACTIVE_LOG_PATH = TRANSPARENCY_DIR / "proactive_candidates.md"
PROACTIVE_STATE_PATH = MEMORY_DIR / "proactive_state.json"

MAX_PROMPT_CHARS = 14000


def now_local() -> datetime:
    return datetime.now()


def read_text(path: Path, max_chars: int = 5000) -> str:
    try:
        if not path.exists():
            return ""
        return path.read_text(encoding="utf-8")[-max_chars:]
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


def latest_file(directory: Path, pattern: str) -> Path | None:
    if not directory.exists():
        return None
    files = sorted(directory.glob(pattern))
    return files[-1] if files else None


def latest_consolidation(max_chars: int = 4500) -> str:
    latest = latest_file(CONSOLIDATION_DIR, "*.md")
    if not latest:
        return ""
    return read_text(latest, max_chars)


def latest_conversation_text(max_chars: int = 4500) -> str:
    files = sorted(CONVERSATIONS_DIR.glob("*.jsonl")) if CONVERSATIONS_DIR.exists() else []
    if not files:
        return ""

    latest = files[-1]
    lines = []

    try:
        for raw in latest.read_text(encoding="utf-8").splitlines()[-30:]:
            try:
                data = json.loads(raw)
            except Exception:
                continue

            role = data.get("role") or data.get("speaker") or "unknown"
            content = data.get("content") or data.get("message") or data.get("text") or ""
            timestamp = data.get("timestamp") or data.get("time") or ""

            content = str(content).replace("\n", " ").strip()
            if not content:
                continue

            if len(content) > 550:
                content = content[:550] + "..."

            lines.append(f"[{timestamp}] {role}: {content}")
    except Exception:
        return ""

    return "\n".join(lines)[-max_chars:]


def input_signature() -> dict[str, Any]:
    paths = [
        STATE_PATH,
        MOOD_PATH,
        PRIORITIES_PATH,
        CHRIS_CORE_PATH,
        STREAM_LOG_PATH,
    ]

    latest_conv = latest_file(CONVERSATIONS_DIR, "*.jsonl")
    latest_cons = latest_file(CONSOLIDATION_DIR, "*.md")

    if latest_conv:
        paths.append(latest_conv)
    if latest_cons:
        paths.append(latest_cons)

    sig = {}
    for path in paths:
        try:
            sig[str(path)] = {
                "mtime": path.stat().st_mtime,
                "size": path.stat().st_size,
            }
        except Exception:
            sig[str(path)] = None

    return sig


def has_new_inputs() -> bool:
    state = load_json(PROACTIVE_STATE_PATH)
    previous = state.get("last_input_signature")
    current = input_signature()
    return previous != current


def append_proactive_log(content: str) -> None:
    TRANSPARENCY_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = now_local().isoformat(timespec="seconds")

    with PROACTIVE_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(f"\n## {timestamp}\n\n{content.strip()}\n")


def call_ollama(prompt: str) -> str:
    payload = {
        "model": OLLAMA_BACKGROUND_MODEL,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Eres Chrisis-X1 en modo proactive draft. "
                    "NO vas a mandar mensajes reales. "
                    "Tu trabajo es decidir si habría algo útil que sugerirle a Chris, "
                    "pero solo como borrador auditable. "
                    "No inventes emociones. No uses halagos vacíos. "
                    "No propongas Flarel, Voice, Vision, Creative o Dashboard si están pausados. "
                    "Si no hay nada útil, responde con NO_CANDIDATE y una razón breve. "
                    "Si sí hay algo útil, usa el formato exacto pedido."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "stream": False,
        "think": False,
        "options": {
            "num_predict": 650,
            "temperature": 0.25,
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
        with urllib.request.urlopen(req, timeout=240) as resp:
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

            if "</think>" in content:
                content = content.split("</think>", 1)[-1].strip()

            if not content:
                return f"[error] Ollama devolvió contenido vacío. raw_preview={raw[:500]}"

            return content

    except urllib.error.URLError as e:
        return f"[error] Ollama request failed: {e}"
    except Exception as e:
        return f"[error] proactive generation failed: {e}"


def build_prompt(force: bool, health: dict[str, Any]) -> str:
    state = json.dumps(load_json(STATE_PATH), ensure_ascii=False, indent=2)
    mood = json.dumps(load_json(MOOD_PATH), ensure_ascii=False, indent=2)

    priorities = read_text(PRIORITIES_PATH, 5000)
    chris_core = read_text(CHRIS_CORE_PATH, 3500)
    stream = read_text(STREAM_LOG_PATH, 4500)
    consolidation = latest_consolidation(4500)
    recent = latest_conversation_text(4500)

    gpu = health.get("gpu", {})
    services = health.get("services", {})

    prompt = f"""
Evalúa si Chrisis debería generar un candidato proactivo en modo DRAFT.

REGLA ABSOLUTA:
- NO mandar Telegram.
- NO interrumpir.
- Solo escribir un candidato en log si sería útil.
- Si no hay algo concreto y útil, responde NO_CANDIDATE.

FORMATO SI HAY CANDIDATO:

### Mensaje sugerido
Texto breve que Chrisis podría decirle a Chris.

### Razón
Por qué sería útil decirlo.

### Evidencia
Cita señales de state, priorities, stream, conversation o consolidation.

### Urgencia
low / medium / high

### Riesgo de molestar
low / medium / high

### Recomendación
draft_only / consider_later / do_not_send

FORMATO SI NO HAY CANDIDATO:

NO_CANDIDATE
Razón: ...

CONTEXTO DE EJECUCIÓN:
- force: {force}
- GPU: {gpu.get('name', 'unknown')}
- Temp: {gpu.get('temperature_c', 'unknown')}C
- VRAM: {gpu.get('vram_percent', 'unknown')}%
- Ollama: {services.get('ollama_running')}
- Telegram service: {services.get('telegram_service_active')}

CHRISIS_STATE:
{state}

MOOD_FUNCIONAL:
{mood}

ACTIVE_PRIORITIES:
{priorities}

CHRIS_CORE:
{chris_core}

STREAM_LOG RECIENTE:
{stream or "No stream log available."}

ÚLTIMA CONSOLIDACIÓN:
{consolidation or "No consolidation available."}

CONVERSACIÓN RECIENTE:
{recent or "No recent conversation available."}

CRITERIO:
- ACTIVE_PRIORITIES es la fuente de verdad principal.
- Nunca sugieras como próximo paso algo que aparezca bajo "Cerrado" en ACTIVE_PRIORITIES.
- Buen candidato: revisar logs reales, evitar blueprint loop, mantener observation mode, detectar stale context, proteger descanso.
- Mal candidato: buenos días genérico, motivación vacía, repetir lo obvio, empujar módulos pausados.
- Prohibido sugerir: validar update_state, crear state_update.py, configurar cron 3am de consolidation, o hacer snapshot "si update_state pasa prueba"; esas tareas ya están cerradas.
- Ahora estamos en observation mode: el mejor candidato debe ser revisar logs y evaluar calidad, no construir más.
- Responde en Markdown, no JSON.
"""
    return prompt[-MAX_PROMPT_CHARS:]



def stale_candidate_guard(result: str) -> str | None:
    """Rechaza candidatos que sugieren tareas ya cerradas en Sprint 3."""
    lowered = result.lower()

    stale_phrases = [
        "si update_state pasa prueba",
        "validar update_state desde cli",
        "validar `update_state` desde cli",
        "preparar state_update.py",
        "crear state_update.py",
        "antes de configurar el cron de 3am",
        "configurar el cron de 3am",
        "consolidation.py necesita ajustes",
        "reparar consolidation.py",
        "si la prueba pasa",
        "tomar snapshot y commit si pasa",
        "prioriza snapshot y commit si `update_state` pasa prueba",
        "prioriza snapshot y commit si update_state pasa prueba",
    ]

    hits = [phrase for phrase in stale_phrases if phrase in lowered]

    if hits:
        return (
            "NO_CANDIDATE\n"
            "Razón: stale_rejected. El candidato sugería tareas ya cerradas o contexto viejo.\n"
            f"Frases detectadas: {hits}\n"
            "Acción correcta: usar `active_priorities.md` como fuente de verdad antes de sugerir próximos pasos."
        )

    return None


def run_proactive(force: bool = False) -> str:
    health = collect_system_health(write_log=False)

    if not force and not has_new_inputs():
        msg = "NO_CANDIDATE\nRazón: no hay inputs nuevos desde el último proactive draft."
        append_proactive_log(msg)
        print("[proactive] skip: no new inputs")
        return msg

    result = call_ollama(build_prompt(force=force, health=health))

    if result.startswith("[error]"):
        append_proactive_log(result)
        print(f"[proactive] {result}")
        return result

    stale_rejection = stale_candidate_guard(result)
    if stale_rejection:
        result = stale_rejection
        append_proactive_log(result)
        print("[proactive] stale candidate rejected")
    elif "NO_CANDIDATE" in result:
        append_proactive_log(result)
        print("[proactive] no candidate")
    else:
        append_proactive_log(result)
        print("[proactive] candidate written")

    state = load_json(PROACTIVE_STATE_PATH)
    state["last_run_at"] = now_local().isoformat()
    state["last_input_signature"] = input_signature()
    state["last_result_preview"] = result[:500]
    save_json(PROACTIVE_STATE_PATH, state)

    print(result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate proactive draft candidate.")
    parser.add_argument("--force", action="store_true", help="Generate/evaluate even if no new inputs.")
    args = parser.parse_args()

    run_proactive(force=args.force)


if __name__ == "__main__":
    main()

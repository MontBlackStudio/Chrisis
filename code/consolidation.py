#!/usr/bin/env python3
"""
Chrisis Consolidation v0.1

Procesamiento nocturno funcional:
- Lee conversaciones recientes
- Lee stream_log.md
- Lee chrisis_state.json
- Lee mood.json
- Lee chris_core.md
- Genera una consolidación del día con Ollama
- Guarda en workspace/04_LOGS/consolidation/YYYY-MM-DD.md
- Actualiza estado de forma conservadora usando state_update.py

No inventa emociones. Resume decisiones, avances, riesgos y próximos pasos.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import urllib.request
import urllib.error
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from config import WORKSPACE, OLLAMA_HOST, OLLAMA_MODEL


CHRISIS_ROOT = Path.home() / "chrisis"
RUNTIME_LOGS = CHRISIS_ROOT / "logs"
CONVERSATIONS_DIR = RUNTIME_LOGS / "conversations"

MEMORY_DIR = WORKSPACE / "02_MEMORY"
CONSOLIDATION_DIR = WORKSPACE / "04_LOGS" / "consolidation"
SYSTEM_LOG_DIR = WORKSPACE / "04_LOGS" / "system"

STATE_PATH = MEMORY_DIR / "chrisis_state.json"
MOOD_PATH = MEMORY_DIR / "mood.json"
CHRIS_CORE_PATH = MEMORY_DIR / "chris_core.md"
PRIORITIES_PATH = MEMORY_DIR / "active_priorities.md"
STREAM_LOG_PATH = MEMORY_DIR / "stream_log.md"

MAX_PROMPT_CHARS = 14000


def today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def yesterday_str() -> str:
    return (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")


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


def parse_jsonl_line(raw: str) -> dict[str, Any] | None:
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def extract_message(data: dict[str, Any]) -> tuple[str, str, str]:
    timestamp = str(
        data.get("timestamp")
        or data.get("time")
        or data.get("created_at")
        or data.get("ts")
        or ""
    )

    role = str(
        data.get("role")
        or data.get("speaker")
        or data.get("author")
        or data.get("from")
        or "unknown"
    )

    content = str(
        data.get("content")
        or data.get("message")
        or data.get("text")
        or data.get("response")
        or ""
    ).strip()

    return timestamp, role, content


def load_conversation_for_date(date_str: str, max_chars: int = 6000) -> str:
    if not CONVERSATIONS_DIR.exists():
        return ""

    files = sorted(CONVERSATIONS_DIR.glob("*.jsonl"))

    # Prefer files with date in filename. If none, scan all and filter by timestamp.
    matching_files = [p for p in files if date_str in p.name]
    scan_files = matching_files if matching_files else files[-3:]

    lines: list[str] = []

    for file_path in scan_files:
        try:
            for raw in file_path.read_text(encoding="utf-8").splitlines():
                data = parse_jsonl_line(raw)
                if not data:
                    continue

                timestamp, role, content = extract_message(data)

                # If timestamp contains dates, filter. If not, keep from matching file.
                if timestamp and date_str not in timestamp and not matching_files:
                    continue

                if not content:
                    continue

                clean = content.replace("\n", " ").strip()
                if len(clean) > 700:
                    clean = clean[:700] + "..."

                lines.append(f"[{timestamp}] {role}: {clean}")
        except Exception:
            continue

    text = "\n".join(lines)
    return text[-max_chars:]


def extract_stream_for_date(date_str: str, max_chars: int = 4000) -> str:
    text = read_text(STREAM_LOG_PATH, 20000)
    if not text:
        return ""

    chunks = text.split("\n## ")
    selected = []

    for chunk in chunks:
        if date_str in chunk:
            selected.append("## " + chunk.strip())

    result = "\n\n".join(selected)
    return result[-max_chars:] if result else ""


def latest_health_log(max_chars: int = 2500) -> str:
    if not SYSTEM_LOG_DIR.exists():
        return ""

    files = sorted(SYSTEM_LOG_DIR.glob("health-*.md"))
    if not files:
        return ""

    return read_text(files[-1], max_chars)


def call_ollama(prompt: str) -> str:
    payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Eres Chrisis-X1 ejecutando consolidación nocturna. "
                    "Tu trabajo es resumir el día de forma operacional y honesta. "
                    "No inventes emociones de Chris. No afirmes conciencia real. "
                    "Extrae decisiones, avances, riesgos, contradicciones observables y próximos pasos. "
                    "Sé concreto y útil."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "stream": False,
        "think": False,
        "options": {
            "num_predict": 700,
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
        return f"[error] consolidation generation failed: {e}"


def build_prompt(date_str: str) -> str:
    state = json.dumps(load_json(STATE_PATH), ensure_ascii=False, indent=2)
    mood = json.dumps(load_json(MOOD_PATH), ensure_ascii=False, indent=2)

    chris_core = read_text(CHRIS_CORE_PATH, 3500)
    priorities = read_text(PRIORITIES_PATH, 2500)
    conversation = load_conversation_for_date(date_str, 6500)
    stream = extract_stream_for_date(date_str, 4500)
    health = latest_health_log(2500)

    prompt = f"""
Genera el CONTENIDO de una consolidación nocturna para Chrisis del día EXACTO {date_str}.

NO escribas título principal.
NO cambies la fecha.
NO uses otra fecha.
NO digas que hoy es otro día.
El script añadirá el título.

FORMATO OBLIGATORIO:

## 1. Resumen del día
3-6 bullets sobre qué pasó realmente.

## 2. Decisiones tomadas
Lista decisiones explícitas. Si no hay, di "No hay decisiones explícitas nuevas."

## 3. Avances cerrados
Lista módulos, commits, pruebas o checkpoints cerrados.

## 4. Riesgos observados
Incluye solo riesgos basados en logs. No inventes emociones.

## 5. Contradicciones o tensiones
Incluye contradicciones si hay evidencia. Si no, dilo.

## 6. Estado para mañana
Qué debe recordar Chrisis al despertar.

## 7. Próximo paso recomendado
Un solo paso concreto.

## 8. Nota de honestidad
Una línea aclarando que esto se basa en logs y archivos observados.

DATOS DE CONTEXTO:

CONVERSACIÓN DEL DÍA:
{conversation or "No conversation data found for this date."}

STREAM_LOG DEL DÍA:
{stream or "No stream entries found for this date."}

SYSTEM HEALTH RECIENTE:
{health or "No health log found."}

CHRIS_CORE:
{chris_core}

FUENTE PRINCIPAL ACTUAL — USAR ESTO PARA DETERMINAR QUÉ ESTÁ CERRADO Y QUÉ SIGUE:

CHRISIS_STATE:
{state}

MOOD_FUNCIONAL:
{mood}

ACTIVE_PRIORITIES:
{priorities}

REGLAS:
- La fuente principal es CHRISIS_STATE + ACTIVE_PRIORITIES.
- No uses conversación vieja para marcar como pendiente algo que ACTIVE_PRIORITIES dice que ya está cerrado.
- No inventes emociones de Chris.
- No agregues filosofía nueva.
- No propongas voz, Flarel, visión, dashboard o creatividad si el estado dice que están pausados.
- Prioriza continuidad y ejecución.
- Máximo 900 palabras.
- Si un módulo ya aparece como implementado/probado/commiteado en state o priorities, NO lo pongas como pendiente.
- Distingue entre "ya cerrado", "probado manualmente", "pendiente de cron real" y "siguiente módulo".
- El próximo paso debe salir del estado actual, no de recuerdos viejos.
- El siguiente módulo actual es consolidation.py, no state_update.py ni daily_bootstrap v2.
"""
    return prompt[-MAX_PROMPT_CHARS:]


def update_state_after_consolidation(date_str: str) -> None:
    script = Path.home() / "chrisis" / "code" / "state_update.py"

    if not script.exists():
        return

    cmd = [
        "python3",
        str(script),
        "--event",
        f"Nightly consolidation generated for {date_str}",
        "--focus",
        "review consolidation and continue current sprint",
        "--risk",
        "blueprint_loop",
        "--next",
        "review consolidation log, then continue with proactive draft or next guarded module",
        "--mode",
        "operator",
        "--confidence",
        "medium",
        "--energy",
        "unknown",
        "--source",
        "consolidation_v0_1",
    ]

    subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)



def build_source_of_truth_section(date_str: str) -> str:
    """Sección determinística: no depende del LLM."""
    state = load_json(STATE_PATH)
    mood = load_json(MOOD_PATH)
    priorities = read_text(PRIORITIES_PATH, 9000)

    current_phase = state.get("current_phase", "unknown")
    focus = state.get("focus", "unknown")
    risk = state.get("current_risk", "unknown")
    next_action = state.get("next_best_action", "unknown")
    last_event = state.get("last_significant_event", "unknown")

    mode = mood.get("mode", "unknown")
    confidence = mood.get("confidence", "unknown")
    energy = mood.get("energy_signal", "unknown")

    return f"""## 0. Fuente de verdad operativa

Esta sección es escrita por código desde `chrisis_state.json`, `mood.json` y `active_priorities.md`. No depende del modelo.

### Estado actual

- **Fecha consolidada:** `{date_str}`
- **Fase:** `{current_phase}`
- **Foco:** `{focus}`
- **Riesgo actual:** `{risk}`
- **Último evento significativo:** `{last_event}`
- **Siguiente acción registrada:** `{next_action}`

### Estado funcional

- **Modo:** `{mode}`
- **Confianza:** `{confidence}`
- **Energía funcional:** `{energy}`
- Nota: esto describe estado funcional, no emociones reales.

### Tablero operativo actual

{priorities if priorities.strip() else "- No hay active_priorities.md disponible."}

---
"""

def generate_consolidation(date_str: str, update_state: bool = True) -> Path:
    CONSOLIDATION_DIR.mkdir(parents=True, exist_ok=True)
    output_path = CONSOLIDATION_DIR / f"{date_str}.md"

    prompt = build_prompt(date_str)
    result = call_ollama(prompt)

    # Defensive cleanup: remove model-generated titles/date headers if present.
    cleaned = result.strip()
    cleaned = re.sub(r"^#\s+.*?\n+", "", cleaned, flags=re.DOTALL)
    cleaned = re.sub(r"^\*\*Consolidaci[oó]n.*?\*\*\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^###\s*Consolidaci[oó]n.*?\n+", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^[-–—]{3,}\s*", "", cleaned)

    header = [
        f"<!-- generated_at: {datetime.now().isoformat()} -->",
        f"<!-- model: {OLLAMA_MODEL} -->",
        "",
        f"# Consolidation — {date_str}",
        "",
    ]

    source_of_truth = build_source_of_truth_section(date_str)

    output_path.write_text(
        "\n".join(header) + source_of_truth + "\n" + cleaned.strip() + "\n",
        encoding="utf-8"
    )

    if update_state and not result.startswith("[error]"):
        update_state_after_consolidation(date_str)

    return output_path

def main() -> None:
    parser = argparse.ArgumentParser(description="Generate nightly Chrisis consolidation.")
    parser.add_argument("--date", default=today_str(), help="Date YYYY-MM-DD to consolidate.")
    parser.add_argument("--no-state-update", action="store_true", help="Do not update chrisis_state.json.")
    args = parser.parse_args()

    output = generate_consolidation(args.date, update_state=not args.no_state_update)
    print(f"[consolidation] created: {output}")


if __name__ == "__main__":
    main()

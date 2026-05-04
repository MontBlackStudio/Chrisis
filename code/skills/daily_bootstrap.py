#!/usr/bin/env python3
"""
Daily Bootstrap v2 for Chrisis.

Genera el "despertar operativo" diario de Chrisis basado en:
- chrisis_state.json
- mood.json
- active_priorities.md
- chris_core.md
- SOUL.md / IDENTITY.md
- conversación reciente
- stream_log.md si existe
- último consolidation log si existe

Output:
~/chrisis/workspace/04_LOGS/daily/YYYY-MM-DD.md
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any


HOME = Path.home()
CHRISIS_ROOT = HOME / "chrisis"
WORKSPACE = CHRISIS_ROOT / "workspace"

MEMORY_DIR = WORKSPACE / "02_MEMORY"
WORKSPACE_LOGS_DIR = WORKSPACE / "04_LOGS"
CONVERSATIONS_DIR = CHRISIS_ROOT / "logs" / "conversations"
DAILY_DIR = WORKSPACE_LOGS_DIR / "daily"
CONSOLIDATION_DIR = WORKSPACE_LOGS_DIR / "consolidation"

MAX_RECENT_MESSAGES = 12


def parse_jsonl_line(raw: str) -> dict[str, Any] | None:
    raw = raw.strip()
    if not raw:
        return None

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None

    return data if isinstance(data, dict) else None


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


def latest_file(directory: Path, pattern: str) -> Path | None:
    if not directory.exists():
        return None

    files = sorted(directory.glob(pattern))
    return files[-1] if files else None


def latest_conversation_file() -> Path | None:
    return latest_file(CONVERSATIONS_DIR, "*.jsonl")


def load_recent_messages(limit: int = MAX_RECENT_MESSAGES) -> list[tuple[str, str, str]]:
    file_path = latest_conversation_file()
    if not file_path:
        return []

    messages: list[tuple[str, str, str]] = []

    try:
        with file_path.open("r", encoding="utf-8") as f:
            for raw in f:
                data = parse_jsonl_line(raw)
                if not data:
                    continue

                timestamp, role, content = extract_message(data)
                if content:
                    messages.append((timestamp, role, content))
    except Exception:
        return []

    return messages[-limit:]


def read_file_safe(path: Path, max_chars: int = 6000) -> str:
    try:
        if not path.exists():
            return ""
        text = path.read_text(encoding="utf-8")
        return text[:max_chars]
    except Exception:
        return ""


def load_json_safe(path: Path) -> dict[str, Any]:
    try:
        if not path.exists():
            return {}
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def summarize_state(state: dict[str, Any]) -> list[str]:
    if not state:
        return ["- No se encontró `chrisis_state.json`."]

    lines = [
        f"- **Sistema:** {state.get('system_name', 'unknown')}",
        f"- **Fase actual:** {state.get('current_phase', 'unknown')}",
        f"- **Estado:** {state.get('status', 'unknown')}",
        f"- **Foco:** {state.get('focus', 'unknown')}",
        f"- **Riesgo actual:** {state.get('current_risk', 'unknown')}",
        f"- **Último evento significativo:** {state.get('last_significant_event', 'unknown')}",
        f"- **Siguiente mejor acción:** {state.get('next_best_action', 'unknown')}",
    ]

    paused = state.get("paused_priorities") or []
    if paused:
        lines.append("- **Pausado explícitamente:** " + ", ".join(str(x) for x in paused))

    return lines


def summarize_mood(mood: dict[str, Any]) -> list[str]:
    if not mood:
        return ["- No se encontró `mood.json`."]

    return [
        f"- **Modo funcional:** {mood.get('mode', 'unknown')}",
        f"- **Energía funcional:** {mood.get('energy_signal', 'unknown')}",
        f"- **Confianza:** {mood.get('confidence', 'unknown')}",
        f"- **Riesgo:** {mood.get('risk', 'unknown')}",
        f"- **Fuente:** {mood.get('source', 'unknown')}",
        "- Nota: esto describe estado funcional, no emociones reales.",
    ]


def summarize_active_priorities(state: dict[str, Any], priorities_md: str) -> list[str]:
    lines: list[str] = []

    state_priorities = state.get("active_priorities") or []
    if state_priorities:
        for item in state_priorities[:8]:
            lines.append(f"- {item}")

    if priorities_md.strip():
        lines.append("")
        lines.append("### Archivo `active_priorities.md`")
        for raw in priorities_md.strip().splitlines()[:20]:
            lines.append(raw)

    if not lines:
        lines.append("- No hay prioridades activas registradas.")

    return lines


def compact_section_from_text(title: str, text: str, max_lines: int = 18) -> list[str]:
    if not text.strip():
        return [f"- No hay contenido disponible para `{title}`."]

    lines = []
    for raw in text.strip().splitlines():
        clean = raw.rstrip()
        if clean:
            lines.append(clean)
        if len(lines) >= max_lines:
            break

    return lines if lines else [f"- `{title}` vacío."]


def build_recent_conversation_section() -> list[str]:
    recent_messages = load_recent_messages()

    if not recent_messages:
        return ["- No hay conversación reciente."]

    lines = []
    for timestamp, role, content in recent_messages:
        clean = content.replace("\n", " ").strip()
        if len(clean) > 500:
            clean = clean[:500] + "..."
        lines.append(f"- **{role}** [{timestamp}]: {clean}")

    return lines


def build_last_consolidation_section() -> list[str]:
    last = latest_file(CONSOLIDATION_DIR, "*.md")
    if not last:
        return ["- Todavía no existe consolidación nocturna. Esto es esperado antes de `consolidation.py`."]

    text = read_file_safe(last, 3000)
    return [f"Archivo: `{last.name}`", ""] + compact_section_from_text(last.name, text, max_lines=20)


def generate_daily_bootstrap() -> Path:
    DAILY_DIR.mkdir(parents=True, exist_ok=True)

    today = datetime.now().strftime("%Y-%m-%d")
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    output_path = DAILY_DIR / f"{today}.md"

    state = load_json_safe(MEMORY_DIR / "chrisis_state.json")
    mood = load_json_safe(MEMORY_DIR / "mood.json")

    priorities_md = read_file_safe(MEMORY_DIR / "active_priorities.md", 4000)
    chris_core = read_file_safe(MEMORY_DIR / "chris_core.md", 5000)
    soul = read_file_safe(WORKSPACE / "SOUL.md", 2500)
    identity = read_file_safe(WORKSPACE / "IDENTITY.md", 2500)
    stream_log = read_file_safe(MEMORY_DIR / "stream_log.md", 3000)

    lines = [
        f"# Daily Bootstrap v2 — {today}",
        "",
        f"Generado: `{now}`",
        "",
        "## 1. Despertar operativo",
        "",
        "Chrisis inicia el día reconstruyendo contexto desde archivos persistentes, no desde memoria vaga.",
        "",
        "### Estado persistente",
        "",
        *summarize_state(state),
        "",
        "### Estado funcional",
        "",
        *summarize_mood(mood),
        "",
        "## 2. Prioridades activas",
        "",
        *summarize_active_priorities(state, priorities_md),
        "",
        "## 3. Chris Core — recordatorio operativo",
        "",
        *compact_section_from_text("chris_core.md", chris_core, max_lines=22),
        "",
        "## 4. Identidad cargada",
        "",
        "### SOUL.md",
        "",
        *compact_section_from_text("SOUL.md", soul, max_lines=10),
        "",
        "### IDENTITY.md",
        "",
        *compact_section_from_text("IDENTITY.md", identity, max_lines=10),
        "",
        "## 5. Conversación reciente",
        "",
        *build_recent_conversation_section(),
        "",
        "## 6. Stream interno",
        "",
    ]

    if stream_log.strip():
        lines.extend(compact_section_from_text("stream_log.md", stream_log, max_lines=20))
    else:
        lines.append("- Todavía no existe `stream_log.md`. Esto es esperado antes de `stream.py`.")

    lines.extend(
        [
            "",
            "## 7. Última consolidación nocturna",
            "",
            *build_last_consolidation_section(),
            "",
            "## 8. Foco recomendado para hoy",
            "",
            f"1. Ejecutar la siguiente mejor acción registrada: `{state.get('next_best_action', 'unknown') if state else 'unknown'}`.",
            "2. Mantener el scope pequeño y verificable.",
            "3. No abrir Flarel, voice, visión, dashboard ni creatividad hasta cerrar el núcleo actual.",
            "",
            "## 9. Riesgos a vigilar",
            "",
            f"- Riesgo funcional actual: `{state.get('current_risk', 'unknown') if state else 'unknown'}`.",
            "- Blueprint loop: seguir diseñando sin cerrar módulos.",
            "- Scope creep: agregar capacidades nuevas antes de estabilizar el ciclo state → bootstrap → stream → consolidation.",
            "- Inventar emociones o estados no observados.",
            "",
            "## 10. Regla del día",
            "",
            "> Primero checkpoint, después expansión.",
            "",
            "## 11. Próximo paso sugerido",
            "",
            "Cerrar este bloque con prueba, snapshot y commit. Después avanzar a `system_health.py` o `stream.py` según el estado real del sistema.",
            "",
        ]
    )

    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def main() -> None:
    output = generate_daily_bootstrap()
    print(f"[daily_bootstrap] created: {output}")


if __name__ == "__main__":
    main()

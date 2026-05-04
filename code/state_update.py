#!/usr/bin/env python3
"""
Chrisis State Update Engine v0.1

Actualiza el estado persistente de Chrisis sin inventar emociones.
Lee chrisis_state.json + mood.json + active_priorities.md y permite
registrar eventos reales observados en logs o declarados por Chris.

Uso:
  python3 state_update.py --event "Sprint 2 cerrado y tag creado"
  python3 state_update.py --focus "build persistent state engine"
  python3 state_update.py --risk "blueprint_loop"
  python3 state_update.py --next "Crear stream.py después de probar state_update"
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


WORKSPACE = Path.home() / "chrisis" / "workspace"
MEMORY_DIR = WORKSPACE / "02_MEMORY"

STATE_PATH = MEMORY_DIR / "chrisis_state.json"
MOOD_PATH = MEMORY_DIR / "mood.json"
PRIORITIES_PATH = MEMORY_DIR / "active_priorities.md"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_json(path: Path, fallback: dict) -> dict:
    if not path.exists():
        return fallback

    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"[state_update] ERROR: JSON inválido en {path}: {exc}")


def save_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")

    tmp_path.replace(path)


def append_priority(priority: str) -> None:
    PRIORITIES_PATH.parent.mkdir(parents=True, exist_ok=True)

    if not PRIORITIES_PATH.exists():
        PRIORITIES_PATH.write_text("# Active Priorities\n\n", encoding="utf-8")

    text = PRIORITIES_PATH.read_text(encoding="utf-8")

    if priority in text:
        return

    with PRIORITIES_PATH.open("a", encoding="utf-8") as f:
        f.write(f"- {priority}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Update Chrisis persistent state.")
    parser.add_argument("--event", help="Evento real o decisión explícita que ocurrió.")
    parser.add_argument("--focus", help="Foco actual.")
    parser.add_argument("--risk", help="Riesgo funcional actual. Ej: blueprint_loop.")
    parser.add_argument("--next", help="Siguiente mejor acción.")
    parser.add_argument("--priority", help="Agregar prioridad activa.")
    parser.add_argument("--mode", help="Modo funcional. Ej: builder, operator, creative, recovery.")
    parser.add_argument("--confidence", help="Confianza funcional. Ej: low, medium, high.")
    parser.add_argument("--energy", help="Señal funcional de energía. Ej: unknown, low, medium, high.")
    parser.add_argument("--source", default="manual_or_observed_input", help="Fuente del update.")

    args = parser.parse_args()

    state = load_json(STATE_PATH, fallback={
        "version": "0.1",
        "system_name": "Chrisis-X1",
        "current_phase": "unknown",
        "focus": "unknown",
        "status": "operational",
        "active_priorities": [],
        "paused_priorities": [],
        "open_questions": [],
        "last_significant_event": "unknown",
        "current_risk": "unknown",
        "next_best_action": "unknown",
        "updated_at": None,
        "notes": []
    })

    mood = load_json(MOOD_PATH, fallback={
        "version": "0.1",
        "mode": "unknown",
        "energy_signal": "unknown",
        "confidence": "unknown",
        "risk": "unknown",
        "source": "fallback_created_by_state_update",
        "rules": [
            "No inventar emociones de Chris",
            "Usar 'unknown' cuando no haya datos suficientes"
        ],
        "updated_at": None
    })

    timestamp = now_iso()

    if args.event:
        state["last_significant_event"] = args.event

    if args.focus:
        state["focus"] = args.focus

    if args.risk:
        state["current_risk"] = args.risk
        mood["risk"] = args.risk

    if args.next:
        state["next_best_action"] = args.next

    if args.priority:
        priorities = state.setdefault("active_priorities", [])
        if args.priority not in priorities:
            priorities.append(args.priority)
        append_priority(args.priority)

    if args.mode:
        mood["mode"] = args.mode

    if args.confidence:
        mood["confidence"] = args.confidence

    if args.energy:
        mood["energy_signal"] = args.energy

    state["updated_at"] = timestamp
    mood["updated_at"] = timestamp
    mood["source"] = args.source

    state.setdefault("state_update_log", [])
    state["state_update_log"].append({
        "timestamp": timestamp,
        "source": args.source,
        "event": args.event,
        "focus": args.focus,
        "risk": args.risk,
        "next": args.next,
        "priority": args.priority,
        "mode": args.mode,
        "confidence": args.confidence,
        "energy": args.energy
    })

    # Mantener solo últimos 20 updates para no inflar el state file.
    state["state_update_log"] = state["state_update_log"][-20:]

    save_json(STATE_PATH, state)
    save_json(MOOD_PATH, mood)

    print("[state_update] OK")
    print(f"state: {STATE_PATH}")
    print(f"mood:  {MOOD_PATH}")
    print(f"updated_at: {timestamp}")


if __name__ == "__main__":
    main()

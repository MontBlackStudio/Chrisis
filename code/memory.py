"""
Memoria de conversación persistente.
Guarda turnos en JSONL por día. Recupera últimos N turnos al iniciar.
"""
import json
from datetime import datetime
from pathlib import Path
from config import CONVERSATIONS_DIR, HISTORY_TURNS


def _today_path() -> Path:
    """Path al archivo del día actual."""
    today = datetime.now().strftime("%Y-%m-%d")
    return CONVERSATIONS_DIR / f"{today}.jsonl"


def append_turn(role: str, content: str, channel: str = "cli"):
    """Append un turno al log del día."""
    entry = {
        "ts": datetime.now().isoformat(),
        "role": role,
        "content": content,
        "channel": channel,
    }
    path = _today_path()
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def load_recent_turns(n: int = HISTORY_TURNS) -> list[dict]:
    """
    Carga los últimos N turnos (user + assistant pairs).
    Busca primero en el día de hoy. Si no llega a N, busca en días anteriores.
    Devuelve lista en formato OpenAI/Ollama: [{"role": ..., "content": ...}]
    """
    all_files = sorted(CONVERSATIONS_DIR.glob("*.jsonl"), reverse=True)

    turns = []
    for f in all_files:
        with f.open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                entry = json.loads(line)
                if entry["role"] in ("user", "assistant"):
                    turns.append({
                        "role": entry["role"],
                        "content": entry["content"],
                    })
        # Como leemos archivos del más reciente al más antiguo,
        # paramos cuando ya tenemos suficiente
        if len(turns) >= n * 2:  # *2 porque cada turno es user+assistant
            break

    # Truncar a últimos N turnos (los más recientes están al final del file de hoy)
    # Pero como leemos en orden cronológico dentro del file, ya están bien ordenados
    # Solo nos quedamos con los últimos N*2 mensajes
    return turns[-(n * 2):] if turns else []


def stats() -> dict:
    """Stats rápidas de toda la memoria."""
    all_files = list(CONVERSATIONS_DIR.glob("*.jsonl"))
    total_turns = 0
    for f in all_files:
        with f.open("r", encoding="utf-8") as fh:
            total_turns += sum(1 for line in fh if line.strip())
    return {
        "files": len(all_files),
        "total_entries": total_turns,
        "today_file": str(_today_path()),
    }


if __name__ == "__main__":
    # Test
    print("[memory] stats:", stats())
    print("[memory] últimos turnos:", load_recent_turns(5))

    # Append de prueba
    append_turn("user", "test message")
    append_turn("assistant", "test response")
    print("\n[memory] después de append:")
    print(stats())
    print(load_recent_turns(5))

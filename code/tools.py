"""Tools que Chrisis puede usar via function calling."""
import json
import subprocess
from datetime import datetime
from pathlib import Path
from config import WORKSPACE, LOGS_DIR
from skills.memory_search import (
    search_memory as semantic_memory_search,
    index_logs as refresh_memory_index,
)

from skills.daily_bootstrap import generate_daily_bootstrap
from skills.system_health import collect_system_health, format_health_for_chat

def _safe_path(rel_path: str) -> Path:
    target = (WORKSPACE / rel_path).resolve()
    if not str(target).startswith(str(WORKSPACE.resolve())):
        raise ValueError(f"Path fuera de workspace: {rel_path}")
    return target


def read_file(path: str) -> str:
    try:
        target = _safe_path(path)
        if not target.exists():
            return f"[error] No existe: {path}"
        if not target.is_file():
            return f"[error] No es archivo: {path}"
        content = target.read_text(encoding="utf-8")
        if len(content) > 10000:
            content = content[:10000] + f"\n\n[truncado a 10000 chars de {len(content)} totales]"
        return content
    except Exception as e:
        return f"[error] {e}"


def list_dir(path: str = "") -> str:
    try:
        target = _safe_path(path) if path else WORKSPACE
        if not target.is_dir():
            return f"[error] No es directorio: {path}"
        items = []
        for p in sorted(target.iterdir()):
            if p.name.startswith("."):
                continue
            kind = "DIR " if p.is_dir() else "FILE"
            items.append(f"{kind}  {p.name}")
        return "\n".join(items) if items else "[vacio]"
    except Exception as e:
        return f"[error] {e}"


def write_log(category: str, content: str) -> str:
    try:
        if category not in ("daily", "transparency", "system"):
            return f"[error] Categoria invalida: {category}. Usa: daily, transparency, system"
        log_dir = LOGS_DIR / category
        log_dir.mkdir(parents=True, exist_ok=True)
        today = datetime.now().strftime("%Y-%m-%d")
        log_file = log_dir / f"{today}.md"
        timestamp = datetime.now().strftime("%H:%M")
        with log_file.open("a", encoding="utf-8") as f:
            f.write(f"\n## {timestamp}\n\n{content}\n")
        return f"[ok] Log escrito en {category}/{today}.md"
    except Exception as e:
        return f"[error] {e}"


def memory_search(query: str, top_k: int = 5) -> str:
    """Busca recuerdos semánticos en logs históricos indexados."""
    try:
        query = str(query).strip()
        if not query:
            return "[error] query vacío"

        try:
            top_k = int(top_k)
        except Exception:
            top_k = 5

        top_k = max(1, min(top_k, 8))
        # Keep memory index fresh before searching recent logs.
        # limit_files keeps this cheap while Sprint 2 is still small.
        try:
            refresh_memory_index(limit_files=14)
        except Exception as refresh_error:
            # Search can still proceed with the existing index.
            pass

        results = semantic_memory_search(query, top_k=top_k)

        if not results:
            return "[memory_search] Sin resultados relevantes."

        chunks = []
        for i, item in enumerate(results, start=1):
            score = item.get("score", 0)
            source = item.get("source_file", "")
            line = item.get("line_number", "")
            timestamp = item.get("timestamp") or ""
            role = item.get("role") or ""
            content = (item.get("content") or "").strip()

            if len(content) > 900:
                content = content[:900] + "\n[truncado]"

            chunks.append(
                f"#{i} score={score:.4f}\n"
                f"source={source}:{line}\n"
                f"time={timestamp}\n"
                f"role={role}\n"
                f"content:\n{content}"
            )

        return "\n\n" + ("\n" + "-" * 60 + "\n").join(chunks)

    except Exception as e:
        return f"[error] memory_search falló: {e}"


def daily_bootstrap() -> str:
    """Genera el bootstrap diario de Chrisis y devuelve el path del archivo."""
    try:
        output_path = generate_daily_bootstrap()
        return f"[ok] Daily bootstrap generado en {output_path}"
    except Exception as e:
        return f"[error] daily_bootstrap falló: {e}"


def update_state(
    event: str = None,
    focus: str = None,
    risk: str = None,
    next_action: str = None,
    priority: str = None,
    mode: str = None,
    confidence: str = None,
    energy: str = None,
    source: str = "tool_call"
) -> str:
    """Actualiza el estado persistente de Chrisis usando state_update.py."""
    try:
        script = Path.home() / "chrisis" / "code" / "state_update.py"
        if not script.exists():
            return f"[error] No existe state_update.py en {script}"

        cmd = ["python3", str(script)]

        mapping = {
            "--event": event,
            "--focus": focus,
            "--risk": risk,
            "--next": next_action,
            "--priority": priority,
            "--mode": mode,
            "--confidence": confidence,
            "--energy": energy,
            "--source": source,
        }

        for flag, value in mapping.items():
            if value is not None and str(value).strip():
                cmd.extend([flag, str(value).strip()])

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=20,
            check=False
        )

        if result.returncode != 0:
            return f"[error] update_state falló:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"

        return f"[ok] Estado actualizado.\n{result.stdout.strip()}"

    except Exception as e:
        return f"[error] update_state falló: {e}"


def system_health(write_log: bool = True) -> str:
    """Devuelve estado de GPU/RAM/disco/servicios y opcionalmente escribe log."""
    try:
        health = collect_system_health(write_log=write_log)
        return format_health_for_chat(health)
    except Exception as e:
        return f"[error] system_health falló: {e}"


TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "system_health",
            "description": "Revisa el estado del hardware y servicios de Chrisis: GPU, VRAM, RAM, disco, uptime, Ollama y Telegram. Úsala cuando Chris pregunte cómo está el sistema, si la GPU está bien, si puedes correr tareas, o antes de tareas autónomas/pesadas.",
            "parameters": {
                "type": "object",
                "properties": {
                    "write_log": {
                        "type": "boolean",
                        "description": "Si true, escribe un log en 04_LOGS/system. Por defecto true."
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "update_state",
            "description": "Actualiza el estado persistente de Chrisis. Úsala cuando Chris declare una decisión, cambio de prioridad, siguiente acción, riesgo actual, foco de trabajo o evento importante. No inventes emociones ni estados no observados.",
            "parameters": {
                "type": "object",
                "properties": {
                    "event": {
                        "type": "string",
                        "description": "Evento real, decisión explícita o avance confirmado por Chris."
                    },
                    "focus": {
                        "type": "string",
                        "description": "Foco actual de trabajo."
                    },
                    "risk": {
                        "type": "string",
                        "description": "Riesgo funcional actual. Ej: blueprint_loop, scope_creep, low_energy, blocked."
                    },
                    "next_action": {
                        "type": "string",
                        "description": "Siguiente mejor acción concreta."
                    },
                    "priority": {
                        "type": "string",
                        "description": "Prioridad activa nueva o reforzada."
                    },
                    "mode": {
                        "type": "string",
                        "description": "Modo funcional. Ej: builder, operator, creative, recovery."
                    },
                    "confidence": {
                        "type": "string",
                        "description": "Confianza funcional: unknown, low, medium, high."
                    },
                    "energy": {
                        "type": "string",
                        "description": "Señal funcional de energía: unknown, low, medium, high."
                    },
                    "source": {
                        "type": "string",
                        "description": "Fuente del update. Por defecto tool_call."
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "daily_bootstrap",
            "description": "Genera el brief/contexto diario de Chrisis en 04_LOGS/daily. Úsala cuando Chris pida el bootstrap del día, brief diario, plan del día o contexto para arrancar.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "memory_search",
            "description": "Busca recuerdos semánticos en los logs históricos de Chrisis. Úsala cuando Chris pregunte qué se habló antes, qué recuerda sobre un tema, o pida buscar en memoria.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Tema o pregunta a buscar en la memoria"
                    },
                    "top_k": {
                        "type": "integer",
                        "description": "Cantidad de resultados a devolver, por defecto 5"
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Lee un archivo del workspace de Chrisis. Usa paths relativos al workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path relativo al workspace, ej: '01_SYSTEM/BLUEPRINT.md' o 'SOUL.md'"
                    }
                },
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "Lista archivos y carpetas. Vacio = root del workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path relativo al workspace. Vacio para root."
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "write_log",
            "description": "Append entrada a log diario. Categoria: 'daily', 'transparency', o 'system'.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "enum": ["daily", "transparency", "system"]
                    },
                    "content": {
                        "type": "string",
                        "description": "Contenido a loguear"
                    }
                },
                "required": ["category", "content"]
            }
        }
    }
]


TOOL_FUNCTIONS = {
    "system_health": system_health,
    "update_state": update_state,
    "daily_bootstrap": daily_bootstrap,
    "memory_search": memory_search,
    "read_file": read_file,
    "list_dir": list_dir,
    "write_log": write_log,
}


def execute_tool_call(name: str, arguments: dict) -> str:
    if name not in TOOL_FUNCTIONS:
        return f"[error] Tool desconocida: {name}"
    try:
        return TOOL_FUNCTIONS[name](**arguments)
    except Exception as e:
        return f"[error] Tool '{name}' fallo: {e}"


if __name__ == "__main__":
    print("--- list_dir() ---")
    print(list_dir())
    print("\n--- read_file('SOUL.md')[:300] ---")
    print(read_file("SOUL.md")[:300])
    print("\n--- write_log('system', 'test') ---")
    print(write_log("system", "Test desde tools.py"))

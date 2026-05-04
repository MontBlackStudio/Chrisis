"""Carga SOUL.md + AGENTS.md + IDENTITY.md + TOOLS.md como system prompt."""
from config import IDENTITY_FILES


def load_system_prompt() -> str:
    """Concatena todos los archivos de identidad en un solo system prompt."""
    parts = []
    for path in IDENTITY_FILES:
        if not path.exists():
            print(f"[soul] Aviso: {path.name} no existe, lo salto.")
            continue
        content = path.read_text(encoding="utf-8")
        parts.append(f"=== {path.name} ===\n\n{content}")

    if not parts:
        raise RuntimeError("No se cargó ningún archivo de identidad. Verificar workspace.")

    full_prompt = "\n\n".join(parts)
    print(f"[soul] Cargados {len(parts)} archivos de identidad ({len(full_prompt)} chars)")
    return full_prompt


if __name__ == "__main__":
    # Test rápido
    prompt = load_system_prompt()
    print("\n--- PRIMEROS 500 CHARS DEL SYSTEM PROMPT ---")
    print(prompt[:500])

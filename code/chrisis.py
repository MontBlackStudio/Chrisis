"""
Chrisis CLI - conversacion interactiva con identidad + memoria + tools.
"""
from soul import load_system_prompt
from ollama_client import chat
from memory import append_turn, load_recent_turns, stats
from tools import TOOLS_SCHEMA
from config import OLLAMA_MODEL, USER_NAME, HISTORY_TURNS


def banner():
    print("=" * 60)
    print(f"  CHRISIS - local en {OLLAMA_MODEL}")
    print(f"  Hablando como {USER_NAME}")
    print(f"  Comandos: /salir /reset /soul /stats /historial")
    print("=" * 60)


def main():
    banner()
    system_prompt = load_system_prompt()

    previous_turns = load_recent_turns(HISTORY_TURNS)
    if previous_turns:
        print(f"[memory] Cargados {len(previous_turns)} mensajes previos del disco")
    else:
        print(f"[memory] Sin historial previo. Empezando fresco.")

    messages = [{"role": "system", "content": system_prompt}] + previous_turns

    while True:
        try:
            user_input = input(f"\n{USER_NAME}> ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\n[chrisis] Hasta luego.")
            break

        if not user_input:
            continue

        if user_input in ("/salir", "/exit", "/quit"):
            print("[chrisis] Hasta luego.")
            break

        if user_input == "/reset":
            messages = [{"role": "system", "content": system_prompt}]
            print("[chrisis] Conversacion reiniciada.")
            continue

        if user_input == "/soul":
            print("\n--- PRIMEROS 500 CHARS DEL SYSTEM PROMPT ---")
            print(system_prompt[:500])
            continue

        if user_input == "/stats":
            print(f"[memory] {stats()}")
            continue

        if user_input == "/historial":
            recent = load_recent_turns(5)
            print(f"\n--- ULTIMOS 5 TURNOS ---")
            for m in recent:
                preview = m["content"][:80] + ("..." if len(m["content"]) > 80 else "")
                print(f"  [{m['role']}] {preview}")
            continue

        messages.append({"role": "user", "content": user_input})
        append_turn("user", user_input, channel="cli")

        print("\nChrisis> ", end="", flush=True)
        try:
            response = chat(messages, stream=False, tools=TOOLS_SCHEMA)
            print(response)
        except Exception as e:
            print(f"\n[error] {e}")
            messages.pop()
            continue

        messages.append({"role": "assistant", "content": response})
        append_turn("assistant", response, channel="cli")


if __name__ == "__main__":
    main()

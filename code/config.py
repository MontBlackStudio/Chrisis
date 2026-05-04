"""Chrisis config - todos los paths y settings centralizados."""
import os
from pathlib import Path
from dotenv import load_dotenv

# Cargar .env desde el root de chrisis
HOME = Path.home()
CHRISIS_ROOT = HOME / "chrisis"
load_dotenv(CHRISIS_ROOT / ".env")

# Paths
WORKSPACE = CHRISIS_ROOT / "workspace"
LOGS_DIR = CHRISIS_ROOT / "logs"
CONVERSATIONS_DIR = LOGS_DIR / "conversations"

LOGS_DIR.mkdir(parents=True, exist_ok=True)
CONVERSATIONS_DIR.mkdir(parents=True, exist_ok=True)

# Archivos de identidad + estado operativo
IDENTITY_FILES = [
    WORKSPACE / "SOUL.md",
    WORKSPACE / "AGENTS.md",
    WORKSPACE / "IDENTITY.md",
    WORKSPACE / "TOOLS.md",
    WORKSPACE / "02_MEMORY" / "chrisis_state.md",      # resumen humano legacy
    WORKSPACE / "02_MEMORY" / "chrisis_state.json",    # estado operativo real
    WORKSPACE / "02_MEMORY" / "mood.json",             # estado funcional, no emocional
    WORKSPACE / "02_MEMORY" / "chris_core.md",          # modelo persistente de Chris
    WORKSPACE / "02_MEMORY" / "active_priorities.md",
]

# Ollama
OLLAMA_HOST = "http://127.0.0.1:11434"
OLLAMA_MODEL = "qwen3:14b-16k"
OLLAMA_BACKGROUND_MODEL = os.getenv("OLLAMA_BACKGROUND_MODEL", OLLAMA_MODEL)
BACKGROUND_VRAM_SKIP_PERCENT = float(os.getenv("BACKGROUND_VRAM_SKIP_PERCENT", "85"))
OLLAMA_TIMEOUT = 180

# Conversacion
HISTORY_TURNS = 10

# User
USER_NAME = "Chris"

# Telegram
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_AUTHORIZED_USER_ID = int(os.getenv("TELEGRAM_AUTHORIZED_USER_ID", "0"))

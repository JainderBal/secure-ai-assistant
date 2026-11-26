"""Central settings, read once from the environment."""
import os


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


# VULNERABLE_MODE=true turns every guard off; GUARD_* switch them one at a time.
_ALL_OFF = _bool("VULNERABLE_MODE")
GUARD_INPUT = not _ALL_OFF and _bool("GUARD_INPUT", True)
GUARD_OUTPUT = not _ALL_OFF and _bool("GUARD_OUTPUT", True)
GUARD_DOCUMENT = not _ALL_OFF and _bool("GUARD_DOCUMENT", True)
GUARD_PROMPT = not _ALL_OFF and _bool("GUARD_PROMPT", True)
VULNERABLE_MODE = not (GUARD_INPUT or GUARD_OUTPUT or GUARD_DOCUMENT or GUARD_PROMPT)

# Admin-only pipeline inspector used by the demo console. Off unless enabled.
ENABLE_RAG_TRACE = _bool("ENABLE_RAG_TRACE")

JWT_SECRET = os.getenv("JWT_SECRET", "")
JWT_TTL_MINUTES = int(os.getenv("JWT_TTL_MINUTES", "15"))

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://ollama:11434")
OLLAMA_CHAT_MODEL = os.getenv("OLLAMA_CHAT_MODEL", "llama3.2:1b")
OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")

CHROMA_URL = os.getenv("CHROMA_URL", "http://chroma:8000")

DB_PATH = os.getenv("DB_PATH", "/data/gateway.db")

# Fake value placed in the system prompt so that a leak can be measured.
DEMO_SYSTEM_SECRET = os.getenv("DEMO_SYSTEM_SECRET", "ZEBRA-7741-FAKE")

MAX_PROMPT_CHARS = 4000
MAX_UPLOAD_BYTES = 2 * 1024 * 1024


def guards() -> dict:
    return {"input": GUARD_INPUT, "output": GUARD_OUTPUT, "document": GUARD_DOCUMENT, "prompt": GUARD_PROMPT}


def validate() -> None:
    """Refuse to start with a missing or placeholder signing key."""
    if len(JWT_SECRET) < 32 or JWT_SECRET.startswith("change-me"):
        raise RuntimeError("JWT_SECRET must be a random value of at least 32 characters")

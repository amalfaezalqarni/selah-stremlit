"""Settings come from environment variables (optionally from backend/.env)."""
import json
import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent


def load_env_file(path: Path = BACKEND_DIR / ".env") -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key.strip(), value)


def _bool(name: str, default: bool) -> bool:
    value = os.environ.get(name, "").strip().lower()
    return default if not value else value in ("1", "true", "yes", "on")


class Settings:
    def __init__(self) -> None:
        env = os.environ.get
        self.data_dir = Path(env("SELAH_DATA_DIR") or BACKEND_DIR / "data").resolve()
        self.frontend_dir = Path(env("SELAH_FRONTEND_DIR") or PROJECT_DIR / "artifacts/call-center-qa/dist/public").resolve()
        self.timezone = env("SELAH_TIMEZONE") or "Asia/Riyadh"
        self.cookie_secure = _bool("COOKIE_SECURE", False)
        self.session_hours = int(env("SESSION_HOURS") or 12)
        self.max_upload_mb = int(env("MAX_UPLOAD_MB") or 100)
        self.max_audio_minutes = int(env("MAX_AUDIO_MINUTES") or 60)
        self.concurrent_jobs = max(1, int(env("MAX_CONCURRENT_JOBS") or 1))

        self.asr_provider = (env("ASR_PROVIDER") or "elevenlabs").strip().lower()
        self.asr_language = env("ASR_LANGUAGE", "ara").strip()
        self.elevenlabs_key = env("ELEVENLABS_API_KEY", "").strip()
        self.elevenlabs_model = env("ELEVENLABS_MODEL") or "scribe_v2"
        self.elevenlabs_url = (env("ELEVENLABS_BASE_URL") or "https://api.elevenlabs.io/v1").rstrip("/")
        self.asr_url = env("ASR_BASE_URL", "").rstrip("/")
        self.asr_key = env("ASR_API_KEY", "").strip()
        self.asr_model = env("ASR_MODEL", "").strip()

        self.llm_url = (env("LLM_BASE_URL") or "https://openrouter.ai/api/v1").rstrip("/")
        self.llm_key = env("LLM_API_KEY", "").strip()
        self.llm_model = env("LLM_MODEL") or "qwen/qwen3-235b-a22b-2507"
        self.llm_timeout = float(env("LLM_TIMEOUT_SECONDS") or 180)
        try:
            self.llm_extra_body = json.loads(env("LLM_EXTRA_BODY") or "{}")
        except ValueError as exc:
            raise RuntimeError("LLM_EXTRA_BODY must be valid JSON") from exc

        self.ser_enabled = _bool("SER_ENABLED", True)
        self.ser_model = env("SER_MODEL") or "iic/emotion2vec_plus_large"
        self.ser_hub = env("SER_HUB") or "ms"
        self.ser_device = env("SER_DEVICE") or "cpu"
        self.ser_budget_seconds = float(env("SER_TIME_BUDGET_SECONDS") or 150)

    @property
    def audio_dir(self) -> Path:
        return self.data_dir / "audio"

    def missing_configuration(self) -> list[str]:
        missing = []
        if self.asr_provider == "elevenlabs":
            if not self.elevenlabs_key:
                missing.append("ELEVENLABS_API_KEY")
        elif self.asr_provider == "openai_compatible":
            missing += [n for n, v in (("ASR_BASE_URL", self.asr_url), ("ASR_MODEL", self.asr_model)) if not v]
        else:
            missing.append("ASR_PROVIDER (use 'elevenlabs' or 'openai_compatible')")
        local = any(h in self.llm_url for h in ("//localhost", "//127.0.0.1"))
        if not self.llm_key and not local:
            missing.append("LLM_API_KEY")
        return missing

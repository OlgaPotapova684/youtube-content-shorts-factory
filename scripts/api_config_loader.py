"""
Загрузка настроек API из config/api_config.yaml.
Ключ берётся из переменной окружения (имя задаётся в конфиге) или из .env.
"""
import os
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "config" / "api_config.yaml"


def load_api_config() -> dict:
    """Читает config/api_config.yaml. Если файла нет — возвращает дефолты."""
    defaults = {
        "platform": "openai",
        "api_base_url": "https://api.openai.com/v1",
        "api_key_env": "OPENAI_API_KEY",
        "chat_model": "gpt-4o-mini",
        "image_model": "",
        "generate_images": False,
    }
    if not CONFIG_PATH.exists():
        return defaults
    with open(CONFIG_PATH, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return {**defaults, **data}


def get_api_key(config: dict | None = None) -> str:
    """API-ключ из окружения или из .env (имя переменной — из конфига)."""
    cfg = config or load_api_config()
    env_name = cfg.get("api_key_env", "OPENAI_API_KEY")
    key = os.environ.get(env_name, "").strip()
    if not key and (PROJECT_ROOT / ".env").exists():
        with open(PROJECT_ROOT / ".env", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith(env_name + "="):
                    key = line.split("=", 1)[1].strip().strip('"\'')
                    break
    return key

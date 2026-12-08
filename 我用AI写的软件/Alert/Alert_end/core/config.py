import json
import os
import sys

APP_TITLE = "监控告警"
DEFAULT_WIDTH = 1600
DEFAULT_HEIGHT = 760

DEFAULTS = {
    "urls": [],
    "last_url": "",
    "selector": "auto",
    "interval": 2,
    "refresh_minutes": 10,
    "sleep_mode": False,
    "sleep_minutes": 5,
    "confirmed_keys": [],
    "strict_mode": False,
}


def _base_dir() -> str:
    """打包后 = exe 所在目录；开发时 = 项目根目录。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


BASE_DIR = _base_dir()
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
USER_DATA_DIR = os.path.join(BASE_DIR, "browser_data")


class ConfigManager:
    """负责 config.json 的读取与保存。"""

    def __init__(self, path: str = CONFIG_PATH):
        self.path = path
        self.data = self._load()

    def _load(self) -> dict:
        cfg = dict(DEFAULTS)
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    cfg.update(json.load(f))
            except Exception:
                pass
        return cfg

    def save(self) -> None:
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
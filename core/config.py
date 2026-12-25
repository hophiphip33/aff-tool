"""Đọc config.json và trạng thái key trong .env (KHÔNG bao giờ trả về giá trị key)."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"

DEFAULTS = {
    "MODELS_DIR": "G:/My Drive/AI_Models",
    "JOBS_DIR": "jobs",
    "KALODATA": {"region": "VN", "language": "vi-VN", "currency": "VND"},
    "CREDIT_TOI_DA_MOI_LAN": 3,
    "FFMPEG_DIR": "C:/ffmpeg/bin",
    "VIDEO_OUT_DIR": "G:/My Drive/AI_Videos",   # nơi Chạy tự động lưu video, chia thư mục theo ngày
}

KEY_NAMES = {
    "KALODATA_API_KEY": "Kalodata",
    "ANTHROPIC_API_KEY": "Anthropic (Claude, tùy chọn)",
    "VIDEO_API_KEY": "Dịch vụ tạo video (tùy chọn)",
}


def load_env() -> None:
    """Nạp .env vào biến môi trường (chỉ những biến chưa có)."""
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def load_config() -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))
    if CONFIG_PATH.exists():
        cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
    return cfg


def save_config(cfg: dict) -> None:
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def models_dir() -> Path:
    return Path(load_config()["MODELS_DIR"])


def jobs_dir() -> Path:
    p = Path(load_config()["JOBS_DIR"])
    return p if p.is_absolute() else ROOT / p


def key_status() -> dict[str, bool]:
    """Chỉ cho biết có key hay không. Không bao giờ trả về giá trị key."""
    load_env()
    return {name: bool(os.environ.get(name, "").strip()) for name in KEY_NAMES}


def ffmpeg_path() -> str | None:
    """Tìm ffmpeg: trong PATH trước, rồi đến FFMPEG_DIR trong config."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    cand = Path(load_config().get("FFMPEG_DIR", "")) / "ffmpeg.exe"
    return str(cand) if cand.exists() else None

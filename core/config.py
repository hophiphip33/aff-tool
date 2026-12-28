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
    # API video local (muse2api). API key KHÔNG nằm ở đây vì config.json được đồng bộ lên GitHub: xem local_video_api_key().
    "LOCAL_VIDEO_API": {"URL": "http://127.0.0.1:18610", "SERVER_DIR": "local-video-api",
                        "TIMEOUT_GIAY": 1800, "POLL_GIAY": 5},
}

KEY_NAMES = {
    "KALODATA_API_KEY": "Kalodata",
    "ANTHROPIC_API_KEY": "Anthropic (Claude, tùy chọn)",
    "VIDEO_API_KEY": "Dịch vụ tạo video (tùy chọn)",
}


LOCAL_KEY = "LOCAL_VIDEO_API_KEY"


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


def local_video_api() -> dict:
    """Cấu hình API video local; thiếu mục nào thì dùng mặc định."""
    api = {**DEFAULTS["LOCAL_VIDEO_API"], **(load_config().get("LOCAL_VIDEO_API") or {})}
    api["SERVER_DIR"] = str(ROOT / api["SERVER_DIR"])     # đường dẫn tương đối tính từ thư mục tool
    return api


def local_video_api_key() -> str:
    """Key của API video local: LOCAL_VIDEO_API_KEY trong .env của tool; chưa có thì đọc MUSE2API_API_KEY trong .env
    của server (nơi API_SPEC.txt chỉ định). Chỉ dùng để gọi API, không hiện ra giao diện hay log."""
    load_env()
    key = os.environ.get(LOCAL_KEY, "").strip()
    if key:
        return key
    try:
        lines = (Path(local_video_api()["SERVER_DIR"]) / ".env").read_text(encoding="utf-8-sig").splitlines()
    except (OSError, ValueError):
        return ""
    for line in lines:
        k, _, v = line.partition("=")
        if k.strip() == "MUSE2API_API_KEY":
            return v.strip().strip('"').strip("'")
    return ""


def save_env_key(name: str, value: str) -> None:
    """Ghi 1 key vào .env của tool (file này không đồng bộ lên GitHub), giữ nguyên các dòng khác."""
    value = value.strip()
    if not value.isascii() or not value.isprintable() or " " in value:
        raise ValueError("API key chỉ gồm chữ, số và ký hiệu, không có dấu cách")
    env = ROOT / ".env"
    lines = env.read_text(encoding="utf-8").splitlines() if env.exists() else []
    lines = [l for l in lines if l.partition("=")[0].strip() != name] + [f"{name}={value}"]
    env.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.environ[name] = value


def ffmpeg_path() -> str | None:
    """Tìm ffmpeg: trong PATH trước, rồi đến FFMPEG_DIR trong config."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    cand = Path(load_config().get("FFMPEG_DIR", "")) / "ffmpeg.exe"
    return str(cand) if cand.exists() else None

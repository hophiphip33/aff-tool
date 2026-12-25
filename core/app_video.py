"""Đăng video đã xong lên App Video AI (kho video mở bằng điện thoại để đăng TikTok).

Địa chỉ app nằm ở config.json → APP_VIDEO_URL; để trống là tắt. Lỗi đăng KHÔNG làm hỏng video trên Drive.
Việc đăng do app_upload.py làm qua giao diện trang (app không nhận yêu cầu gửi thẳng từ chương trình ngoài).
Đăng tay hoặc đăng lại: python -m core.app_video "<file.mp4>" [...]
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from core.config import ROOT, load_config
from core.errors import UserError

MAX_MB = 100          # giới hạn mỗi video của app
MAX_NAME = 60         # tên dài làm caption khó đọc
WAIT_S = 600          # mạng chậm: chờ gửi tối đa 10 phút


def app_url(cfg: dict | None = None) -> str:
    return str((load_config() if cfg is None else cfg).get("APP_VIDEO_URL") or "").strip().rstrip("/")


def _python() -> str:
    """Python hệ thống, nơi cài Playwright (không có trong .venv)."""
    return getattr(sys, "_base_executable", None) or shutil.which("python") or "python"


def _run(args: list[str]) -> str:
    r = subprocess.run([_python(), str(ROOT / "app_upload.py"), *args], cwd=ROOT, capture_output=True,
                       timeout=WAIT_S + 180, env={**os.environ, "PYTHONUTF8": "1"},
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return (r.stdout + b"\n" + r.stderr).decode("utf-8", "replace")


def clean_name(name: str) -> str:
    """Gọn khoảng trắng, hạ chữ nếu viết hoa hết, quá dài thì cắt ở ranh giới từ (không cắt giữa chữ)."""
    name = " ".join(name.split())
    name = name.capitalize() if name.isupper() else name
    return name if len(name) <= MAX_NAME else name[:MAX_NAME + 1].rsplit(" ", 1)[0].rstrip(" ,-–")


def upload(video: Path | str, name: str = "", base: str | None = None) -> str:
    """Đăng 1 video. name = tên sản phẩm có dấu (app tự đoán từ tên file thì hay sai dấu).
    Trả về 'moi' (vừa đăng) hoặc 'da_co' (app đã có video này)."""
    video = Path(video)
    base = app_url() if base is None else base
    if not base:
        raise UserError("Chưa cài địa chỉ app (APP_VIDEO_URL trong config.json).")
    if not video.is_file():
        raise UserError(f"Không thấy file {video}")
    if video.stat().st_size > MAX_MB * 1048576:
        raise UserError(f"Video lớn hơn {MAX_MB} MB, app không nhận.")
    name = clean_name(name)
    try:
        out = _run([base, str(video), "--name", name, "--wait", str(WAIT_S)])
    except subprocess.TimeoutExpired as e:
        raise UserError("đăng quá lâu, có thể mạng chậm") from e
    kq = next((l.split(":", 1)[1].strip() for l in out.splitlines() if l.startswith("KET_QUA:")), "")
    if kq in ("moi", "da_co"):
        return kq
    raise UserError(kq.removeprefix("loi ").strip() or (out.strip().splitlines() or ["không rõ lý do"])[-1][:200])


def name_from_jobs(video: Path) -> str:
    """Tên sản phẩm có dấu, tìm theo mã sản phẩm ở đầu tên video."""
    from core import auto
    from core.jobs import list_jobs, load_job
    pid = video.name.split("_", 1)[0]
    for d in list_jobs():
        if pid.isdigit() and d.name.endswith("_" + pid):
            return auto.short_description(load_job(d.name))
    return ""


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    bad = 0
    for a in sys.argv[1:]:
        p = Path(a)
        try:
            kq = upload(p, name_from_jobs(p))
            print(("✅ Đã đăng: " if kq == "moi" else "☑️ App đã có sẵn: ") + p.name)
        except Exception as e:
            bad += 1
            print(f"❌ {p.name}: {e}")
    return 1 if bad else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

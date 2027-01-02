"""Tự soi trước khi đăng app, thấy khác thì cảnh báo để người dùng tự kiểm tra: video có đúng là của sản phẩm này không (02/01/2027, sau lần gắn sai sản phẩm bị TikTok phạt).

Khung đầu video luôn gần như trùng ảnh treo đã gửi cho Muse. Đo trên 131 video thật: với ảnh treo của chính nó độ giống
trung vị 0,99; với món khác 95% dưới 0,07. Máy KHÔNG so được ảnh treo với ảnh sản phẩm thật, việc đó người dùng nhìn trên app.
"""

from __future__ import annotations

import re
from pathlib import Path

import cv2
import numpy as np

from core.jobs import job_path, list_jobs

GIONG = 0.6          # từ mức này coi là cùng một cảnh
HON = 0.1            # giống món khác hơn chừng này thì là video của món kia
SO_MON = 60          # so với chừng này món gần nhất


def _small(img: np.ndarray) -> np.ndarray:
    a = cv2.cvtColor(cv2.resize(img, (36, 64)), cv2.COLOR_BGR2LAB).astype(np.float32)
    a = cv2.GaussianBlur(a, (5, 5), 0)
    return a - a.mean((0, 1))


def similarity(a: np.ndarray, b: np.ndarray) -> float:
    return float((a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum() + 1))


def _pictures(job_dir: Path) -> list[np.ndarray]:
    out = []
    for p in (job_dir / "khung").glob("treo_*.jpg"):
        img = cv2.imdecode(np.fromfile(str(p), np.uint8), 1)
        if img is not None:
            out.append(_small(img))
    return out


def first_frames(video: Path, n: int = 8) -> list[np.ndarray]:
    cap, out = cv2.VideoCapture(str(video)), []
    try:
        while len(out) < n:
            ok, img = cap.read()
            if not ok:
                break
            out.append(_small(img))
    finally:
        cap.release()
    return out


def check_video(job: dict, video: Path) -> str:
    """Lời cảnh báo, rỗng nếu không thấy gì khác. Không chặn: người dùng chốt 02/01 là tự kiểm tra."""
    me = job_path(job)
    code = me.name.split("_")[-1]
    if not video.name.startswith(code + "_"):
        return f"Tên video không mang mã sản phẩm {code}"
    mine = _pictures(me)
    if not mine:
        return ""                             # video làm kiểu khác, không có ảnh treo để so
    frames = first_frames(video)
    if not frames:
        return "Không đọc được video"
    best = lambda pics: max((similarity(f, p) for f in frames for p in pics), default=0.0)
    own = best(mine)
    if own >= 0.95:
        return ""
    others = [d for d in sorted(list_jobs(), key=lambda p: p.name, reverse=True) if d.name.split("_")[-1] != code][:SO_MON]
    top, name = max(((best(_pictures(d)), d.name.split("_")[-1]) for d in others), default=(0.0, ""))
    if top >= GIONG and top > own + HON:
        return f"Video giống sản phẩm {name} hơn, nghi lấy nhầm video"
    return "" if own >= GIONG else "Cảnh đầu video không khớp ảnh đã dùng để làm video, xem kỹ kẻo nhầm món"


def picture_warning(job: dict) -> str:
    """Ảnh tool tự chọn (00.jpg…) có vẻ là bảng size. Ảnh người cắt (g_*.jpg) thì đã xem rồi."""
    from core.auto import is_chart
    name = (job.get("tu_dong") or {}).get("anh") or ""
    p = job_path(job) / "san_pham" / name
    if re.fullmatch(r"\d+\.jpg", name) and p.is_file() and is_chart(p):
        return "Ảnh dùng làm video có vẻ là bảng size, dễ sai sản phẩm"
    return ""

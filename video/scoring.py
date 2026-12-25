"""Chấm điểm từng đoạn của clip bằng OpenCV: độ nét, độ ổn định (không giật), nhấp nháy, chuyển động.

Điểm được chuẩn hóa theo thứ hạng trong cả lô clip (so các đoạn với nhau), nên không phụ thuộc
vào độ phân giải hay nội dung cụ thể của từng clip.
"""

from __future__ import annotations

import statistics as st
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

SAMPLE_FPS = 6          # số khung/giây dùng để chấm (đủ chính xác, chạy nhanh)
ANALYZE_WIDTH = 360     # thu nhỏ khung trước khi đo
WEIGHTS = {"net": 0.35, "on_dinh": 0.30, "khong_nhap_nhay": 0.20, "chuyen_dong": 0.15}


@dataclass
class FrameStat:
    t: float
    sharp: float      # phương sai Laplacian: càng cao càng nét
    bright: float     # độ sáng trung bình
    diff: float       # chênh lệch trung bình so với khung trước (chuyển động)


def video_info(path: Path) -> tuple[float, float, int, int]:
    """(thời lượng giây, fps, rộng, cao)."""
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError(f"Không mở được video: {path.name}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    n = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    return (n / fps if fps else 0.0), fps, w, h


def analyze(path: Path) -> list[FrameStat]:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError(f"Không mở được video: {path.name}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    step = max(1, round(fps / SAMPLE_FPS))
    out, prev, i = [], None, 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if i % step == 0:
            h, w = frame.shape[:2]
            small = cv2.resize(frame, (ANALYZE_WIDTH, max(1, int(h * ANALYZE_WIDTH / w))))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            diff = float(np.mean(cv2.absdiff(gray, prev))) if prev is not None else 0.0
            out.append(FrameStat(t=i / fps, sharp=sharp, bright=float(gray.mean()), diff=diff))
            prev = gray
        i += 1
    cap.release()
    return out


def window_metrics(frames: list[FrameStat], t0: float, t1: float) -> dict | None:
    w = [f for f in frames if t0 <= f.t < t1]
    if len(w) < 4:
        return None
    diffs = [f.diff for f in w[1:]]
    med = st.median(diffs)
    return {
        "net": st.mean(f.sharp for f in w),
        "giat": max(diffs) / (med + 0.5),                                   # đỉnh so với mức thường
        "nhap_nhay": st.mean(abs(w[k].bright - w[k - 1].bright) for k in range(1, len(w))),
        "chuyen_dong": med,
    }


def _ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    r = [0.0] * len(values)
    n = max(len(values) - 1, 1)
    for k, i in enumerate(order):
        r[i] = k / n
    return r


def score_windows(windows: list[dict]) -> None:
    """Gán 'diem' (0-100) cho từng đoạn, so sánh trong cả lô."""
    if not windows:
        return
    net = _ranks([w["net"] for w in windows])
    giat = _ranks([w["giat"] for w in windows])
    nhay = _ranks([w["nhap_nhay"] for w in windows])
    cd = _ranks([w["chuyen_dong"] for w in windows])
    for i, w in enumerate(windows):
        parts = {
            "net": net[i],
            "on_dinh": 1 - giat[i],
            "khong_nhap_nhay": 1 - nhay[i],
            "chuyen_dong": 1 - abs(cd[i] - 0.5) * 2,   # chuộng chuyển động vừa phải, không đứng im, không quá mạnh
        }
        w["diem"] = round(100 * sum(WEIGHTS[k] * v for k, v in parts.items()), 1)

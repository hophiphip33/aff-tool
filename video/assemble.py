"""Bước 4: chọn 3-5 đoạn đẹp nhất từ các clip và ghép thành video 15s.

Quy tắc (CLAUDE.md): cắt thẳng, mỗi shot 3-5s, 1080x1920, 30fps, KHÔNG âm thanh,
không làm chậm, không nội suy khung, không làm nét.
"""

from __future__ import annotations

import csv
import subprocess
from dataclasses import dataclass
from pathlib import Path

from core.config import ffmpeg_path
from core.errors import UserError
from video.scoring import analyze, score_windows, video_info, window_metrics

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
STEP = 0.5        # bước trượt cửa sổ (giây)
MARGIN = 0.3      # bỏ đầu/cuối mỗi clip (hay bị khựng)
GRAIN = "noise=alls=5:allf=t"   # hạt phim nhẹ, thay đổi theo thời gian như máy quay thật


@dataclass
class Plan:
    shots: list[dict]      # các đoạn được chọn, theo thứ tự xuất hiện
    windows: list[dict]    # mọi đoạn đã chấm (để xuất bảng điểm)
    shot_len: float


def _ffprobe() -> str:
    ff = ffmpeg_path()
    if not ff:
        raise UserError("Chưa có ffmpeg. Xem hướng dẫn cài ở tab Cài đặt.")
    return str(Path(ff).with_name("ffprobe" + Path(ff).suffix))


def has_audio(path: Path) -> bool:
    r = subprocess.run([_ffprobe(), "-v", "error", "-select_streams", "a", "-show_entries",
                        "stream=index", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    return bool(r.stdout.strip())


def pick_shot_count(n_clips: int, total: float, requested: int | None = None) -> int:
    """Số shot sao cho mỗi shot dài 3-5s. Mặc định: 1 shot mỗi clip, tối đa 4."""
    valid = [n for n in range(2, 7) if 3 <= total / n <= 5]
    if not valid:
        raise UserError(f"Không chia được {total}s thành các shot dài 3-5 giây.")
    if requested:
        if requested not in valid:
            raise UserError(f"Với video {total:g}s, số shot phải là {', '.join(map(str, valid))}.")
        return requested
    want = min(max(n_clips, min(valid)), 4)
    return min(valid, key=lambda n: abs(n - want))


def plan_shots(clips: list[Path], total: float = 15.0, n_shots: int | None = None) -> Plan:
    clips = [c for c in clips if c.suffix.lower() in VIDEO_EXT]
    if not clips:
        raise UserError("Chưa có clip nào. Tải lên 3-5 clip video (mp4).")
    durs = {c: video_info(c)[0] for c in clips}
    n = pick_shot_count(len(clips), total, n_shots)
    if not n_shots:
        # Tự động: chọn số shot mà đủ clip đủ dài (mỗi clip ≥ độ dài shot + 2 lề)
        valid = [k for k in range(2, 7) if 3 <= total / k <= 5]
        feasible = [k for k in valid
                    if sum(int((d - 2 * MARGIN + 1e-6) // (total / k)) for d in durs.values()) >= k]
        if feasible and n not in feasible:
            n = min(feasible, key=lambda k: abs(k - n))
    shot_len = round(total / n, 3)

    windows = []
    for ci, c in enumerate(clips):
        dur = durs[c]
        if dur < shot_len + 2 * MARGIN - 0.05:
            continue
        frames = analyze(c)
        t = MARGIN
        while t + shot_len <= dur - MARGIN + 1e-6:
            m = window_metrics(frames, t, t + shot_len)
            if m:
                windows.append({"clip": c.name, "clip_idx": ci, "path": str(c),
                                "start": round(t, 2), "end": round(t + shot_len, 2), **m})
            t += STEP
    if not windows:
        raise UserError(f"Các clip quá ngắn: mỗi clip cần dài ít nhất {shot_len + 2 * MARGIN:.1f}s.")
    score_windows(windows)

    # Chọn: ưu tiên mỗi clip 1 đoạn tốt nhất; thiếu thì lấy thêm đoạn không chồng lên nhau
    best_per_clip = {}
    for w in sorted(windows, key=lambda w: -w["diem"]):
        best_per_clip.setdefault(w["clip_idx"], w)
    chosen = sorted(best_per_clip.values(), key=lambda w: -w["diem"])[:n]
    for w in sorted(windows, key=lambda w: -w["diem"]):
        if len(chosen) >= n:
            break
        if w in chosen:
            continue
        if all(o["clip_idx"] != w["clip_idx"] or w["end"] <= o["start"] or w["start"] >= o["end"]
               for o in chosen):
            chosen.append(w)
    if len(chosen) < n:
        raise UserError(f"Không đủ cảnh để ghép {n} shot. Thêm clip hoặc giảm số shot.")
    chosen.sort(key=lambda w: (w["clip_idx"], w["start"]))   # giữ thứ tự clip như khi tải lên
    for w in windows:
        w["chon"] = "x" if w in chosen else ""
    return Plan(shots=chosen, windows=windows, shot_len=shot_len)


def render(plan: Plan, dest: Path, total: float = 15.0, grain: bool = False) -> Path:
    ff = ffmpeg_path()
    if not ff:
        raise UserError("Chưa có ffmpeg. Xem hướng dẫn cài ở tab Cài đặt.")
    n_total = round(total * 30)
    k = len(plan.shots)
    cuts = [round(n_total * (i + 1) / k) for i in range(k)]
    n_frames = [c - (cuts[i - 1] if i else 0) for i, c in enumerate(cuts)]
    inputs, parts = [], []
    for i, s in enumerate(plan.shots):
        inputs += ["-ss", f"{s['start']}", "-t", f"{s['end'] - s['start'] + 0.2}", "-i", s["path"]]
        # phóng vừa khung 1080x1920 (cắt mép), 30fps bằng nhân/bỏ khung (KHÔNG nội suy), không làm nét
        parts.append(f"[{i}:v]scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,"
                     f"crop=1080:1920,fps=30,trim=end_frame={n_frames[i]},setsar=1,setpts=PTS-STARTPTS[v{i}]")
    tail = f",{GRAIN}" if grain else ""
    concat = "".join(f"[v{i}]" for i in range(k)) + f"concat=n={k}:v=1:a=0{tail}[out]"
    dest.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([ff, "-v", "error", "-y", *inputs, "-filter_complex", ";".join(parts + [concat]),
                        "-map", "[out]", "-an", "-c:v", "libx264", "-preset", "slow", "-crf", "18",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dest)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg lỗi: {r.stderr[-800:]}")
    return dest


def write_scores(plan: Plan, dest: Path) -> Path:
    cols = ["clip", "start", "end", "diem", "net", "giat", "nhap_nhay", "chuyen_dong", "chon"]
    with open(dest, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for row in sorted(plan.windows, key=lambda x: (x["clip_idx"], x["start"])):
            w.writerow({k: (round(v, 2) if isinstance(v, float) else v) for k, v in row.items()})
    return dest

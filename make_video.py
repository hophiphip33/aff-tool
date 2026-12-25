"""Bước 6-7 (dòng lệnh): chấm điểm clip và ghép video 15s. Lõi nằm ở video/assemble.py
(dùng chung với giao diện).

  python make_video.py clips/20261126_..._embons_nau_pose --name embons_nau [--grain] [--shots 4]
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from video.assemble import VIDEO_EXT, plan_shots, render, write_scores
from video.scoring import video_info

ROOT = Path(__file__).parent


def main() -> int:
    ap = argparse.ArgumentParser(description="Chấm điểm clip và ghép video 15s")
    ap.add_argument("clip_dir")
    ap.add_argument("--name", default="video")
    ap.add_argument("--total", type=float, default=15.0)
    ap.add_argument("--shots", type=int, default=0, help="3, 4 hoặc 5 (0 = tự động)")
    ap.add_argument("--grain", action="store_true", help="Thêm hạt phim nhẹ")
    a = ap.parse_args()

    clips = sorted(p for p in Path(a.clip_dir).iterdir() if p.suffix.lower() in VIDEO_EXT)
    plan = plan_shots(clips, a.total, a.shots or None)
    for s in plan.shots:
        print(f"  {s['clip']}: {s['start']}-{s['end']}s, điểm {s['diem']}")
    dest = ROOT / "output" / "videos" / f"{datetime.now():%Y%m%d_%H%M%S}_{a.name}_{int(a.total)}s.mp4"
    render(plan, dest, a.total, a.grain)
    write_scores(plan, dest.with_suffix(".csv"))
    print(f"Xong: {dest} ({video_info(dest)[0]:.2f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

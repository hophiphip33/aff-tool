"""Test giai đoạn 3: chấm điểm đoạn clip (OpenCV) và ghép video 15s (ffmpeg)."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import ffmpeg_path  # noqa: E402
from core.errors import UserError  # noqa: E402
from video.assemble import pick_shot_count, plan_shots, render  # noqa: E402
from video.scoring import video_info  # noqa: E402


def make_clip(path: Path, seconds: float = 6, fps: int = 24, flash_from: float | None = None,
              blur: bool = False, seed: int = 0) -> None:
    """Clip giả 360x640: một khối chữ nhật di chuyển chậm trên nền có họa tiết."""
    rng = np.random.default_rng(seed)
    bg = (rng.integers(0, 255, (640, 360, 3))).astype(np.uint8)
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (360, 640))
    for i in range(int(seconds * fps)):
        f = bg.copy()
        x = 50 + int(i * 1.5)
        cv2.rectangle(f, (x, 200), (x + 120, 450), (40, 60, 160), -1)
        if blur:
            f = cv2.GaussianBlur(f, (21, 21), 0)
        if flash_from is not None and i / fps >= flash_from and (i // 2) % 2 == 0:
            f = cv2.add(f, np.full_like(f, 120))     # chớp sáng = nhấp nháy
        vw.write(f)
    vw.release()


@unittest.skipUnless(ffmpeg_path(), "chưa có ffmpeg")
class TestAssemble(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_so_shot(self):
        self.assertEqual(pick_shot_count(4, 15), 4)
        self.assertEqual(pick_shot_count(3, 15), 3)
        self.assertEqual(pick_shot_count(8, 15), 4)
        with self.assertRaises(UserError):
            pick_shot_count(4, 15, requested=2)   # 7,5s/shot > 5s

    def test_tranh_doan_nhap_nhay(self):
        make_clip(self.d / "a.mp4", seconds=12, flash_from=6.5)
        make_clip(self.d / "b.mp4", seed=1)
        make_clip(self.d / "c.mp4", seed=2)
        plan = plan_shots(sorted(self.d.glob("*.mp4")), 15, 3)
        shot_a = [s for s in plan.shots if s["clip"] == "a.mp4"][0]
        self.assertLessEqual(shot_a["end"], 6.6)    # chọn phần trước khi chớp sáng

    def test_ghep_dung_quy_cach(self):
        for i in range(4):
            make_clip(self.d / f"clip_{i}.mp4", seed=i)
        plan = plan_shots(sorted(self.d.glob("*.mp4")), 15)
        self.assertEqual(len(plan.shots), 4)
        self.assertEqual(len({s["clip"] for s in plan.shots}), 4)     # mỗi clip 1 đoạn
        out = render(plan, self.d / "out" / "v.mp4", 15, grain=True)
        dur, fps, w, h = video_info(out)
        self.assertEqual((w, h), (1080, 1920))
        self.assertAlmostEqual(fps, 30, delta=0.1)
        self.assertAlmostEqual(dur, 15.0, delta=0.05)
        probe = str(Path(ffmpeg_path()).with_name("ffprobe" + Path(ffmpeg_path()).suffix))
        r = subprocess.run([probe, "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                            "-of", "csv=p=0", str(out)], capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "")                         # không có âm thanh

    def test_it_clip_lay_nhieu_doan_khong_chong(self):
        make_clip(self.d / "dai1.mp4", seconds=12)
        make_clip(self.d / "dai2.mp4", seconds=12, seed=3)
        plan = plan_shots(sorted(self.d.glob("*.mp4")), 15, 3)
        self.assertEqual(len(plan.shots), 3)
        same = [s for s in plan.shots if s["clip"] == plan.shots[0]["clip"]]
        if len(same) > 1:
            self.assertTrue(same[0]["end"] <= same[1]["start"] or same[1]["end"] <= same[0]["start"])

    def test_clip_qua_ngan(self):
        make_clip(self.d / "ngan.mp4", seconds=2)
        with self.assertRaises(UserError):
            plan_shots([self.d / "ngan.mp4"], 15)


if __name__ == "__main__":
    unittest.main()

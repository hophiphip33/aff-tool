"""Test giai đoạn 4: tách cảnh, chia đoạn, lấy khung, viết prompt hành động (không gọi API)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.errors import UserError  # noqa: E402
from models.sample import create_sample  # noqa: E402
from ui.tab_learn import video_id_from_link  # noqa: E402
from video import learn  # noqa: E402


def two_scene_video(path: Path, fps: int = 24) -> None:
    """3s cảnh màu be + 4s cảnh màu xanh (một cú cắt cảnh ở giây 3)."""
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (360, 640))
    for i in range(7 * fps):
        f = np.full((640, 360, 3), (190, 210, 230) if i < 3 * fps else (160, 90, 40), np.uint8)
        x = 40 + (i % 60) * 2
        cv2.rectangle(f, (x, 220), (x + 100, 460), (30, 30, 30), -1)
        vw.write(f)
    vw.release()


class TestLearn(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.model = create_sample(self.d / "models")

    def tearDown(self):
        self.tmp.cleanup()

    def test_tach_canh(self):
        v = self.d / "v.mp4"
        two_scene_video(v)
        scenes, dur = learn.detect_scenes(v)
        self.assertAlmostEqual(dur, 7.0, delta=0.1)
        self.assertEqual(len(scenes), 2)
        self.assertAlmostEqual(scenes[0][1], 3.0, delta=0.3)

    def test_chia_doan_va_lay_khung(self):
        v = self.d / "v.mp4"
        two_scene_video(v)
        an = learn.analyze_video(v, self.model)
        self.assertGreaterEqual(len(an.segs), 3)                 # 3s → 1-2 đoạn, 4s → 2 đoạn
        self.assertTrue(all(Path(f["file"]).exists() for f in an.frames))
        self.assertTrue((an.out_dir / "phan_canh.json").exists())
        c = learn.estimate_cost(an.frames)
        self.assertLess(c["usd"], 0.05)

    def test_prompt_hanh_dong_tre_em(self):
        rows = [
            [1, 1, 0, 2.5, "toàn thân", "đứng yên", "bước đi tự tin về phía máy, tay đút túi", "tỉnh bơ", "", ""],
            [2, 1, 2.5, 5, "toàn thân", "đứng yên", "uốn éo đánh hông trước máy", "", "", ""],
            [3, 2, 5, 12, "nửa người", "cầm tay", "gãi đầu cười ngượng", "đáng yêu", "", ""],
        ]
        p, removed = learn.build_motion_prompt(rows, "công tử nhí", self.model, "mau.mp4")
        self.assertIn("- 0-2 giây", p)           # 12s co lại còn 10s (2,5s → ~2s)
        self.assertIn("gãi đầu", p)
        self.assertNotIn("uốn éo", p)            # bị loại theo quy tắc trẻ em
        self.assertTrue(removed)
        self.assertNotIn("CHIA CLIP", p)         # Muse chỉ tạo 1 video, không chia clip

    def test_bang_rong_bao_loi(self):
        with self.assertRaises(UserError):
            learn.build_motion_prompt([[1, 1, 0, 2, "", "", "", "", "", ""]], "", self.model, "x.mp4")

    def test_ma_video(self):
        self.assertEqual(video_id_from_link("https://www.tiktok.com/@a.b/video/7700593481227537685?_r=1"),
                         "7700593481227537685")
        self.assertIsNone(video_id_from_link("https://vt.tiktok.com/ZSsLfvrTF/"))


if __name__ == "__main__":
    unittest.main()

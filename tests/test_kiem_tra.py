"""Nghi gắn sai sản phẩm thì cảnh báo trên app, không chặn."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from core import auto, chon_app as ca, kiem_tra as kt


def scene(seed: int) -> np.ndarray:
    return cv2.resize(np.random.default_rng(seed).integers(0, 255, (16, 9, 3), np.uint8), (180, 320), interpolation=cv2.INTER_CUBIC)


class TestKiemTra(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for i in (1, 2):
            (self.root / f"j_{i}" / "khung").mkdir(parents=True)
            cv2.imencode(".jpg", scene(i))[1].tofile(self.root / f"j_{i}" / "khung" / "treo_1.jpg")
        for p in (patch.object(kt, "job_path", lambda j: self.root / j["id"]),
                  patch.object(kt, "list_jobs", lambda: [self.root / "j_1", self.root / "j_2"])):
            p.start()
            self.addCleanup(p.stop)

    def video(self, name: str, img: np.ndarray) -> Path:
        p = self.root / name
        w = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 30, (180, 320))
        for _ in range(5):
            w.write(img)
        w.release()
        return p

    def test_dung_mon(self):
        self.assertEqual(kt.check_video({"id": "j_1"}, self.video("1_a.mp4", scene(1))), "")

    def test_video_mon_khac_canh_bao(self):
        self.assertIn("sản phẩm 2", kt.check_video({"id": "j_1"}, self.video("1_a.mp4", scene(2))))

    def test_sai_ma_trong_ten_file(self):
        self.assertIn("mã sản phẩm 1", kt.check_video({"id": "j_1"}, self.video("2_a.mp4", scene(1))))

    def test_canh_la_thi_canh_bao(self):
        self.assertIn("không khớp", kt.check_video({"id": "j_1"}, self.video("1_a.mp4", scene(9))))

    def test_nghi_ngo_van_dang_kem_canh_bao(self):
        v = self.video("1_a.mp4", scene(2))
        with patch.object(auto, "load_config", lambda: {"APP_VIDEO_URL": "http://x"}), \
             patch.object(auto, "short_description", lambda j: "áo"), patch("core.app_video.upload") as up, \
             patch.object(ca, "post_compare", return_value=1) as pc:
            self.assertIn("⚠️", auto.post_to_app({"id": "j_1"}, v))
            up.assert_called_once()
            self.assertIn("sản phẩm 2", pc.call_args[0][2])

    def test_doi_chieu_luon_co_anh_bia(self):
        job = {"id": "j_1", "tu_dong": {"anh": "a", "anh_them": ["b", "c", "d"]}, "san_pham": {"master_image_url": "http://bia"}}
        with patch.object(ca, "jpg", lambda s, n: Path(str(s)).name), patch("core.jobs.job_path", lambda j: self.root / j["id"]):
            self.assertEqual(ca.compare_pictures(job), ["a", "bia", "b", "c"])


if __name__ == "__main__":
    unittest.main()

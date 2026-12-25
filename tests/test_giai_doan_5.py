"""Test giai đoạn 5: chạy trọn quy trình job bằng provider GIẢ (không tốn tiền)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import jobs as cj  # noqa: E402
from core import workflow as wf  # noqa: E402
from core.config import ffmpeg_path  # noqa: E402
from core.errors import UserError  # noqa: E402
from kalodata import search as ks  # noqa: E402
from models.sample import create_sample  # noqa: E402
from providers import PROVIDERS  # noqa: E402
from video.filter import delta_e, garment_color, product_color  # noqa: E402
from video.scoring import video_info  # noqa: E402


class TestFilter(unittest.TestCase):
    def test_lech_mau(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            prod = np.full((400, 400, 3), 255, np.uint8)
            cv2.rectangle(prod, (100, 100), (300, 300), (40, 60, 110), -1)        # áo nâu trên nền trắng
            cv2.imwrite(str(t / "p.jpg"), prod)
            same = np.full((1280, 720, 3), 200, np.uint8)
            same[300:750, 180:540] = (40, 60, 110)
            other = same.copy(); other[300:750, 180:540] = (60, 120, 60)          # xanh rêu
            cv2.imwrite(str(t / "a.jpg"), same); cv2.imwrite(str(t / "b.jpg"), other)
            ref = product_color(t / "p.jpg")
            self.assertLess(delta_e(garment_color(t / "a.jpg"), ref), 8)
            self.assertGreater(delta_e(garment_color(t / "b.jpg"), ref), 25)


@unittest.skipUnless(ffmpeg_path(), "chưa có ffmpeg")
class TestWorkflowMock(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.patches = [mock.patch.object(ks, "CACHE_DIR", t / "cache"),
                        mock.patch.object(cj, "jobs_dir", lambda: t / "jobs")]
        for p in self.patches:
            p.start()
        self.model = create_sample(t / "models")
        (self.model.folder / "templates" / "hanh_dong_thu.txt").write_text(
            "Diễn biến:\n- 0-2 giây: bước vào khung hình\n- 2-4 giây: đứng xoay người\n"
            "- 4-6 giây: uốn éo trước máy\n- 6-8 giây: chỉ vào áo cười\n", encoding="utf-8")
        res = ks.search(self.model, ks.SearchParams(category_ids=["1"], mock=True))
        prod = res["rows"][0]
        d, _ = cj.create_job(self.model, prod, ks.product_image_urls(prod, True), mock=True)
        self.job_id = d.name

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_quy_trinh_day_du(self):
        job = cj.load_job(self.job_id)
        prod = wf.product_images(job)[0]
        outs = wf.run_try_on(job, "mock", prod, 2)
        self.assertEqual(len(outs), 2)
        rows = wf.score_try_on(cj.load_job(self.job_id))
        self.assertEqual(len(rows), 2)
        wf.choose_images(cj.load_job(self.job_id), [rows[0]["path"]])
        job = cj.load_job(self.job_id)
        req = wf.build_request(job, prod, None, "hanh_dong_thu.txt", None, "áo", "nâu")
        self.assertNotIn("uốn éo trước máy", " ".join(req.motion_prompts))     # quy tắc trẻ em
        self.assertEqual(len(req.motion_prompts), 4)                            # bổ sung cho đủ 4 clip
        clips = wf.run_clips(job, "mock", req)
        self.assertEqual(len(clips), 4)
        self.assertAlmostEqual(video_info(clips[0])[0], 5.0, delta=0.1)
        dest, _ = wf.assemble(cj.load_job(self.job_id), keep_sequence=True, grain=False)
        dur, fps, w, h = video_info(dest)
        self.assertEqual((w, h), (1080, 1920)); self.assertAlmostEqual(dur, 15, delta=0.05)
        with self.assertRaises(UserError):
            wf.approve(cj.load_job(self.job_id), wf.REVIEW_ITEMS[:2])             # thiếu mục kiểm
        final, note = wf.approve(cj.load_job(self.job_id), wf.REVIEW_ITEMS)
        self.assertTrue(final.exists())
        self.assertIn("NHÃN NỘI DUNG AI", note)
        job = json.loads((cj.jobs_dir() / self.job_id / "job.json").read_text(encoding="utf-8"))
        self.assertEqual(set(job["buoc"].values()), {"xong"})

    def test_chua_chon_anh_thi_khong_tao_clip(self):
        job = cj.load_job(self.job_id)
        req = wf.build_request(job, wf.product_images(job)[0], None, None, None, "áo", "")
        with self.assertRaises(UserError):
            wf.run_clips(job, "mock", req)

    def test_muse_bo_qua_try_on(self):
        job = cj.load_job(self.job_id)
        self.assertEqual(wf.run_try_on(job, "muse", wf.product_images(job)[0]), [])
        self.assertEqual(cj.load_job(self.job_id)["buoc"]["try_on"], "bo_qua")

    def test_provider_chua_dung_duoc_bao_ro(self):
        ok, msg = PROVIDERS["comfyui"].available()
        self.assertFalse(ok); self.assertTrue(msg)
        ok, msg = PROVIDERS["api_tra_phi"].available()
        self.assertFalse(ok); self.assertTrue(msg)


if __name__ == "__main__":
    unittest.main()

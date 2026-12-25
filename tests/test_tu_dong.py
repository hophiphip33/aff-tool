"""Test Chạy tự động: tự chọn ảnh, màu, mô tả; chạy trọn bằng provider GIẢ; lưu vào thư mục ngày."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import auto  # noqa: E402
from core import jobs as cj  # noqa: E402
from core.config import ffmpeg_path  # noqa: E402
from kalodata import search as ks  # noqa: E402
from models.sample import create_sample  # noqa: E402


def _img(path: Path, bgr, collage=False):
    im = np.full((600, 600, 3), 245, np.uint8)
    if collage:   # ảnh nhiều màu
        for i, c in enumerate([(30, 30, 200), (40, 140, 40), (200, 120, 30)]):
            cv2.rectangle(im, (60 + i * 170, 120), (200 + i * 170, 480), c, -1)
    else:
        cv2.rectangle(im, (120, 100), (480, 520), bgr, -1)
    cv2.imwrite(str(path), im)


class TestTuChon(unittest.TestCase):
    def test_ten_mau(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            for name, bgr, want in [("do", (35, 30, 170), "đỏ"), ("den", (15, 15, 15), "đen"),
                                    ("xanhla", (50, 140, 40), "xanh lá"), ("navy", (80, 30, 20), "xanh navy"),
                                    ("trang", (250, 250, 250), "trắng")]:
                _img(t / f"{name}.jpg", bgr)
                self.assertEqual(auto.color_name(t / f"{name}.jpg"), want, name)

    def test_mo_ta_ngan_va_chu_be(self):
        job = {"san_pham": {"product_name": "Áo nỉ thu đông bé trai 14-45kg mẫu chữ RYHG. Chất liệu co dãn. D28"}}
        self.assertEqual(auto.short_description(job), "Áo nỉ thu đông bé trai mẫu chữ RYHG")
        self.assertEqual(auto.guess_color(job, None), "")          # "bé" không phải màu "be"
        self.assertEqual(auto.guess_color({"san_pham": {"product_name": "Bộ Áo Dài Be Trai Cách Tân"}}, None), "")
        job2 = {"san_pham": {"product_name": "Áo khoác bé trai màu nâu"}}
        self.assertEqual(auto.guess_color(job2, None), "nâu")

    def test_chon_anh_mot_mau(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            job = {"id": "j", "san_pham": {}}
            d = t / "j" / "san_pham"
            d.mkdir(parents=True)
            _img(d / "00.jpg", None, collage=True)
            _img(d / "01.jpg", (35, 30, 170))
            with mock.patch.object(cj, "jobs_dir", lambda: t):
                self.assertEqual(auto.pick_product_image(job).name, "01.jpg")


@unittest.skipUnless(ffmpeg_path(), "chưa có ffmpeg")
class TestChayTuDong(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.t = Path(self.tmp.name)
        self.saved = {}
        self.patches = [mock.patch.object(ks, "CACHE_DIR", t / "cache"),
                        mock.patch.object(cj, "jobs_dir", lambda: t / "jobs"),
                        mock.patch.object(auto, "out_root", lambda: t / "Drive" / "AI_Videos"),                        mock.patch.object(auto, "save_config", lambda c: self.saved.update(c)),
                        mock.patch.object(auto, "load_config", lambda: dict(self.saved))]
        for p in self.patches:
            p.start()
        (t / "Drive").mkdir()
        self.model = create_sample(t / "models")
        prod = ks.search(self.model, ks.SearchParams(category_ids=["1"], mock=True))["rows"][0]
        d, _ = cj.create_job(self.model, prod, ks.product_image_urls(prod, True), mock=True)
        self.job_id = d.name

    def tearDown(self):
        from core import auto as _auto
        _auto.wait_cat_ghep()          # cắt ghép chạy nền: chờ xong rồi mới xoá thư mục tạm
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_tu_dau_den_drive(self):
        self.assertEqual([j["id"] for j in auto.jobs_of_model(self.model.id)], [self.job_id])
        s = auto.suggest(cj.load_job(self.job_id))
        self.assertTrue(s["anh"])
        s["provider"] = "mock"
        steps = list(auto.run(self.job_id, s))
        video = steps[-1][1]
        self.assertIsNotNone(video)
        self.assertTrue(video.exists())
        pid = str(cj.load_job(self.job_id)["san_pham"]["product_id"])
        auto.wait_cat_ghep()                                   # cắt ghép chạy nền, cùng thư mục video
        cg = cj.load_job(self.job_id)["dau_ra"]["ghep_video"].get("drive_catghep")
        self.assertTrue(cg and Path(cg).exists() and Path(cg).parent == video.parent)
        job = cj.load_job(self.job_id)
        # <gốc>/<model>/<ngày>/<mã sp>_<mô tả>/video
        self.assertTrue(video.parent.name.startswith(pid + "_"))
        self.assertEqual(video.parent.parent.name, datetime.now().strftime("%Y-%m-%d"))
        self.assertEqual(video.parent.parent.parent, self.t / "Drive" / "AI_Videos" / job["model_id"])
        self.assertTrue(video.name.startswith(pid + "_"))                         # tên bắt đầu bằng mã sản phẩm
        link = video.with_suffix(".url")
        self.assertTrue(link.exists())
        self.assertIn(f"URL=https://shop.tiktok.com/view/product/{pid}", link.read_text(encoding="utf-8"))
        job = cj.load_job(self.job_id)
        self.assertEqual(job["buoc"]["ghep_video"], "xong")
        self.assertEqual(job["buoc"]["duyet"], "chua_lam")                       # duyệt vẫn là việc của người
        self.assertEqual(job["dau_ra"]["ghep_video"]["drive"], str(video))
        self.assertEqual(self.saved["AUTO"]["provider"], "mock")                  # nhớ lựa chọn lần sau
        # nhớ ảnh/màu đã dùng cho sản phẩm này
        s2 = auto.suggest(cj.load_job(self.job_id))
        self.assertEqual((s2["anh"], s2["mau"]), (s["anh"], s["mau"]))
        # chạy lần 2 cùng ngày không ghi đè
        video2 = list(auto.run(self.job_id, s))[-1][1]
        self.assertNotEqual(video, video2)
        self.assertTrue(video.exists() and video2.exists())

    def test_nen_ngau_nhien(self):
        from core.errors import UserError
        mdir = self.model.folder
        shutil.rmtree(mdir / "backgrounds", ignore_errors=True)
        self.assertIsNone(auto.random_background(mdir))             # chưa có thư mục: không lỗi, không nền
        s0 = auto.suggest(cj.load_job(self.job_id)); s0["provider"] = "mock"
        with self.assertRaises(UserError):                           # chỉ dùng nền trong Drive: không có thì dừng
            list(auto.run(self.job_id, s0))
        street, home = mdir / "backgrounds" / "street", mdir / "backgrounds" / "phong_khach"
        street.mkdir(parents=True); home.mkdir()
        for n in ("a.webp", "b.jpg"):
            _img(street / n, (120, 120, 120))
        _img(home / "c.png", (180, 200, 210))
        (street / "ghi_chu.txt").write_text("x", encoding="utf-8")   # file không phải ảnh bị bỏ qua
        self.assertEqual(auto.background_groups(mdir), ["phong_khach", "street"])
        seen = {auto.random_background(mdir, "street").name for _ in range(40)}
        self.assertEqual(seen, {"a.webp", "b.jpg"})
        seen_all = {auto.random_background(mdir, auto.ALL_BG).name for _ in range(60)}
        self.assertEqual(seen_all, {"a.webp", "b.jpg", "c.png"})
        s = auto.suggest(cj.load_job(self.job_id)); s["provider"] = "mock"; s["boi_canh"] = auto.NEN + "street"
        steps = [line for line, _ in auto.run(self.job_id, s)]
        self.assertTrue(any("Ảnh nền (chọn ngẫu nhiên): `street/" in l for l in steps))
        used = Path(cj.load_job(self.job_id)["dau_ra"]["tao_clip"]["anh_nen"])
        self.assertEqual(used.parent, street)
        self.assertEqual(auto.suggest(cj.load_job(self.job_id))["nhom_nen"], "street")   # nhớ bối cảnh

    def test_khong_co_o_drive(self):
        with mock.patch.object(auto, "out_root", lambda: self.t / "khong_co" / "AI_Videos"):
            from core.errors import UserError
            with self.assertRaises(UserError):
                auto.save_to_drive(cj.load_job(self.job_id), self.t / "x.mp4")


if __name__ == "__main__":
    unittest.main()

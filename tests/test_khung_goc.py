"""Test cách "khung hình gốc cố định": tạo/lưu ảnh gốc, thay đồ + cử động bằng Muse GIẢ, lọc prompt trẻ em."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import auto  # noqa: E402
from core import frames as fr  # noqa: E402
from core import jobs as cj  # noqa: E402
from core.config import ffmpeg_path  # noqa: E402
from core.errors import UserError  # noqa: E402
from kalodata import search as ks  # noqa: E402
from models.safety import clean_child_prompt  # noqa: E402
from models.sample import create_sample  # noqa: E402

REAL_TPL = Path("G:/My Drive/AI_Models/model_betrai_01/templates/khung_goc")


class FakeMuse:
    """Muse giả: 'image' trả về 1 ảnh mới, 'video' trả về 1 video 8s. Ghi lại các lần gọi."""
    key, label, does_try_on = "muse", "Muse giả", False

    def __init__(self, work: Path):
        self.work, self.calls = work, []
        work.mkdir(parents=True, exist_ok=True)

    def available(self):
        return True, ""

    def frames(self, mode, files, prompt_text, log_dir):
        self.calls.append((mode, [Path(f).name for f in files], prompt_text))
        out = Path(tempfile.mkdtemp(dir=self.work if self.work.exists() else None))
        if mode == "image":
            p = out / "anh_moi.jpg"
            cv2.imwrite(str(p), np.full((1280, 720, 3), (60 + 40 * len(self.calls)) % 250, np.uint8))
            return p
        p = out / "clip_01.mp4"
        subprocess.run([ffmpeg_path(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=720x1280:rate=24",
                        "-t", "8", "-pix_fmt", "yuv420p", str(p)], check=True)
        return p


def _write_templates(model_dir: Path):
    d = model_dir / "templates" / "khung_goc"
    d.mkdir(parents=True, exist_ok=True)
    (d / "1_anh_goc.txt").write_text("# ghi chú\nTạo 1 ảnh gốc từ ANH_BOI_CANH_1.jpg.", encoding="utf-8")
    (d / "2_thay_do.txt").write_text("Mặc {san_pham}, màu {mau}. Bé uốn éo trước máy.\nGiữ nguyên tóc.",
                                     encoding="utf-8")
    (d / "3_cu_dong.txt").write_text("Cho ANH_DAU.jpg cử động. Sản phẩm {san_pham}.", encoding="utf-8")


@unittest.skipUnless(ffmpeg_path(), "chưa có ffmpeg")
class TestKhungGoc(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.t = Path(self.tmp.name)
        self.saved = {}
        self.patches = [mock.patch.object(ks, "CACHE_DIR", t / "cache"),
                        mock.patch.object(cj, "jobs_dir", lambda: t / "jobs"),
                        mock.patch.object(auto, "out_root", lambda: t / "Drive" / "AI_Videos"),
                        mock.patch.object(auto, "save_config", lambda c: self.saved.update(c)),
                        mock.patch.object(auto, "load_config", lambda: dict(self.saved))]
        for p in self.patches:
            p.start()
        (t / "Drive").mkdir()
        self.model = create_sample(t / "models")
        _write_templates(self.model.folder)
        prod = ks.search(self.model, ks.SearchParams(category_ids=["1"], mock=True))["rows"][0]
        d, _ = cj.create_job(self.model, prod, ks.product_image_urls(prod, True), mock=True)
        self.job_id = d.name
        self.muse = FakeMuse(t / "muse")

    def tearDown(self):
        from core import auto as _auto
        _auto.wait_cat_ghep()          # cắt ghép chạy nền: chờ xong rồi mới xoá thư mục tạm
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_tao_va_luu_anh_goc(self):
        mdir = self.model.folder
        self.assertEqual(fr.base_frames(mdir), [])
        bg = auto.backgrounds(mdir)[0]
        img = fr.make_base(mdir, bg, self.muse)
        mode, names, prompt = self.muse.calls[0]
        self.assertEqual(mode, "image")
        self.assertIn("ANH_BOI_CANH_1" + bg.suffix.lower(), names)            # ảnh nền đổi tên cố định
        self.assertFalse(any("sau" in n for n in names))                       # không gửi ảnh sau lưng
        self.assertNotIn("ghi chú", prompt)                                     # dòng # không gửi
        self.assertEqual(fr.base_frames(mdir), [])                              # chưa duyệt thì chưa là ảnh gốc
        dest = fr.save_base(mdir, img, "Street 02!")
        self.assertEqual(dest.name, "street_02.jpg")
        self.assertEqual(fr.base_frames(mdir), [dest])
        with self.assertRaises(UserError):
            fr.save_base(mdir, img, "street_02")                                # không ghi đè ảnh gốc cũ
        self.assertTrue(any(v == auto.GOC + "street_02.jpg" for _, v in auto.context_choices(mdir)))

    def test_chay_tu_dong_bang_anh_goc(self):
        mdir = self.model.folder
        base = fr.save_base(mdir, fr.make_base(mdir, auto.backgrounds(mdir)[0], self.muse), "goc1")
        self.muse.calls.clear()
        s = auto.suggest(cj.load_job(self.job_id))
        self.assertEqual(s["boi_canh"], auto.GOC + base.name)                   # ảnh gốc được chọn sẵn
        s.update(provider="muse", san_pham="áo nỉ đỏ in chữ RYHG", mau="đỏ")
        with mock.patch.object(auto, "get", return_value=self.muse):
            steps = [l for l, _ in auto.run(self.job_id, s)]
        modes = [c[0] for c in self.muse.calls]
        self.assertEqual(modes, ["image", "video"])                             # thay đồ rồi cử động: 2 lượt
        self.assertEqual(self.muse.calls[0][1], ["KHUNG_GOC.jpg", "SAN_PHAM" + Path(s["anh"]).suffix.lower()])
        self.assertIn("áo nỉ đỏ in chữ RYHG", self.muse.calls[0][2])
        self.assertNotIn("uốn éo", self.muse.calls[0][2])                       # quy tắc trẻ em
        self.assertEqual(self.muse.calls[1][1][0], "ANH_DAU.jpg")
        job = cj.load_job(self.job_id)
        self.assertEqual(job["buoc"]["tao_clip"], "xong")
        self.assertEqual(job["buoc"]["try_on"], "bo_qua")
        self.assertEqual(job["dau_ra"]["tao_clip"]["cach"], "khung_goc")
        self.assertTrue(Path(job["dau_ra"]["tao_clip"]["anh_thay_do"]).exists())
        drive = Path(job["dau_ra"]["ghep_video"]["drive"])
        self.assertTrue(drive.exists())
        from video.scoring import video_info
        self.assertAlmostEqual(video_info(drive)[0], 8 - auto.TRIM_START, delta=0.15)   # bỏ đoạn khựng đầu video
        self.assertTrue(any("Ảnh gốc" in l for l in steps))

    def test_anh_goc_khong_ton_tai(self):
        s = auto.suggest(cj.load_job(self.job_id))
        s.update(provider="muse", boi_canh=auto.GOC + "khong_co.jpg")
        with mock.patch.object(auto, "get", return_value=self.muse), self.assertRaises(UserError):
            list(auto.run(self.job_id, s))
        self.assertEqual(self.muse.calls, [])                                   # không tốn lượt


@unittest.skipUnless(REAL_TPL.exists(), "không có mẫu thật trên Drive")
class TestMauKhungGocThat(unittest.TestCase):
    def test_mau_that_khong_bi_loc(self):
        for name in fr.TEMPLATES.values():
            text = "\n".join(l for l in (REAL_TPL / name).read_text(encoding="utf-8").splitlines()
                             if not l.lstrip().startswith("#"))
            self.assertEqual(clean_child_prompt(text)[1], [], name)


if __name__ == "__main__":
    unittest.main()

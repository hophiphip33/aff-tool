"""Test chạy hàng loạt: lần lượt từng sản phẩm, lỗi thì làm tiếp, Muse hết lượt thì dừng, nút Dừng."""

from __future__ import annotations

import random
import shutil
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import auto  # noqa: E402
from core import batch as bt  # noqa: E402
from core import frames as fr  # noqa: E402
from core import jobs as cj  # noqa: E402
from core.config import ffmpeg_path  # noqa: E402
from core.errors import UserError  # noqa: E402
from kalodata import search as ks  # noqa: E402
from models.sample import create_sample  # noqa: E402
from tests.test_khung_goc import FakeMuse, _write_templates  # noqa: E402


class FlakyMuse(FakeMuse):
    """Muse giả: lần gọi thứ `fail_at` (đếm theo sản phẩm) báo lỗi `error`."""

    def __init__(self, work, fail_product=(), error="Muse không trả ảnh nào"):
        super().__init__(work)
        self.fail_product = {fail_product} if isinstance(fail_product, int) else set(fail_product)
        self.error, self.products = error, 0

    def frames(self, mode, files, prompt_text, log_dir):
        if mode == "image":
            self.products += 1
            if self.products in self.fail_product:
                raise UserError(self.error)
        return super().frames(mode, files, prompt_text, log_dir)


@unittest.skipUnless(ffmpeg_path(), "chưa có ffmpeg")
class TestHangLoat(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.t = Path(self.tmp.name)
        self.saved = {}
        self.patches = [mock.patch.object(ks, "CACHE_DIR", t / "cache"),
                        mock.patch.object(cj, "jobs_dir", lambda: t / "jobs"),
                        mock.patch.object(auto, "out_root", lambda: t / "Drive" / "AI_Videos"),
                        mock.patch.object(auto, "save_config", lambda c: self.saved.update(c)),
                        mock.patch.object(auto, "load_config", lambda: dict(self.saved)),
                        mock.patch.object(bt, "STOP_FLAG", t / "dung.flag")]
        for p in self.patches:
            p.start()
        (t / "Drive").mkdir()
        self.model = create_sample(t / "models")
        _write_templates(self.model.folder)
        base_maker = FakeMuse(t / "m0")
        fr.save_base(self.model.folder, fr.make_base(self.model.folder, auto.backgrounds(self.model.folder)[0],
                                                     base_maker), "goc1")
        real = bt.search_params
        self.patches.append(mock.patch.object(bt, "search_params", lambda m: replace(real(m), mock=True)))
        self.patches[-1].start()

    def tearDown(self):
        from core import auto as _auto
        _auto.wait_cat_ghep()          # cắt ghép chạy nền: chờ xong rồi mới xoá thư mục tạm
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def _run(self, muse, n, source=bt.SRC_NEW, kind=None):
        with mock.patch.object(auto, "get", return_value=muse), \
                mock.patch.object(ks, "product_image_urls", lambda prod, mock_: [prod["master_image_url"]]), \
                mock.patch.object(bt, "create_job", lambda m, prod, urls, mk: cj.create_job(m, prod, urls, True)):
            steps = list(bt.run_batch(self.model, source, n, "muse", rng=random.Random(0), kind=kind))
        return [l for l, _ in steps], steps[-1][1]

    def test_loi_tam_thoi_tu_thu_lai(self):
        lines, rep = self._run(FlakyMuse(self.t / "m5", fail_product=2), 3)   # lỗi lần đầu, lần thử lại thì được
        self.assertEqual([i.ket_qua for i in rep.items], ["✅ xong"] * 3)
        self.assertTrue(any("Tự thử lại 1 sản phẩm" in l for l in lines))

    def test_muse_tu_choi_thi_bo_qua_khong_thu_lai(self):
        muse = FlakyMuse(self.t / "m6", fail_product=1, error="Muse **từ chối hoặc báo vi phạm chính sách**.")
        lines, rep = self._run(muse, 2)
        self.assertTrue(rep.items[0].ket_qua.startswith("🚫"))
        self.assertEqual(rep.items[1].ket_qua, "✅ xong")
        self.assertFalse(any("Tự thử lại" in l for l in lines))
        self.assertEqual(muse.products, 2)                                     # không gọi lại sản phẩm bị từ chối

    def test_lan_luot_va_loi_thi_lam_tiep(self):
        lines, rep = self._run(FlakyMuse(self.t / "m1", fail_product=(2, 4)), 3)   # lỗi cả lần thử lại
        self.assertEqual([i.ket_qua for i in rep.items], ["✅ xong", "❌ lỗi", "✅ xong"])
        idx = [next(k for k, l in enumerate(lines) if l.startswith(f"\n### [{i}/3]")) for i in (1, 2, 3)]
        self.assertEqual(idx, sorted(idx))                                      # lần lượt, không chồng nhau
        self.assertTrue(all(i.product_id and i.video.startswith(i.product_id) for i in rep.items
                            if i.ket_qua == "✅ xong"))                           # tên video bắt đầu bằng mã sản phẩm
        # chạy lại nguồn "đã có job chưa có video": chỉ còn sản phẩm lỗi
        _, rep2 = self._run(FakeMuse(self.t / "m2"), 5, bt.SRC_JOBS)
        self.assertEqual(len(rep2.items), 1)
        self.assertEqual(rep2.items[0].ket_qua, "✅ xong")

    def test_muse_het_luot_thi_dung_ca_loat(self):
        lines, rep = self._run(FlakyMuse(self.t / "m3", fail_product=2, error="Tài khoản Muse đã hết mức sử dụng"), 4)
        self.assertEqual(rep.items[0].ket_qua, "✅ xong")
        self.assertEqual(rep.items[1].ket_qua, "❌ lỗi")
        self.assertTrue(all("hết lượt" in i.ket_qua for i in rep.items[2:]))
        self.assertTrue(any("dừng cả loạt" in l for l in lines))

    def test_nut_dung(self):
        muse = FakeMuse(self.t / "m4")
        orig = muse.frames

        def frames_then_stop(*a, **k):
            bt.request_stop()                                                   # bấm Dừng khi đang làm sản phẩm 1
            return orig(*a, **k)
        muse.frames = frames_then_stop
        _, rep = self._run(muse, 3)
        self.assertEqual(rep.items[0].ket_qua, "✅ xong")                         # sản phẩm đang làm vẫn làm xong
        self.assertTrue(all(i.ket_qua.startswith("⏹️") for i in rep.items[1:]))
        self.assertFalse(bt.STOP_FLAG.exists())

    def test_kieu_treo(self):
        """Chọn kiểu treo: dùng ảnh bối cảnh treo (không dùng ảnh gốc người mẫu), nhớ lại lựa chọn cho lần sau."""
        d = self.model.folder
        (d / "khung_treo").mkdir()
        shutil.copy2(fr.base_frames(d)[0], d / "khung_treo" / "tu_go_01.jpg")
        tpl = d / "templates" / "khung_goc"
        (tpl / "6_treo_san_pham.txt").write_text("Treo {san_pham} lên móc.", encoding="utf-8")
        (tpl / "8_cam_moc.txt").write_text("Tay cầm móc {san_pham}.", encoding="utf-8")
        (tpl / "9_xoay_moc_tay.txt").write_text("Xoay móc {san_pham}.", encoding="utf-8")
        (tpl / "7_tay_cham.txt").write_text("Bàn tay chạm khoe {san_pham}.", encoding="utf-8")
        muse = FakeMuse(self.t / "m7")
        _, rep = self._run(muse, 1, kind=auto.TREO)
        self.assertEqual(rep.items[0].ket_qua, "✅ xong", rep.items[0].ghi_chu)
        self.assertIn("cầm móc", muse.calls[0][2])
        self.assertIn("Xoay móc", muse.calls[1][2])
        self.assertEqual(cj.load_job(rep.items[0].job_id)["dau_ra"]["tao_clip"]["cach"], auto.TREO)
        self.assertEqual(self.saved["AUTO"]["kieu_video"], auto.TREO)

    def test_toi_da(self):
        m = bt.MAX_PRODUCTS
        self.assertIn(f"**Muse:** {2 * m}–{6 * m} lượt", bt.estimate(self.model, bt.SRC_JOBS, 999))


if __name__ == "__main__":
    unittest.main()

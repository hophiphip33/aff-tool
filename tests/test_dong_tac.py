"""Test thư viện động tác: đoán loại sản phẩm, chọn động tác hợp, lưu từ video mẫu, dùng khi chạy tự động."""

from __future__ import annotations

import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import auto  # noqa: E402
from core import frames as fr  # noqa: E402
from core import jobs as cj  # noqa: E402
from core import motions as mo  # noqa: E402
from core.config import ffmpeg_path  # noqa: E402
from kalodata import search as ks  # noqa: E402
from models.safety import clean_child_prompt  # noqa: E402
from models.sample import create_sample  # noqa: E402
from tests.test_khung_goc import FakeMuse, _write_templates  # noqa: E402
from video import learn  # noqa: E402

REAL = Path("G:/My Drive/AI_Models/model_betrai_01/templates/khung_goc")


class TestLoaiSanPham(unittest.TestCase):
    def test_doan_loai(self):
        cases = {
            "Bộ Áo Dài Be Trai Cách Tân Tết 2027": ["ao_dai", "bo"],
            "Áo khoác kaki 2 lớp bé trai": ["ao_khoac"],
            "Áo nỉ thu đông bé trai mẫu chữ RYHG": ["ao"],
            "bộ quần áo dài tay thể thao cho bé trai": ["bo"],     # "quần áo" = đồ, "áo dài tay" ≠ áo dài
            "Quần jean ống suông bé trai": ["quan"],
            "Mũ lưỡi trai trẻ em": ["mu"],
            "Kính râm trẻ em chống tia UV": ["kinh"],
            "Đồng hồ điện tử trẻ em chống nước": ["phu_kien"],
            "Dép sandal quai dán cho bé": ["giay"],
            "Balo đi học bé trai": ["tui"],
            "Váy công chúa bé gái": ["vay"],
        }
        for name, want in cases.items():
            self.assertEqual(mo.product_types(name), want, name)

    def test_goi_y_loai_tu_dong_tac(self):
        self.assertEqual(mo.suggest_tags("- 0-2 giây: hai tay đút túi, cười"), ["ao_khoac", "quan"])
        self.assertEqual(mo.suggest_tags("- 0-2 giây: vẫy tay cười"), [mo.TAT_CA])


class TestThuVien(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.model = create_sample(Path(self.tmp.name) / "models")

    def tearDown(self):
        self.tmp.cleanup()

    def test_luu_va_chon(self):
        d = self.model.folder
        self.assertIsNone(mo.pick_motion(d, "Áo khoác"))                         # thư viện trống
        mo.save_motion(d, "Mac dinh", "- 0-3 giây: cười.", [mo.TAT_CA])
        mo.save_motion(d, "dut tui", "- 0-3 giây: hai tay đút túi.", ["ao_khoac", "quan"], "a.mp4", "công tử")
        p, removed = mo.save_motion(d, "tet", "- 0-2 giây: chắp tay chúc Tết. Bé uốn éo.", ["ao_dai", "bo"])
        self.assertTrue(removed)                                                 # quy tắc trẻ em
        self.assertNotIn("uốn éo", mo.get_motion(d, "tet").body)
        m = mo.get_motion(d, "dut_tui")
        self.assertEqual((m.tags, m.video, m.mo_ta), (["ao_khoac", "quan"], "a.mp4", "công tử"))
        rng = random.Random(1)
        self.assertEqual(mo.pick_motion(d, "Áo khoác gió bé trai", rng).name, "dut_tui")
        self.assertEqual(mo.pick_motion(d, "Bộ áo dài cách tân", rng).name, "tet")
        self.assertEqual(mo.pick_motion(d, "Áo nỉ in chữ", rng).name, "mac_dinh")  # không hợp riêng → mọi loại

    def test_prompt_day_du(self):
        d = self.model.folder
        _write_templates(d)
        mo.motion_dir(d).mkdir(parents=True, exist_ok=True)
        (mo.motion_dir(d) / "di_bo.txt").write_text(
            "# kieu: day_du\n# phu_hop: ao\n# video: v.mp4\n=== YÊU CẦU ===\nGiữ {san_pham} màu {mau}. Bé đi chéo.\n"
            "Bé lắc hông.", encoding="utf-8")
        m = mo.get_motion(d, "di_bo")
        self.assertTrue(m.full)
        self.assertIn("=== YÊU CẦU ===", m.body)                               # tiêu đề === không bị coi là ghi chú

        class P:
            def frames(self, mode, files, prompt, log_dir):
                self.prompt = prompt
                out = Path(tempfile.mkdtemp()) / "clip_01.mp4"
                out.write_bytes(b"v")
                return out
        p = P()
        fr.animate(Path(self.tmp.name) / "job", d, d / "photos" / "chinh_dien.jpg", None, "áo nỉ", "đỏ", p,
                   m.body, full_prompt=True)
        self.assertIn("Giữ áo nỉ màu đỏ", p.prompt)                              # dùng nguyên prompt, điền sẵn
        self.assertNotIn("Cho ANH_DAU.jpg cử động", p.prompt)                    # không dùng 3_cu_dong.txt
        self.assertNotIn("lắc hông", p.prompt)                                   # vẫn lọc quy tắc trẻ em

    def test_dong_tac_di_chuyen_dung_mau_chung(self):
        d = self.model.folder
        _write_templates(d)
        (d / "templates" / "khung_goc" / "4_di_chuyen.txt").write_text("MẪU DI CHUYỂN\n{dong_tac}", encoding="utf-8")
        mo.save_motion(d, "di", "- 0-10 giây: bước chéo.", ["ao"])
        p = mo.get_motion(d, "di").path
        p.write_text(p.read_text(encoding="utf-8").replace("# phu_hop", "# kieu: di_chuyen\n# phu_hop"),
                     encoding="utf-8")
        m = mo.get_motion(d, "di")
        self.assertTrue(m.moving and not m.full)
        self.assertEqual(m.template, "di_chuyen")
        self.assertIn("🚶", m.label())
        text = fr.fill_template(d, m.template, "áo", "đỏ", m.body)
        self.assertIn("MẪU DI CHUYỂN", text)
        self.assertIn("bước chéo", text)

    def test_dien_vao_prompt(self):
        d = self.model.folder
        _write_templates(d)
        (d / "templates" / "khung_goc" / "3_cu_dong.txt").write_text("ĐỘNG TÁC\n{dong_tac}\nHết.", encoding="utf-8")
        text = fr.fill_template(d, "cu_dong", "áo", "đỏ", "- 0-5 giây: vẫy tay.")
        self.assertIn("- 0-5 giây: vẫy tay.", text)
        self.assertIn("gãi đầu", fr.fill_template(d, "cu_dong"))                 # không có động tác → mặc định


class TestHocTuVideo(unittest.TestCase):
    def test_doi_buoc_di_thanh_tai_cho(self):
        rows = [[1, 1, 0, 6, "toàn thân", "đứng yên", "bước tới hai bước, tay đút túi", "tự tin", "", ""],
                [2, 1, 6, 20, "toàn thân", "đứng yên", "gãi đầu cười ngượng", "", "", ""]]
        body = learn.build_standing_motion(rows, "hồn nhiên")
        self.assertIn("- 0-3 giây:", body)                                       # 20s co về 10s
        self.assertIn("- 3-10 giây: gãi đầu", body)
        self.assertNotIn("bước tới", body)
        self.assertIn("không bước đi", body)


@unittest.skipUnless(ffmpeg_path(), "chưa có ffmpeg")
class TestChayVoiDongTac(unittest.TestCase):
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
        d = self.model.folder
        _write_templates(d)
        (d / "templates" / "khung_goc" / "3_cu_dong.txt").write_text("Cho ANH_DAU.jpg cử động.\n{dong_tac}",
                                                                      encoding="utf-8")
        (d / "motion_refs").mkdir(exist_ok=True)
        (d / "motion_refs" / "mau.mp4").write_bytes(b"x")
        mo.save_motion(d, "vay_tay", "- 0-10 giây: vẫy tay chào.", [mo.TAT_CA], "mau.mp4")
        prod = ks.search(self.model, ks.SearchParams(category_ids=["1"], mock=True))["rows"][0]
        jd, _ = cj.create_job(self.model, prod, ks.product_image_urls(prod, True), mock=True)
        self.job_id = jd.name
        self.muse = FakeMuse(t / "muse")
        fr.save_base(d, fr.make_base(d, auto.backgrounds(d)[0], self.muse), "goc1")
        self.muse.calls.clear()

    def tearDown(self):
        from core import auto as _auto
        _auto.wait_cat_ghep()          # cắt ghép chạy nền: chờ xong rồi mới xoá thư mục tạm
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_dung_dong_tac_va_video_mau(self):
        s = auto.suggest(cj.load_job(self.job_id))
        self.assertEqual(s["dong_tac"], "vay_tay")
        s.update(provider="muse")
        with mock.patch.object(auto, "get", return_value=self.muse):
            steps = [l for l, _ in auto.run(self.job_id, s)]
        video_call = self.muse.calls[1]
        self.assertEqual(video_call[1], ["ANH_DAU.jpg", "mau.mp4"])              # gửi kèm video mẫu của động tác
        self.assertIn("vẫy tay chào", video_call[2])
        self.assertEqual(cj.load_job(self.job_id)["dau_ra"]["tao_clip"]["dong_tac"], "vay_tay")
        self.assertTrue(any("động tác `vay_tay`" in l for l in steps))


@unittest.skipUnless((REAL / "dong_tac").exists(), "không có thư viện thật trên Drive")
class TestThuVienThat(unittest.TestCase):
    def test_dong_tac_that_khong_bi_loc(self):
        for p in (REAL / "dong_tac").glob("*.txt"):
            self.assertEqual(clean_child_prompt(mo.parse(p).body)[1], [], p.name)
        tpl = "\n".join(l for l in (REAL / "3_cu_dong.txt").read_text(encoding="utf-8").splitlines()
                        if not l.startswith("#"))
        self.assertIn("{dong_tac}", tpl)


if __name__ == "__main__":
    unittest.main()

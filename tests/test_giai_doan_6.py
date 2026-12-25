"""Test giai đoạn 6: lịch sử job (tóm tắt, lọc, chi tiết, job hỏng, file đã xóa)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import history as hs  # noqa: E402
from core import jobs as cj  # noqa: E402


def _job(jid, buoc, dau_ra=None, name="Áo khoác bé trai"):
    return {"id": jid, "model_id": "m1", "tao_luc": "2026-11-27T10:00:00", "buoc": buoc,
            "dau_ra": dau_ra or {}, "san_pham": {"product_id": 1, "product_name": name}}


class TestHistory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "jobs"
        self.p = mock.patch.object(cj, "jobs_dir", lambda: self.root)
        self.p.start()
        final = self.root / "j_xong" / "ket_qua" / "j_xong_15s_DA_DUYET.mp4"
        final.parent.mkdir(parents=True)
        final.write_bytes(b"x")
        self.jobs = {
            "j_xong": _job("j_xong", {s: "xong" for s in cj.STEPS},
                           {"duyet": {"video_cuoi": str(final)},
                            "tao_clip": {"clip": [str(self.root / "da_xoa.mp4")], "provider": "mock"}}),
            "j_do": _job("j_do", {"try_on": "bo_qua", "loc_anh": "bo_qua", "tao_clip": "chua_lam",
                                  "ghep_video": "chua_lam", "duyet": "chua_lam"}, name="Quần jean"),
        }
        for jid, j in self.jobs.items():
            (self.root / jid).mkdir(parents=True, exist_ok=True)
            (self.root / jid / "job.json").write_text(json.dumps(j, ensure_ascii=False), encoding="utf-8")
        (self.root / "j_hong").mkdir()
        (self.root / "j_hong" / "job.json").write_text("{hỏng", encoding="utf-8")

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def test_tom_tat(self):
        s = hs.summarize(self.jobs["j_xong"])
        self.assertTrue(s["da_duyet"]); self.assertEqual(s["so_xong"], 5); self.assertEqual(s["buoc_tiep"], "Hoàn tất")
        s = hs.summarize(self.jobs["j_do"])
        self.assertFalse(s["da_duyet"]); self.assertEqual(s["so_xong"], 2)       # bỏ qua cũng tính là qua bước
        self.assertEqual(s["buoc_tiep"], cj.STEP_LABELS["tao_clip"])

    def test_job_hong_khong_lam_hong_danh_sach(self):
        jobs, broken = hs.load_all()
        self.assertEqual({j["id"] for j in jobs}, {"j_xong", "j_do"})
        self.assertEqual(broken, ["j_hong"])

    def test_loc(self):
        jobs, _ = hs.load_all()
        self.assertEqual([j["id"] for j in hs.filter_jobs(jobs, hs.LOC_DA_DUYET)], ["j_xong"])
        self.assertEqual([j["id"] for j in hs.filter_jobs(jobs, hs.LOC_DANG_DO)], ["j_do"])
        self.assertEqual([j["id"] for j in hs.filter_jobs(jobs, hs.LOC_TAT_CA, "jean")], ["j_do"])
        self.assertEqual(len(hs.table_rows(jobs)[0]), len(hs.HISTORY_COLS))

    def test_chi_tiet_bo_qua_file_da_xoa(self):
        d = hs.detail(self.jobs["j_xong"])
        self.assertIsNotNone(d["video_cuoi"])
        self.assertEqual(d["clips"], [])
        self.assertEqual(len(d["missing"]), 1)
        self.assertEqual(d["provider"], "mock")

    def test_video_cuoi_bi_xoa_thi_chua_tinh_la_duyet(self):
        Path(self.jobs["j_xong"]["dau_ra"]["duyet"]["video_cuoi"]).unlink()
        self.assertFalse(hs.summarize(self.jobs["j_xong"])["da_duyet"])


class TestAnhKalodata(unittest.TestCase):
    def test_1056_dung_anh_chinh(self):
        from kalodata import search as ks
        from kalodata_client import KaloError

        class Fake:
            def __init__(self, code):
                self.code = code

            def product_images(self, pid):
                raise KaloError(f"Lỗi Kalodata (code {self.code}): Product images not found")

        prod = {"product_id": 1, "master_image_url": "https://x/anh.jpg"}
        with mock.patch.object(ks, "client", lambda m: Fake(1056)):
            self.assertEqual(ks.product_image_urls(prod, False), ["https://x/anh.jpg"])
        with mock.patch.object(ks, "client", lambda m: Fake(2016)), self.assertRaises(KaloError):
            ks.product_image_urls(prod, False)          # lỗi khác vẫn phải báo


class TestMuseTuTraLoi(unittest.TestCase):
    def setUp(self):
        import types
        fake = types.ModuleType("playwright.sync_api"); fake.sync_playwright = None
        mb = types.ModuleType("muse_browser"); mb.open_context = None
        self.p = mock.patch.dict(sys.modules, {"playwright": types.ModuleType("playwright"),
                                               "playwright.sync_api": fake, "muse_browser": mb})
        self.p.start()
        import importlib
        self.mg = importlib.import_module("muse_generate")

    def tearDown(self):
        sys.modules.pop("muse_generate", None)
        self.p.stop()

    def test_phan_loai(self):
        c = self.mg.classify_reply
        self.assertEqual(c("Bạn muốn video dài 10 giây hay 15 giây?"), "hoi")
        self.assertEqual(c("Hiện hệ thống đang quá tải, vui lòng thử lại sau."), "qua_tai")
        self.assertEqual(c("Xin lỗi, tôi không thể tạo nội dung này vì chính sách."), "tu_choi")
        # 03/12: video đã xong nhưng mạng chậm chưa tải được → không được hiểu là "hỏi lại" (tránh tốn lượt)
        self.assertEqual(c("Video đã tạo xong theo yêu cầu của bạn."), "da_xong")
        self.assertEqual(c("Video đã tạo xong. Bạn có muốn làm thêm bản khác không?"), "hoi")

    def test_video_cu_gui_kem_khi_qua_tai_thi_thu_lai(self):
        """Muse báo quá tải (502) kèm lại video CŨ: không được coi là xong, phải chờ rồi nhắn thử lại."""
        mg = self.mg
        sent = []
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(mg, "wait_until_done", side_effect=[True, True]), \
                mock.patch.object(mg, "download_new", side_effect=[0, 1]), \
                mock.patch.object(mg, "video_names", return_value={"cu.mp4"}), \
                mock.patch.object(mg, "snapshot"), \
                mock.patch.object(mg, "last_reply", return_value="hệ thống vừa báo lỗi quá tải (502), bản cũ đây"), \
                mock.patch.object(mg, "send_message", side_effect=lambda p, txt: sent.append(txt)), \
                mock.patch.object(mg.time, "sleep"):
            saved = mg.wait_and_answer(None, Path(t), 1, 4, known=set())
        self.assertEqual(saved, 1)
        self.assertEqual(sent, [mg.RETRY_ANSWER])

    def test_nhan_ra_muse_tu_bao_loi(self):
        mg = self.mg
        # câu thật Muse đã trả lời (30/11 và 29/11)
        self.assertTrue(mg.needs_fix("Mình nói thật chỗ còn lệch: ở khoảng 2 giây cuối, bé bước lại gần máy quá nên "
                                     "giày bị cắt ở mép dưới. Nếu bạn muốn mình làm lại một bản nữa thì bảo mình."))
        self.assertTrue(mg.needs_fix("Mình kiểm tra vẫn còn 2 chỗ chưa đúng hẳn, chữ in đọc thành DYUO niny."))
        self.assertFalse(mg.needs_fix("Xong rồi, đúng 1 ảnh tĩnh duy nhất, khung dọc 9:16. Mình kiểm tra rồi, ảnh đạt "
                                      "các điểm bạn yêu cầu. Bạn xem thử nhé."))
        self.assertFalse(mg.needs_fix("Xin lỗi, mình không thể tạo nội dung này vì chính sách, chỗ chưa đúng."))
        # câu thật 30/11: đã sửa xong, "không còn lỗi nào" KHÔNG phải báo lỗi
        self.assertFalse(mg.needs_fix("Mình đã sửa hết cả hai lỗi và kiểm tra lại kỹ bằng ảnh phóng to. Bạn xem thử "
                                      "nhé, lần này không còn lỗi nào mình thấy nữa."))
        self.assertTrue(mg.needs_fix("Mình nói thật hai chỗ nhỏ còn lệch: hàng gai khủng long nằm ở vai phải."))
        self.assertIn("sửa hết", mg.fix_answer("video"))

    def test_chi_doc_cau_tra_loi_sau_tin_minh_gui(self):
        page = mock.Mock()
        page.locator.return_value.inner_text.return_value = (
            "Bạn: Hãy SỬA ẢNH ... làm lại nếu cần. Không cần hỏi lại: hãy tạo ngay. "
            "Muse: Xong rồi, ảnh đạt yêu cầu.")
        r = self.mg.reply_after(page, "Hãy SỬA ẢNH ... làm lại nếu cần. Không cần hỏi lại: hãy tạo ngay.")
        self.assertEqual(r, "Muse: Xong rồi, ảnh đạt yêu cầu.")
        self.assertFalse(self.mg.needs_fix(r))                                    # chữ 'sửa' trong prompt không tính

    def test_chi_lay_video_sau_tin_nhan_vua_gui(self):
        snap = ('- paragraph: "Làm video A. Không cần hỏi lại: hãy tạo ngay."\n'
                '- img "media-generation-cu-0-aaaa.mp4"\n'
                '- paragraph: "Làm video B. Không cần hỏi lại: hãy tạo ngay."\n'
                '- img "tiktok_mau.mp4"\n'
                '- paragraph: Video đã xong\n'
                '- img "media-generation-moi-0-bbbb.mp4"\n')
        self.assertEqual(self.mg.videos_after(snap, "Làm video B. Không cần hỏi lại: hãy tạo ngay."),
                         ["media-generation-moi-0-bbbb.mp4"])          # bỏ video cũ phía trên và video mẫu mình gửi
        self.assertEqual(self.mg.videos_after(snap, "tin nhắn không có trong chat"), [])

    def test_provider_bao_ro_khi_muse_tu_choi(self):
        from core.errors import UserError
        from providers.muse import MuseProvider
        with tempfile.TemporaryDirectory() as t:
            log = "Kết quả lưu ở " + str(Path(t) / "khong_co") + "\nMUSE_CAN_NGUOI_DUNG: tu_choi | tôi không thể làm\n"
            r = mock.Mock(stdout=log, stderr="", returncode=0)
            with mock.patch("providers.muse.subprocess.run", return_value=r), \
                    self.assertRaises(UserError) as cm:
                MuseProvider()._run(["x"], Path(t) / "clips")
            self.assertIn("từ chối", str(cm.exception))
            self.assertIn("tôi không thể làm", str(cm.exception))


class TestMotVideo(unittest.TestCase):
    def test_ten_video_muse(self):
        import re
        rx = re.compile(r'Mở video[^"\n]*?([\w.\-]+\.mp4)')
        line = '- button "Mở video có hoạt ảnh media-generation-video-moi-clip-1-0-7s-0-9335.mp4"'
        self.assertEqual(rx.findall(line), ["media-generation-video-moi-clip-1-0-7s-0-9335.mp4"])

    def test_prompt_hanh_dong_1_video_rut_gon(self):
        from models.sample import create_sample
        from video.learn import build_motion_prompt
        with tempfile.TemporaryDirectory() as t:
            m = create_sample(Path(t))
            rows = [[1, 1, 0, 7, "toàn thân", "đứng yên", "bước vào khung hình", "", "", ""],
                    [2, 1, 7, 15, "toàn thân", "đứng yên", "xoay người chỉ vào sản phẩm", "", "", ""]]
            p, _ = build_motion_prompt(rows, "hồn nhiên", m, "mau.mp4")
            self.assertNotIn("CHIA CLIP", p)
            self.assertIn("1 video", p)
            self.assertIn("- 0-4,5 giây", p)          # 15s co lại còn 10s
            self.assertIn("4,5-10 giây", p)

    @unittest.skipUnless(__import__("core.config", fromlist=["x"]).ffmpeg_path(), "chưa có ffmpeg")
    def test_mot_video_muse_giu_nguyen(self):
        import subprocess
        from core import workflow as wf
        from core.config import ffmpeg_path
        with tempfile.TemporaryDirectory() as t:
            v = Path(t) / "muse_clip_01.mp4"
            subprocess.run([ffmpeg_path(), "-v", "error", "-f", "lavfi", "-i", "testsrc=size=720x1280:rate=24",
                            "-t", "10", str(v)], check=True)
            self.assertEqual(wf.full_sequence([v]), v)
            self.assertIsNone(wf.full_sequence([v, v]))    # nhiều clip ngắn thì vẫn chấm điểm và ghép


class TestMauPromptChung(unittest.TestCase):
    def test_mau_that_khong_bi_loc_tre_em(self):
        from core.config import models_dir
        from models.safety import clean_child_prompt
        tdir = models_dir() / "model_betrai_01" / "templates"
        if not tdir.exists():
            self.skipTest("không có Drive")
        for f in ("hinh_anh_chan_that.txt", "khung_goc/dong_tac/version_2/street_oversize_ngau.txt"):
            _, removed = clean_child_prompt((tdir / f).read_text(encoding="utf-8"))
            self.assertEqual(removed, [], f)


if __name__ == "__main__":
    unittest.main()

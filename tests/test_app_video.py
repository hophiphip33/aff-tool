"""Test đăng video lên App Video AI (giả lập app_upload.py, không đụng tới app thật)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import app_video as av  # noqa: E402
from core import auto  # noqa: E402
from core.errors import UserError  # noqa: E402

URL = "http://app.gia"


class TestAppVideo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.v = Path(self.tmp.name) / "123456789012_1000_ao_10s.mp4"
        self.v.write_bytes(b"0123456789")

    def tearDown(self):
        self.tmp.cleanup()

    def _up(self, out: str, name: str = ""):
        with mock.patch.object(av, "_run", return_value=out) as run:
            return av.upload(self.v, name, URL), run.call_args[0][0]

    def test_ket_qua_va_ten(self):
        kq, args = self._up("dòng khác\nKET_QUA: moi\n", "ÁO NỈ  NAM")
        self.assertEqual(kq, "moi")
        self.assertEqual(args[:4], [URL, str(self.v), "--name", "Áo nỉ nam"])     # tên viết hoa hết thì hạ xuống
        self.assertEqual(self._up("KET_QUA: da_co")[0], "da_co")

    def test_ten_dai_khong_cat_giua_chu(self):
        dai = "Áo khoác gió Bomber QUỶ NAM NỮ HOA HỒNG 2 lớp chất liệu gió cao cấp 4 MÀU cản gi"
        ngan = av.clean_name(dai)
        self.assertLessEqual(len(ngan), av.MAX_NAME)
        self.assertTrue(dai.startswith(ngan + " "))

    def test_loi_thi_bao_ly_do(self):
        with self.assertRaisesRegex(UserError, "^Kho đầy$"):
            self._up("KET_QUA: loi Kho đầy")
        with self.assertRaisesRegex(UserError, "No module named 'playwright'"):    # chưa cài Playwright
            self._up("Traceback\nModuleNotFoundError: No module named 'playwright'\n")

    def test_loi_dang_khong_hong_video(self):
        job = {"id": "j", "san_pham": {"product_name": "Áo"}}
        with mock.patch.object(auto, "load_config", lambda: {"APP_VIDEO_URL": URL}), \
                mock.patch.object(av, "upload", side_effect=UserError("mất mạng")):
            self.assertIn("mất mạng", auto.post_to_app(job, self.v))

    def test_khong_dang_du_lieu_gia_hoac_chua_cai(self):
        with mock.patch.object(av, "upload") as up:
            with mock.patch.object(auto, "load_config", lambda: {}):
                self.assertEqual(auto.post_to_app({"san_pham": {}}, self.v), "")
            with mock.patch.object(auto, "load_config", lambda: {"APP_VIDEO_URL": URL}):
                self.assertEqual(auto.post_to_app({"du_lieu_gia": True, "san_pham": {}}, self.v), "")
            up.assert_not_called()


if __name__ == "__main__":
    unittest.main()

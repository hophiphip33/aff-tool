import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

import cho_chon as cc
from core import chon_app as ca
from core.errors import UserError

V = {"ma": "1738000000000000001", "model": "m1", "trangThai": "chon", "duLieu": {"product_name": "Áo khoác nam"}}


class ChonApp(unittest.TestCase):
    def test_anh_thanh_jpg_nho(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.png"
            Image.effect_noise((3000, 3000), 90).convert("RGBA").save(p)
            raw = base64.b64decode(ca.jpg(p, 900))
            self.assertTrue(raw.startswith(b"\xff\xd8") and len(raw) <= ca.MAX_JPG)
            self.assertEqual(ca.jpg(Path(d) / "khong_co.jpg", 900), "")

    def test_dang_bo_mon_da_lam_va_chia_lo(self):
        rows = [{"product_id": str(10**18 + i), "product_name": f"Áo {i}"} for i in range(25)]
        with mock.patch.object(ca, "call") as call:
            self.assertEqual(ca.post_products("m1", rows, {str(10**18)}), 24)
        lots = [c.args[1]["sanPham"] for c in call.call_args_list]
        self.assertEqual([len(x) for x in lots], [4, 10, 10])
        self.assertEqual(lots[-1][0]["ten"], "Áo 1")      # điểm cao nhất gửi sau cùng → nằm trên cùng
        json.dumps(lots)

    def test_thieu_khoa_thi_tat(self):
        with mock.patch.object(ca, "_key", lambda: ""):
            self.assertFalse(ca.enabled())
            self.assertRaises(UserError, ca.call, "cho")

    def go(self, results, post="📱 Đã đăng lên app", co_video=False):
        job = {"id": "j", "san_pham": {}, "dau_ra": {}}
        it = iter(results)
        with mock.patch.multiple(cc, prepare=lambda v: "j", finished_before=lambda v: None, load_job=lambda n: job, save_job=lambda j: None,
                                 server_ready=lambda: True, video_of=lambda j: Path("v.mp4"), log_exception=mock.Mock()), \
                mock.patch.object(cc.cl, "one", lambda *a: next(it)), mock.patch.object(cc.cl, "say"), \
                mock.patch.object(cc.cl, "restart_server", lambda: True), mock.patch.object(cc.cl, "wait_net", lambda: None), \
                mock.patch.object(cc.auto, "post_to_app", return_value=post) as up, \
                mock.patch.object(ca, "has_video", return_value=co_video), \
                mock.patch.object(ca, "report") as rep:
            return cc.make(V), rep.call_args.args, up.called

    def test_xong_thi_dang_va_bao(self):
        self.assertEqual(self.go(["ok"]), ("xong", (V["ma"], "xong", ""), True))
        self.assertEqual(self.go(["loi", "ok"])[0], "xong")

    def test_da_co_video_thi_khong_lam_lai(self):
        self.assertEqual(self.go([], co_video=True), ("xong", (V["ma"], "xong"), False))

    def test_het_luot_thi_tra_lai_hang_cho_va_dung(self):
        kq, rep, up = self.go(["dung"])
        self.assertEqual((kq, rep[1], up), ("dung", "chon", False))

    def test_loi_thi_bao_loi_khong_dang(self):
        for r in (["hut"], ["bo"], ["loi"] * 3):
            kq, rep, up = self.go(r)
            self.assertEqual((kq, rep[1], up), ("loi", "loi", False))

    def test_gui_link_thi_tu_hoi_ten_anh_va_model(self):
        m = mock.Mock(id="m1", is_child=True, data={})
        kc = mock.Mock(**{"product_detail.return_value": {"product_name": "Áo khoác gió nam", "unit_price": "9", "master_image_url": None}})
        v = V | {"model": "", "duLieu": {}}
        with mock.patch.multiple(cc, list_models=lambda d: ([m], []), list_jobs=lambda: [], load_job=lambda n: {"anh_san_pham": ["0.jpg"]},
                                 save_job=lambda j: None, video_of=lambda j: None), \
                mock.patch("kalodata.search.client", return_value=kc), \
                mock.patch("kalodata.search.product_image_urls", return_value=["u1", "u2"]) as img, \
                mock.patch.object(cc, "create_job", return_value=(Path("j"), 2)) as cj, mock.patch.object(ca, "jpg", return_value="x"), \
                mock.patch.object(ca, "call") as call:
            self.assertEqual(cc.prepare(cc.with_model(v)), "j")
            self.assertEqual(cj.call_args.args[2], ["u1", "u2"])
            self.assertEqual(cj.call_args.args[1]["product_id"], V["ma"])
            self.assertEqual(img.call_count, 1)
            path, body = call.call_args.args
            self.assertEqual((path, body["sanPham"]["ten"]), ("thong-tin/" + V["ma"], "Áo khoác gió nam"))
            json.dumps(body)
            kc.product_detail.return_value = {}
            self.assertRaises(UserError, cc.prepare, cc.with_model(v))
            kc.product_detail.return_value = {"product_name": "Quần bơi"}      # vẫn qua bộ lọc của model
            self.assertRaises(UserError, cc.prepare, cc.with_model(v))

    def test_lam_lai_thi_bo_anh_treo_cu(self):
        m = mock.Mock(id="m1", is_child=False, data={})
        for doing, keep in ((False, False), (True, True)):   # đang làm dở (hết lượt) thì giữ ảnh treo
            job = {"anh_san_pham": ["a.jpg"], "anh_treo_san": "t.png", **({"cho_lam": True} if doing else {})}
            with mock.patch.multiple(cc, list_models=lambda d: ([m], []), list_jobs=lambda: [Path("20261230_m1_" + V["ma"])],
                                     load_job=lambda n: job, save_job=lambda j: None, video_of=lambda j: Path("v.mp4")):
                cc.prepare(V)
            self.assertEqual(("anh_treo_san" in job, job["cho_lam"]), (keep, True))


if __name__ == "__main__":
    unittest.main()

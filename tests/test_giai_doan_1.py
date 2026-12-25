"""Test giai đoạn 1: bộ lọc trẻ em, đọc/kiểm tra model.json, chấm điểm win.

Chạy: .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from models.profile import create_model, list_models, load_model, slugify  # noqa: E402
from models.safety import clean_child_prompt, product_violation, prompt_violations  # noqa: E402
from models.sample import create_sample  # noqa: E402


class TestChildSafety(unittest.TestCase):
    def test_loai_do_boi_do_lot(self):
        for name in ["Bộ đồ bơi bé trai siêu xinh", "Quần lót cotton cho bé", "BIKINI kids",
                     "Áo ngực học sinh", "Set nội y", "kids swimwear set", "Boys Underwear 5 pack",
                     "Đồ ngủ hai dây", "váy XUYÊN THẤU"]:
            self.assertIsNotNone(product_violation(name, is_child=True), name)

    def test_khong_loai_nham(self):
        for name in ["Áo khoác kaki cho bé trai", "Áo thun brand EMBONS", "Quần jean bé trai",
                     "Bộ đồ bé trai đi học"]:
            self.assertIsNone(product_violation(name, is_child=True), name)

    def test_nguoi_lon_khong_ap_dung_danh_sach_tre_em(self):
        self.assertIsNone(product_violation("Bikini đi biển", is_child=False))

    def test_tu_khoa_loai_tru_cua_model(self):
        self.assertEqual(product_violation("Áo len cổ lọ", False, ["cổ lọ"]), "cổ lọ")

    def test_prompt_tre_em(self):
        self.assertTrue(prompt_violations("bé tạo dáng gợi cảm, đánh hông"))
        self.assertFalse(prompt_violations("bé đứng xoay người, cười, chỉ vào áo"))
        # không loại nhầm khi cụm cấm nằm bên trong từ khác ("ưỡn" trong "khuôn")
        self.assertFalse(prompt_violations("khuôn mặt đối xứng hoàn hảo, mắt to bất thường"))
        clean, removed = clean_child_prompt("Bé bước đi tự nhiên. Bé uốn éo trước máy. Cận cổ áo.")
        self.assertIn("bước đi", clean)
        self.assertNotIn("uốn éo", clean)
        self.assertEqual(len(removed), 1)


class TestModelProfile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_mau_be_trai_7t_dung_cau_truc(self):
        m = create_sample(self.dir)
        for sub in ("photos", "motion_refs", "backgrounds", "templates"):
            self.assertTrue((m.folder / sub).is_dir(), sub)
        self.assertTrue((m.folder / "gioi_thieu.md").exists())
        data = json.loads((m.folder / "model.json").read_text(encoding="utf-8"))
        self.assertEqual(data["id"], "be_trai_7t")
        r = load_model(m.folder).check()
        self.assertTrue(r.usable, r.errors)
        self.assertTrue(m.is_child)

    def test_thieu_anh_chinh_dien(self):
        m = create_model(self.dir, {"ten_hien_thi": "Bé Na", "mo_ta_ngoai_hinh": "bé gái 6 tuổi"})
        r = m.check()
        self.assertFalse(r.usable)
        self.assertTrue(any("ảnh" in e for e in r.errors))

    def test_tre_that_chua_dong_y_bi_khoa(self):
        m = create_sample(self.dir)
        m.data["nguon_anh"] = "tre_that"
        m.data["dong_y_phu_huynh"] = False
        self.assertIsNotNone(m.check().locked)
        m.data["dong_y_phu_huynh"] = True
        self.assertIsNone(m.check().locked)

    def test_duoi_18_khong_the_tat_tre_em(self):
        m = create_sample(self.dir)
        m.data["la_tre_em"] = False
        self.assertTrue(m.is_child)               # vẫn áp dụng quy tắc trẻ em
        self.assertFalse(m.check().usable)        # và báo lỗi hồ sơ

    def test_json_loi_duoc_bao(self):
        bad = self.dir / "loi"
        bad.mkdir()
        (bad / "model.json").write_text("{khong phai json", encoding="utf-8")
        models, problems = list_models(self.dir)
        self.assertEqual(models, [])
        self.assertTrue(problems)

    def test_slug(self):
        self.assertEqual(slugify("Bé Trai 7 tuổi"), "be_trai_7_tuoi")


class TestWinScore(unittest.TestCase):
    def test_cham_diem(self):
        from find_winners import score_products
        rows = [
            {"sales_volumn": 500, "revenue_growth_rate": 300, "commission_rate": 10,
             "video_revenue": 90, "revenue": 100, "launch_date": "2026-11-01"},
            {"sales_volumn": 30, "revenue_growth_rate": 5, "commission_rate": 2,
             "video_revenue": 10, "revenue": 100, "launch_date": "2024-01-01"},
            {"sales_volumn": 5, "revenue_growth_rate": 999, "commission_rate": 50,
             "video_revenue": 100, "revenue": 100, "launch_date": "2026-11-20"},  # bán quá ít: bị loại
        ]
        out = score_products(rows, min_sales=20)
        self.assertEqual(len(out), 2)
        self.assertGreater(out[0]["win_score"], out[1]["win_score"])
        self.assertEqual(out[0]["sales_volumn"], 500)


if __name__ == "__main__":
    unittest.main()

"""Test công thức "hoa hồng dự kiến trên 1.000 view", bộ lọc loại trừ và hệ số set (find_winners.py)."""

from __future__ import annotations

import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kalodata import winners as W  # noqa: E402

S = W.settings({})


def row(pid="1", name="Áo khoác bé trai", price=200000, comm=10, sales=100, growth=50, seller="s1"):
    return {"product_id": pid, "product_name": name, "unit_price": price, "commission_rate": comm,
            "sales_volumn": sales, "revenue_growth_rate": growth, "seller_id": seller, "seller_name": "Shop"}


GOOD_SHOP = {"shop_rating": 4.8, "review_count": 500}
GOOD_DETAIL = {"review_count": 100, "review_with_image_count": 20, "creator_count": 5}


class TestCongThuc(unittest.TestCase):
    def test_cong_thuc_hh_tren_1000_view(self):
        # 200.000đ × 10% × 0,5% × (1 − 10%) × 1000 = 90.000đ
        self.assertAlmostEqual(W.hh_per_1000(200000, 10, 0.005, 0.10), 90000)

    def test_ty_le_chuyen_doi_tu_video(self):
        vids = [{"views": 100000, "revenue": 200000 * 300},    # 300 đơn
                {"views": 50000, "revenue": 200000 * 100},     # 100 đơn
                {"views": 2000, "revenue": 200000 * 500}]      # < 5.000 view: bỏ (số ảo)
        cvr, n = W.conversion(vids, 200000, 5000, 10)
        self.assertEqual(n, 2)
        self.assertAlmostEqual(cvr, 400 / 150000)

    def test_uu_tien_sales_volumn_cua_video_neu_co(self):
        cvr, _ = W.conversion([{"views": 10000, "sales_volumn": 30, "revenue": 1}], 100000, 5000, 10)
        self.assertAlmostEqual(cvr, 0.003)

    def test_chi_lay_toi_da_n_video_ban_chay_nhat(self):
        vids = [{"views": 10000, "sales_volumn": i} for i in range(20)]
        _, n = W.conversion(vids, 1, 5000, 10)
        self.assertEqual(n, 10)

    def test_khong_co_video_du_view_thi_uoc_tinh_tho(self):
        r = W.evaluate(row(), [{"views": 100, "revenue": 1e9}], GOOD_DETAIL, GOOD_SHOP, {}, S)
        self.assertEqual(r["nguon_ty_le_chuyen_doi"], "uoc_tinh_tho")
        self.assertEqual(r["ty_le_chuyen_doi"], S["ty_le_chuyen_doi_mac_dinh"])

    def test_ty_le_hoan_tu_file_kenh(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "hoan.csv"
            f.write_text("product_id,ty_le_hoan\n1,0.25\n2,12%\n3,abc\n", encoding="utf-8")
            ref = W.load_refunds(f)
        self.assertEqual(ref, {"1": 0.25, "2": 0.12})
        r1 = W.evaluate(row("1"), [], GOOD_DETAIL, GOOD_SHOP, ref, S)
        r9 = W.evaluate(row("9"), [], GOOD_DETAIL, GOOD_SHOP, ref, S)
        self.assertEqual((r1["ty_le_hoan"], r1["nguon_ty_le_hoan"]), (0.25, "kenh"))
        self.assertEqual((r9["ty_le_hoan"], r9["nguon_ty_le_hoan"]), (0.10, "mac_dinh"))
        self.assertLess(r1["hh_tren_1000_view"], r9["hh_tren_1000_view"])


class TestHeSoSet(unittest.TestCase):
    def test_nhan_dien_set(self):
        for name in ["Set áo quần bé trai", "Bộ đồ thể thao", "COMBO 3 áo", "Áo anh em mặc đôi",
                     "Đồ gia đình in hình"]:
            self.assertTrue(W.is_set(name, S["tu_set"]), name)
        for name in ["Áo khoác bé trai", "Áo boxy", "Áo bo gấu", "Quần setup"]:
            self.assertFalse(W.is_set(name, S["tu_set"]), name)

    def test_set_nhan_he_so_va_xep_tren(self):
        a = W.evaluate(row("1", "Áo thun bé trai"), [], GOOD_DETAIL, GOOD_SHOP, {}, S)
        b = W.evaluate(row("2", "Set áo thun bé trai"), [], GOOD_DETAIL, GOOD_SHOP, {}, S)
        self.assertEqual(a["hh_tren_1000_view"], b["hh_tren_1000_view"])     # số tiền giữ nguyên
        self.assertAlmostEqual(b["diem_xep_hang"], a["diem_xep_hang"] * 1.15, delta=1)
        self.assertEqual([r["product_id"] for r in W.rank([a, b])], ["2", "1"])


class TestLoaiTru(unittest.TestCase):
    def test_an_toan_tre_em_luon_loai(self):
        rows = [row("1", "Đồ bơi bé trai siêu nhân"), row("2", "Combo quần lót bé trai"),
                row("3", "Váy ngủ hở vai bé gái"), row("4", "Kids swimwear set"), row("5", "Áo khoác bé trai")]
        kept, bad = W.step1(rows, S, is_child=True)
        self.assertEqual([r["product_id"] for r in kept], ["5"])
        self.assertTrue(all("an toàn trẻ em" in b["ly_do_loai"] for b in bad))
        kept_adult, _ = W.step1(rows, S, is_child=False)
        self.assertEqual(len(kept_adult), 5)

    def test_loc_tai_may_va_xep_so_bo(self):
        rows = [row("1", price=100000, comm=10, sales=100),     # 1.000.000
                row("2", price=200000, comm=10, sales=100),     # 2.000.000
                row("3", sales=5), row("4", price=900000), row("5", comm=3)]
        kept, bad = W.step1(rows, S, is_child=True, min_sales=20, price=(50000, 500000), min_commission=5)
        self.assertEqual([r["product_id"] for r in kept], ["2", "1"])
        self.assertEqual({b["product_id"] for b in bad}, {"3", "4", "5"})

    def test_loai_theo_danh_gia(self):
        cases = [({"shop_rating": 4.0, "review_count": 500}, GOOD_DETAIL, "điểm shop"),
                 ({"shop_rating": 96, "review_count": 500}, GOOD_DETAIL, None),      # thang 100 → 4,8
                 ({"shop_rating": 4.9, "review_count": 10}, GOOD_DETAIL, "số đánh giá shop"),
                 (GOOD_SHOP, GOOD_DETAIL | {"review_count": 3}, "số đánh giá sản phẩm"),
                 (GOOD_SHOP, GOOD_DETAIL | {"product_review_count": 0}, None),   # 0 = Kalodata chưa thu thập
                 (GOOD_SHOP, GOOD_DETAIL | {"product_review_count": 4}, "số đánh giá sản phẩm"),
                 (GOOD_SHOP, GOOD_DETAIL | {"review_with_image_count": 1}, "có ảnh")]
        for shop, detail, expect in cases:
            r = W.evaluate(row(), [], detail, shop, {}, S)
            if expect:
                self.assertIn(expect, r["ly_do_loai"])
            else:
                self.assertEqual(r["ly_do_loai"], "")

    def test_thieu_truong_thi_khong_loai_ma_ghi_chu(self):
        r = W.evaluate(row(), [], {}, {}, {}, S)
        self.assertEqual(r["ly_do_loai"], "")
        self.assertIn("không có điểm shop", r["ghi_chu"])

    def test_truong_long_nhau_van_tim_thay(self):
        self.assertEqual(W.find_field({"extra": {"stat": {"creator_count": "12"}}}, W.F_CREATORS),
                         ("creator_count", 12.0))

    def test_dang_len(self):
        hot = W.evaluate(row(growth=500), [], GOOD_DETAIL, GOOD_SHOP, {}, S)
        crowded = W.evaluate(row(growth=500), [], GOOD_DETAIL | {"creator_count": 80}, GOOD_SHOP, {}, S)
        slow = W.evaluate(row(growth=20), [], GOOD_DETAIL, GOOD_SHOP, {}, S)
        self.assertEqual((hot["dang_len"], crowded["dang_len"], slow["dang_len"]), ("có", "không", "không"))


class TestChayMock(unittest.TestCase):
    def test_find_winners_mock(self):
        with tempfile.TemporaryDirectory() as t:
            r = subprocess.run([sys.executable, str(ROOT / "find_winners.py"), "--mock", "--out", t],
                               capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(Path(t) / "winners.csv", encoding="utf-8-sig") as fh:
                win = list(csv.DictReader(fh))
            with open(Path(t) / "loai_bo.csv", encoding="utf-8-sig") as fh:
                loai = list(csv.DictReader(fh))
        self.assertTrue(set(W.CSV_COLS) <= set(win[0]))
        ok = [w for w in win if w["hang"]]
        diem = [float(w["diem_xep_hang"]) for w in ok]
        self.assertEqual(diem, sorted(diem, reverse=True))
        names = " ".join(x["ten"] for x in win)
        self.assertNotIn("đồ bơi", names.lower())
        self.assertTrue(any("an toàn trẻ em" in x["ly_do_loai"] for x in loai))
        self.assertTrue(any("điểm shop" in x["ly_do_loai"] for x in loai))


if __name__ == "__main__":
    unittest.main()

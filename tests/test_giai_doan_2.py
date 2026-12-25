"""Test giai đoạn 2: điểm phù hợp, bộ lọc trẻ em khi tìm, lọc giá/hoa hồng, cache, tạo job (dữ liệu giả)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import jobs as cj  # noqa: E402
from kalodata import search as ks  # noqa: E402
from kalodata.fit import fit_score, parse_age_ranges, parse_kg_ranges  # noqa: E402
from models.safety import normalize  # noqa: E402
from models.sample import create_sample  # noqa: E402

BOY = {"gioi_tinh": "nam", "do_tuoi": [5, 11], "tim_san_pham": {"tu_khoa": ["áo khoác bé trai"]}}
GIRL = {"gioi_tinh": "nu", "do_tuoi": [5, 11], "tim_san_pham": {}}


class TestFit(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_age_ranges(normalize("cho bé 4-12 tuổi")), [(4.0, 12.0)])
        self.assertEqual(parse_kg_ranges(normalize("size 15-35kg")), [(15.0, 35.0)])
        lo, hi = parse_age_ranges(normalize("6M - 5 TUỔI áo phao"))[0]
        self.assertAlmostEqual(lo, 0.5); self.assertEqual(hi, 5.0)

    def test_dung_be_trai_cao_hon_be_gai(self):
        boy, _ = fit_score("Áo khoác kaki cho bé trai 4-12 tuổi", BOY, True)
        girl, _ = fit_score("Váy công chúa bé gái 4-10 tuổi", BOY, True)
        self.assertGreater(boy, 80)
        self.assertLess(girl, 50)

    def test_sai_lua_tuoi_bi_tru(self):
        ok, _ = fit_score("Bộ đồ bé trai 5-10 tuổi", BOY, True)
        small, why = fit_score("Bộ quần áo bé trai 1-3 tuổi", BOY, True)
        self.assertGreater(ok, small)
        self.assertTrue(any("sai lứa tuổi" in w for w in why))

    def test_do_nguoi_lon_bi_tru_voi_model_tre_em(self):
        s, why = fit_score("Áo khoác bomber nam nữ unisex người lớn", BOY, True)
        self.assertLess(s, 30)

    def test_mau_be_khong_phai_tre_em(self):
        _, why = fit_score("Quần short màu be nam", {"gioi_tinh": "nam", "do_tuoi": [20, 30]}, False)
        self.assertFalse(any("trẻ em" in w for w in why))

    def test_model_nu(self):
        a, _ = fit_score("Váy công chúa bé gái 4-10 tuổi", GIRL, True)
        b, _ = fit_score("Áo khoác cho bé trai 5-10 tuổi", GIRL, True)
        self.assertGreater(a, b)


class TestSearchMock(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.model = create_sample(t / "models")
        self.patches = [mock.patch.object(ks, "CACHE_DIR", t / "cache"),
                        mock.patch.object(cj, "jobs_dir", lambda: t / "jobs")]
        for p in self.patches:
            p.start()
        self.t = t

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_loai_do_boi_do_lot_va_cham_diem(self):
        res = ks.search(self.model, ks.SearchParams(category_ids=["802952"], min_sales=20, mock=True))
        names = " | ".join(r["product_name"] for r in res["rows"])
        self.assertNotIn("đồ bơi", names.lower())
        self.assertNotIn("quần lót", names.lower())
        self.assertTrue(any("quy tắc trẻ em" in why for _, why in res["excluded"]))
        top = res["rows"][0]["product_name"].lower()
        self.assertIn("bé trai", top)                       # đứng đầu phải là đồ bé trai
        scores = [r["tong_diem"] for r in res["rows"]]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_loc_gia_va_hoa_hong(self):
        res = ks.search(self.model, ks.SearchParams(category_ids=["x"], price="80000-200000",
                                                    commission=">=10", min_sales=0, mock=True))
        for r in res["rows"]:
            self.assertTrue(80000 <= float(r["unit_price"]) <= 200000)
            self.assertGreaterEqual(float(r["commission_rate"]), 10)

    def test_cache_va_uoc_tinh(self):
        p = ks.SearchParams(keywords=["áo khoác", "áo nỉ"], mock=False)
        self.assertEqual(ks.plan(p)["calls"], 2)            # mỗi từ khóa 1 lần gọi
        p2 = ks.SearchParams(keywords=["a"], category_ids=["1"], mock=False)
        self.assertEqual(ks.plan(p2)["calls"], 1)           # có danh mục: 1 lần
        pm = ks.SearchParams(category_ids=["1"], mock=True)
        ks.search(self.model, pm)
        self.assertEqual(ks.plan(pm)["cached"], 1)          # lần sau dùng cache

    def test_tao_job(self):
        res = ks.search(self.model, ks.SearchParams(category_ids=["1"], mock=True))
        prod = res["rows"][0]
        d, n = cj.create_job(self.model, prod, ks.product_image_urls(prod, True), mock=True)
        job = json.loads((d / "job.json").read_text(encoding="utf-8"))
        self.assertEqual(n, 1)
        self.assertEqual(job["model_id"], "be_trai_7t")
        self.assertIn("ghi_chu_tre_em", job)
        self.assertEqual(set(job["buoc"].values()), {"chua_lam"})


if __name__ == "__main__":
    unittest.main()

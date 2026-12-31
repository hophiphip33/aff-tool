import unittest

import tim_boy_pho as t


def sp(i, name, gia=200000, hh=10, ban=100):
    return {"product_id": str(i), "product_name": name, "unit_price": gia, "commission_rate": hh, "sales_volumn": ban}


class TimBoyPho(unittest.TestCase):
    def test_phan_loai(self):
        self.assertEqual(t.kind("Áo hoodie có mũ thêu rồng"), "quan_ao")
        self.assertEqual(t.kind("Áo thun trơn nam"), "")
        self.assertEqual(t.kind("Giày sneaker nam"), "giay")
        self.assertEqual(t.kind("Mũ bucket thêu chữ"), "mu")

    def test_gia_duoi_600k_va_loai_hang_cam(self):
        self.assertTrue(t.keep(sp(1, "Áo khoác thêu rồng", 599000)))
        self.assertFalse(t.keep(sp(1, "Áo khoác thêu rồng", 600000)))
        self.assertFalse(t.keep(sp(1, "Áo khoác bé trai in hình")))
        self.assertFalse(t.keep(sp(1, "Mũ Nike thêu")))
        self.assertFalse(t.keep(sp(1, "Giày nam", ban=3)))

    def test_chia_ty_le_va_bo_mon_da_co(self):
        rows = [sp(i, "Áo in hình") for i in range(50)] + [sp(100 + i, "Giày nam") for i in range(50)] + [sp(200 + i, "Mũ nam") for i in range(50)]
        got = t.choose(rows, {"0", "100"}, 20)
        self.assertEqual([len([p for p in got if t.kind(p["product_name"]) == k]) for k in ("quan_ao", "giay", "mu")], [12, 5, 3])
        self.assertFalse({"0", "100"} & {p["product_id"] for p in got})


if __name__ == "__main__":
    unittest.main()

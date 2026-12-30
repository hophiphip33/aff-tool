import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.auto import SIZE_ADULT, SIZE_CHILD, size_hint, with_size


class TestCoSanPham(unittest.TestCase):
    def test_doan_co(self):
        self.assertEqual(size_hint("Áo khoác gió 2 mặt hình in 3D sắc nét"), SIZE_ADULT)
        self.assertEqual(size_hint("Áo thun nam form rộng"), SIZE_ADULT)
        self.assertEqual(size_hint("Áo Khoác Varsity BABY BLUE Syntee"), SIZE_ADULT)
        self.assertEqual(size_hint("áo polo dài tay thu đông cho bé 18-45kg"), SIZE_CHILD)
        self.assertEqual(size_hint("Bộ Bé Trai Polo Kẻ Ngang"), SIZE_CHILD)
        self.assertEqual(size_hint("Set đồ 2-8 tuổi"), SIZE_CHILD)

    def test_khong_them_khi_da_noi_ro(self):
        sp = "áo khoác NGƯỜI LỚN màu đen"
        self.assertEqual(with_size(sp, "Áo khoác"), sp)
        self.assertTrue(with_size("áo polo vàng", "áo polo cho bé").endswith(SIZE_CHILD))


if __name__ == "__main__":
    unittest.main()

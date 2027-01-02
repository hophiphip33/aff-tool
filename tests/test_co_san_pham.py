import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.auto import SIZE_ADULT, SIZE_CHILD, size_hint, with_size


class TestBoBangSize(unittest.TestCase):
    def test_bang_chu_bi_bo_anh_san_pham_giu(self):
        import cv2, numpy as np, tempfile
        from core.auto import is_chart
        bang, ao = np.full((600, 600, 3), 255, np.uint8), np.full((600, 600, 3), 255, np.uint8)
        for y in range(60, 560, 60):
            cv2.putText(bang, "SIZE M 62 55 58", (40, y), 0, 1, (0, 0, 0), 2)
        ao[120:500, 180:420] = (40, 40, 40)
        with tempfile.TemporaryDirectory() as d:
            for name, img, kq in (("bang.jpg", bang, True), ("ao.jpg", ao, False)):
                cv2.imencode(".jpg", img)[1].tofile(f"{d}/{name}")
                self.assertEqual(is_chart(Path(d) / name), kq)


    def test_bang_co_dong_tieu_de_den(self):
        import cv2, numpy as np, tempfile
        from core.auto import is_chart
        bang = np.full((800, 800, 3), 255, np.uint8)
        bang[300:380, 20:780] = 0
        cv2.putText(bang, "SIZE WEIGHT HEIGHT", (60, 355), 0, 1.4, (255, 255, 255), 3)
        for k, y in enumerate((440, 520, 600)):
            bang[y + 25:y + 29, 20:780] = 0
            cv2.putText(bang, "M 43kg-55kg 160-170cm", (40, y), 0, 1.2, (0, 0, 0), 2)
        with tempfile.TemporaryDirectory() as d:
            cv2.imencode(".jpg", bang)[1].tofile(f"{d}/bang.jpg")
            self.assertTrue(is_chart(Path(d) / "bang.jpg"))

    def test_bang_ke_o_manh(self):
        import cv2, numpy as np, tempfile
        from core.auto import is_chart
        bang = np.full((600, 600, 3), 255, np.uint8)
        for v in (100, 220, 340, 460):
            bang[v:v + 6, 20:580] = 150
        for v in (20, 200, 380, 574):
            bang[100:466, v:v + 6] = 150
        cv2.putText(bang, "M 40-53", (40, 180), 0, 1, (150, 150, 150), 2)
        with tempfile.TemporaryDirectory() as d:
            cv2.imencode(".jpg", bang)[1].tofile(f"{d}/bang.jpg")
            self.assertTrue(is_chart(Path(d) / "bang.jpg"))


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

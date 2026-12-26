"""21/12: kiểu treo chọn CŨ/MỚI theo tỷ lệ 7/3 (bối cảnh tủ gỗ + động tác tay)."""
import random
import tempfile
import unittest
from pathlib import Path

from core import auto
from core import frames as fr


class TestBienTheTreo(unittest.TestCase):
    def test_scene_ratio(self):
        scenes = [Path("tu_go_01.jpg"), Path("tu_go_02.jpg"), Path("tu_go_03.jpg")]
        rng = random.Random(1)
        picks = [auto.pick_scene(scenes, rng).stem for _ in range(2000)]
        old = picks.count("tu_go_01") / len(picks)
        self.assertAlmostEqual(old, 0.7, delta=0.04)
        self.assertIn("tu_go_02", picks)
        self.assertIn("tu_go_03", picks)

    def test_scene_only_main_or_only_new(self):
        self.assertEqual(auto.pick_scene([Path("tu_go_01.jpg")]).stem, "tu_go_01")
        self.assertEqual(auto.pick_scene([Path("khac.jpg")]).stem, "khac")

    def test_scene_fits_product(self):
        with tempfile.TemporaryDirectory() as d:
            m = Path(d)
            (m / "khung_treo").mkdir()
            (m / "khung_treo" / "hop_loai.json").write_text('{"ke": ["giay", "mu"], "gach": ["quan"]}', encoding="utf-8")
            sc = [Path("tu_go_01.jpg"), Path("ke.jpg"), Path("gach.jpg")]
            f = lambda ten, chon="": [x.stem for x in auto.scenes_for(m, sc, ten, chon)]  # noqa: E731
            self.assertEqual(f("Giày sneaker nam"), ["ke"])
            self.assertEqual(f("Quần jean nam"), ["tu_go_01", "gach"])
            self.assertEqual(f("Áo khoác nam"), ["tu_go_01"])
            self.assertEqual(f("Áo khoác nam", "gach"), ["gach"])
            with self.assertRaises(Exception):
                f("Áo", "khong_co")

    def test_close_scene(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "a.jpg"
            im = Image.new("RGB", (90, 160), "white")
            im.paste("black", (0, 0, 90, 10))              # "thanh treo" ở mép trên
            im.save(src)
            top = Image.open(fr.close_scene(src, Path(d) / "k", "ao_khoac"))
            self.assertEqual(top.size, (90, 160))
            self.assertLess(sum(top.getpixel((45, 3))), 200)       # đồ treo: còn thanh treo
            low = Image.open(fr.close_scene(src, Path(d) / "k", "giay"))
            self.assertGreater(sum(low.getpixel((45, 3))), 600)    # món nhỏ: giữ phần dưới

    def test_hand_variant_ratio_and_fill(self):
        with tempfile.TemporaryDirectory() as d:
            m = Path(d)
            k = m / "templates" / "khung_goc"
            (k / fr.HAND_VARIANT_DIR).mkdir(parents=True)
            (k / "7_tay_cham.txt").write_text(
                "# ghi chú\nĐẦU\n=== DIỄN BIẾN (cũ) ===\n- cũ 1\n\n=== MÁY QUAY ===\nmáy\n", encoding="utf-8")
            v = k / fr.HAND_VARIANT_DIR / "1_moi.txt"
            v.write_text("# x\n=== DIỄN BIẾN (mới) ===\n- mới 1\n", encoding="utf-8")
            rng = random.Random(2)
            picks = [auto.pick_hand_variant(m, rng) for _ in range(2000)]
            self.assertAlmostEqual(picks.count(None) / len(picks), 0.7, delta=0.04)
            text = fr.read_variant(v)
            self.assertNotIn("# x", text)
            # thay đúng mục DIỄN BIẾN, giữ phần đầu và MÁY QUAY
            import re
            src = "\n".join(l for l in (k / "7_tay_cham.txt").read_text(encoding="utf-8").splitlines()
                            if not l.startswith("#"))
            out = re.sub(r"=== DIỄN BIẾN.*?(?==== MÁY QUAY)", lambda _: text + "\n\n", src, flags=re.S)
            self.assertIn("ĐẦU", out)
            self.assertIn("mới 1", out)
            self.assertNotIn("cũ 1", out)
            self.assertIn("=== MÁY QUAY", out)


if __name__ == "__main__":
    unittest.main()

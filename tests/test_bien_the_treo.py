"""Kiểu treo: bối cảnh đổi mỗi video (28/12), động tác tay cũ/mới theo tỷ lệ 7/3 (21/12)."""
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import auto
from core import frames as fr


class TestBienTheTreo(unittest.TestCase):
    def test_scene_never_repeats_until_all_used(self):
        with tempfile.TemporaryDirectory() as d:
            m = Path(d)
            (m / "khung_treo").mkdir()
            scenes = [Path(f"canh_{i}.jpg") for i in range(5)]
            picks, clock = [], iter(range(1, 100))
            with mock.patch.object(auto.time, "time", lambda: next(clock)):
                for _ in range(15):
                    s = auto.pick_scene(scenes, auto.used_scenes(m))
                    auto.mark_scene(m, s)
                    picks.append(s.stem)
            for k in (0, 5, 10):
                self.assertEqual(len(set(picks[k:k + 5])), 5)      # hết 5 cái mới quay lại
            self.assertTrue(all(a != b for a, b in zip(picks, picks[1:])))

    def test_scene_log_missing_or_broken(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(auto.used_scenes(Path(d)), {})
            (Path(d) / "khung_treo").mkdir()
            (Path(d) / "khung_treo" / auto.SCENE_LOG).write_text("hỏng", encoding="utf-8")
            self.assertEqual(auto.used_scenes(Path(d)), {})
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

    def test_nen_khong_trung_mau_san_pham(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            sc = []
            for n, c in (("toi", (18, 14, 12)), ("be", (205, 188, 165)), ("go", (150, 95, 55))):
                sc.append(Path(d) / f"{n}.jpg")
                Image.new("RGB", (90, 160), c).save(sc[-1])
            f = lambda mau, s=sc: [x.stem for x in auto.contrast_scenes(s, mau)]  # noqa: E731
            self.assertEqual(f("đen, dây hồng"), ["be", "go"])
            self.assertEqual(f("be cát phối nâu đen"), ["toi", "go"])
            self.assertEqual(f("trắng kem"), ["toi", "go"])
            self.assertEqual(f(""), ["toi", "be", "go"])              # không rõ màu: giữ nguyên
            self.assertEqual(f("màu lạ"), ["toi", "be", "go"])
            self.assertEqual(f("đen", sc[:1]), ["toi"])               # chỉ có 1 bối cảnh / chỉ định sẵn
        self.assertEqual(auto.color_lab("xanh rêu"), auto.COLOR_LAB["xanh rêu"])
        self.assertEqual(auto.color_lab("thân đen, tay cam đất"), auto.COLOR_LAB["đen"])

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

    def test_so_le_hai_kieu(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(auto, "save_job"):
            m = Path(d)
            (m / "khung_treo").mkdir()
            jobs = [{} for _ in range(4)]
            self.assertEqual([auto.pick_held(m, j, "ao") for j in jobs], [True, False, True, False])
            self.assertTrue(auto.pick_held(m, jobs[0], "ao"))               # làm lại: giữ kiểu, không đổi lượt
            self.assertFalse(auto.pick_held(m, {}, "giay"))                 # món nhỏ không chiếm lượt
            self.assertTrue(auto.pick_held(m, {}, "quan"))

    def test_quan_ao_cam_moc_mon_nho_dat_ke(self):
        with mock.patch.object(fr, "dress", side_effect=lambda *a, **k: (a[2], k["template"])), \
                mock.patch.object(fr, "close_scene", return_value="gan"):
            self.assertEqual(fr.hang(Path("j"), "m", "canh", "ao", True), ("canh", "treo_tay"))
            self.assertEqual(fr.hang(Path("j"), "m", "canh", "ao", False), ("gan", "treo"))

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

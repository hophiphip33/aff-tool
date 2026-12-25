import unittest

from video.catghep import Frame, plan_cuts, plan_shots, plan_stills, shuffle_shots


def fake(seq: str, step=0.1):
    """d = đối diện, n = đi ngang, l = quay lưng, c = đối diện cười."""
    out = []
    for i, ch in enumerate(seq):
        kind = {"d": "doi_dien", "n": "ngang", "l": "lung", "c": "doi_dien"}[ch]
        smile = 0.0 if ch == "l" else (1.2 if ch == "c" else 0.85)
        out.append(Frame(round(i * step, 2), kind, smile, 100.0))
    return out


class TestCatGhep(unittest.TestCase):
    def setUp(self):
        # 0-1.5 đối diện, 1.5-3 đi ngang, 3-4.5 quay lưng, 4.5-6 cười, 6-10 đối diện
        self.fr = fake("d" * 15 + "n" * 15 + "l" * 15 + "c" * 15 + "d" * 40)

    def test_4_canh_khac_kieu_khong_chong(self):
        shots = plan_shots(self.fr, 7.5)
        self.assertEqual(len(shots), 4)
        self.assertEqual({k for _, _, k in shots}, {"doi_dien", "ngang", "lung", "cuoi"})
        for (a1, b1, _), (a2, b2, _) in zip(shots, shots[1:]):
            self.assertLessEqual(b1, a2)
        self.assertTrue(all(b <= 7.5 for _, b, _ in shots))

    def test_anh_tinh_cach_nhau_va_khong_lay_cuoi(self):
        st = plan_stills(self.fr, 7)
        self.assertGreaterEqual(len(st), 4)
        ts = [t for t, _ in st]
        self.assertEqual(ts, sorted(ts))
        self.assertTrue(all(b - a >= 0.99 for a, b in zip(ts, ts[1:])))
        self.assertTrue(all(t <= 9.9 - 0.7 + 1e-6 for t in ts))

    def test_thieu_kieu_van_du_4_canh(self):
        shots = plan_shots(fake("d" * 100), 7.5)
        self.assertEqual(len(shots), 4)

    def test_kieu_moi_3_4_canh_moi_canh_1_5s(self):
        fr = self.fr
        for i, f in enumerate(fr):          # 2-4s máy lia theo (viền đổi nhiều)
            f.edge = 9.0 if 20 <= i < 40 else 1.0
            f.center = 2.0
        cuts = plan_cuts(fr, 10.0)
        self.assertTrue(3 <= len(cuts) <= 4)
        self.assertTrue(all(b - a >= 1.5 - 1e-6 for a, b, _ in cuts))
        total = sum(b - a for a, b, _ in cuts)
        self.assertTrue(6.5 <= total <= 8.0)
        for (a1, b1, _), (a2, b2, _) in zip(cuts, cuts[1:]):
            self.assertTrue(0.99 <= a2 - b1 <= 1.51)        # cách nhau ~1s
        real = [k for _, _, k in cuts if k != "them"]
        self.assertEqual(len(real), len(set(real)))       # không trùng kiểu
        self.assertIn("lung", real)
        self.assertIn("doi_dien", real)


class TestDaoThuTu(unittest.TestCase):
    def test_dao_thu_tu_khac_goc_va_on_dinh(self):
        shots = [(0.0, 1.7, "doi_dien"), (2.7, 4.4, "lung"), (5.4, 7.1, "xoay"), (8.1, 9.8, "di_chuyen")]
        for seed in ("a.mp4", "b.mp4", "c.mp4"):
            s = shuffle_shots(shots, seed)
            self.assertNotEqual(s, shots)
            self.assertEqual(sorted(s), shots)
            self.assertEqual(s, shuffle_shots(shots, seed))


if __name__ == "__main__":
    unittest.main()

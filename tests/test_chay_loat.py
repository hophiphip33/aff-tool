import unittest
from unittest import mock

import chay_loat as cl


class ChayLoat(unittest.TestCase):
    def go(self, ids, plan, restart_ok=True):
        """plan[mã] = danh sách (phút, kết quả); chạy với đồng hồ giả."""
        self.t, self.boots = 0.0, []

        def one(c, deadline):
            mins, kq = plan[c].pop(0)
            self.t += mins * 60
            return kq

        def restart():
            self.boots.append(self.t / 60)
            return restart_ok
        with mock.patch.object(cl, "say"):
            return cl.run(ids, one, restart, 0.0, lambda: self.t)

    def test_chay_deu_thi_khong_khoi_dong_lai(self):
        done, left = self.go(list("abc"), {c: [(12, "ok")] for c in "abc"})
        self.assertEqual((done, left, self.boots), (list("abc"), [], []))

    def test_30_phut_khong_ra_thi_khoi_dong_lai_va_lam_tiep(self):
        done, left = self.go(list("abc"), {"a": [(15, "loi"), (3, "ok")], "b": [(15, "loi"), (3, "ok")], "c": [(3, "ok")]})
        self.assertEqual((sorted(done), left, self.boots), (list("abc"), [], [30.0]))

    def test_het_luot_thi_dung_khong_khoi_dong_lai(self):
        done, left = self.go(list("ab"), {"a": [(40, "dung")], "b": []})
        self.assertEqual((done, left, self.boots), ([], list("ab"), []))

    def test_khoi_dong_lai_mai_khong_duoc_thi_dung(self):
        ids = list("abcdefgh")
        done, left = self.go(ids, {c: [(30, "loi")] * 3 for c in ids})
        self.assertEqual((done, sorted(left), len(self.boots)), ([], ids, cl.MAX_RESTARTS))

    def test_bi_tu_choi_thi_bo_qua(self):
        done, left = self.go(list("ab"), {"a": [(2, "bo")], "b": [(2, "ok")]})
        self.assertEqual((done, left), (["b"], ["a"]))

    def test_muse_chua_nhan_thi_gui_lai_ngay(self):
        done, left = self.go(list("ab"), {"a": [(2, "chua_gui")] * 4 + [(3, "ok")], "b": [(3, "ok")]})
        self.assertEqual((done, left, self.boots), (["a", "b"], [], [4.0, 8.0]))

    def test_tai_hut_thi_bo_qua_hai_lan_lien_thi_dung(self):
        done, left = self.go(list("abcde"), {"a": [(2, "hut")], "b": [(2, "ok")], "c": [(2, "hut")], "d": [(2, "hut")], "e": []})
        self.assertEqual((done, left), (["b"], list("acde")))


if __name__ == "__main__":
    unittest.main()

"""26/12: trang xem ảnh của Muse còn hiện ảnh sản phẩm trước → chỉ nhận ảnh trùng tiêu đề với ô vừa bấm."""
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import playwright.sync_api  # noqa: F401
except ImportError:             # .venv không cài Playwright; hàm cần thử không dùng tới nó
    _m = types.ModuleType("playwright.sync_api")
    _m.sync_playwright = None
    sys.modules.setdefault("playwright", types.ModuleType("playwright"))
    sys.modules["playwright.sync_api"] = _m
import muse_frames as mf  # noqa: E402

GIAY = "Mở hình ảnh đã tạo Đôi giày sneaker trên bục"


class PickShownTest(unittest.TestCase):
    def test_title(self):
        quan = {"src": "q", "alt": "Quần kaki nâu", "dialog": True}
        giay = {"src": "g", "alt": "Đôi giày sneaker trên bục", "dialog": True}
        nho = {"src": "n", "alt": "Đôi giày sneaker trên bục", "dialog": False}
        self.assertEqual(mf.pick_shown([quan, giay, nho], GIAY), [giay])
        self.assertEqual(mf.pick_shown([quan], GIAY), [])          # chưa hiện đúng ảnh: chờ, không lấy bừa
        self.assertEqual(mf.pick_shown([], GIAY), [])
        cu = {"src": "c"}
        self.assertEqual(mf.pick_shown([cu], GIAY), [cu])          # giao diện không ghi tiêu đề


if __name__ == "__main__":
    unittest.main()

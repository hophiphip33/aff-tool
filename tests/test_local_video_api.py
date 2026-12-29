"""Test provider API video local bằng server HTTP GIẢ (không gọi server thật, không tốn lượt Muse)."""

from __future__ import annotations

import base64
import json
import os
import socket
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import config as cc  # noqa: E402
from core import frames as fr  # noqa: E402
from core.batch import QUOTA_WORDS  # noqa: E402
from core.errors import UserError, friendly  # noqa: E402
from providers import PROVIDERS, ClipRequest  # noqa: E402
from providers import local_video_api as lva  # noqa: E402
from ui import tab_settings as ts  # noqa: E402

MP4 = b"\x00\x00\x00\x18ftypisom" + b"video-gia" * 20
KEY = "key-thu"


class FakeServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server_port}"
        self.posts, self.polls, self.media_auth = [], 0, []
        self.post_errors, self.poll_errors = [], []     # (status, code, message) trả lần lượt trước khi thành công
        self.final = None                               # kết quả cuối khác thành công
        self.running = 2
        threading.Thread(target=self.serve_forever, daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, status, obj):
        self._send(status, json.dumps(obj).encode(), "application/json")

    def _send(self, status, data, mime):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _error(self, status, code, message):
        self._json(status, {"error": {"message": message, "type": "x", "code": code}})

    def _authorized(self):
        if self.headers.get("Authorization") == f"Bearer {KEY}":
            return True
        self._error(401, "invalid_api_key", "invalid or missing API key")
        return False

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        s = self.server
        if not self._authorized():
            return
        s.posts.append((self.path, body))
        if s.post_errors:
            return self._error(*s.post_errors.pop(0))
        self._json(200, {"id": "task_1", "status": "queued", "progress": 0, "result": None, "error": None})

    def do_GET(self):
        s = self.server
        if self.path.startswith("/v1/media/"):
            s.media_auth.append(self.headers.get("Authorization"))
            if self.path.endswith(".mp4"):
                return self._send(200, MP4, "video/mp4")
            return self._send(200, s.png, "image/png")
        if not self._authorized():
            return
        if not self.path.endswith("/task_1"):
            return self._error(404, "not_found", "no task")
        s.polls += 1
        if s.poll_errors:
            return self._error(*s.poll_errors.pop(0))
        if s.polls <= s.running:
            return self._json(200, {"id": "task_1", "status": "running", "progress": 40})
        if s.final:
            return self._json(200, {"id": "task_1", **s.final})
        if "images" in self.path:
            result = {"data": [{"url": s.url + "/v1/media/img_1.png"}]}
        else:
            result = {"url": s.url + "/v1/media/vid_1.mp4", "mime": "video/mp4", "width": None, "height": None}
        self._json(200, {"id": "task_1", "status": "succeeded", "progress": 100, "result": result, "error": None})


def _photo(path: Path, color) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (32, 48), color).save(path)
    return path


def _color(ref: str) -> tuple:
    head, data = ref.split(",", 1)
    assert head == "data:image/jpeg;base64", head
    import io
    im = Image.open(io.BytesIO(base64.b64decode(data)))
    assert im.format == "JPEG"
    return im.convert("RGB").getpixel((16, 24))


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = Path(tmp.name)
        self.srv = FakeServer()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.srv.png = _photo(self.t / "kq.png", (9, 200, 9)).read_bytes()
        self.cfg = {"URL": self.srv.url, "SERVER_DIR": str(self.t / "server"), "TIMEOUT_GIAY": 20, "POLL_GIAY": 0.01}
        self.key = KEY
        for p in (mock.patch.object(lva, "local_video_api", lambda: self.cfg),
                  mock.patch.object(lva, "local_video_api_key", lambda: self.key),
                  mock.patch.object(lva, "ROOT", self.t), mock.patch.object(lva, "RETRY_429", (0, 0, 0))):
            p.start()
            self.addCleanup(p.stop)
        self.prov = PROVIDERS["local_video_api"]

    def assertColors(self, refs, colors):
        self.assertEqual(len(refs), len(colors))
        for i, (ref, want) in enumerate(zip(refs, colors), 1):
            got = _color(ref)
            self.assertTrue(all(abs(a - b) < 12 for a, b in zip(got, want)), f"ảnh {i}: {got} khác {want}")

    def request(self, n_frames=2):
        m = self.t / "model"
        _photo(m / "photos" / "01_can_mat.png", (250, 0, 0))
        _photo(m / "photos" / "02_chinh_dien.webp", (0, 250, 0))
        _photo(m / "photos" / "03_phia_sau.jpg", (1, 2, 3))       # ảnh sau lưng: không gửi
        tpl = m / "mau.txt"
        tpl.write_text("# ghi chú\nMặc {san_pham} màu {mau}.", encoding="utf-8")
        frames = [_photo(self.t / f"doan{i:02d}_1_a.jpg", (0, 10 * i, 250)) for i in range(n_frames)]
        return ClipRequest(job_dir=self.t / "jobs" / "job1", model_dir=m, is_child=False,
                           product_image=_photo(self.t / "sp" / "05.jpg", (250, 250, 0)),
                           image_prompt_file=tpl, background=_photo(self.t / "nen" / "pho.png", (250, 0, 250)),
                           motion_ref_frames=frames, san_pham="áo nỉ", mau="đỏ")

    def simple(self):
        return self.prov.frames("video", [_photo(self.t / "ANH_DAU.jpg", (5, 5, 5))], "Cử động.", self.t / "log")


class TestGuiAnh(Base):
    def test_nhieu_anh_dung_thu_tu(self):
        out = self.prov.make_clips(self.request(), self.t / "jobs" / "job1" / "clips")
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].parent, self.t / "jobs" / "job1" / "clips")
        self.assertEqual(out[0].read_bytes(), MP4)
        path, body = self.srv.posts[0]
        self.assertEqual(path, "/v1/videos")
        self.assertColors(body["images"], [(250, 0, 0), (0, 250, 0), (250, 250, 0), (250, 0, 250), (0, 0, 250), (0, 10, 250)])
        self.assertEqual((body["size"], body["duration"]), ("9:16", 10))
        names = ["01_can_mat.jpg", "02_chinh_dien.jpg", "05.jpg", "ANH_BOI_CANH_1.jpg", "doan00_1_a.jpg", "doan01_1_a.jpg"]
        self.assertIn("\n".join(f"- Ảnh {i}: {n}" for i, n in enumerate(names, 1)), body["prompt"])
        self.assertIn("Mặc áo nỉ màu đỏ.", body["prompt"])
        self.assertNotIn("ghi chú", body["prompt"])
        self.assertEqual(self.srv.media_auth, [None])      # tải file không gửi key

    def test_thua_khung_hinh_thi_bot_nhung_giu_anh_chinh(self):
        self.prov.make_clips(self.request(n_frames=20), self.t / "ra")
        refs = self.srv.posts[0][1]["images"]
        self.assertEqual(len(refs), 12)
        self.assertColors(refs[:4], [(250, 0, 0), (0, 250, 0), (250, 250, 0), (250, 0, 250)])

    def test_treo_san_pham_anh_roi_video(self):
        """core.frames.dress + animate chạy được với provider này; video mẫu bị bỏ và prompt nói rõ."""
        ref = self.t / "mau.mp4"
        ref.write_bytes(MP4)
        with mock.patch.object(fr, "fill_template", lambda *a, **k: "Prompt mẫu."):
            img = fr.dress(self.t / "job", self.t, _photo(self.t / "goc.jpg", (200, 0, 0)),
                           _photo(self.t / "sp.webp", (0, 0, 200)), "áo", "đen", self.prov, template="treo")
            self.srv.polls = 0
            clip = fr.animate(self.t / "job", self.t, img, ref, "áo", "đen", self.prov, template="tay_cham")
        self.assertEqual(img.read_bytes()[:3], b"\xff\xd8\xff")
        self.assertEqual(clip.read_bytes(), MP4)
        (p1, b1), (p2, b2) = self.srv.posts
        self.assertEqual((p1, b1["async"]), ("/v1/images/generations", True))
        self.assertColors(b1["image"], [(200, 0, 0), (0, 0, 200)])
        self.assertIn("- Ảnh 1: KHUNG_GOC.jpg\n- Ảnh 2: SAN_PHAM.jpg", b1["prompt"])
        self.assertEqual(p2, "/v1/videos")
        self.assertColors(b2["images"], [(9, 200, 9)])
        self.assertIn("Không có video mẫu đính kèm", b2["prompt"])

    def test_treo_gui_kem_anh_goc_khac(self):
        """29/12: ảnh = bối cảnh + sản phẩm + 2 góc (server tối đa 4); video = ảnh treo + sản phẩm + 3 góc."""
        sp = _photo(self.t / "g_sp.jpg", (0, 0, 200))
        them = [_photo(self.t / n, c) for n, c in (("g_sau.jpg", (200, 200, 0)), ("g_nghieng.jpg", (0, 200, 200)),
                                                   ("07.jpg", (200, 0, 200)))]
        with mock.patch.object(fr, "fill_template", lambda *a, **k: "Prompt mẫu."):
            img = fr.dress(self.t / "job", self.t, _photo(self.t / "goc.jpg", (200, 0, 0)), sp, "áo", "đen", self.prov,
                           template="treo", extra=them)
            self.srv.polls = 0
            fr.animate(self.t / "job", self.t, img, None, "áo", "đen", self.prov, template="tay_cham", extra=[sp, *them])
        (_, b1), (_, b2) = self.srv.posts
        self.assertColors(b1["image"], [(200, 0, 0), (0, 0, 200), (200, 200, 0), (0, 200, 200)])
        self.assertIn("- GOC_1.jpg: MẶT SAU", b1["prompt"])
        self.assertIn("- GOC_2.jpg: GÓC NGHIÊNG", b1["prompt"])
        self.assertNotIn("GOC_3.jpg", b1["prompt"])
        self.assertColors(b2["images"], [(9, 200, 9), (0, 0, 200), (200, 200, 0), (0, 200, 200), (200, 0, 200)])
        self.assertIn("- GOC_4.jpg: góc chụp khác", b2["prompt"])

    def test_tao_anh_qua_4_anh_thi_bao_truoc_khi_gui(self):
        files = [_photo(self.t / f"{i}.jpg", (i, i, i)) for i in range(5)]
        with self.assertRaises(UserError):
            self.prov.frames("image", files, "x", self.t / "log")
        self.assertEqual(self.srv.posts, [])


class TestLoi(Base):
    def fails(self) -> str:
        with self.assertRaises(UserError) as c:
            self.simple()
        return friendly(c.exception)

    def test_chua_bat_server(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.cfg["URL"] = f"http://127.0.0.1:{s.getsockname()[1]}"
        self.assertFalse(self.prov.available()[0])
        self.assertIn("start_server.bat", self.fails())

    def test_sai_key_va_thieu_key(self):
        self.assertEqual(self.prov.available(), (True, ""))
        self.key = "sai"
        self.assertIn("401", self.fails())
        self.key = ""
        self.assertIn("Chưa có API key", self.fails())
        self.assertEqual(self.srv.posts, [])

    def test_429_thu_lai(self):
        self.srv.post_errors = [(429, "busy", "bận")] * 2
        self.assertEqual(self.simple().read_bytes(), MP4)
        self.assertEqual(len(self.srv.posts), 3)

    def test_429_mai_thi_dung(self):
        self.srv.post_errors = [(429, "busy", "bận")] * 10
        self.assertIn("429", self.fails())
        self.assertEqual(len(self.srv.posts), 4)

    def test_het_luot_khong_gui_lai_va_dung_ca_loat(self):
        self.srv.post_errors = [(429, "upstream_quota_exhausted", "out of quota")] * 5
        msg = self.fails().lower()
        self.assertTrue(any(w in msg for w in QUOTA_WORDS))
        self.assertEqual(len(self.srv.posts), 1)

    def test_loi_500_khi_gui_khong_gui_lai(self):
        self.srv.post_errors = [(500, "internal_error", "hỏng")]
        self.assertIn("hỏng", self.fails())
        self.assertEqual(len(self.srv.posts), 1)

    def test_server_chap_chon_khi_dang_cho(self):
        self.srv.poll_errors = [(502, "", "")] * 3
        self.assertEqual(self.simple().read_bytes(), MP4)
        self.assertEqual(len(self.srv.posts), 1)

    def test_task_that_bai(self):
        for code, message, want in (("upstream_refused", "vi phạm chính sách", "từ chối"),
                                    ("upstream_quota_exhausted", "", "hết lượt"),
                                    ("upstream_refused", "Giới hạn video trong 7 ngày", "hết lượt"),
                                    ("no_account_available", "", "tài khoản Muse")):
            with self.subTest(code=code, message=message):
                self.srv.polls = 0
                self.srv.final = {"status": "failed", "result": None, "error": {"code": code, "message": message}}
                self.assertIn(want, self.fails())

    def test_server_tra_anh_bia_thay_video(self):
        self.srv.final = {"status": "succeeded", "error": None,
                          "result": {"url": self.srv.url + "/v1/media/vid_1.webp", "mime": "image/webp"}}
        self.assertIn("không tải về được", self.fails())     # lam_tiep.py dừng loạt khi gặp chữ này
        self.assertEqual(self.srv.media_auth, [])

    def test_qua_gio(self):
        self.srv.running, self.cfg["TIMEOUT_GIAY"] = 10 ** 6, 0.2
        self.assertIn("task_1", self.fails())
        self.assertEqual(len(self.srv.posts), 1)


class TestCauHinh(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = Path(tmp.name)
        env = {k: v for k, v in os.environ.items() if k != cc.LOCAL_KEY}
        for p in (mock.patch.object(cc, "ROOT", self.t), mock.patch.object(cc, "CONFIG_PATH", self.t / "config.json"),
                  mock.patch.dict(os.environ, env, clear=True)):
            p.start()
            self.addCleanup(p.stop)

    def test_key_doc_tu_env_cua_server_roi_toi_key_nguoi_dung_nhap(self):
        srv = self.t / "server"
        srv.mkdir()
        (srv / ".env").write_text("MUSE2API_ADMIN_KEY=admin\nMUSE2API_API_KEY=abc\n", encoding="utf-8")
        cc.save_config({"LOCAL_VIDEO_API": {"SERVER_DIR": str(srv)}})
        self.assertEqual(cc.local_video_api()["URL"], "http://127.0.0.1:18610")   # thiếu mục thì dùng mặc định
        self.assertEqual(cc.local_video_api_key(), "abc")
        (self.t / ".env").write_text("# ghi chú\nKALODATA_API_KEY=k", encoding="utf-8")
        cfg = {"AUTO": {"boi_canh": "x"}}
        ts.save_video_service(cfg, "local_video_api", "http://127.0.0.1:9/", " moi ", 5, 0)
        self.assertEqual(cc.local_video_api_key(), "moi")
        self.assertEqual((self.t / ".env").read_text(encoding="utf-8"),
                         "# ghi chú\nKALODATA_API_KEY=k\nLOCAL_VIDEO_API_KEY=moi\n")
        self.assertEqual(cfg["AUTO"], {"boi_canh": "x", "provider": "local_video_api"})
        self.assertEqual(cfg["LOCAL_VIDEO_API"]["URL"], "http://127.0.0.1:9")
        self.assertNotIn("moi", json.dumps(cfg))            # key không vào config.json

    def test_nhap_sai_thi_bao(self):
        with self.assertRaises(UserError):
            ts.save_video_service({}, "muse", "127.0.0.1", "", 60, 5)
        with self.assertRaises(UserError):
            ts.save_video_service({}, "muse", "http://x", "a b", 60, 5)
        self.assertFalse((self.t / ".env").exists())


if __name__ == "__main__":
    unittest.main()

"""Mở trình duyệt riêng cho Muse (Meta AI) với hồ sơ đăng nhập được lưu lại.

  python muse_browser.py login     # mở trình duyệt, bạn tự đăng nhập, xong thì ĐÓNG cửa sổ
  python muse_browser.py inspect   # mở trang, chụp màn hình + lưu cấu trúc trang để viết script

Phiên đăng nhập lưu trong thư mục .muse_profile (giống cookie của trình duyệt).
KHÔNG chia sẻ hay gửi thư mục này cho ai: ai có nó là vào được tài khoản Meta của bạn.
Script không đọc hay lưu mật khẩu.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent
PROFILE = ROOT / ".muse_profile"
DEFAULT_URL = "https://muse.ai/"


CDP_PORT = 9333


def _cdp_alive() -> bool:
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/version", timeout=2).read()
        return True
    except Exception:
        return False


LOCK = ROOT / "cache" / "muse_dang_dung.lock"
LOCK_WAIT_MIN = 40


def _pid_alive(pid: int) -> bool:
    """Tiến trình còn chạy không (KHÔNG dùng os.kill trên Windows: nó giết tiến trình)."""
    if os.name == "nt":
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(h)
        return code.value == 259                                    # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def acquire_lock(wait_min: float = LOCK_WAIT_MIN) -> None:
    """Mỗi lúc chỉ 1 tiến trình được dùng tab Muse (lỗi 03/12: 2 loạt chạy song song tranh 1 tab, gửi trùng,
    đóng trang của nhau). Tiến trình khác đang giữ khóa thì chờ; khóa của tiến trình đã chết thì bỏ."""
    LOCK.parent.mkdir(exist_ok=True)
    end = time.time() + wait_min * 60
    said = False
    while True:
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return
        except FileExistsError:
            try:
                pid = int(LOCK.read_text().strip() or 0)
            except (OSError, ValueError):
                pid = 0
            if pid == os.getpid():
                return
            if not pid or not _pid_alive(pid):
                LOCK.unlink(missing_ok=True)
                continue
            if time.time() > end:
                raise RuntimeError(f"Muse đang được tiến trình khác dùng (PID {pid}). Chờ nó xong rồi chạy lại.")
            if not said:
                print(f"  Muse đang được tiến trình khác dùng (PID {pid}), chờ tới lượt...", flush=True)
                said = True
            time.sleep(10)


def release_lock() -> None:
    try:
        if LOCK.exists() and LOCK.read_text().strip() == str(os.getpid()):
            LOCK.unlink()
    except OSError:
        pass


class KeepOpen:
    """Context của cửa sổ Chrome đang mở sẵn. close() chỉ ngắt kết nối, KHÔNG đóng cửa sổ, để lần sau dùng tiếp."""

    def __init__(self, browser, ctx):
        self._browser, self._ctx = browser, ctx

    def __getattr__(self, name):
        return getattr(self._ctx, name)

    def close(self) -> None:
        release_lock()


def open_context(p, keep_open: bool = True):
    """Mặc định (người dùng yêu cầu 03/12): GIỮ 1 cửa sổ Chrome suốt cả loạt, không mở/đóng nhiều lần (tránh bị
    khóa tài khoản). Chrome chạy như trình duyệt thường (không cờ tự động hóa, nên bấm được captcha), mở cổng
    gỡ lỗi nội bộ 127.0.0.1:CDP_PORT; các lần sau chỉ kết nối vào cửa sổ đó.
    keep_open=False: cách cũ, mở Chrome tự động hóa riêng rồi đóng khi xong."""
    PROFILE.mkdir(exist_ok=True)
    if not keep_open:
        return p.chromium.launch_persistent_context(
            str(PROFILE), headless=False, viewport={"width": 1280, "height": 860}, locale="vi-VN")
    acquire_lock()
    import atexit
    atexit.register(release_lock)
    if not _cdp_alive():
        flags = (0x00000008 | 0x00000200) if os.name == "nt" else 0   # DETACHED_PROCESS | NEW_PROCESS_GROUP
        subprocess.Popen([p.chromium.executable_path, f"--remote-debugging-port={CDP_PORT}",
                          f"--user-data-dir={PROFILE}", "--no-first-run", "--no-default-browser-check",
                          "--window-size=1300,950", "--lang=vi-VN", "--accept-lang=vi-VN,vi",  # tool tìm nút
                          DEFAULT_URL],                                                         # theo chữ tiếng Việt
                         creationflags=flags, close_fds=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            if _cdp_alive():
                break
            time.sleep(1)
        else:
            raise RuntimeError("Không mở được Chrome cho Muse (cổng gỡ lỗi không phản hồi).")
        time.sleep(5)
    browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{CDP_PORT}")
    ctx = browser.contexts[0] if browser.contexts else browser.new_context()
    return KeepOpen(browser, ctx)


def cmd_login(url: str) -> None:
    with sync_playwright() as p:
        ctx = open_context(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:   # trang đăng nhập hay chuyển hướng và tải chậm: không vì thế mà đóng cửa sổ
            page.goto(url, wait_until="domcontentloaded", timeout=120000)
        except Exception as e:
            print("Trang tải chậm, cửa sổ vẫn mở để bạn đăng nhập:", str(e).splitlines()[0][:100])
        print("Đăng nhập Meta AI trong cửa sổ vừa mở. Xong thì ĐÓNG cửa sổ trình duyệt.", flush=True)
        # Chờ đến khi người dùng đóng hết các tab (tối đa 15 phút)
        try:
            ctx.wait_for_event("close", timeout=15 * 60 * 1000)
        except Exception:
            ctx.close()
        print("Đã lưu phiên đăng nhập.")


def cmd_inspect(url: str, wait_s: int) -> None:
    out = ROOT / "muse_inspect" / datetime.now().strftime("%Y%m%d_%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        ctx = open_context(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(url)
        page.wait_for_timeout(wait_s * 1000)
        page.screenshot(path=str(out / "page.png"), full_page=False)
        (out / "url.txt").write_text(page.url, encoding="utf-8")
        # Cấu trúc trang dạng cây (nút, ô nhập...) để tìm đúng chỗ bấm
        (out / "aria.yaml").write_text(page.locator("body").aria_snapshot(), encoding="utf-8")
        ctx.close()
    print(f"Đã lưu ảnh chụp và cấu trúc trang vào {out}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Trình duyệt cho Muse (Meta AI)")
    ap.add_argument("cmd", choices=["login", "inspect"])
    ap.add_argument("--url", default=DEFAULT_URL)
    ap.add_argument("--wait", type=int, default=8, help="Số giây chờ trang tải (inspect)")
    a = ap.parse_args()
    if a.cmd == "login":
        cmd_login(a.url)
    else:
        cmd_inspect(a.url, a.wait)
    return 0


if __name__ == "__main__":
    sys.exit(main())

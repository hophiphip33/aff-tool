"""Nạp một tài khoản Muse vào server local-video-api: bạn đăng nhập tay, tool tự lấy cookie.

Bấm đúp lay_cookie.bat, hoặc:  .venv\\Scripts\\python.exe lay_cookie.py [nhãn tài khoản]

1. Đọc cổng và admin key từ .env (qua cấu hình của chính server).
2. Mở một cửa sổ Chrome sạch (hồ sơ tạm, không dính Chrome bạn đang dùng) vào muse.ai.
3. Chờ bạn đăng nhập tới khi thấy khung chat, rồi gửi cookie lên /admin/accounts/import.
4. Đóng cửa sổ và xoá hồ sơ tạm. KHÔNG bấm đăng xuất, vì đăng xuất làm cookie vừa lấy hết hiệu lực.

Không in cookie hay key ra màn hình, không ghi ra file.
Nút "Kết nối tài khoản (Mở trình duyệt)" trên dashboard chạy chính file này với --json (in kết quả 1 dòng JSON).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
LOGIN_TIMEOUT = 15 * 60  # giây chờ đăng nhập
STABLE = 5  # khung chat phải hiện liên tục chừng này giây mới tính là đã đăng nhập
CLOSED_AFTER = 8  # không còn tab nào chừng này giây thì coi như người dùng đã đóng cửa sổ


class Loi(Exception):
    """Lỗi có thông điệp cho người dùng."""


def call(base: str, key: str, path: str, body: Any = None) -> dict[str, Any]:
    req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    # Server nằm trên máy này: không đi qua proxy hệ thống.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise Loi("Server không nhận admin key. Nếu vừa sửa .env thì tắt server rồi bật lại.") from None
        raise Loi(f"Server báo lỗi HTTP {e.code} ở {path}.") from None
    except OSError:
        raise Loi(f"Không gọi được server ở {base}. Hãy chạy start_server.bat trước, rồi thử lại.") from None


def find_chrome(configured: str) -> str:
    """Google Chrome; máy không có thì dùng Chromium của Playwright nếu đã cài."""
    places = [configured] + [str(Path(os.environ[v]) / "Google/Chrome/Application/chrome.exe")
                             for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA") if os.environ.get(v)]
    for p in places:
        if p and Path(p).is_file():
            return p
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        if Path(p.chromium.executable_path).is_file():
            return p.chromium.executable_path
    raise Loi("Không tìm thấy Google Chrome trên máy.")


def to_entries(cookies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Cookie của Playwright -> dạng danh sách server nhận (name, value, expirationDate)."""
    out = []
    for c in cookies:
        if c.get("value"):
            entry = {"name": c["name"], "value": c["value"]}
            if c.get("expires", -1) > 0:  # -1 = cookie theo phiên, không có hạn
                entry["expirationDate"] = c["expires"]
            out.append(entry)
    return out


def is_site(url: str, site: str) -> bool:
    return urlsplit(url).hostname == urlsplit(site).hostname


def wait_login(browser: Any, site: str) -> list[dict[str, Any]]:
    """Chờ tới khi có đủ 2 cookie đăng nhập VÀ khung chat đã hiện."""
    from playwright.sync_api import Error

    from muse2api.drivers.browser.dom import PAGE_STATE
    from muse2api.upstream.muse import SESSION_COOKIES

    closed = Loi("Cửa sổ đã bị đóng trước khi đăng nhập xong. Chưa nạp gì.")
    context = browser.contexts[0]
    end, since, seen = time.monotonic() + LOGIN_TIMEOUT, None, time.monotonic()
    while time.monotonic() < end:
        pages = context.pages
        if pages:
            seen = time.monotonic()
        # Lúc mới mở, tab hiện ra chậm hơn trình duyệt vài giây.
        if not browser.is_connected() or time.monotonic() - seen > CLOSED_AFTER:
            raise closed
        ready = False
        for page in pages:
            try:
                ready = ready or (is_site(page.url, site) and bool(page.evaluate(PAGE_STATE)["ready"]))
            except Error:  # trang đang chuyển hoặc vừa đóng
                pass
        try:
            cookies = context.cookies(site)
        except Error:
            raise closed from None
        have = {c["name"] for c in cookies if c.get("value")}
        if ready and have.issuperset(SESSION_COOKIES):
            since = since or time.monotonic()
            if time.monotonic() - since >= STABLE:
                return cookies
        else:
            since = None
        try:
            (pages[0].wait_for_timeout if pages else lambda ms: time.sleep(ms / 1000))(1000)
        except Error:
            time.sleep(1)
    raise Loi(f"Quá {LOGIN_TIMEOUT // 60} phút chưa đăng nhập xong. Chưa nạp gì.")


def capture(chrome: str, site: str, proxy: str = "") -> list[dict[str, Any]]:
    from playwright.sync_api import Error, sync_playwright

    profile = Path(tempfile.mkdtemp(prefix="muse_dang_nhap_"))
    # Mở Chrome bình thường rồi Playwright nối vào: bước xác minh "tôi là người thật" không bấm được
    # trong cửa sổ do Playwright tự mở.
    proc = subprocess.Popen([chrome, f"--user-data-dir={profile}", "--remote-debugging-port=0", "--no-first-run",
                             "--no-default-browser-check", "--new-window",
                             *([f"--proxy-server={proxy}"] if proxy else []), site])
    try:
        port_file, end = profile / "DevToolsActivePort", time.monotonic() + 30
        while not (port_file.is_file() and port_file.read_text().strip()):
            if time.monotonic() > end:
                raise Loi("Chrome không mở được cửa sổ mới.")
            time.sleep(0.3)
        port = port_file.read_text().split()[0]
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=30_000)
            try:
                return wait_login(browser, site)
            finally:
                try:  # chỉ đóng cửa sổ, không đăng xuất
                    browser.new_browser_cdp_session().send("Browser.close")
                except Error:
                    pass
    finally:
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
        for _ in range(10):  # Chrome nhả file chậm; hồ sơ tạm có cookie nên phải xoá sạch
            shutil.rmtree(profile, ignore_errors=True)
            if not profile.exists():
                break
            time.sleep(1)
        else:
            print(f"Chú ý: chưa xoá được hồ sơ tạm, hãy xoá tay thư mục {profile}")


def run(label: str) -> tuple[dict[str, Any], str, list[dict[str, Any]]]:
    """Trả về (tài khoản vừa nạp, địa chỉ server, các tài khoản cũ)."""
    os.chdir(HERE)  # server đọc .env theo thư mục đang đứng
    from muse2api.config import get_settings

    s = get_settings()
    key = s.effective_admin_key
    if not key:
        raise Loi("Trong .env chưa có MUSE2API_ADMIN_KEY.")
    host = "127.0.0.1" if s.host in ("0.0.0.0", "::", "") else s.host
    base = f"http://{host}:{s.port}"
    old = call(base, key, "/admin/accounts")["data"]  # kiểm tra server và key trước khi bắt đăng nhập
    label = label or time.strftime("muse %d-%m %H:%M")

    entries = to_entries(capture(find_chrome(s.chromium_path), s.site_url, s.browser_proxy))

    res = call(base, key, "/admin/accounts/import", {"accounts": [{"label": label, "cookies": entries}]})["data"][0]
    if not res["ok"]:
        raise Loi(f"Server không nhận tài khoản: {res['error']}")
    if res["missing_cookies"]:
        raise Loi(f"Đã nạp nhưng thiếu cookie: {', '.join(res['missing_cookies'])}. Hãy thử lại.")
    return res["account"], base, old


def main(args: list[str]) -> int:
    print("Đang mở Chrome. Hãy đăng nhập Muse tới khi thấy khung chat, đừng đăng xuất.")
    print("Cửa sổ sẽ tự đóng khi lấy xong.")
    acc, base, old = run(" ".join(args).strip())
    print(f"\nXONG: đã nạp tài khoản \"{acc['label']}\" (mã {acc['id']}).")
    failing = [a for a in old if a.get("last_error")]
    if failing:
        print(f"\nTài khoản cũ đang báo lỗi (nếu là tài khoản vừa đăng nhập lại thì xoá bản cũ ở {base}/dashboard):")
        for a in failing:
            print(f"  - {a.get('label') or '(không nhãn)'} | {a['id']} | {a['last_error']}")
    return 0


def main_json() -> int:
    """Cho dashboard: in đúng 1 dòng JSON, không có cookie hay key."""
    try:
        acc, _, _ = run("")
        out = {"ok": True, "account_id": acc["id"], "label": acc["label"]}
    except Loi as e:
        out = {"ok": False, "error": str(e)}
    except Exception as e:  # noqa: BLE001 - dashboard chỉ cần biết loại lỗi
        out = {"ok": False, "error": f"Lỗi không lường trước: {type(e).__name__}"}
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        sys.exit(main_json() if sys.argv[1:] == ["--json"] else main(sys.argv[1:]))
    except Loi as e:
        print(f"\nLỖI: {e}")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nĐã dừng.")
        sys.exit(1)

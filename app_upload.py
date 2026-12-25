"""Đăng 1 video lên App Video AI bằng chính giao diện trang (nút "+ Thêm video", màn hình Sửa).

App không nhận yêu cầu gửi thẳng từ chương trình ngoài, nên dùng trình duyệt chạy ẩn như người dùng bấm tay.
Chạy bằng Python hệ thống (nơi cài Playwright): python app_upload.py <địa chỉ app> <file.mp4> [--name "Tên có dấu"]
Dòng cuối in ra: KET_QUA: moi | da_co | loi <lý do>
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright


def find(page, file_name: str) -> dict | None:
    data = page.evaluate("async () => { const r = await fetch('/api/kho', {cache: 'no-store'}); return r.ok ? await r.json() : null }")
    if data is None:
        raise RuntimeError("không đọc được danh sách video trong app")
    return next((v for v in data.get("videos") or [] if v.get("tenFile") == file_name), None)


def fix_name(page, row: dict, name: str) -> None:
    """Màn hình Sửa: đổi tên thì app tự đổi tên trong caption."""
    page.goto(page.url.split("#")[0] + f"#/sua/{row['id']}")
    page.locator("#ten").wait_for(timeout=20000)
    page.locator("#ten").fill(name)
    page.locator("button[type=submit]").click()
    page.locator("video[data-id]").wait_for(timeout=30000)      # lưu xong app chuyển sang màn hình xem


def unselect(page) -> None:
    """25/12: app tự chọn hết video và nạp sẵn vào bộ nhớ ("Đang chuẩn bị 8 video") → trang ẩn bị sập lúc đăng.
    Bấm "Bỏ chọn" để dừng nạp (chỉ bỏ dấu tick, không xoá gì)."""
    try:
        page.get_by_text("Bỏ chọn", exact=True).first.click(timeout=6000)
    except Exception:
        pass                                    # không có video nào đang được chọn


def upload(url: str, video: Path, name: str, wait_s: int) -> str:
    with sync_playwright() as p:
        b = p.chromium.launch()
        try:
            page = b.new_page(locale="vi-VN", viewport={"width": 480, "height": 900})
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            page.locator('[data-viec="them"]').wait_for(timeout=30000)
            unselect(page)
            if find(page, video.name):
                return "da_co"
            page.locator("#o-them").set_input_files(str(video))
            end, row = time.time() + wait_s, None
            while time.time() < end:
                err = page.locator("#them .loi")
                if err.count():
                    text = err.first.inner_text().replace("Đã hiểu", "").strip()
                    return "da_co" if "đã có trong app" in text else "loi " + text
                if page.locator('[data-viec="them"]').count():  # nút trở lại bình thường = đã gửi xong
                    row = find(page, video.name)
                    if row:
                        break
                page.wait_for_timeout(1500)
            if not row:
                return "loi hết giờ chờ, chưa thấy video trong app"
            if name and name != row.get("ten"):
                try:
                    fix_name(page, row, name)
                except Exception as e:                          # video đã lên, chỉ là tên chưa đẹp
                    print("Chưa sửa được tên:", str(e).splitlines()[0])
            return "moi"
        finally:
            b.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("video", type=Path)
    ap.add_argument("--name", default="")
    ap.add_argument("--wait", type=int, default=600)
    a = ap.parse_args()
    try:
        kq = upload(a.url, a.video, a.name, a.wait)
    except Exception as e:
        kq = "loi " + (str(e).splitlines() or ["không rõ"])[0]
    print("KET_QUA:", kq)
    return 1 if kq.startswith("loi") else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

"""Nối tool với màn "Chọn sản phẩm" và bước đối chiếu trên App Video AI.

Khóa APP_VIDEO_TOOL_KEY nằm trong .env (không đồng bộ GitHub); web chỉ giữ bản băm. Thiếu khóa thì tính năng tắt.
"""

from __future__ import annotations

import base64
import io
import json
import os
import platform
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from core.app_video import app_url, clean_name
from core.config import load_env
from core.errors import UserError
from core.jobs import PRODUCT_FIELDS

KEY = "APP_VIDEO_TOOL_KEY"
MAX_POST = 200        # số sản phẩm đăng mỗi lần tìm
CHUNK = 10            # web nhận tối đa 10 món mỗi lần
MAX_JPG = 140_000     # byte, web nhận tối đa 150 KB
MAY = platform.node() or "may-tinh"


def _key() -> str:
    load_env()
    return os.environ.get(KEY, "").strip()


def enabled() -> bool:
    return bool(app_url() and _key())


def call(path: str, body: dict | None = None) -> dict:
    """GET nếu không có body, ngược lại POST."""
    if not enabled():
        raise UserError(f"Máy này chưa có {KEY} trong .env hoặc chưa cài APP_VIDEO_URL.")
    req = urllib.request.Request(f"{app_url()}/api/tool/{path}", data=None if body is None else json.dumps(body).encode(),
                                 headers={"x-khoa-tool": _key(), "content-type": "application/json",
                                          "user-agent": "AppVideoAI-Tool"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            why = json.loads(e.read()).get("loi") or ""
        except (ValueError, AttributeError):
            why = ""
        if e.code == 404 and why in ("", "Không có trang này"):
            why = "web chưa có bản mới, cần đưa dist.zip lên Cloudflare"
        raise UserError(f"App báo lỗi {e.code}: {why or 'không rõ lý do'}") from e
    except (OSError, ValueError) as e:
        raise UserError("không nối được với app, kiểm tra mạng") from e


def jpg(src: str | Path, side: int) -> str:
    """Ảnh (file hoặc link) → JPG nhỏ dạng base64; không đọc được thì ''."""
    from PIL import Image
    try:
        if str(src).startswith(("http://", "https://")):
            req = urllib.request.Request(str(src), headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                raw = r.read()
        else:
            raw = Path(src).read_bytes()
        im = Image.open(io.BytesIO(raw))
        if im.mode in ("RGBA", "LA", "P"):          # nền trong suốt → trắng, không thành đen
            im = im.convert("RGBA")
            im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im)
        im = im.convert("RGB")
        im.thumbnail((side, side))
        for q in (82, 65, 45, 25):
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=q)
            if buf.tell() <= MAX_JPG:
                return base64.b64encode(buf.getvalue()).decode()
    except Exception:
        pass
    return ""


def post_products(model_id: str, rows: list[dict], skip: set[str] = frozenset()) -> int:
    """Đăng kết quả tìm lên màn Chọn sản phẩm. Bỏ sản phẩm đã làm (skip). Trả về số đã đăng."""
    rows = [r for r in rows if str(r.get("product_id")) not in skip][:MAX_POST]
    with ThreadPoolExecutor(8) as ex:
        pics = list(ex.map(lambda r: jpg(r["master_image_url"], 320) if r.get("master_image_url") else "", rows))
    items = [{"ma": str(r["product_id"]), "ten": clean_name(r.get("product_name") or "Sản phẩm"), "anh": p,
              "duLieu": {k: r.get(k) for k in PRODUCT_FIELDS} | {"product_id": str(r["product_id"])}}
             for r, p in zip(rows, pics)]
    # Gửi lô cuối trước để món điểm cao nhất nằm trên cùng (app xếp mới lên trước).
    for i in reversed(range(0, len(items), CHUNK)):
        call("dang", {"model": model_id, "sanPham": items[i:i + CHUNK]})
    return len(items)


def waiting() -> list[dict]:
    return call("cho?may=" + urllib.parse.quote(MAY))["viec"]


def has_video(ma: str) -> bool:
    """App đang giữ video của món này và người dùng chưa bấm Sai (bấm Sai hoặc xoá video = muốn làm lại)."""
    req = urllib.request.Request(app_url() + "/api/kho", headers={"user-agent": "AppVideoAI-Tool"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return any(v.get("maSP") == ma and v.get("doiChieu") != "sai" for v in json.loads(r.read())["videos"])


def claim(ma: str) -> bool:
    return bool(call(f"nhan/{ma}", {"may": MAY})["nhan"])


def send_info(ma: str, prod: dict, image: str) -> None:
    """Món gửi bằng link chưa có tên, ảnh trên app: gửi bù để người dùng nhận ra."""
    call(f"thong-tin/{ma}", {"may": MAY, "sanPham": {
        "ten": clean_name(prod.get("product_name") or "Sản phẩm"), "anh": jpg(image, 320) if image else "",
        "duLieu": {k: prod.get(k) for k in PRODUCT_FIELDS} | {"product_id": ma}}})


def report(ma: str, status: str, note: str = "") -> None:
    call(f"bao-lai/{ma}", {"may": MAY, "trangThai": status, "ghiChu": note[:300]})


def compare_pictures(job: dict) -> list[str]:
    """Tối đa 4 ảnh base64: ảnh đã dùng làm video, ảnh bìa trên TikTok, rồi góc khác.
    Luôn có ảnh bìa: tool mà chọn nhầm ảnh thì người dùng vẫn thấy sản phẩm thật."""
    from core.jobs import job_path
    used, folder = job.get("tu_dong") or {}, job_path(job) / "san_pham"
    names = [n for n in [used.get("anh"), *(used.get("anh_them") or [])] if n]
    from core.auto import is_chart                 # bảng size thì không so được gì
    real = [n for n in names if not ((folder / n).is_file() and is_chart(folder / n))]
    pics = [p for p in (jpg(folder / n, 900) for n in real[:4]) if p]
    url = (job.get("san_pham") or {}).get("master_image_url")
    cover = jpg(url, 900) if url else ""
    if not cover:
        first = next((p for p in sorted(folder.glob("0?.jpg")) if p.name not in names and not is_chart(p)), None)
        cover = jpg(first, 900) if first else ""
    return (pics[:1] + [cover] * bool(cover and cover not in pics) + pics[1:])[:4]


def post_compare(job: dict, video: Path, warn: str = "") -> int:
    """Gửi ảnh sản phẩm thật (và lời cảnh báo của máy) cho màn Kiểm tra trên app. Trả về số ảnh."""
    if not enabled():
        return 0
    pics = compare_pictures(job)
    if pics:
        call("doi-chieu", {"tenFile": video.name, "anh": pics, "canhBao": warn[:300]})
    return len(pics)

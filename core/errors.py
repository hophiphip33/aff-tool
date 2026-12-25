"""Báo lỗi tiếng Việt dễ hiểu cho người dùng; traceback đầy đủ ghi vào logs/app.log."""

from __future__ import annotations

import functools
import logging
import traceback
from datetime import datetime

from core.config import ROOT

LOG_DIR = ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)
logging.basicConfig(
    filename=LOG_DIR / "app.log", level=logging.INFO, encoding="utf-8",
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("aff_tool")


class UserError(Exception):
    """Lỗi có thông điệp đã viết sẵn cho người dùng (tiếng Việt, kèm cách khắc phục)."""


def friendly(exc: Exception) -> str:
    if isinstance(exc, UserError):
        return str(exc)
    if type(exc).__name__ == "KaloError":   # thông điệp Kalodata đã dễ đọc, không chứa key
        return f"{exc}. Thử lại sau, hoặc bỏ sản phẩm này."
    if isinstance(exc, PermissionError):
        return ("Không có quyền ghi file. Kiểm tra Google Drive for Desktop đang chạy "
                "và thư mục không bị đặt chỉ đọc.")
    if isinstance(exc, FileNotFoundError):
        return (f"Không tìm thấy file hoặc thư mục: {getattr(exc, 'filename', '')}. "
                "Kiểm tra đường dẫn trong tab Cài đặt.")
    return (f"Có lỗi không mong muốn ({type(exc).__name__}). Chi tiết đã ghi vào "
            f"logs/app.log lúc {datetime.now():%H:%M:%S}. Gửi file đó cho người hỗ trợ.")


def log_exception(where: str, exc: Exception) -> None:
    log.error("%s: %s\n%s", where, exc, traceback.format_exc())


def safe(fallback):
    """Bọc hàm xử lý của giao diện: lỗi thì ghi log và trả về fallback(thông_báo)."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            try:
                return fn(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001 - mọi lỗi đều phải báo dễ hiểu
                log_exception(fn.__name__, exc)
                return fallback("❌ " + friendly(exc))
        return wrapper
    return deco

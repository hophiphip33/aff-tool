"""Provider API trả phí (Kling, Veo, Wan Animate...). Chưa chọn dịch vụ cụ thể.

Khi người dùng chọn dịch vụ: thêm key vào .env (VIDEO_API_KEY), viết phần gọi API ở đây,
và luôn hiện chi phí ước tính + chờ xác nhận trước khi gọi.
"""

from __future__ import annotations

from pathlib import Path

from core.config import key_status
from core.errors import UserError
from providers.base import ClipRequest, Provider


class PaidAPIProvider(Provider):
    key = "api_tra_phi"
    label = "API trả phí (chưa cấu hình)"
    paid = True

    def available(self) -> tuple[bool, str]:
        if not key_status().get("VIDEO_API_KEY"):
            return False, "Chưa chọn dịch vụ và chưa có VIDEO_API_KEY trong .env. Báo người hỗ trợ khi muốn dùng."
        return False, "Đã có key nhưng chưa viết phần gọi dịch vụ. Báo người hỗ trợ."

    def try_on(self, model_photo: Path, product_image: Path, out_dir: Path, n: int) -> list[Path]:
        raise UserError(self.available()[1])

    def make_clips(self, req: ClipRequest, out_dir: Path) -> list[Path]:
        raise UserError(self.available()[1])

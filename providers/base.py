"""Giao diện chung cho các dịch vụ try-on (bước 1) và ảnh thành clip (bước 3).

Mỗi dịch vụ là một class. Thêm dịch vụ mới = viết class mới, đăng ký trong providers/__init__.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from core.errors import UserError


@dataclass
class ClipRequest:
    """Thông tin để tạo clip cho 1 job."""
    job_dir: Path
    model_dir: Path
    is_child: bool
    product_image: Path                       # ảnh áo đã chọn (chỉ 1 ảnh)
    images: list[Path] = field(default_factory=list)   # ảnh try-on đã duyệt (provider cần try-on)
    motion_prompts: list[str] = field(default_factory=list)  # mỗi clip 1 câu chuyển động
    image_prompt_file: Path | None = None     # prompt hình ảnh (độ chân thật) của model
    motion_prompt_file: Path | None = None    # prompt hành động (học từ video mẫu)
    motion_ref_video: Path | None = None      # video mẫu (Muse dùng để bắt chước)
    motion_ref_frames: list[Path] = field(default_factory=list)
    background: Path | None = None            # ảnh nền (bối cảnh) gửi kèm, không bắt buộc
    san_pham: str = "áo"
    mau: str = ""
    seconds: float = 5.0


class Provider:
    key = "base"
    label = "Chưa đặt tên"
    paid = False                 # tốn tiền / tốn lượt → phải hỏi trước
    does_try_on = True           # có bước try-on riêng không (Muse: không, tự mặc thử luôn)

    def available(self) -> tuple[bool, str]:
        return True, ""

    def estimate(self, step: str, n: int) -> str:
        """Câu ước tính chi phí cho người dùng (bắt buộc hiện trước khi chạy nếu paid)."""
        return "Miễn phí."

    def try_on(self, model_photo: Path, product_image: Path, out_dir: Path, n: int) -> list[Path]:
        raise UserError(f"{self.label} không có bước try-on riêng.")

    def make_clips(self, req: ClipRequest, out_dir: Path) -> list[Path]:
        raise NotImplementedError

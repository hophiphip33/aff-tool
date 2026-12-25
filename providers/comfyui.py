"""Provider ComfyUI chạy trên máy (http://127.0.0.1:8188).

Máy hiện tại: AMD RX 6550M 4GB VRAM → KHÔNG đủ cho try-on (CatVTON/IDM-VTON) hay Wan/LTX-Video.
Class này chỉ kiểm tra ComfyUI có chạy không; phần gửi workflow sẽ làm khi có máy/GPU phù hợp.
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path

from core.errors import UserError
from providers.base import ClipRequest, Provider

URL = "http://127.0.0.1:8188"


class ComfyUIProvider(Provider):
    key = "comfyui"
    label = "ComfyUI trên máy này"
    paid = False

    def available(self) -> tuple[bool, str]:
        try:
            with urllib.request.urlopen(URL + "/system_stats", timeout=2) as r:
                stats = json.loads(r.read())
            vram = max((d.get("vram_total", 0) for d in stats.get("devices", [])), default=0) / 1024 ** 3
            if vram < 8:
                return False, (f"ComfyUI đang chạy nhưng GPU chỉ có {vram:.0f}GB VRAM. Try-on và tạo video "
                               "cần từ 8GB trở lên.")
            return False, "ComfyUI đang chạy, nhưng chưa có workflow try-on/tạo clip trong tool (làm sau)."
        except Exception:
            return False, ("Không thấy ComfyUI ở 127.0.0.1:8188. Máy này (AMD RX 6550M, 4GB VRAM) không đủ để chạy "
                           "try-on hay tạo video local, nên chưa dùng được.")

    def try_on(self, model_photo: Path, product_image: Path, out_dir: Path, n: int) -> list[Path]:
        raise UserError(self.available()[1])

    def make_clips(self, req: ClipRequest, out_dir: Path) -> list[Path]:
        raise UserError(self.available()[1])

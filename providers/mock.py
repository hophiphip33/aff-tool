"""Provider GIẢ: tạo ảnh try-on và clip giả để chạy thử toàn bộ quy trình, không tốn tiền.

- Try-on giả: dán ảnh áo (đã bỏ nền trắng) lên vùng thân của ảnh model chính diện.
- Clip giả: lấy ảnh, zoom/lia rất chậm trong 5 giây bằng ffmpeg (không có chuyển động người thật).
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from core.config import ffmpeg_path
from core.errors import UserError
from providers.base import ClipRequest, Provider


def _font(size):
    for f in ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf"):
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def _cutout(product: Image.Image) -> Image.Image:
    """Bỏ nền trắng/xám sáng của ảnh sản phẩm (đơn giản, đủ để thử)."""
    rgba = product.convert("RGBA")
    a = np.array(rgba)
    bright = (a[..., :3].min(axis=2) > 225)
    a[..., 3] = np.where(bright, 0, 255)
    return Image.fromarray(a)


class MockProvider(Provider):
    key = "mock"
    label = "Chạy thử (giả, miễn phí)"
    paid = False
    does_try_on = True

    def estimate(self, step: str, n: int) -> str:
        return f"🧪 Chạy thử: tạo {n} {'ảnh' if step == 'try_on' else 'clip'} GIẢ, **miễn phí**."

    def try_on(self, model_photo: Path, product_image: Path, out_dir: Path, n: int) -> list[Path]:
        out_dir.mkdir(parents=True, exist_ok=True)
        base = Image.open(model_photo).convert("RGB")
        W, H = base.size
        garment = _cutout(Image.open(product_image))
        outs = []
        for i in range(n):
            im = base.copy()
            gw = int(W * (0.52 + 0.04 * i))
            g = garment.resize((gw, int(garment.height * gw / garment.width)))
            im.paste(g, ((W - gw) // 2 + (i - n // 2) * int(W * .01), int(H * 0.25)), g)
            d = ImageDraw.Draw(im)
            d.text((int(W * .04), int(H * .03)), "TRY-ON GIẢ", font=_font(max(24, W // 14)), fill=(200, 20, 20))
            p = out_dir / f"tryon_gia_{i + 1:02d}.jpg"
            im.save(p, quality=90)
            outs.append(p)
        return outs

    def make_clips(self, req: ClipRequest, out_dir: Path) -> list[Path]:
        ff = ffmpeg_path()
        if not ff:
            raise UserError("Chưa có ffmpeg. Xem hướng dẫn ở tab Cài đặt.")
        if not req.images:
            raise UserError("Chưa có ảnh try-on nào được chọn ở bước 2.")
        out_dir.mkdir(parents=True, exist_ok=True)
        prompts = req.motion_prompts or ["đứng xoay người chậm"]
        n_frames = int(req.seconds * 30)
        outs = []
        for i, prompt in enumerate(prompts):
            img = req.images[i % len(req.images)]
            # zoom vào chậm hoặc lùi ra chậm xen kẽ: giả chuyển động máy quay (nháp 720x1280)
            z = "min(zoom+0.0009,1.12)" if i % 2 == 0 else "if(eq(on,0),1.12,max(zoom-0.0009,1))"
            vf = (f"scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,"
                  f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n_frames}:s=720x1280:fps=30")
            dest = out_dir / f"clip_gia_{i + 1:02d}.mp4"
            r = subprocess.run([ff, "-v", "error", "-y", "-loop", "1", "-i", str(img), "-vf", vf,
                                "-frames:v", str(n_frames), "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(dest)],
                               capture_output=True, text=True)
            if r.returncode != 0:
                raise RuntimeError(f"ffmpeg lỗi: {r.stderr[-500:]}")
            (dest.with_suffix(".txt")).write_text(prompt, encoding="utf-8")   # ghi lại prompt của clip
            outs.append(dest)
        return outs

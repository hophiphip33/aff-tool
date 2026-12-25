"""Bước 2: lọc ảnh try-on. So màu áo với ảnh sản phẩm gốc (lệch màu ΔE trong không gian LAB)
và đo độ nét. Người dùng xem điểm rồi tự chọn ảnh dùng tiếp."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

TORSO = (0.30, 0.70, 0.28, 0.55)   # vùng thân áo trong ảnh dọc (x0, x1, y0, y1) theo tỉ lệ


def _lab_median(bgr: np.ndarray, mask: np.ndarray | None = None) -> np.ndarray:
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
    # OpenCV 8-bit: L 0-255 → 0-100, a/b lệch 128
    lab[:, 0] *= 100 / 255
    lab[:, 1:] -= 128
    if mask is not None:
        m = mask.reshape(-1) > 0
        if m.sum() > 50:
            lab = lab[m]
    return np.median(lab, axis=0)


def product_color(path: Path) -> np.ndarray:
    """Màu chủ đạo của áo trong ảnh sản phẩm: bỏ nền trắng/xám nhạt, lấy vùng giữa ảnh."""
    img = cv2.imread(str(path))
    if img is None:
        raise ValueError(f"Không đọc được ảnh {path.name}")
    h, w = img.shape[:2]
    c = img[int(h * .2):int(h * .8), int(w * .2):int(w * .8)]
    hsv = cv2.cvtColor(c, cv2.COLOR_BGR2HSV)
    not_bg = ((hsv[..., 1] > 30) | (hsv[..., 2] < 170)).astype(np.uint8)   # bỏ nền trắng/xám sáng
    return _lab_median(c, not_bg)


def garment_color(path: Path) -> np.ndarray:
    img = cv2.imread(str(path))
    if img is None:
        raise ValueError(f"Không đọc được ảnh {path.name}")
    h, w = img.shape[:2]
    x0, x1, y0, y1 = TORSO
    return _lab_median(img[int(h * y0):int(h * y1), int(w * x0):int(w * x1)])


def delta_e(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(a - b))   # CIE76: dưới ~10 khó nhận ra, trên ~25 lệch rõ


def sharpness(path: Path) -> float:
    img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return 0.0
    h, w = img.shape
    img = cv2.resize(img, (512, int(h * 512 / w)))
    return float(cv2.Laplacian(img, cv2.CV_64F).var())


def score_images(images: list[Path], product_img: Path) -> list[dict]:
    ref = product_color(product_img)
    rows = []
    for p in images:
        de = delta_e(garment_color(p), ref)
        sh = sharpness(p)
        color_ok = max(0.0, 100 - de * 2.5)          # ΔE 0 → 100 điểm, ΔE 40 → 0
        sharp_ok = min(100.0, sh / 3)                 # phương sai Laplacian ~300 trở lên là nét
        rows.append({"anh": p.name, "path": str(p), "lech_mau": round(de, 1),
                     "do_net": round(sh, 0), "diem": round(0.7 * color_ok + 0.3 * sharp_ok, 1),
                     "nhan_xet": "màu khớp" if de < 12 else ("màu hơi lệch" if de < 25 else "MÀU LỆCH RÕ")})
    return sorted(rows, key=lambda r: -r["diem"])

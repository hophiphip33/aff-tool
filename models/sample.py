"""Tạo model mẫu `be_trai_7t` với ẢNH GIẢ (hình bóng vẽ đơn giản) để chạy thử giao diện."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from models.profile import Model, create_model, load_model

SAMPLE = {
    "id": "be_trai_7t",
    "ten_hien_thi": "Bé Bin (mẫu thử)",
    "gioi_tinh": "nam",
    "do_tuoi": [5, 11],
    "la_tre_em": True,
    "chieu_cao_cm": 122,
    "can_nang_kg": 23,
    "size_goi_y": "size 6-8 tuổi",
    "nguon_anh": "ai_tao_hoan_toan",
    "dong_y_phu_huynh": False,
    "mo_ta_ngoai_hinh": "bé trai Việt Nam 7 tuổi, tóc ngắn, gương mặt tươi tắn",
    "phong_cach": ["năng động", "đi học", "dạo phố"],
    "chuyen_dong_phu_hop": ["đứng xoay người chậm", "bước đi tự nhiên", "giơ tay chỉ vào áo"],
    "tim_san_pham": {
        "tu_khoa": ["áo thun bé trai", "quần short bé trai", "bộ đồ bé trai"],
        "category_ids": [],
        "khoang_gia": "80000-300000",
        "hoa_hong_toi_thieu": ">=8",
        "tu_khoa_loai_tru": [],
    },
    "background_mac_dinh": "backgrounds/phong_khach.jpg",
    "ghi_chu": "Model mẫu với ảnh giả, chỉ để thử tool. Xóa khi đã có model thật.",
}

PHOTOS = {
    "chinh_dien": "Toàn thân chính diện",
    "nghieng": "Nghiêng 3/4",
    "sau_lung": "Sau lưng",
    "can_mat": "Cận mặt",
}


def _font(size: int):
    for f in ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf"):
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def _fake_photo(path: Path, label: str, view: str) -> None:
    W, H = 768, 1365
    im = Image.new("RGB", (W, H), (226, 214, 198))
    d = ImageDraw.Draw(im)
    d.rectangle([0, int(H * 0.8), W, H], fill=(196, 160, 120))  # sàn gỗ
    cx, top = W // 2, 300
    body = (70, 80, 95)
    if view == "can_mat":
        d.ellipse([cx - 220, 330, cx + 220, 830], fill=body)
    else:
        w = 70 if view == "nghieng" else 95
        d.ellipse([cx - 75, top, cx + 75, top + 160], fill=body)           # đầu
        d.rounded_rectangle([cx - w, top + 170, cx + w, top + 520], 40, fill=body)  # thân
        d.rectangle([cx - w + 10, top + 520, cx - 10, top + 830], fill=body)  # chân
        d.rectangle([cx + 10, top + 520, cx + w - 10, top + 830], fill=body)
    d.text((40, 40), "ẢNH GIẢ - CHỈ ĐỂ THỬ", font=_font(46), fill=(180, 30, 30))
    d.text((40, 110), label, font=_font(40), fill=(40, 40, 40))
    im.save(path, quality=90)


def _fake_background(path: Path) -> None:
    im = Image.new("RGB", (1080, 1920), (232, 224, 210))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 1500, 1080, 1920], fill=(190, 150, 110))
    d.rectangle([700, 500, 1000, 1100], fill=(250, 250, 245))  # cửa sổ
    d.text((40, 40), "BỐI CẢNH GIẢ - phòng khách", font=_font(46), fill=(180, 30, 30))
    im.save(path, quality=90)


def create_sample(models_dir: Path) -> Model:
    folder = models_dir / SAMPLE["id"]
    if (folder / "model.json").exists():
        return load_model(folder)
    models_dir.mkdir(parents=True, exist_ok=True)
    m = create_model(models_dir, SAMPLE)
    for name, label in PHOTOS.items():
        _fake_photo(folder / "photos" / f"{name}.jpg", label, name)
    _fake_background(folder / "backgrounds" / "phong_khach.jpg")
    return m

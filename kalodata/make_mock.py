"""Tạo dữ liệu GIẢ cho Kalodata (chạy 1 lần): python -m kalodata.make_mock

Gồm đủ loại để thử bộ lọc: đồ bé trai đúng tuổi, đồ bé gái, đồ người lớn, đồ bơi/đồ lót
(phải bị loại với model trẻ em), đồ cho bé quá nhỏ...
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

MOCK_DIR = Path(__file__).parent / "mock_data"

PRODUCTS = [
    # (id, tên, giá, đã bán, tăng trưởng %, hoa hồng %, ngày ra mắt, màu ảnh)
    ("9000000000000000001", "Áo khoác kaki 2 lớp cổ bẻ cho bé trai 4-12 tuổi, 15-35kg", 159000, 2100, 640, 10, "2026-10-01", (110, 70, 45)),
    ("9000000000000000002", "Áo nỉ hoodie bé trai in hình khủng long 5-10 tuổi", 129000, 950, 820, 12, "2026-10-20", (60, 90, 140)),
    ("9000000000000000003", "Bộ đồ thu đông bé trai dài tay size 20-32kg", 189000, 640, 450, 9, "2026-09-15", (80, 80, 80)),
    ("9000000000000000004", "Áo phao siêu nhẹ cho bé trai bé gái 3-12 tuổi", 249000, 1300, 1200, 8, "2026-10-05", (40, 60, 110)),
    ("9000000000000000005", "Quần jean bé trai co giãn 6-11 tuổi", 139000, 420, 210, 11, "2026-08-01", (50, 80, 130)),
    ("9000000000000000006", "Áo thun dài tay bé trai cotton 8-30kg", 89000, 3100, 300, 7, "2026-07-10", (200, 200, 200)),
    ("9000000000000000007", "Váy công chúa bé gái 4-10 tuổi tay bồng", 199000, 1800, 900, 12, "2026-10-12", (230, 150, 190)),
    ("9000000000000000008", "Set áo len cardigan bé gái 5-12 tuổi", 169000, 700, 500, 10, "2026-10-02", (240, 200, 160)),
    ("9000000000000000009", "Áo khoác bomber nam nữ unisex người lớn form rộng", 259000, 5200, 700, 9, "2026-09-20", (30, 30, 30)),
    ("9000000000000000010", "Áo hoodie nữ form rộng Hàn Quốc", 179000, 4100, 350, 8, "2026-09-01", (180, 160, 200)),
    ("9000000000000000011", "Bộ đồ bơi bé trai siêu nhân 4-10 tuổi", 119000, 2600, 400, 15, "2026-06-01", (40, 150, 200)),
    ("9000000000000000012", "Combo 5 quần lót bé trai cotton 5-12 tuổi", 99000, 3900, 150, 14, "2026-05-01", (150, 190, 230)),
    ("9000000000000000013", "Bộ body cho bé sơ sinh 0-12 tháng", 79000, 2500, 600, 10, "2026-09-25", (250, 230, 200)),
    ("9000000000000000014", "Bộ quần áo bé trai 1-3 tuổi in hình gấu", 99000, 1500, 800, 9, "2026-10-08", (200, 170, 120)),
    ("9000000000000000015", "Áo gile chần bông bé trai 6-12 tuổi", 149000, 380, 950, 13, "2026-11-05", (90, 110, 70)),
    ("9000000000000000016", "Áo sơ mi kẻ caro bé trai đi học 5-11 tuổi", 119000, 260, 120, 8, "2026-08-20", (170, 60, 60)),
    ("9000000000000000017", "Bộ vest công tử bé trai dự tiệc 3-10 tuổi", 289000, 610, 1500, 10, "2026-10-25", (20, 20, 20)),
    ("9000000000000000018", "Quần short kaki bé trai 15-30kg", 69000, 12, 50, 6, "2026-11-10", (200, 180, 140)),
]


# (shop_id, điểm shop, số đánh giá shop). Shop thứ 3 điểm thấp → mọi sản phẩm của shop này bị loại.
# Tên trường trong dữ liệu giả là PHỎNG ĐOÁN (tài liệu công khai không liệt kê); chạy --probe để biết tên thật.
SHOPS = [("7000000000000000001", 4.8, 1200), ("7000000000000000002", 4.6, 300),
         ("7000000000000000003", 3.9, 800), ("7000000000000000004", 4.7, 250)]


def _deep_mocks(rows: list[dict]) -> None:
    """Dữ liệu giả cho video/rank, product/detail, shop/detail, khác nhau theo từng sản phẩm (by_id)."""
    videos, details = {}, {}
    for i, r in enumerate(rows):
        pid, price = r["product_id"], r["unit_price"]
        k = int(pid[-2:])
        cvr = [0.001, 0.003, 0.006, 0.002, 0.004][k % 5]          # đơn / view
        base_views = 3000 if k == 6 else 40000                     # sp 06: mọi video < 5.000 view → ước tính thô
        n_vid = 3 + k % 4
        videos[pid] = [{"video_id": f"{pid[-4:]}{j:02d}", "video_title": f"video giả {j}",
                        "belonged_creator_id": f"c{(k * 7 + j) % (2 + k % 9)}",
                        "views": base_views * (j + 1), "revenue": round(base_views * (j + 1) * cvr * price),
                        "digg_count": 100 * j} for j in range(n_vid)]
        details[pid] = {"product_id": pid, "product_shop_id": r["seller_id"],
                        "review_count": 5 if k == 8 else 40 + 13 * k,
                        "review_with_image_count": 1 if k == 15 else 4 + k,
                        "creator_count": 3 + (k * 5) % 30}
    shops = {sid: {"shop_id": sid, "shop_rating": rating, "review_count": n} for sid, rating, n in SHOPS}
    for name, data in [("tiktok_video_rank", videos), ("tiktok_product_detail", details),
                       ("tiktok_shop_detail", shops)]:
        (MOCK_DIR / f"{name}.json").write_text(json.dumps({"success": True, "data": None, "by_id": data},
                                                          ensure_ascii=False, indent=2), encoding="utf-8")


def _font(size):
    for f in ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf"):
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def _image(path: Path, name: str, color) -> None:
    im = Image.new("RGB", (600, 600), (245, 245, 245))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([150, 140, 450, 470], 40, fill=color)          # thân áo
    d.rectangle([90, 160, 160, 380], fill=color)                        # tay trái
    d.rectangle([440, 160, 510, 380], fill=color)                       # tay phải
    d.text((20, 15), "SẢN PHẨM GIẢ", font=_font(30), fill=(180, 30, 30))
    words, line, y = name.split(), "", 500
    for w in words:
        if len(line + w) > 34:
            d.text((20, y), line, font=_font(22), fill=(30, 30, 30)); y += 28; line = ""
        line += w + " "
    d.text((20, y), line, font=_font(22), fill=(30, 30, 30))
    im.save(path, quality=88)


def main() -> None:
    img_dir = MOCK_DIR / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for pid, name, price, sold, growth, comm, launch, color in PRODUCTS:
        img = img_dir / f"{pid}.jpg"
        _image(img, name, color)
        revenue = price * sold
        rows.append({
            "product_id": pid, "product_name": name, "unit_price": price, "sales_volumn": sold,
            "revenue": revenue, "revenue_growth_rate": growth, "commission_rate": comm,
            "video_revenue": round(revenue * (0.3 + (int(pid[-1]) % 6) / 10)),
            "launch_date": launch, "seller_name": "Shop giả " + pid[-2:],
            "seller_id": SHOPS[int(pid[-2:]) % len(SHOPS)][0],
            "master_image_url": f"images/{img.name}",      # tương đối với mock_data/: máy nào cũng dùng được
        })
    (MOCK_DIR / "tiktok_product_rank.json").write_text(
        json.dumps({"success": True, "data": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    _deep_mocks(rows)
    (MOCK_DIR / "credit_balance.json").write_text(
        json.dumps({"success": True, "data": {"totalRemain": 99.0, "mainRemain": 99.0}}), encoding="utf-8")
    (MOCK_DIR / "tiktok_product_images.json").write_text(
        json.dumps({"success": True, "data": {"images": []}}), encoding="utf-8")
    print(f"Đã tạo {len(rows)} sản phẩm giả ở {MOCK_DIR}")


if __name__ == "__main__":
    main()

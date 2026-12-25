"""Xếp hạng sản phẩm "win" theo HOA HỒNG DỰ KIẾN TRÊN 1.000 VIEW (theo tài liệu vận hành kênh).

    hh_tren_1000_view = Giá × %hoa_hồng × Tỷ_lệ_chuyển_đổi × (1 − Tỷ_lệ_hoàn) × 1000

- Tỷ lệ chuyển đổi (đơn / view): từ 5-10 video bán chạy nhất của sản phẩm (/tiktok/video/rank), bỏ video
  dưới `view_toi_thieu` view. Video của Kalodata KHÔNG có số đơn, nên số đơn của video = doanh thu video / giá.
  Không có video đủ dữ liệu thì dùng giá trị mặc định và ghi nguồn "uoc_tinh_tho".
- Tỷ lệ hoàn: Kalodata không có. Đọc từ data/ty_le_hoan.csv (kênh tự ghi), chưa có thì dùng mặc định.

Điểm xếp hạng = hh_tren_1000_view × hệ số set (nếu tên là set/bộ/combo/anh em/gia đình).
Mọi ngưỡng nằm trong config.json → "TIM_WIN" (thiếu khóa nào thì lấy DEFAULTS bên dưới).

Các trường đánh giá / số creator: tài liệu công khai KHÔNG liệt kê. Code tìm theo danh sách tên có thể có;
không thấy trường nào thì KHÔNG lọc theo tiêu chí đó và ghi vào cột ghi_chu (không tự bịa số).
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

from models.safety import product_violation

DEFAULTS = {
    "top_deep": 8,                          # số sản phẩm được phân tích sâu (bước 2)
    "so_video_toi_da": 10,                  # số video bán chạy lấy cho mỗi sản phẩm
    "view_toi_thieu": 5000,                 # video ít view hơn bị bỏ (tránh số ảo)
    "ty_le_chuyen_doi_mac_dinh": 0.002,     # 0,2% đơn/view khi không có dữ liệu video
    "ty_le_hoan_mac_dinh": 0.10,
    "file_ty_le_hoan": "data/ty_le_hoan.csv",
    "he_so_set": 1.15,
    "tu_set": ["set", "bộ", "combo", "anh em", "gia đình"],
    "diem_shop_toi_thieu": 4.5,             # thang 5
    "so_danh_gia_shop_toi_thieu": 50,
    "so_danh_gia_sp_toi_thieu": 10,
    "so_danh_gia_co_anh_toi_thieu": 3,
    "dang_len_tang_truong_toi_thieu": 100,  # revenue_growth_rate (%)
    "dang_len_creator_toi_da": 10,
    "credit_moi_lan": [0.2, 0.4],
}

# Tên trường có thể có trong /product/detail và /shop/detail (chưa xác minh với API thật)
F_PRODUCT_REVIEWS = ("product_review_count", "review_count", "reviews_count", "product_review_count", "rating_count", "review_num")
F_IMAGE_REVIEWS = ("review_with_image_count", "image_review_count", "review_image_count",
                   "pic_review_count", "media_review_count", "review_with_media_count")
F_SHOP_RATING = ("shop_rating", "shop_score", "rating", "star_rating", "avg_rating")
F_SHOP_REVIEWS = ("shop_review_count", "review_count", "rating_count", "reviews_count")
F_CREATORS = ("creator_number", "creator_count", "creator_num", "related_creator_count", "affiliate_creator_count",
              "creator_cnt", "total_creator_count")
F_SHOP_ID = ("product_shop_id", "shop_id", "seller_id")

CSV_COLS = ["hang", "diem_xep_hang", "product_id", "ten", "gia", "hoa_hong_pct", "ty_le_chuyen_doi",
            "nguon_ty_le_chuyen_doi", "ty_le_hoan", "nguon_ty_le_hoan", "hh_tren_1000_view", "da_ban",
            "tang_truong", "so_creator", "dang_len", "la_set", "shop", "ly_do_loai", "ghi_chu"]


def settings(cfg: dict | None = None) -> dict:
    s = dict(DEFAULTS)
    s.update((cfg or {}).get("TIM_WIN") or {})
    return s


def num(x) -> float | None:
    try:
        if x is None or x == "":
            return None
        return float(str(x).replace(",", "").rstrip("%"))
    except (TypeError, ValueError):
        return None


def find_field(obj, names: tuple[str, ...]):
    """Tìm giá trị số của trường đầu tiên có trong `names` (theo thứ tự ưu tiên), kể cả trong dict lồng nhau.
    Trả về (tên trường, giá trị) hoặc (None, None)."""
    def walk(o, depth=0):
        if isinstance(o, dict):
            yield o
            if depth < 3:
                for v in o.values():
                    yield from walk(v, depth + 1)
    dicts = list(walk(obj))
    for name in names:
        for d in dicts:
            if name in d and num(d[name]) is not None:
                return name, num(d[name])
    return None, None


def is_set(name: str, words: list[str]) -> bool:
    """Tên có chữ set/bộ/combo/anh em/gia đình (khớp nguyên từ, giữ dấu: "bộ" khác "bo")."""
    low = (name or "").lower()
    return any(re.search(rf"(?<!\w){re.escape(w.lower())}(?!\w)", low) for w in words)


def pre_score(row: dict) -> float:
    """Xếp sơ bộ ở bước 1: giá × %hoa hồng × số đơn (≈ tổng hoa hồng đã chi)."""
    return (num(row.get("unit_price")) or 0) * (num(row.get("commission_rate")) or 0) / 100 \
        * (num(row.get("sales_volumn")) or 0)


def video_orders(v: dict, price: float) -> float:
    """Số đơn của 1 video: dùng sales_volumn nếu Kalodata trả về, không thì doanh thu video / giá."""
    s = num(v.get("sales_volumn"))
    if s is not None:
        return s
    rev = num(v.get("revenue")) or 0
    return rev / price if price > 0 else 0.0


def conversion(videos: list[dict], price: float, min_views: float, max_videos: int) -> tuple[float | None, int]:
    """(đơn/view, số video dùng). Bỏ video ít view; lấy `max_videos` video bán chạy nhất; tổng đơn / tổng view."""
    ok = [v for v in videos if (num(v.get("views")) or 0) >= min_views]
    ok.sort(key=lambda v: video_orders(v, price), reverse=True)
    ok = ok[:max_videos]
    views = sum(num(v.get("views")) or 0 for v in ok)
    if not ok or views <= 0:
        return None, 0
    return sum(video_orders(v, price) for v in ok) / views, len(ok)


def load_refunds(path: Path | str) -> dict[str, float]:
    """data/ty_le_hoan.csv: product_id, ty_le_hoan (0.12 hoặc 12 hoặc 12%). Dòng hỏng thì bỏ qua."""
    p = Path(path)
    out = {}
    if not p.exists():
        return out
    with open(p, newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            pid, v = (r.get("product_id") or "").strip(), num(r.get("ty_le_hoan"))
            if pid and v is not None:
                out[pid] = v / 100 if v > 1 else v
    return out


def hh_per_1000(price: float, commission_pct: float, cvr: float, refund: float) -> float:
    return price * (commission_pct / 100) * cvr * (1 - refund) * 1000


def _rating5(v: float | None) -> float | None:
    """Đưa điểm về thang 5 (nếu API trả thang 100, ví dụ 96 = 96% đánh giá tốt)."""
    return None if v is None else (v / 20 if v > 5 else v)


def review_check(detail: dict, shop: dict, s: dict) -> tuple[list[str], list[str]]:
    """(lý do loại, ghi chú thiếu dữ liệu). Chỉ lọc theo trường thật sự có trong dữ liệu."""
    reasons, missing = [], []
    checks = [
        (shop, F_SHOP_RATING, "diem_shop_toi_thieu", "điểm shop", True),
        (shop, F_SHOP_REVIEWS, "so_danh_gia_shop_toi_thieu", "số đánh giá shop", False),
        (detail, F_PRODUCT_REVIEWS, "so_danh_gia_sp_toi_thieu", "số đánh giá sản phẩm", False),
        (detail, F_IMAGE_REVIEWS, "so_danh_gia_co_anh_toi_thieu", "số đánh giá có ảnh", False),
    ]
    for data, names, key, label, is_rating in checks:
        field, val = find_field(data, names) if data else (None, None)
        if field is None:
            missing.append(f"không có {label}")
            continue
        val = _rating5(val) if is_rating else val
        if val == 0 and not is_rating:
            # Dữ liệu thật 03/12: product_review_count = 0 ở 4/6 sản phẩm đã bán 88-362 đơn → Kalodata chưa thu
            # thập, không phải "không có đánh giá". Không loại, chỉ ghi chú.
            missing.append(f"Kalodata báo 0 {label} (có thể chưa thu thập)")
            continue
        if val < float(s[key]):
            reasons.append(f"{label} {val:g} < {s[key]}")
    return reasons, missing


def creator_count(detail: dict, videos: list[dict], page_size: int) -> tuple[int | None, str]:
    """Số creator đang bán: lấy từ product/detail nếu có; không thì đếm creator khác nhau trong danh sách video
    (nếu danh sách đầy trang thì thực tế còn nhiều hơn → coi là không biết)."""
    field, v = find_field(detail, F_CREATORS) if detail else (None, None)
    if field:
        return int(v), "detail"
    ids = {str(x.get("belonged_creator_id") or x.get("belonged_creator_handle") or "") for x in videos} - {""}
    if ids and len(videos) < page_size:
        return len(ids), "video"
    return (len(ids) if ids else None), ("video_toi_thieu" if ids else "khong_co")


def step1(rows: list[dict], s: dict, *, is_child: bool, min_sales: int = 0, price: tuple | None = None,
          min_commission: float | None = None, name_has: list[str] | None = None,
          extra_excluded: list[str] | None = None) -> tuple[list[dict], list[dict]]:
    """Lọc tại máy (không tốn credit) và xếp sơ bộ. Trả về (giữ lại đã xếp, bị loại kèm ly_do_loai)."""
    kept, rejected = [], []
    for r in rows:
        name = r.get("product_name") or ""
        bad = product_violation(name, is_child, extra_excluded)
        p, c = num(r.get("unit_price")) or 0, num(r.get("commission_rate")) or 0
        reason = None
        if bad:
            reason = f"an toàn trẻ em: '{bad}'" if is_child else f"từ bị loại: '{bad}'"
        elif (num(r.get("sales_volumn")) or 0) < min_sales:
            reason = f"bán dưới {min_sales}"
        elif price and not (price[0] <= p <= price[1]):
            reason = "ngoài khoảng giá"
        elif min_commission is not None and c < min_commission:
            reason = f"hoa hồng dưới {min_commission:g}%"
        elif name_has and not any(w.lower() in name.lower() for w in name_has):
            reason = "tên không chứa từ cần tìm"
        if reason:
            rejected.append(base_row(r) | {"ly_do_loai": reason})
        else:
            kept.append(r)
    kept.sort(key=pre_score, reverse=True)
    return kept, rejected


def base_row(r: dict) -> dict:
    return {"product_id": str(r.get("product_id")), "ten": r.get("product_name") or "",
            "gia": num(r.get("unit_price")), "hoa_hong_pct": num(r.get("commission_rate")),
            "da_ban": num(r.get("sales_volumn")), "tang_truong": num(r.get("revenue_growth_rate")),
            "shop": r.get("seller_name") or ""}


def shop_id_of(row: dict, detail: dict) -> str | None:
    for src in (row, detail or {}):
        for k in F_SHOP_ID:
            if src.get(k):
                return str(src[k])
    return None


def evaluate(row: dict, videos: list[dict] | None, detail: dict | None, shop: dict | None,
             refunds: dict[str, float], s: dict, notes: list[str] | None = None) -> dict:
    """Tính đủ các cột cho 1 sản phẩm đã phân tích sâu."""
    out = base_row(row)
    videos = videos or []
    price, comm = out["gia"] or 0, out["hoa_hong_pct"] or 0
    cvr, n_used = conversion(videos, price, s["view_toi_thieu"], s["so_video_toi_da"])
    if cvr is None:
        cvr, cvr_src = float(s["ty_le_chuyen_doi_mac_dinh"]), "uoc_tinh_tho"
    else:
        cvr_src = "that"
    pid = out["product_id"]
    refund, ref_src = (refunds[pid], "kenh") if pid in refunds else (float(s["ty_le_hoan_mac_dinh"]), "mac_dinh")
    hh = hh_per_1000(price, comm, cvr, refund)
    la_set = is_set(out["ten"], s["tu_set"])
    n_creator, c_src = creator_count(detail or {}, videos, s["so_video_toi_da"])
    growth = out["tang_truong"] or 0
    few = n_creator is not None and c_src in ("detail", "video") and n_creator <= s["dang_len_creator_toi_da"]
    reasons, missing = review_check(detail or {}, shop or {}, s)
    notes = list(notes or [])
    if cvr_src == "that":
        notes.append(f"chuyển đổi từ {n_used} video")
    if c_src == "video_toi_thieu":
        notes.append(f"creator ≥{n_creator} (đếm từ video, chưa đủ)")
    if missing:
        notes.append("; ".join(missing))
    return out | {
        "ty_le_chuyen_doi": round(cvr, 6), "nguon_ty_le_chuyen_doi": cvr_src,
        "ty_le_hoan": round(refund, 4), "nguon_ty_le_hoan": ref_src,
        "hh_tren_1000_view": round(hh), "so_creator": "" if n_creator is None else n_creator,
        "dang_len": "có" if growth >= s["dang_len_tang_truong_toi_thieu"] and few else "không",
        "la_set": "có" if la_set else "không",
        "diem_xep_hang": round(hh * (float(s["he_so_set"]) if la_set else 1.0)),
        "ly_do_loai": "; ".join(reasons), "ghi_chu": " | ".join(notes),
    }


def rank(evaluated: list[dict]) -> list[dict]:
    """Sản phẩm đạt xếp theo điểm (có số hạng), sản phẩm bị loại ở cuối (không có hạng)."""
    ok = sorted((r for r in evaluated if not r["ly_do_loai"]), key=lambda r: r["diem_xep_hang"], reverse=True)
    bad = [r for r in evaluated if r["ly_do_loai"]]
    for i, r in enumerate(ok, 1):
        r["hang"] = i
    for r in bad:
        r["hang"] = ""
    return ok + bad


def write_csv(rows: list[dict], path: Path, cols: list[str] = CSV_COLS) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

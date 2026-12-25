"""Bước 1 của tool: tìm sản phẩm "win" trên Kalodata, xếp theo HOA HỒNG DỰ KIẾN TRÊN 1.000 VIEW.

Công thức và ngưỡng: xem kalodata/winners.py và config.json → "TIM_WIN".

Ví dụ:
  python find_winners.py --credit                                  # xem số credit còn lại
  python find_winners.py --find-category "áo"                      # tìm mã danh mục
  python find_winners.py --mock                                    # chạy thử bằng dữ liệu giả, không tốn credit
  python find_winners.py --category 802952 803336 --price 80000-300000 --min-commission 8
  python find_winners.py --category 802952 --deep 5 --top 3 --images --yes
  python find_winners.py --probe 1736886352969303954               # xem các trường thật của detail/video

Tiết kiệm credit:
  Bước 1: gọi product/rank 1 lần, lọc tại máy, xếp sơ bộ theo giá × %hoa hồng × số đơn.
  Bước 2: chỉ gọi video/rank + product/detail + shop/detail cho top --deep sản phẩm (mặc định 8).
  Trước khi gọi API sẽ in số lần gọi + credit ước tính và hỏi xác nhận (--yes để bỏ qua).
  Kết quả API lưu theo ngày ở cache/kalodata_api/<ngày>/, chạy lại trong ngày không tốn credit.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import urllib.request
from datetime import date, datetime
from pathlib import Path

from core.config import ROOT, load_config
from kalodata import winners as W
from kalodata_client import KaloError, KalodataClient

MOCK_DIR = ROOT / "kalodata" / "mock_data"
PROBE_DIR = ROOT / "cache" / "kalodata_probe"


# ---- Điểm "win" CŨ: chỉ còn dùng cho tab Tìm sản phẩm / Chạy hàng loạt trên giao diện (kalodata/search.py) ----
WEIGHTS = {"growth": 0.30, "sales": 0.25, "video_share": 0.20, "commission": 0.15, "fresh": 0.10}


def pct_rank(values: list[float]) -> list[float]:
    """Đổi giá trị thành thứ hạng 0..1 trong lô (không bị lệch vì số quá lớn)."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    n = max(len(values) - 1, 1)
    for r, i in enumerate(order):
        ranks[i] = r / n
    return ranks


def days_since(s: str | None) -> float:
    try:
        return (date.today() - datetime.strptime((s or "")[:10], "%Y-%m-%d").date()).days
    except ValueError:
        return 365


def score_products(rows: list[dict], min_sales: int) -> list[dict]:
    rows = [r for r in rows if float(r.get("sales_volumn") or 0) >= min_sales]
    if not rows:
        return []
    f = lambda k: [float(r.get(k) or 0) for r in rows]  # noqa: E731
    growth = pct_rank(f("revenue_growth_rate"))
    sales = pct_rank([math.log1p(x) for x in f("sales_volumn")])
    commission = pct_rank(f("commission_rate"))
    video_share = pct_rank([float(r.get("video_revenue") or 0) / float(r.get("revenue") or 1) for r in rows])
    fresh = pct_rank([-days_since(r.get("launch_date")) for r in rows])
    for i, r in enumerate(rows):
        parts = {"growth": growth[i], "sales": sales[i], "video_share": video_share[i],
                 "commission": commission[i], "fresh": fresh[i]}
        r["win_score"] = round(100 * sum(WEIGHTS[k] * v for k, v in parts.items()), 1)
        r["video_share"] = round(float(r.get("video_revenue") or 0) / float(r.get("revenue") or 1), 2)
    return sorted(rows, key=lambda r: r["win_score"], reverse=True)


def download(url: str, dest: Path) -> bool:
    try:
        if not url.startswith("http"):          # ảnh giả (đường dẫn trên máy)
            dest.write_bytes(Path(url).read_bytes())
            return True
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            dest.write_bytes(resp.read())
        return True
    except Exception as e:  # ảnh lỗi thì bỏ qua, không dừng cả lô
        print(f"  ! Không tải được {url[:70]}...: {e}")
        return False


def parse_range(text: str | None) -> tuple[float, float] | None:
    if not text or "-" not in text:
        return None
    a, b = text.split("-", 1)
    return float(a), float(b)


def confirm(n_calls: int, s: dict, yes: bool, what: str) -> bool:
    lo, hi = s["credit_moi_lan"]
    if n_calls == 0:
        print("Mọi dữ liệu cần dùng đã có trong cache hôm nay: không tốn credit.")
        return True
    print(f"{what}: tối đa {n_calls} lần gọi API, khoảng {n_calls * lo:.1f}-{n_calls * hi:.1f} credit.")
    if yes:
        return True
    try:
        return input("Tiếp tục? (y/n): ").strip().lower() in ("y", "yes", "c", "co", "có")
    except EOFError:
        print("Không có ai trả lời (chạy tự động?). Thêm --yes nếu muốn chạy luôn.")
        return False


def key_tree(obj, prefix="", depth=0) -> list[str]:
    """Liệt kê TÊN trường (kèm kiểu) của một phản hồi, để biết API thật trả về gì."""
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            t = type(v).__name__
            out.append(f"{prefix}{k}: {t}" + (f" = {v}" if isinstance(v, (int, float)) else ""))
            if depth < 2:
                out += key_tree(v, prefix + "  ", depth + 1)
    elif isinstance(obj, list) and obj:
        out.append(f"{prefix}[{len(obj)} phần tử], phần tử đầu:")
        out += key_tree(obj[0], prefix + "  ", depth + 1)
    return out


def probe(kc: KalodataClient, pid: str, shop_id: str | None, s: dict, yes: bool) -> int:
    n = 3 - sum(kc.is_cached(p, b) for p, b in [("/tiktok/video/rank", kc.body_video_rank(pid)),
                                                  ("/tiktok/product/detail", kc.body_product_detail(pid))])
    if not kc.mock_dir and not confirm(n, s, yes, "Xem trường dữ liệu thật"):
        return 0
    PROBE_DIR.mkdir(parents=True, exist_ok=True)
    results = {}
    for name, fn in [("video_rank", lambda: kc.video_rank_for_product(pid)),
                     ("product_detail", lambda: kc.product_detail(pid))]:
        try:
            results[name] = fn()
        except KaloError as e:
            results[name] = {"LOI": str(e)}
    shop_id = shop_id or W.shop_id_of({}, results.get("product_detail") or {})
    if shop_id:
        try:
            results["shop_detail"] = kc.shop_detail(shop_id)
        except KaloError as e:
            results["shop_detail"] = {"LOI": str(e)}
    else:
        print("Không tìm thấy shop_id trong product/detail: thêm --shop <seller_id> lấy từ product/rank.")
    for name, data in results.items():
        f = PROBE_DIR / f"{pid}_{name}.json"
        f.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n=== {name} (lưu ở {f}) ===")
        print("\n".join(key_tree(data)) or "(rỗng)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Tìm sản phẩm win trên Kalodata (hoa hồng dự kiến / 1.000 view)")
    ap.add_argument("--credit", action="store_true", help="Chỉ xem số credit còn lại")
    ap.add_argument("--find-category", metavar="TU_KHOA", help="Tìm mã danh mục theo từ khóa")
    ap.add_argument("--probe", metavar="PRODUCT_ID", help="Gọi detail/video 1 sản phẩm, in tên các trường thật")
    ap.add_argument("--shop", help="shop_id (= seller_id trong product/rank) dùng cho --probe")
    ap.add_argument("--category", nargs="*", help="Mã danh mục (category_ids)")
    ap.add_argument("--keyword", help="Từ khóa sản phẩm, ví dụ 'áo thun bé trai'")
    ap.add_argument("--range", default="last7Day", help="lastDay | last7Day | last30Day")
    ap.add_argument("--price", help="Khoảng giá, ví dụ 80000-300000 (gửi API và lọc lại tại máy)")
    ap.add_argument("--min-commission", type=float, help="Hoa hồng tối thiểu %% (lọc tại máy)")
    ap.add_argument("--pool", type=int, default=50, help="Số sản phẩm lấy ở bước 1 (tối đa 100)")
    ap.add_argument("--name-has", nargs="*", metavar="TU", help="Chỉ giữ sản phẩm có tên chứa 1 trong các từ")
    ap.add_argument("--min-sales", type=int, default=20, help="Bỏ sản phẩm bán ít hơn số này")
    ap.add_argument("--deep", type=int, help="Số sản phẩm phân tích sâu ở bước 2 (mặc định theo config, 8)")
    ap.add_argument("--top", type=int, default=5, help="Số sản phẩm đạt được tải ảnh (với --images)")
    ap.add_argument("--images", action="store_true", help="Tải ảnh các sản phẩm đạt đứng đầu")
    ap.add_argument("--nguoi-lon", action="store_true",
                    help="Tìm cho model NGƯỜI LỚN. Mặc định coi là model trẻ em: luôn loại đồ bơi, đồ lót, đồ ngủ hở…")
    ap.add_argument("--yes", action="store_true", help="Không hỏi xác nhận trước khi gọi API")
    ap.add_argument("--out", default="output", help="Thư mục kết quả")
    ap.add_argument("--mock", nargs="?", const=str(MOCK_DIR), help="Chạy bằng dữ liệu giả, không gọi API")
    a = ap.parse_args()

    cfg = load_config()
    s = W.settings(cfg)
    kcfg = cfg.get("KALODATA") or {}
    cache = None if a.mock else ROOT / "cache" / "kalodata_api" / date.today().strftime("%Y%m%d")
    try:
        kc = KalodataClient(region=kcfg.get("region", "VN"), language=kcfg.get("language", "vi-VN"),
                            currency=kcfg.get("currency", "VND"),
                            mock_dir=Path(a.mock) if a.mock else None, cache_dir=cache)
        if a.credit:
            print(json.dumps(kc.credit_balance(), ensure_ascii=False, indent=2))
            return 0
        if a.find_category:
            for c in kc.search_category(a.find_category):
                print(c.get("id"), "|", c.get("name"))
            return 0
        if a.probe:
            return probe(kc, a.probe, a.shop, s, a.yes)
        return run(kc, a, s)
    except KaloError as e:
        print("Lỗi:", e)
        return 1


def run(kc: KalodataClient, a, s: dict) -> int:
    deep = a.deep if a.deep is not None else int(s["top_deep"])
    is_child = not a.nguoi_lon
    rank_body = kc.body_product_rank(date_range=a.range, page_size=a.pool, category_ids=a.category,
                                     keyword=a.keyword, price_range=a.price)
    filt = dict(is_child=is_child, min_sales=a.min_sales, price=parse_range(a.price),
                min_commission=a.min_commission, name_has=a.name_has)

    # ---- ước tính số lần gọi, hỏi xác nhận ----
    if not a.mock:
        n = 0 if kc.is_cached("/tiktok/product/rank", rank_body) else 1
        if n == 0:   # đã có xếp hạng hôm nay → biết chính xác sản phẩm nào cần phân tích sâu
            kept, _ = W.step1(kc.product_rank(**_rank_kw(a)), s, **filt)
            for r in kept[:deep]:
                pid = str(r["product_id"])
                n += not kc.is_cached("/tiktok/video/rank", kc.body_video_rank(pid, s["so_video_toi_da"]))
                n += not kc.is_cached("/tiktok/product/detail", kc.body_product_detail(pid))
                sid = W.shop_id_of(r, {})
                n += not (sid and kc.is_cached("/tiktok/shop/detail", kc.body_shop_detail(sid)))
        else:
            n += deep * 3
        n += a.top if a.images else 0
        if not confirm(n, s, a.yes, f"Bước 1 (xếp hạng) + bước 2 (phân tích sâu {deep} sản phẩm)"):
            print("Đã dừng, không gọi API.")
            return 0

    # ---- bước 1 ----
    rows = kc.product_rank(**_rank_kw(a))
    kept, rejected = W.step1(rows, s, **filt)
    print(f"Bước 1: lấy {len(rows)} sản phẩm, còn {len(kept)} sau lọc tại máy, phân tích sâu {min(deep, len(kept))}.")

    # ---- bước 2 ----
    refunds = W.load_refunds(ROOT / s["file_ty_le_hoan"])
    shops: dict[str, dict] = {}
    evaluated = []
    for r in kept[:deep]:
        pid, notes = str(r["product_id"]), []
        videos, detail, shop = [], {}, {}
        try:
            videos = kc.video_rank_for_product(pid, s["so_video_toi_da"])
        except KaloError as e:
            notes.append(f"video/rank lỗi: {e}")
        try:
            detail = kc.product_detail(pid)
        except KaloError as e:
            notes.append(f"product/detail lỗi: {e}")
        sid = W.shop_id_of(r, detail)
        if sid:
            if sid not in shops:
                try:
                    shops[sid] = kc.shop_detail(sid)
                except KaloError as e:
                    shops[sid] = {}
                    notes.append(f"shop/detail lỗi: {e}")
            shop = shops[sid]
        else:
            notes.append("không có shop_id")
        evaluated.append(W.evaluate(r, videos, detail, shop, refunds, s, notes))
    ranked = W.rank(evaluated)

    out = Path(a.out)
    W.write_csv(ranked, out / "winners.csv")
    loai = rejected + [x for x in ranked if x["ly_do_loai"]]
    W.write_csv(loai, out / "loai_bo.csv", ["product_id", "ten", "gia", "hoa_hong_pct", "da_ban", "shop",
                                           "ly_do_loai"])
    (out / "winners.json").write_text(json.dumps(ranked, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n{'Hạng':>4} | {'HH/1000 view':>12} | {'Điểm':>8} | Nguồn CĐ     | Set   | Lên   | Tên")
    for x in ranked:
        print(f"{str(x['hang']):>4} | {x['hh_tren_1000_view']:>12,} | {x['diem_xep_hang']:>8,} | "
              f"{x['nguon_ty_le_chuyen_doi']:12} | {x['la_set']:5} | {x['dang_len']:5} | {x['ten'][:45]}"
              + (f"  ❌ {x['ly_do_loai']}" if x["ly_do_loai"] else ""))

    if a.images:
        by_id = {str(r["product_id"]): r for r in kept}
        for x in [x for x in ranked if not x["ly_do_loai"]][: a.top]:
            pdir = out / "products" / x["product_id"]
            pdir.mkdir(parents=True, exist_ok=True)
            try:
                urls = kc.product_images(x["product_id"])
            except KaloError as e:
                print(f"  ! {x['product_id']}: không lấy được bộ ảnh ({e}), chỉ tải ảnh chính.")
                urls = []
            urls = urls or [by_id[x["product_id"]].get("master_image_url")]
            for i, u in enumerate(u for u in urls if u):
                ext = ".webp" if "webp" in u.split("~")[-1] else ".jpg"
                download(u, pdir / f"{i:02d}{ext}")
            (pdir / "info.json").write_text(json.dumps(x, ensure_ascii=False, indent=2), encoding="utf-8")

    lo, hi = s["credit_moi_lan"]
    print(f"\nĐã lưu {out / 'winners.csv'} và {out / 'loai_bo.csv'} ({len(loai)} sản phẩm bị loại). "
          f"Gọi API thật {kc.calls} lần (~{kc.calls * lo:.1f}-{kc.calls * hi:.1f} credit), "
          f"dùng cache {kc.cache_hits} lần.")
    return 0


def _rank_kw(a) -> dict:
    return dict(date_range=a.range, page_size=a.pool, category_ids=a.category, keyword=a.keyword,
                price_range=a.price)


if __name__ == "__main__":
    sys.exit(main())

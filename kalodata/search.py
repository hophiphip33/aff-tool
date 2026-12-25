"""Tìm sản phẩm theo model: ước tính credit, gọi Kalodata (hoặc dữ liệu giả), lọc, chấm điểm, cache."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from core.config import ROOT, load_config
from core.errors import UserError
from find_winners import score_products
from kalodata.fit import fit_score
from kalodata_client import KaloError
from models.profile import Model
from models.safety import product_violation

MOCK_DIR = Path(__file__).parent / "mock_data"
CACHE_DIR = ROOT / "cache" / "kalodata"
CREDIT_PER_CALL = (0.2, 0.4)   # ước tính theo tài liệu (thực tế thường rẻ hơn)
W_WIN, W_FIT = 0.6, 0.4        # điểm tổng = 60% win + 40% phù hợp


@dataclass
class SearchParams:
    keywords: list[str] = field(default_factory=list)
    category_ids: list[str] = field(default_factory=list)
    price: str = ""            # "80000-300000"
    commission: str = ""       # ">=8"
    date_range: str = "last7Day"
    pool: int = 50
    min_sales: int = 20
    mock: bool = True


def _requests(p: SearchParams) -> list[dict]:
    """Các lần gọi product/rank cần thiết. Có danh mục: 1 lần. Không có: 1 lần mỗi từ khóa."""
    base = {"date_range": p.date_range, "page_size": min(int(p.pool), 100)}
    if p.category_ids:
        return [base | {"category_ids": list(p.category_ids)}]
    if p.keywords:
        return [base | {"keyword": k} for k in p.keywords]
    raise UserError("Cần ít nhất 1 từ khóa hoặc 1 mã danh mục để tìm.")


def _cache_file(req: dict, mock: bool) -> Path:
    cfg = load_config()["KALODATA"]
    key = json.dumps({"req": req, "mock": mock, **cfg}, sort_keys=True, ensure_ascii=False)
    return CACHE_DIR / date.today().strftime("%Y%m%d") / (hashlib.sha1(key.encode()).hexdigest()[:16] + ".json")


def plan(p: SearchParams) -> dict:
    reqs = _requests(p)
    uncached = [r for r in reqs if not _cache_file(r, p.mock).exists()]
    n = 0 if p.mock else len(uncached)
    limit = float(load_config().get("CREDIT_TOI_DA_MOI_LAN", 3))
    return {
        "calls": n, "total_requests": len(reqs), "cached": len(reqs) - len(uncached),
        "credit_lo": round(n * CREDIT_PER_CALL[0], 2), "credit_hi": round(n * CREDIT_PER_CALL[1], 2),
        "max_calls": int(limit // CREDIT_PER_CALL[1]), "over_limit": n * CREDIT_PER_CALL[1] > limit,
    }


def client(mock: bool):
    from kalodata_client import KalodataClient
    cfg = load_config()["KALODATA"]
    return KalodataClient(region=cfg["region"], language=cfg["language"], currency=cfg["currency"],
                          mock_dir=MOCK_DIR if mock else None)


def credit_remaining(mock: bool) -> float | None:
    data = client(mock).credit_balance() or {}
    v = data.get("totalRemain")
    return float(v) if v is not None else None


def _parse_range(text: str) -> tuple[float | None, float | None]:
    text = (text or "").replace(".", "").replace(",", "").replace(" ", "")
    if not text:
        return None, None
    for op in (">=", "<=", ">", "<"):
        if text.startswith(op):
            v = float(text[len(op):])
            return (v, None) if ">" in op else (None, v)
    if "-" in text:
        a, b = text.split("-", 1)
        return float(a) if a else None, float(b) if b else None
    v = float(text)
    return v, None


def _in_range(value, rng) -> bool:
    lo, hi = rng
    v = float(value or 0)
    return (lo is None or v >= lo) and (hi is None or v <= hi)


def fetch(p: SearchParams) -> tuple[list[dict], int, int]:
    """Lấy dữ liệu thô (từ cache nếu có). Trả về (rows, số lần gọi API, số lần lấy từ cache)."""
    rows, calls, from_cache = [], 0, 0
    kc = None
    seen = set()
    for req in _requests(p):
        cf = _cache_file(req, p.mock)
        if cf.exists():
            data = json.loads(cf.read_text(encoding="utf-8"))
            from_cache += 1
        else:
            kc = kc or client(p.mock)
            data = kc.product_rank(date_range=req["date_range"], page_size=req["page_size"],
                                   category_ids=req.get("category_ids"), keyword=req.get("keyword"),
                                   affiliate_only=True, need_image=1)
            calls += 0 if p.mock else 1
            cf.parent.mkdir(parents=True, exist_ok=True)
            cf.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        for r in data:
            pid = str(r.get("product_id"))
            if pid not in seen:
                seen.add(pid)
                rows.append(r)
    return rows, calls, from_cache


def search(model: Model, p: SearchParams) -> dict:
    """Trả về {'rows': [...đã chấm điểm...], 'excluded': [(tên, lý do)], 'calls', 'from_cache'}."""
    raw, calls, from_cache = fetch(p)
    excluded, kept = [], []
    extra = (model.data.get("tim_san_pham") or {}).get("tu_khoa_loai_tru", [])
    price_rng, comm_rng = _parse_range(p.price), _parse_range(p.commission)
    for r in raw:
        name = r.get("product_name") or ""
        bad = product_violation(name, model.is_child, extra)
        if bad:
            excluded.append((name, f"chứa '{bad}'" + (" (quy tắc trẻ em)" if model.is_child else "")))
            continue
        if not _in_range(r.get("unit_price"), price_rng):
            excluded.append((name, "ngoài khoảng giá")); continue
        if not _in_range(r.get("commission_rate"), comm_rng):
            excluded.append((name, "hoa hồng thấp hơn mức tối thiểu")); continue
        kept.append(dict(r))
    before = len(kept)
    scored = score_products(kept, p.min_sales)
    if len(scored) < before:
        excluded.append((f"{before - len(scored)} sản phẩm", f"bán dưới {p.min_sales} đơn"))
    for r in scored:
        r["fit_score"], r["fit_ly_do"] = fit_score(r.get("product_name") or "", model.data, model.is_child)
        r["tong_diem"] = round(W_WIN * r["win_score"] + W_FIT * r["fit_score"], 1)
    scored.sort(key=lambda r: r["tong_diem"], reverse=True)
    return {"rows": scored, "excluded": excluded, "calls": calls, "from_cache": from_cache,
            "raw_count": len(raw)}


def image_plan(n_products: int, mock: bool) -> dict:
    n = 0 if mock else n_products
    return {"calls": n, "credit_lo": round(n * CREDIT_PER_CALL[0], 2),
            "credit_hi": round(n * CREDIT_PER_CALL[1], 2)}


def product_image_urls(product: dict, mock: bool) -> list[str]:
    if mock:
        return [product.get("master_image_url")] if product.get("master_image_url") else []
    main = [product["master_image_url"]] if product.get("master_image_url") else []
    try:
        urls = client(False).product_images(str(product["product_id"]))
    except KaloError as e:
        # 1056 "Product images not found": Kalodata không có bộ ảnh → dùng ảnh chính từ kết quả tìm
        if "code 1056" in str(e) and main:
            return main
        raise
    return urls or main


def params_dict(p: SearchParams) -> dict:
    return asdict(p)

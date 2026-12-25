"""Client gọi Kalodata OpenAPI (chỉ dùng thư viện chuẩn của Python 3.9+).

Theo tài liệu chính thức: mọi endpoint dùng POST + JSON, key gửi trong header
`secret-key`. Base URL: https://www.kalodata.com/openapi/v1

Key đọc từ biến môi trường KALODATA_API_KEY hoặc file .env cạnh script.
KHÔNG ghi key trực tiếp vào code.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE_URL = "https://www.kalodata.com/openapi/v1"


class KaloError(Exception):
    pass


def load_env(path: Path | None = None) -> None:
    """Đọc file .env đơn giản (KEY=VALUE) vào biến môi trường nếu chưa có."""
    path = path or Path(__file__).with_name(".env")
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


class KalodataClient:
    def __init__(self, api_key: str | None = None, region: str = "VN",
                 language: str = "vi-VN", currency: str = "VND",
                 min_interval: float = 1.1, mock_dir: Path | None = None,
                 cache_dir: Path | None = None):
        load_env()
        self.api_key = api_key or os.environ.get("KALODATA_API_KEY")
        self.region, self.language, self.currency = region, language, currency
        self.min_interval = min_interval  # product/rank: tối đa 10 request / 10 giây
        self.mock_dir = mock_dir
        self.cache_dir = cache_dir        # có thì lưu kết quả, gọi lại cùng yêu cầu không tốn credit
        self.calls = 0                    # số lần gọi API THẬT (tốn credit)
        self.cache_hits = 0
        self._last = 0.0
        if not self.api_key and not mock_dir:
            raise KaloError("Chưa có KALODATA_API_KEY. Tạo file .env theo mẫu .env.example.")

    # ---- cache -----------------------------------------------------------
    def _cache_file(self, path: str, body: dict | None) -> Path | None:
        if not self.cache_dir:
            return None
        key = json.dumps({"p": path, "b": body or {}, "mock": bool(self.mock_dir)}, sort_keys=True,
                         ensure_ascii=False)
        return self.cache_dir / (path.strip("/").replace("/", "_") + "_" +
                                 hashlib.sha1(key.encode("utf-8")).hexdigest()[:16] + ".json")

    def is_cached(self, path: str, body: dict | None = None) -> bool:
        f = self._cache_file(path, body)
        return bool(f and f.exists())

    # ---- tầng HTTP -------------------------------------------------------
    def _request(self, path: str, body: dict | None = None, method: str = "POST"):
        cf = self._cache_file(path, body) if method == "POST" else None   # số dư credit: luôn lấy mới
        if cf and cf.exists():
            self.cache_hits += 1
            return json.loads(cf.read_text(encoding="utf-8"))
        data = self._fetch(path, body, method)
        if cf:
            cf.parent.mkdir(parents=True, exist_ok=True)
            cf.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return data

    def _fetch(self, path: str, body: dict | None, method: str):
        if self.mock_dir:  # chế độ chạy thử, không tốn credit
            f = self.mock_dir / (path.strip("/").replace("/", "_") + ".json")
            env = json.loads(f.read_text(encoding="utf-8"))
            by_id = env.get("by_id") or {}        # dữ liệu giả riêng cho từng product_id / shop_id
            for k in ("product_id", "shop_id"):
                if body and str(body.get(k)) in by_id:
                    return by_id[str(body[k])]
            data = env.get("data")
            for r in data if isinstance(data, list) else []:      # ảnh giả ghi đường dẫn tương đối
                u = r.get("master_image_url") or ""
                if u.startswith("images/"):
                    r["master_image_url"] = str(self.mock_dir / u)
            return data
        self.calls += 1

        wait = self.min_interval - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        url = BASE_URL + path
        data = json.dumps(body or {}).encode("utf-8") if method == "POST" else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Content-Type": "application/json;charset=UTF-8",
            "secret-key": self.api_key,
        })
        last_err = ""
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    raw = resp.read()
                break
            except urllib.error.HTTPError as e:
                raw = e.read()
                break
            except (urllib.error.URLError, TimeoutError) as e:
                last_err = str(e)
                time.sleep(1 + attempt)
        else:
            raise KaloError(f"Không kết nối được Kalodata: {last_err}")
        self._last = time.time()

        env = json.loads(raw)
        if env.get("success"):
            return env.get("data")
        msg, code = str(env.get("message") or ""), str(env.get("code"))
        if code == "501" and msg.lower().startswith("the key"):
            raise KaloError(f"Key bị từ chối: {msg}")
        if code == "2016":
            raise KaloError(f"Giới hạn gói/credit hoặc sai tham số: {msg}")
        raise KaloError(f"Lỗi Kalodata (code {code}): {msg}")

    def _base(self, date_range: str = "last7Day") -> dict:
        return {"region": self.region, "language": self.language,
                "currency": self.currency, "date_range": date_range}

    @staticmethod
    def _as_list(data) -> list:
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and isinstance(data.get("data"), list):
            return data["data"]
        return []

    # ---- endpoint --------------------------------------------------------
    def credit_balance(self):
        return self._request("/credit/balance", method="GET")

    def search_category(self, keyword: str) -> list:
        body = self._base() | {"keyword": keyword}
        return self._as_list(self._request("/tiktok/category/searchByKeyword", body))

    def product_rank(self, **kw) -> list:
        return self._as_list(self._request("/tiktok/product/rank", self.body_product_rank(**kw)))

    def body_product_rank(self, *, date_range="last7Day", sort="revenue_growth_rate",
                          page_size=50, page=1, category_ids=None, keyword=None,
                          price_range=None, commission=None, affiliate_only=True,
                          launch_date=None, need_image=1) -> dict:
        body = self._base(date_range) | {
            "sort_field": {"field": sort, "type": "DESC"},
            "page_size": min(page_size, 100),
            "page_number": page,
            "need_image": need_image,
            "need_extra": True,
        }
        if affiliate_only:
            body["is_affiliate"] = 1
        if category_ids:
            body["category_ids"] = list(category_ids)
        if keyword:
            body["keyword"] = keyword
        if price_range:
            body["unit_price_range"] = price_range
        if commission:
            body["commission_rate"] = commission
        if launch_date:
            body["launch_date"] = launch_date
        return body

    def product_images(self, product_id: str, tries: int = 4, wait: float = 15) -> list[str]:
        # Lần đầu gọi, Kalodata có thể trả code 1055 ("đang lấy ảnh, thử lại sau").
        for attempt in range(tries):
            try:
                data = self._request("/tiktok/product/images", {"product_id": product_id}) or {}
                return list(data.get("images") or [])
            except KaloError as e:
                if "code 1055" not in str(e) or attempt == tries - 1:
                    raise
                print(f"  ... Kalodata đang chuẩn bị ảnh, chờ {wait:.0f}s rồi thử lại")
                time.sleep(wait)
        return []

    def video_url(self, video_id: str) -> str | None:
        """Link tải video TikTok (link ký số, hết hạn sau ~5 phút).
        CHƯA THỬ với API thật: định dạng body đoán theo mẫu product/images ({product_id}).
        Đọc mọi chuỗi http trong data để không phụ thuộc tên trường."""
        data = self._request("/tiktok/video/url", {"video_id": str(video_id)})

        def find_url(x):
            if isinstance(x, str) and x.startswith("http"):
                return x
            if isinstance(x, dict):
                for k in ("url", "play_url", "download_url", "video_url"):
                    if isinstance(x.get(k), str) and x[k].startswith("http"):
                        return x[k]
                for v in x.values():
                    u = find_url(v)
                    if u:
                        return u
            if isinstance(x, list):
                for v in x:
                    u = find_url(v)
                    if u:
                        return u
            return None
        return find_url(data)

    # Tên tham số theo mã nguồn skill cộng đồng sailtonight/kalodata-skill (trang tài liệu chính thức chặn
    # truy cập tự động): video/rank lọc theo `product_id` (1 giá trị), detail nhận 1 id + `need_extra: true`.
    def body_video_rank(self, product_id: str, page_size: int = 10, date_range: str = "last30Day") -> dict:
        return self._base(date_range) | {"product_id": str(product_id), "page_size": page_size,
                                         "page_number": 1, "need_extra": True,
                                         "sort_field": {"field": "revenue", "type": "DESC"}}

    def body_product_detail(self, product_id: str, date_range: str = "last30Day") -> dict:
        return self._base(date_range) | {"product_id": str(product_id), "need_extra": True}

    def body_shop_detail(self, shop_id: str, date_range: str = "last30Day") -> dict:
        return self._base(date_range) | {"shop_id": str(shop_id), "need_extra": True}

    def video_rank_for_product(self, product_id: str, page_size=10) -> list:
        """Video bán chạy nhất của 1 sản phẩm (xếp theo doanh thu). Theo skill, video KHÔNG có trường số đơn,
        chỉ có `revenue`, `views`, `belonged_creator_id`…"""
        return self._as_list(self._request("/tiktok/video/rank", self.body_video_rank(product_id, page_size)))

    def product_detail(self, product_id: str) -> dict:
        data = self._request("/tiktok/product/detail", self.body_product_detail(product_id))
        return data if isinstance(data, dict) else {}

    def shop_detail(self, shop_id: str) -> dict:
        data = self._request("/tiktok/shop/detail", self.body_shop_detail(shop_id))
        return data if isinstance(data, dict) else {}

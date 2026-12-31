"""Tìm sản phẩm theo tiêu chí người dùng chốt 31/12/2026: quần áo HỌA TIẾT boy phố + phụ kiện (giày, dép, mũ), giá DƯỚI 600k.

.venv\\Scripts\\python.exe tim_boy_pho.py [số món]            tìm, ghi output/boy_pho.json + ảnh xem nhanh (tốn credit Kalodata)
.venv\\Scripts\\python.exe tim_boy_pho.py --dang [số thứ tự bỏ]  đăng kết quả vừa tìm lên app, bỏ các món có số thứ tự đó
"""
import io
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from core import chon_app as ca
from core.batch import done_product_ids
from core.config import load_config

ROOT = Path(__file__).parent
OUT = ROOT / "output" / "boy_pho.json"
GIA = (50_000, 600_000)
MIN_BAN, MIN_HH = 20, 5
TY_LE = {"giay": 0.25, "mu": 0.15}      # còn lại là quần áo họa tiết
TU_KHOA = ["áo khoác bomber nam họa tiết", "áo thun nam boy phố in hình", "hoodie nam graffiti", "áo sơ mi nam họa tiết",
           "áo khoác nam thêu rồng", "quần jean nam thêu họa tiết", "áo nỉ nam in hình vintage", "áo khoác jean nam họa tiết",
           "giày sneaker nam boy phố", "giày thể thao nam đế cao", "dép nam boy phố", "dép sục nam",
           "mũ lưỡi trai nam thêu", "mũ bucket nam họa tiết", "mũ len nam"]
# Đồ trẻ em, đồ nữ, đồ lót, thương hiệu lớn (dễ là hàng nhái), nhân vật có bản quyền, người thật
BAD = re.compile(
    r"bé (trai|gái)|trẻ em|cho bé|sơ sinh|\bnữ tính|váy|đầm|áo dài|đồ ngủ|pijama|lót|gucci|louis|\blv\b|dior|chanel|nike|"
    r"adidas|jordan|supreme|balenciaga|burberry|versace|d&g|dolce|philip|plein|essentials|stussy|bape|chrome hearts|"
    r"off.?white|puma|converse|vans|crocs|new balance|\bnb\b|moncler|north face|lacoste|mlb|\bny\b|yankees|\bla\b|naruto|luffy|"
    r"one piece|goku|dragon ball|marvel|batman|spider|nhện|disney|mickey|pokemon|labubu|messi|ronaldo|doraemon|kuromi|"
    r"hello kitty|anime|rep ?1|siêu cấp|1:1|like auth|túi xách|(dép|giày|mũ|nón|áo|quần)( \w+){0,2} nữ(?! nam)|cao gót|tùng|"
    r"jack|bảo hiểm|bảo hộ|fullface|dây giày|xịt|chai |vệ sinh|sáp", re.I)
HOA_TIET = re.compile(
    r"thêu|h[oọ]a ti[eế]t|hoạ tiết|hình in|in hình|in chữ|graphic|graffiti|rồng|hổ|sư tử|đại bàng|cá chép|samurai|sukajan|varsity|"
    r"patch|bandana|paisley|loang|tie ?dye|đầu lâu|skull|ngôi sao|star|lửa|tia sét|racing|y2k|vintage|hip ?hop|boy ?phố|street", re.I)
GIAY = re.compile(r"\bgiày|giầy|\bdép|sneaker|\bboot|sục|sandal", re.I)
MU = re.compile(r"\bmũ|\bnón|bucket|snapback|beanie", re.I)
QUAN_AO = re.compile(r"\báo\b|quần|bomber|hoodie|jacket|\bset\b|\bbộ\b", re.I)


def num(x) -> float:
    try:
        return float(str(x).replace("%", "").replace(",", ""))
    except ValueError:
        return 0.0


def kind(name: str) -> str:
    """'giay' | 'mu' | 'quan_ao' | ''. Áo hoodie "có mũ" vẫn là quần áo; quần áo phải có họa tiết."""
    if QUAN_AO.search(name):
        return "quan_ao" if HOA_TIET.search(name) else ""
    return "giay" if GIAY.search(name) else "mu" if MU.search(name) else ""


def keep(p: dict) -> bool:
    name = p.get("product_name") or ""
    if BAD.search(name) or not GIA[0] <= num(p.get("unit_price")) < GIA[1]:
        return False
    if num(p.get("sales_volumn")) < MIN_BAN or num(p.get("commission_rate")) < MIN_HH:
        return False
    return bool(kind(name))


def score(p: dict) -> float:
    """Tiền hoa hồng mỗi đơn × căn bậc hai số đã bán."""
    return num(p["unit_price"]) * num(p["commission_rate"]) / 100 * num(p["sales_volumn"]) ** 0.5


def choose(rows: list[dict], skip: set[str], n: int) -> list[dict]:
    good = sorted((p for p in rows if str(p["product_id"]) not in skip and keep(p)), key=score, reverse=True)
    by = {k: [p for p in good if kind(p["product_name"]) == k] for k in ("quan_ao", "giay", "mu")}
    small = [p for k, part in TY_LE.items() for p in by[k][:round(n * part)]]
    return by["quan_ao"][:n - len(small)] + small


def on_app() -> set[str]:
    req = urllib.request.Request(ca.app_url() + "/api/kho", headers={"User-Agent": "AppVideoAI-Tool"})
    return {s["ma"] for s in json.loads(urllib.request.urlopen(req, timeout=30).read())["sanPham"]}


def sheet(rows: list[dict]) -> None:
    from PIL import Image, ImageDraw

    def pic(p):
        try:
            req = urllib.request.Request(p["master_image_url"], headers={"User-Agent": "Mozilla/5.0"})
            im = Image.open(io.BytesIO(urllib.request.urlopen(req, timeout=20).read())).convert("RGB")
            im.thumbnail((330, 330))
            return im
        except Exception:
            return Image.new("RGB", (330, 330), "gray")
    with ThreadPoolExecutor(12) as ex:
        pics = list(ex.map(pic, rows))
    for a in range(0, len(rows), 24):
        im = Image.new("RGB", (1998, 1332), "white")
        d = ImageDraw.Draw(im)
        for k, x in enumerate(pics[a:a + 24]):
            at = (k % 6 * 333, k // 6 * 333)
            im.paste(x, at)
            d.text((at[0] + 4, at[1] + 2), str(a + k), fill="red", font_size=34, stroke_width=2, stroke_fill="white")
        im.save(OUT.with_name(f"boy_pho_{a // 24 + 1}.jpg"), quality=85)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    nums = [int(a) for a in sys.argv[1:] if a.isdigit()]
    if "--dang" in sys.argv:
        rows = [p for i, p in enumerate(json.loads(OUT.read_text(encoding="utf-8"))) if i not in nums]
        model = (load_config().get("AUTO") or {}).get("model") or "model_betrai_01"
        print("Đã đăng", ca.post_products(model, rows, done_product_ids()), "món lên app")
        return
    from kalodata_client import KalodataClient
    kc = KalodataClient(cache_dir=ROOT / "cache" / "kalodata_api" / date.today().isoformat())
    before, found = float((kc.credit_balance() or {}).get("totalRemain") or 0), {}
    for k in TU_KHOA:
        try:
            rows = kc.product_rank(date_range="last30Day", sort="sales_volumn", page_size=100, keyword=k)
        except Exception as e:          # một từ khóa lỗi thì vẫn tìm tiếp
            print("LỖI", k, str(e)[:150])
            continue
        print(k, len(rows))
        for p in rows:
            found.setdefault(str(p["product_id"]), p)
    after = float((kc.credit_balance() or {}).get("totalRemain") or 0)
    rows = choose(list(found.values()), done_product_ids() | on_app(), nums[0] if nums else 50)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    sheet(rows)
    print(f"Tìm thấy {len(found)}, giữ {len(rows)}. Credit {before} -> {after}")
    for i, p in enumerate(rows):
        print(i, f"{num(p['unit_price']) / 1000:.0f}k {num(p['commission_rate']):.0f}% bán {num(p['sales_volumn']):.0f}", p["product_name"][:85])


if __name__ == "__main__":
    main()

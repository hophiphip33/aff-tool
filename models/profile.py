"""Thư viện model: đọc/ghi/kiểm tra model.json và cấu trúc thư mục của từng model."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from models.safety import normalize

SUBDIRS = ("photos", "motion_refs", "backgrounds", "templates")
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}
MIN_PHOTO_SIDE = 512  # cạnh ngắn tối thiểu (px)

GIOI_TINH = {"nam": "Nam", "nu": "Nữ", "khac": "Khác"}
NGUON_ANH = {
    "ai_tao_hoan_toan": "Ảnh AI tạo hoàn toàn",
    "tre_that": "Ảnh một em bé có thật",
    "nguoi_lon_that": "Ảnh một người lớn có thật",
}
REQUIRED = ("id", "ten_hien_thi", "gioi_tinh", "do_tuoi", "la_tre_em", "nguon_anh", "mo_ta_ngoai_hinh")

# Tên file được coi là ảnh "chính diện toàn thân" (so khớp đã bỏ dấu)
FRONT_HINTS = ("chinh dien", "chinh_dien", "nhin thang", "nhin_thang", "truoc", "front", "toan than")


def default_profile(model_id: str = "", ten: str = "") -> dict:
    return {
        "id": model_id,
        "ten_hien_thi": ten,
        "gioi_tinh": "nam",
        "do_tuoi": [5, 11],
        "la_tre_em": True,
        "chieu_cao_cm": None,
        "can_nang_kg": None,
        "size_goi_y": "",
        "nguon_anh": "ai_tao_hoan_toan",
        "dong_y_phu_huynh": False,
        "mo_ta_ngoai_hinh": "",
        "phong_cach": [],
        "chuyen_dong_phu_hop": [],
        "tim_san_pham": {
            "tu_khoa": [],
            "category_ids": [],
            "khoang_gia": "",
            "hoa_hong_toi_thieu": "",
            "tu_khoa_loai_tru": [],
        },
        "background_mac_dinh": "",
        "ghi_chu": "",
    }


def slugify(text: str) -> str:
    s = normalize(text).replace(" ", "_")
    s = re.sub(r"[^a-z0-9_]", "", s)
    return re.sub(r"_+", "_", s).strip("_")


@dataclass
class CheckResult:
    errors: list[str] = field(default_factory=list)     # thiếu bắt buộc: chưa dùng được
    warnings: list[str] = field(default_factory=list)   # nên bổ sung
    locked: str | None = None                            # lý do khóa model (quy tắc trẻ em)

    @property
    def status(self) -> str:
        if self.locked:
            return "🔒 Bị khóa"
        if self.errors:
            return "❌ Thiếu thông tin"
        if self.warnings:
            return "⚠️ Nên bổ sung"
        return "✅ Sẵn sàng"

    @property
    def usable(self) -> bool:
        return not self.locked and not self.errors


@dataclass
class Model:
    folder: Path
    data: dict

    @property
    def id(self) -> str:
        return self.data.get("id") or self.folder.name

    @property
    def is_child(self) -> bool:
        """Coi là trẻ em nếu bật la_tre_em HOẶC độ tuổi nhỏ nhất dưới 18 (không thể lách)."""
        tuoi = self.data.get("do_tuoi") or [0, 0]
        try:
            young = int(tuoi[0]) < 18
        except (TypeError, ValueError, IndexError):
            young = False
        return bool(self.data.get("la_tre_em")) or young

    def photos(self) -> list[Path]:
        d = self.folder / "photos"
        return sorted(p for p in d.iterdir() if p.suffix.lower() in IMG_EXT) if d.exists() else []

    def front_photo(self) -> Path | None:
        for p in self.photos():
            if any(h in normalize(p.stem) for h in FRONT_HINTS):
                return p
        return None

    def avatar(self) -> Path | None:
        return self.front_photo() or next(iter(self.photos()), None)

    def check(self) -> CheckResult:
        return check_profile(self)


def check_profile(m: Model) -> CheckResult:
    r = CheckResult()
    d = m.data
    for k in REQUIRED:
        v = d.get(k)
        if v is None or v == "" or v == []:
            r.errors.append(f"Thiếu trường bắt buộc `{k}`.")
    if d.get("gioi_tinh") and d["gioi_tinh"] not in GIOI_TINH:
        r.errors.append("`gioi_tinh` phải là nam, nu hoặc khac.")
    tuoi = d.get("do_tuoi")
    if not (isinstance(tuoi, list) and len(tuoi) == 2 and all(isinstance(x, (int, float)) for x in tuoi)
            and tuoi[0] <= tuoi[1]):
        r.errors.append("`do_tuoi` phải có dạng [nhỏ nhất, lớn nhất], ví dụ [5, 11].")
    elif tuoi[0] < 18 and not d.get("la_tre_em"):
        r.errors.append("Độ tuổi dưới 18 nên phải đánh dấu là trẻ em (`la_tre_em: true`).")
    if d.get("nguon_anh") and d["nguon_anh"] not in NGUON_ANH:
        r.errors.append("`nguon_anh` không hợp lệ.")
    if d.get("id") and d["id"] != m.folder.name:
        r.warnings.append(f"`id` ({d['id']}) khác tên thư mục ({m.folder.name}).")

    photos = m.photos()
    if not photos:
        r.errors.append("Chưa có ảnh nào trong thư mục `photos/`.")
    elif not m.front_photo():
        r.errors.append("Thiếu ảnh toàn thân chính diện: đặt tên file có chữ 'chinh_dien' "
                        "(ví dụ chinh_dien.jpg).")
    small = [p.name for p in photos if _short_side(p) < MIN_PHOTO_SIDE]
    if small:
        r.warnings.append(f"Ảnh quá nhỏ (cạnh ngắn dưới {MIN_PHOTO_SIDE}px): {', '.join(small)}.")
    names = " ".join(normalize(p.stem) for p in photos)
    for hint, label in (("nghieng", "ảnh nghiêng"), ("sau", "ảnh sau lưng"), ("can mat", "ảnh cận mặt")):
        if photos and hint not in names and hint.replace(" ", "_") not in names:
            r.warnings.append(f"Nên có {label} (tên file chứa '{hint.replace(' ', '_')}').")
    if not (d.get("tim_san_pham") or {}).get("tu_khoa"):
        r.warnings.append("Chưa có từ khóa tìm sản phẩm (`tim_san_pham.tu_khoa`).")

    # Quy tắc trẻ em (mục 5): ảnh một em bé có thật thì bắt buộc có đồng ý của phụ huynh
    if m.is_child and d.get("nguon_anh") == "tre_that" and not d.get("dong_y_phu_huynh"):
        r.locked = ("Model dùng ảnh một em bé có thật. Cần sự đồng ý của cha mẹ hoặc người giám hộ "
                    "trước khi dùng: khi đã có, đánh dấu 'Đã có đồng ý của phụ huynh'.")
    return r


def _short_side(p: Path) -> int:
    try:
        from PIL import Image
        with Image.open(p) as im:
            return min(im.size)
    except Exception:
        return 0


# ---- đọc / ghi --------------------------------------------------------------

def load_model(folder: Path) -> Model:
    f = folder / "model.json"
    data = json.loads(f.read_text(encoding="utf-8"))
    base = default_profile()
    base.update(data)
    base["tim_san_pham"] = default_profile()["tim_san_pham"] | (data.get("tim_san_pham") or {})
    return Model(folder=folder, data=base)


def list_models(models_dir: Path) -> tuple[list[Model], list[str]]:
    """Trả về (các model đọc được, các lỗi đọc file)."""
    models, problems = [], []
    if not models_dir.exists():
        return [], [f"Chưa có thư mục model: {models_dir}"]
    for d in sorted(p for p in models_dir.iterdir() if p.is_dir()):
        if not (d / "model.json").exists():
            continue
        try:
            models.append(load_model(d))
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            problems.append(f"{d.name}/model.json bị lỗi định dạng: {e}")
    return models, problems


def save_model(m: Model) -> None:
    for s in SUBDIRS:
        (m.folder / s).mkdir(parents=True, exist_ok=True)
    (m.folder / "model.json").write_text(json.dumps(m.data, ensure_ascii=False, indent=2), encoding="utf-8")


def create_model(models_dir: Path, data: dict) -> Model:
    from core.errors import UserError

    mid = slugify(data.get("id") or data.get("ten_hien_thi") or "")
    if not mid:
        raise UserError("Cần nhập tên hoặc mã model.")
    folder = models_dir / mid
    if folder.exists():
        raise UserError(f"Đã có model với mã '{mid}'. Chọn mã khác.")
    base = default_profile(mid, data.get("ten_hien_thi", mid))
    base.update({k: v for k, v in data.items() if k != "tim_san_pham"})
    base["id"] = mid
    if "tim_san_pham" in data:
        base["tim_san_pham"].update(data["tim_san_pham"])
    folder.mkdir(parents=True)
    m = Model(folder=folder, data=base)
    save_model(m)
    (folder / "gioi_thieu.md").write_text(
        f"# {base['ten_hien_thi']}\n\nGiới thiệu, tính cách, phong cách của model.\n", encoding="utf-8")
    return m

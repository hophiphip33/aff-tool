"""Thư viện ĐỘNG TÁC cho cách ảnh gốc cố định (người dùng yêu cầu 30/11).

Mỗi động tác là 1 file <model>/templates/khung_goc/dong_tac/<tên>.txt:

    # phu_hop: ao, ao_khoac, bo          ← hợp với loại sản phẩm nào (tat_ca = mọi loại)
    # video: tiktok_cong_tu.mp4           ← video mẫu trong motion_refs/ (gửi kèm cho Muse học phong thái)
    # mo_ta: Công tử nhí, gãi đầu cười    ← ghi chú ngắn
    - 0-3 giây: ...                       ← diễn biến theo từng giây (tại chỗ)

Khi chạy, tool đoán loại sản phẩm từ tên rồi chọn động tác hợp nhất.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field
from pathlib import Path

from core.errors import UserError
from models.profile import load_model, slugify
from models.safety import clean_child_prompt, normalize

TAT_CA = "tat_ca"
# Thứ tự = từ cụ thể đến chung. Từ khóa so khớp trên tên sản phẩm (chữ thường, có dấu).
PRODUCT_TYPES: dict[str, tuple[str, tuple[str, ...]]] = {
    "ao_dai": ("Áo dài", ("áo dài",)),
    "ao_khoac": ("Áo khoác", ("áo khoác", "khoác", "jacket", "bomber", "hoodie", "gile", "gilê", "áo gió",
                              "cardigan", "blazer", "áo phao", "măng tô")),
    "vay": ("Váy, đầm", ("váy", "đầm")),
    "quan": ("Quần", ("quần", "jean", "jeans")),
    "bo": ("Bộ, set", ("bộ", "set", "đồ bộ")),
    "ao": ("Áo (thun, nỉ, sơ mi, len...)", ("áo",)),
    "mu": ("Mũ, nón", ("mũ", "nón")),
    "tui": ("Túi, balo", ("túi", "balo", "ba lô")),
    "giay": ("Giày, dép", ("giày", "dép", "sandal", "sneaker")),
    "kinh": ("Kính mắt, kính râm", ("kính", "mắt kính", "gọng kính")),
    "phu_kien": ("Đồng hồ, khăn, vòng, cài tóc", ("đồng hồ", "khăn", "vòng tay", "vòng cổ", "cài tóc", "kẹp tóc",
                                                  "thắt lưng", "dây lưng")),
}
TYPE_CHOICES = [(label, key) for key, (label, _) in PRODUCT_TYPES.items()] + [("Mọi loại sản phẩm", TAT_CA)]


def product_types(name: str) -> list[str]:
    """Các loại của sản phẩm theo tên, cụ thể trước. 'Bộ áo dài' → ['ao_dai', 'bo']; 'Áo khoác' → ['ao_khoac']."""
    text = " " + re.sub(r"\s+", " ", (name or "").lower()) + " "
    text = text.replace("quần áo", "đồ")              # "bộ quần áo" = bộ đồ, không phải quần
    text = re.sub(r"áo dài (tay|ngắn tay)", r"áo \1", text)   # "áo dài tay" không phải áo dài
    found = []
    for key, (_, kws) in PRODUCT_TYPES.items():
        if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", text) for k in kws):
            found.append(key)
    if "ao" in found and any(t in found for t in ("ao_dai", "ao_khoac")):
        found.remove("ao")          # "áo khoác"/"áo dài" thì không tính là "áo" chung
    return found


@dataclass
class Motion:
    name: str
    path: Path
    tags: list[str] = field(default_factory=list)
    video: str = ""
    mo_ta: str = ""
    body: str = ""
    kieu: str = ""       # "day_du" = body là PROMPT ĐẦY ĐỦ (thay cho 3_cu_dong.txt, vd động tác có di chuyển)

    @property
    def full(self) -> bool:
        return self.kieu == "day_du"

    @property
    def moving(self) -> bool:
        """Có di chuyển: prompt đầy đủ, hoặc diễn biến dùng mẫu chung 4_di_chuyen.txt."""
        return self.kieu in ("day_du", "di_chuyen")

    @property
    def template(self) -> str:
        """Mẫu khung bọc quanh diễn biến: 'di_chuyen' (4_di_chuyen.txt) hoặc 'cu_dong' (3_cu_dong.txt, đứng tại chỗ)."""
        return "di_chuyen" if self.kieu == "di_chuyen" else "cu_dong"

    def label(self) -> str:
        tags = ", ".join(PRODUCT_TYPES[t][0] if t in PRODUCT_TYPES else "mọi loại" for t in self.tags) or "mọi loại"
        kind = " · 🚶 có di chuyển" if self.moving else ""
        return f"{self.name} · hợp: {tags}{kind}" + (f" · {self.mo_ta}" if self.mo_ta else "")


def motion_root(model_dir: Path | str) -> Path:
    return Path(model_dir) / "templates" / "khung_goc" / "dong_tac"


def _versions(model_dir: Path | str) -> list[Path]:
    """Thư mục phiên bản dong_tac/version_<n>/ (người dùng yêu cầu 04/12), số nhỏ → lớn."""
    root = motion_root(model_dir)
    if not root.is_dir():
        return []
    vs = [d for d in root.iterdir() if d.is_dir() and re.fullmatch(r"version_\d+", d.name)]
    return sorted(vs, key=lambda d: int(d.name.split("_")[1]))


def motion_dir(model_dir: Path | str, for_write: bool = False) -> Path:
    """Thư viện động tác đang dùng = phiên bản MỚI NHẤT có động tác (version_2 có thì bỏ version_1).
    Chưa chia phiên bản thì dùng thẳng dong_tac/. Ghi mới thì vào phiên bản mới nhất."""
    vs = _versions(model_dir)
    if for_write and vs:
        return vs[-1]
    for d in reversed(vs):
        if any(d.glob("*.txt")):
            return d
    return motion_root(model_dir)


def parse(path: Path) -> Motion:
    m = Motion(name=path.stem, path=path)
    body = []
    for line in path.read_text(encoding="utf-8").splitlines():
        h = re.match(r"\s*#\s*(phu_hop|video|mo_ta|kieu)\s*:\s*(.*)$", line)
        if h:
            key, val = h.group(1), h.group(2).strip()
            if key == "phu_hop":
                m.tags = [t.strip() for t in val.split(",") if t.strip()]
            elif key == "video":
                m.video = val
            elif key == "kieu":
                m.kieu = val.lower()
            else:
                m.mo_ta = val
        elif not line.lstrip().startswith("#"):
            body.append(line)
    m.body = "\n".join(body).strip()
    return m


def list_motions(model_dir: Path | str) -> list[Motion]:
    d = motion_dir(model_dir)
    return [parse(p) for p in sorted(d.glob("*.txt"))] if d.is_dir() else []


def get_motion(model_dir: Path | str, name: str) -> Motion:
    p = motion_dir(model_dir) / f"{name}.txt"
    if not p.exists():
        raise UserError(f"Không thấy động tác `{name}` trong `{motion_dir(model_dir)}`.")
    return parse(p)


def score(motion: Motion, types: list[str]) -> int:
    """Hợp loại cụ thể nhất (đứng đầu) = 3, hợp loại khác = 2, động tác cho mọi loại = 1, không hợp = 0."""
    if types and types[0] in motion.tags:
        return 3
    if any(t in motion.tags for t in types):
        return 2
    return 1 if (TAT_CA in motion.tags or not motion.tags) else 0


def pick_motion(model_dir: Path | str, product_name: str, rng: random.Random | None = None) -> Motion | None:
    """Chọn động tác hợp nhất với sản phẩm; nhiều động tác hợp như nhau thì chọn ngẫu nhiên cho đỡ lặp."""
    motions = list_motions(model_dir)
    if not motions:
        return None
    types = product_types(product_name)
    best = max(score(m, types) for m in motions)
    if best == 0:
        return None
    pool = [m for m in motions if score(m, types) == best]
    return (rng or random).choice(pool)


def suggest_tags(text: str) -> list[str]:
    """Gợi ý loại sản phẩm hợp với động tác (từ mô tả hành động)."""
    t = normalize(text)
    tags = []
    if re.search(r"\btui\b", t) or "dut tay" in t:
        tags += ["ao_khoac", "quan"]
    if any(k in t for k in ("chinh mu", "cham mu", "vanh mu", "doi mu")):
        tags.append("mu")
    if any(k in t for k in ("vat ao", "ta ao", "gau vay", "xoe vay", "xoay vay")):
        tags += ["vay", "ao_dai"]
    if any(k in t for k in ("keo khoa", "co ao", "chinh ao")):
        tags.append("ao_khoac")
    return list(dict.fromkeys(tags)) or [TAT_CA]


def save_motion(model_dir: Path | str, name: str, body: str, tags: list[str], video: str = "",
                mo_ta: str = "") -> tuple[Path, list[str]]:
    """Lưu động tác vào thư viện. Model trẻ em: lọc câu trái quy tắc. Trả về (file, các câu bị bỏ)."""
    body = (body or "").strip()
    if not body:
        raise UserError("Động tác đang trống.")
    removed: list[str] = []
    if load_model(Path(model_dir)).is_child:
        body, removed = clean_child_prompt(body)
    name = slugify(name) or "dong_tac_moi"
    d = motion_dir(model_dir, for_write=True)
    d.mkdir(parents=True, exist_ok=True)
    dest = d / f"{name}.txt"
    head = [f"# ĐỘNG TÁC (tại chỗ) cho cách ảnh gốc cố định. Sửa được bằng Notepad.",
            f"# phu_hop: {', '.join(tags or [TAT_CA])}",
            f"# video: {video or ''}",
            f"# mo_ta: {(mo_ta or '').strip()}"]
    dest.write_text("\n".join(head) + "\n" + body + "\n", encoding="utf-8")
    return dest, removed

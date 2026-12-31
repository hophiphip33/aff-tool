"""Cách "khung hình gốc cố định" (người dùng chốt 29/11): video nào cũng bắt đầu từ cùng 1 ảnh gốc,
nên tóc, bối cảnh, ánh sáng và góc máy giữ y hệt giữa các lần tạo.

  Bước 1 (1 lần / bối cảnh): Muse tạo ẢNH GỐC từ ảnh người mẫu + 1 ảnh nền. Người dùng duyệt rồi lưu vào
          <model>/khung_goc/<tên>.jpg.
  Bước 2 (mỗi sản phẩm): Muse CHỈ thay đồ trên ảnh gốc.
  Bước 3 (mỗi sản phẩm): Muse làm ảnh đã thay đồ cử động thành 1 video ~10s.
Mẫu prompt: <model>/templates/khung_goc/1_anh_goc.txt, 2_thay_do.txt, 3_cu_dong.txt (người dùng sửa được).
"""

from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path

from core.errors import UserError
from models.profile import load_model
from models.safety import clean_child_prompt

IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}
TEMPLATES = {"anh_goc": "1_anh_goc.txt", "thay_do": "2_thay_do.txt", "cu_dong": "3_cu_dong.txt",
             "di_chuyen": "4_di_chuyen.txt",   # 3 = đứng tại chỗ, 4 = có di chuyển (máy đi theo)
             # 17/12 kiểu TREO SẢN PHẨM (không có người mẫu): 5 = ảnh bối cảnh trống, 6 = treo sản phẩm, 7 = tay chạm khoe
             "khung_treo": "5_khung_treo.txt", "treo": "6_treo_san_pham.txt", "tay_cham": "7_tay_cham.txt",
             # 31/12: quần áo dùng góc nhìn người CẦM MÓC giơ sản phẩm (8 = ảnh, 9 = video); giày, mũ, túi vẫn 6 + 7
             "treo_tay": "8_cam_moc.txt", "treo_tay_quay": "9_xoay_moc_tay.txt"}
MOOD_REF = "MAU_KHONG_KHI.jpg"    # khung_treo/_tham_khao/: ảnh tham khảo không khí cho bước 5
BACK_HINTS = ("sau_lung", "phia_sau", "sau lưng")


def base_dir(model_dir: Path | str) -> Path:
    return Path(model_dir) / "khung_goc"


def base_frames(model_dir: Path | str) -> list[Path]:
    """Ảnh gốc đã duyệt: các ảnh nằm NGAY trong khung_goc/ (thư mục con như thu_nghiem/ không tính)."""
    d = base_dir(model_dir)
    return sorted(p for p in d.iterdir() if p.is_file() and p.suffix.lower() in IMG_EXT) if d.is_dir() else []


def hanger_dir(model_dir: Path | str) -> Path:
    return Path(model_dir) / "khung_treo"


def hanger_frames(model_dir: Path | str) -> list[Path]:
    """Ảnh bối cảnh treo sản phẩm đã duyệt (ảnh nằm ngay trong khung_treo/; _tham_khao/ không tính)."""
    d = hanger_dir(model_dir)
    return sorted(p for p in d.iterdir() if p.is_file() and p.suffix.lower() in IMG_EXT) if d.is_dir() else []


# 26/12 người dùng: góc máy GẦN hơn. Muse giữ nguyên khung của ảnh bối cảnh, nên phải cắt bối cảnh lại gần
# TRƯỚC khi treo sản phẩm (chỉ dặn trong prompt thì áo vẫn chỉ chiếm nửa khung). Số = phần khung giữ lại.
CLOSE_UP = {"ao": 0.68, "quan": 0.84, "nho": 0.74}
SMALL_KINDS = ("giay", "mu", "tui", "kinh", "phu_kien")


def held(kind: str) -> bool:
    """Quần áo: tay cầm móc giơ lên. Món nhỏ: đặt trên kệ."""
    return kind not in SMALL_KINDS


def hang(job_dir: Path, model_dir: Path | str, scene: Path, kind: str, *args, **kw) -> Path:
    """Ảnh khung đầu của video sản phẩm. Cầm móc thì bối cảnh là nền phía sau nên không cắt lại gần."""
    if held(kind):
        return dress(job_dir, model_dir, scene, *args, template="treo_tay", **kw)
    return dress(job_dir, model_dir, close_scene(scene, job_dir / "khung", kind), *args, template="treo", **kw)


def close_scene(scene: Path, work: Path, kind: str) -> Path:
    """Cắt ảnh bối cảnh lại gần theo loại sản phẩm: đồ treo giữ phần trên (có thanh treo), món nhỏ giữ phần dưới (mặt kệ)."""
    from PIL import Image
    small = kind in SMALL_KINDS
    keep = CLOSE_UP["nho" if small else "quan" if kind in ("quan", "bo", "ao_dai", "vay") else "ao"]
    im = Image.open(scene).convert("RGB")
    w, h = int(im.width * keep), int(im.height * keep)
    x, y = (im.width - w) // 2, (im.height - h if small else 0)
    work.mkdir(parents=True, exist_ok=True)
    dest = work / f"{scene.stem}_gan.jpg"
    im.crop((x, y, x + w, y + h)).resize(im.size, Image.LANCZOS).save(dest, quality=95)
    return dest


def make_hanger_base(model_dir: Path | str, provider) -> Path:
    """Tạo ảnh bối cảnh treo trống (1 lượt Muse). Chưa lưu: duyệt rồi chép vào khung_treo/<tên>.jpg."""
    work = hanger_dir(model_dir) / "_nhap" / datetime.now().strftime("%Y%m%d_%H%M%S")
    mood = hanger_dir(model_dir) / "_tham_khao" / MOOD_REF
    if not mood.exists():
        raise UserError(f"Thiếu ảnh tham khảo `{mood}`.")
    return provider.frames("image", [_copy_as(mood, work, "MAU_KHONG_KHI")], fill_template(model_dir, "khung_treo"), work)


DEFAULT_MOTION = ("- 0-3 giây: nhìn vào máy, cười, hơi đung đưa người, hai bàn chân vẫn đứng yên.\n"
                  "- 3-7 giây: đưa một tay lên gãi đầu, cười ngượng, liếc sang một bên.\n"
                  "- 7-10 giây: xoay nửa người khoe dáng sản phẩm (bàn chân vẫn tại chỗ) rồi quay lại nhìn máy, mỉm cười.")


def fill_template(model_dir: Path | str, step: str, san_pham: str = "", mau: str = "", dong_tac: str = "") -> str:
    path = Path(model_dir) / "templates" / "khung_goc" / TEMPLATES[step]
    if not path.exists():
        raise UserError(f"Thiếu mẫu prompt `{path}`.")
    lines = [l for l in path.read_text(encoding="utf-8").splitlines() if not l.lstrip().startswith("#")]
    text = "\n".join(lines).strip()
    if step == "tay_cham" and dong_tac.strip():
        # 21/12: biến thể động tác tay (tay_cham_moi/*.txt) thay cả mục DIỄN BIẾN, giữ nguyên phần khóa sản phẩm/máy quay
        text = re.sub(r"=== DIỄN BIẾN.*?(?==== MÁY QUAY)", lambda _: dong_tac.strip() + "\n\n", text, flags=re.S)
    text = text.replace("{dong_tac}", (dong_tac or DEFAULT_MOTION).strip())
    return fill_text(model_dir, text, san_pham, mau)


HAND_VARIANT_DIR = "tay_cham_moi"   # templates/khung_goc/tay_cham_moi/*.txt: mục DIỄN BIẾN thay thế (bắt đầu bằng "=== DIỄN BIẾN")


def hand_variants(model_dir: Path | str) -> list[Path]:
    d = Path(model_dir) / "templates" / "khung_goc" / HAND_VARIANT_DIR
    return sorted(d.glob("*.txt")) if d.is_dir() else []


def read_variant(path: Path) -> str:
    return "\n".join(l for l in path.read_text(encoding="utf-8").splitlines() if not l.lstrip().startswith("#")).strip()


HAIR_LOCK = ("KHÓA KIỂU TÓC: kiểu tóc trong ảnh gốc đính kèm là chuẩn và phải giữ Y HỆT (với video: từ khung đầu "
             "tới khung cuối): {toc}. {toc_cam}. Kể cả khi quay nghiêng, cúi đầu hay đưa tay lên tóc, tóc chỉ rung nhẹ "
             "rồi trở về đúng kiểu cũ. Với video: ngay từ những khung hình đầu tiên phải chuyển động tự nhiên, "
             "không đứng khựng.")


def hair_lock(model_dir: Path | str) -> str:
    """Câu khóa kiểu tóc theo hồ sơ model (mo_ta_toc, toc_cam). Lỗi 01/12: Muse vẽ lại tóc thành kiểu nấm."""
    d = load_model(Path(model_dir)).data
    toc = (d.get("mo_ta_toc") or "đúng kiểu tóc như ảnh").strip().rstrip(".")
    cam = (d.get("toc_cam") or "KHÔNG đổi kiểu tóc, không đổi độ dài, không đổi mái").strip().rstrip(".")
    return HAIR_LOCK.format(toc=toc, toc_cam=cam)


def fill_text(model_dir: Path | str, text: str, san_pham: str = "", mau: str = "") -> str:
    """Điền {san_pham}/{mau}/{khoa_toc} và lọc quy tắc trẻ em (dùng cho cả prompt đầy đủ trong thư viện động tác)."""
    text = text.replace("{san_pham}", san_pham or "sản phẩm").replace("{mau}", mau or "như ảnh")
    if "{khoa_toc}" in text:
        text = text.replace("{khoa_toc}", hair_lock(model_dir))
    if load_model(Path(model_dir)).is_child:   # quy tắc trẻ em: bỏ câu vi phạm
        text, _ = clean_child_prompt(text)
    return text


def model_photos(model_dir: Path | str) -> list[Path]:
    """Ảnh người mẫu gửi cho Muse ở bước 1 (bỏ ảnh sau lưng)."""
    photos = load_model(Path(model_dir)).photos()
    return [p for p in photos if not any(h in p.stem.lower() for h in BACK_HINTS)]


def _copy_as(src: Path, dest_dir: Path, name: str) -> Path:
    """Chép file thành tên cố định (Muse đọc được tên file, prompt gọi đúng tên này)."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{name}{src.suffix.lower()}"
    shutil.copy2(src, dest)
    return dest


def make_base(model_dir: Path | str, background: Path, provider) -> Path:
    """Bước 1: Muse tạo ảnh gốc. Trả về ảnh (chưa lưu vào khung_goc/, chờ người dùng duyệt)."""
    work = Path(model_dir) / "khung_goc" / "_nhap" / datetime.now().strftime("%Y%m%d_%H%M%S")
    bg = _copy_as(background, work, "ANH_BOI_CANH_1")
    files = model_photos(model_dir) + [bg]
    return provider.frames("image", files, fill_template(model_dir, "anh_goc"), work)


def save_base(model_dir: Path | str, image: Path, name: str) -> Path:
    name = re.sub(r"[^a-z0-9_]+", "_", (name or "").lower()).strip("_") or datetime.now().strftime("goc_%Y%m%d_%H%M")
    d = base_dir(model_dir)
    d.mkdir(parents=True, exist_ok=True)
    dest = d / f"{name}.jpg"
    if dest.exists():
        raise UserError(f"Đã có ảnh gốc tên `{dest.name}`. Đặt tên khác.")
    shutil.copy2(image, dest)
    return dest


# 29/12 người dùng: gửi thêm ảnh mặt trước/sau/nghiêng của CÙNG sản phẩm để Muse khỏi tự đoán mặt khuất.
MAX_EXTRA = 3          # ảnh góc khác mỗi sản phẩm (cộng ảnh chính là 4)
MAX_EXTRA_IMAGE = 2    # bước tạo ẢNH: server nhận tối đa 4 ảnh = bối cảnh + sản phẩm + 2 góc khác
VIEW_NAMES = (("sau", "MẶT SAU"), ("truoc", "MẶT TRƯỚC"), ("nghieng", "GÓC NGHIÊNG"), ("tren", "NHÌN TỪ TRÊN"),
              ("de", "PHẦN ĐẾ"), ("can", "CẬN CHI TIẾT"))   # đọc từ tên file, ví dụ g_sau.jpg


def view_name(path: Path) -> str:
    words = re.split(r"[^a-z]+", path.stem.lower())
    return next((label for key, label in VIEW_NAMES if key in words), "góc chụp khác")


def extra_views(extra, work: Path, main: str, limit: int) -> tuple[list[Path], str]:
    """Chép ảnh góc khác thành GOC_1.jpg, GOC_2.jpg... và viết đoạn dặn Muse cách dùng. Không có ảnh thì ([], "")."""
    extra = [Path(p) for p in extra or ()][:limit]
    if not extra:
        return [], ""
    files = [_copy_as(p, work, f"GOC_{i}") for i, p in enumerate(extra, 1)]
    note = ("\n\n=== ẢNH GÓC KHÁC CỦA CÙNG SẢN PHẨM ===\n"
            + "\n".join(f"- {f.name}: {view_name(p)} của chính sản phẩm này." for f, p in zip(files, extra))
            + "\n- Dùng các ảnh này để biết ĐÚNG hình dạng, họa tiết, chữ in ở từng mặt. Mặt nào lộ ra thì phải khớp "
              "ảnh của mặt đó, KHÔNG tự nghĩ ra."
            + f"\n- Mặt quay ra máy và màu sắc vẫn theo {main}. KHÔNG chép hình in của mặt này sang mặt kia."
            + "\n- Chỉ có MỘT sản phẩm (giày dép: một đôi) trong khung hình, không thêm cái thứ hai. KHÔNG lấy người, "
              "nền, móc treo hay ánh sáng từ các ảnh góc khác.")
    return files, note


def dress(job_dir: Path, model_dir: Path | str, base: Path, product: Path, san_pham: str, mau: str,
          provider, template: str = "thay_do", extra=()) -> Path:
    """Bước 2: Muse thay đồ trên ảnh gốc (template="treo": treo sản phẩm lên móc). Trả về ảnh (jobs/<job>/khung/)."""
    work = job_dir / "khung"
    views, note = extra_views(extra, work, "SAN_PHAM.jpg", MAX_EXTRA_IMAGE)
    files = [_copy_as(base, work, "KHUNG_GOC"), _copy_as(product, work, "SAN_PHAM")] + views
    img = provider.frames("image", files, fill_template(model_dir, template, san_pham, mau) + note, job_dir / "clips")
    dest = work / f"{template}_{datetime.now():%Y%m%d_%H%M%S}.jpg"
    shutil.copy2(img, dest)
    return dest


def animate(job_dir: Path, model_dir: Path | str, dressed: Path, ref_video: Path | None, san_pham: str, mau: str,
            provider, dong_tac: str = "", full_prompt: bool = False, template: str = "cu_dong",
            extra=()) -> Path:
    """Bước 3: Muse làm ảnh đã mặc sản phẩm cử động theo `dong_tac` (diễn biến từng giây).
    full_prompt=True: `dong_tac` là PROMPT ĐẦY ĐỦ (động tác có di chuyển), dùng thay cho 3_cu_dong.txt.
    Trả về video (lưu trong jobs/<job>/clips/)."""
    work = job_dir / "khung"
    views, note = extra_views(extra, work, "ANH_DAU.jpg", MAX_EXTRA + 1)
    files = [_copy_as(dressed, work, "ANH_DAU")] + views + ([ref_video] if ref_video and ref_video.exists() else [])
    prompt = (fill_text(model_dir, dong_tac, san_pham, mau) if full_prompt and dong_tac.strip()
              else fill_template(model_dir, template, san_pham, mau, dong_tac))
    clip = provider.frames("video", files, prompt + note, job_dir / "clips")
    dest = job_dir / "clips" / f"muse_{datetime.now():%Y%m%d_%H%M%S}_khung_goc.mp4"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(clip, dest)
    return dest

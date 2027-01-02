"""Chạy tự động: chọn model + sản phẩm (job) → tạo clip → ghép → lưu video vào Drive theo thư mục ngày.

Tool tự chọn ảnh sản phẩm, mô tả, màu, mẫu prompt và video mẫu (sửa được trước khi chạy).
Duyệt cuối và đăng TikTok vẫn là việc của người dùng.
"""

from __future__ import annotations

import json
import random
import re
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Iterator

import cv2
import numpy as np

from core import frames as fr
from core import motions as mo
from core import workflow as wf
from core.config import load_config, save_config
from core.errors import UserError, log_exception
from core.jobs import job_path, list_jobs, load_job, save_job, set_step
from models.safety import CHILD_NOTICE, normalize
from providers import get

DEFAULT_OUT_DIR = "G:/My Drive/AI_Videos"
COLORS = ("nâu", "đen", "trắng", "be", "kem", "xám", "xanh", "đỏ", "hồng", "vàng", "tím", "cam", "ghi")


def out_root() -> Path:
    return Path(load_config().get("VIDEO_OUT_DIR") or DEFAULT_OUT_DIR)


ALL_BG = "Ngẫu nhiên (mọi bối cảnh)"
GOC, NEN = "goc:", "nen:"     # giá trị ô Bối cảnh: "goc:<ảnh gốc>.jpg" hoặc "nen:<nhóm nền>"


def context_choices(model_dir: Path | str) -> list[tuple[str, str]]:
    """Lựa chọn ô Bối cảnh: ảnh gốc cố định (khuyên dùng) trước, rồi nền ngẫu nhiên."""
    out = [(f"🖼️ Ảnh gốc cố định: {p.stem} (khuyên dùng, 2 lượt Muse)", GOC + p.name) for p in fr.base_frames(model_dir)]
    out += [(f"🎲 Nền ngẫu nhiên: {g} (1 lượt Muse)", NEN + g) for g in background_groups(model_dir)]
    if backgrounds(model_dir):
        out.append((f"🎲 Nền ngẫu nhiên: mọi bối cảnh (1 lượt Muse)", NEN + ALL_BG))
    return out


def background_dir(model_dir: Path | str) -> Path:
    return Path(model_dir) / "backgrounds"


def background_groups(model_dir: Path | str) -> list[str]:
    """Các nhóm bối cảnh = thư mục con trong backgrounds/ có ảnh (vd 'street')."""
    d = background_dir(model_dir)
    if not d.is_dir():
        return []
    return sorted(s.name for s in d.iterdir() if s.is_dir() and backgrounds(model_dir, s.name))


def backgrounds(model_dir: Path | str, group: str | None = None) -> list[Path]:
    d = background_dir(model_dir)
    if group and group != ALL_BG:
        d = d / group
    return sorted(p for p in d.rglob("*") if p.suffix.lower() in wf.IMG_EXT) if d.is_dir() else []


def random_background(model_dir: Path | str, group: str | None = None) -> Path | None:
    bgs = backgrounds(model_dir, group)
    return random.choice(bgs) if bgs else None


def jobs_of_model(model_id: str) -> list[dict]:
    out = []
    for d in list_jobs():
        try:
            job = load_job(d.name)
        except Exception:
            continue
        if job.get("model_id") == model_id:
            out.append(job)
    return out


# ---- tự chọn ảnh, mô tả, màu --------------------------------------------------------

def _chroma_spread(path: Path) -> float:
    """Độ 'loang màu' của phần sản phẩm trong ảnh: ảnh chỉ 1 màu, ít đồ trang trí thì thấp."""
    img = cv2.imread(str(path))
    if img is None:
        return 1e9
    h, w = img.shape[:2]
    c = img[int(h * .15):int(h * .85), int(w * .15):int(w * .85)]
    hsv = cv2.cvtColor(c, cv2.COLOR_BGR2HSV)
    fg = (hsv[..., 1] > 30) | (hsv[..., 2] < 170)
    if fg.mean() < 0.08:                      # gần như trống
        return 1e9
    lab = cv2.cvtColor(c, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)[fg.reshape(-1)]
    return float(lab[:, 1].std() + lab[:, 2].std())


FACE_MODEL = Path(__file__).resolve().parent.parent / "assets" / "face_detection_yunet_2023mar.onnx"
_face_det = None


def face_count(path: Path) -> int:
    """Số khuôn mặt người trong ảnh (YuNet của OpenCV). Không có mô hình thì trả 0."""
    global _face_det
    if not FACE_MODEL.exists():
        return 0
    img = cv2.imread(str(path))
    if img is None:
        return 0
    h, w = img.shape[:2]
    s = 640 / max(h, w)
    img = cv2.resize(img, (max(1, int(w * s)), max(1, int(h * s))))
    if _face_det is None:
        _face_det = cv2.FaceDetectorYN.create(str(FACE_MODEL), "", (320, 320), 0.8)
    _face_det.setInputSize((img.shape[1], img.shape[0]))
    _, faces = _face_det.detect(img)
    return 0 if faces is None else len(faces)


def is_chart(path: Path) -> bool:
    """Bảng size, hướng dẫn giặt, ảnh quảng cáo chữ: nền phẳng và không có vật nào đủ lớn để là sản phẩm."""
    img = cv2.imdecode(np.fromfile(str(path), np.uint8), 1)
    if img is None:
        return True
    img = cv2.resize(img, (300, 300))
    q = (img // 16).astype(int)
    key = q[..., 0] * 256 + q[..., 1] * 16 + q[..., 2]
    bg = img[key == np.bincount(key.ravel()).argmax()].mean(0)
    fg = (np.abs(img.astype(int) - bg).max(2) > 22).astype(np.uint8)
    n, _, st, _ = cv2.connectedComponentsWithStats(fg)
    if fg.mean() >= 0.5:
        return False
    if n < 2 or st[1:, 4].max() / fg.size < 0.05:
        return True
    thin = cv2.subtract(fg, cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8)))
    if grid_lines(thin, (150, 1)) >= 3 and grid_lines(thin, (1, 100)) >= 2:     # bảng kẻ ô
        return True
    # Bảng có ô màu hoặc khung kẻ: không có mảng đặc nào to, mà lại nhiều chữ
    if cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((41, 41), np.uint8)).mean() >= 0.06:
        return False
    return letter_count(path) >= 50


def grid_lines(fg: np.ndarray, size: tuple[int, int]) -> int:
    """Số đường kẻ mảnh, thẳng, dài ít nhất bằng size (rộng, cao)."""
    st = cv2.connectedComponentsWithStats(cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones(size[::-1], np.uint8)))[2][1:]
    return int((np.minimum(st[:, 2], st[:, 3]) <= 6).sum())


def letter_count(path: Path) -> int:
    """Số mảng nhỏ cỡ chữ cái trong ảnh."""
    g = cv2.resize(cv2.imdecode(np.fromfile(str(path), np.uint8), 0), (800, 800))
    best = 0
    for kind in (cv2.THRESH_BINARY, cv2.THRESH_BINARY_INV):
        st = cv2.connectedComponentsWithStats(cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, kind, 31, 12))[2]
        w, h, area = st[:, 2], st[:, 3], st[:, 4]
        best = max(best, int(((h > 7) & (h < 40) & (w > 2) & (w < 45) & (area > 12)).sum()))
    return best


def pick_product_image(job: dict) -> Path | None:
    """Ảnh 1 màu, ít đồ trang trí, và ƯU TIÊN ẢNH KHÔNG CÓ NGƯỜI (tránh gửi ảnh trẻ em thật cho Muse)."""
    imgs = wf.product_images(job)
    if len(imgs) <= 1:
        return imgs[0] if imgs else None
    imgs = [p for p in imgs if not is_chart(p)] or imgs
    no_face = [p for p in imgs if face_count(p) == 0]
    pool = no_face or imgs
    scores = [(_chroma_spread(p) + imgs.index(p) * 0.5, p) for p in pool]   # hòa điểm thì ưu tiên ảnh đầu
    return min(scores, key=lambda s: s[0])[1]


def color_name(path: Path) -> str:
    """Tên màu tiếng Việt từ màu chủ đạo của sản phẩm trong ảnh."""
    img = cv2.imread(str(path))
    if img is None:
        return ""
    h, w = img.shape[:2]
    c = img[int(h * .3):int(h * .7), int(w * .3):int(w * .7)]   # giữa ảnh: thường là thân sản phẩm, ít nền
    lab = cv2.cvtColor(c, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
    lab[:, 0] *= 100 / 255
    lab[:, 1:] -= 128
    # bỏ chữ/hình in: giữ nửa số điểm gần màu trung vị nhất rồi lấy trung vị lần nữa
    med = np.median(lab, axis=0)
    d = np.linalg.norm(lab - med, axis=1)
    L, a, b = (float(x) for x in np.median(lab[d <= np.median(d)], axis=0))
    chroma = (a * a + b * b) ** 0.5
    hue = (np.degrees(np.arctan2(b, a)) + 360) % 360
    warm = 20 <= hue < 105
    if chroma < 6 or (chroma < 12 and not warm):
        return "đen" if L < 25 else ("trắng" if L > 80 else "xám")
    if hue < 20 or hue >= 345:
        return "hồng" if L > 65 else "đỏ"
    if warm:
        if chroma < 40:                                   # màu đất nhạt: be / kem / nâu
            return "be" if L > 60 else ("xanh rêu" if hue > 85 and chroma >= 20 else "nâu")
        if hue < 40:
            return "đỏ" if L < 55 else "cam"
        if hue < 70:
            return "cam" if L > 50 else "nâu"
        return "vàng" if L > 55 else "xanh rêu"
    if hue < 200:
        return "xanh lá"
    if hue < 300:
        return "xanh dương" if L > 40 else "xanh navy"
    return "tím"


def guess_color(job: dict, img: Path | None) -> str:
    # so khớp CÓ DẤU: "bé" (trẻ em) không được hiểu là màu "be"
    words = re.findall(r"\w+", ((job.get("san_pham") or {}).get("product_name", "") or "").lower())
    # "Be Trai"/"be gai" là "bé trai/gái" viết không dấu, không phải màu be
    words = [w for i, w in enumerate(words)
             if not (w == "be" and i + 1 < len(words) and words[i + 1] in ("trai", "gai", "gái", "so", "sơ"))]
    found = [c for c in COLORS if c in words]
    if len(found) == 1:            # tên chỉ nhắc 1 màu thì tin tên
        return found[0]
    try:
        return color_name(img) if img else ""
    except Exception:
        return ""


def short_description(job: dict) -> str:
    """Mô tả ngắn từ tên sản phẩm: bỏ size, cân nặng, mã hàng, câu quảng cáo."""
    name = (job.get("san_pham") or {}).get("product_name", "") or "sản phẩm"
    name = re.sub(r"^[\s|]*([\[\(【{][^\]\)】}]*[\]\)】}][\s|]*)+", "", name)   # bỏ mã đầu tên: "[BN18] ", "| TT GARMENT |"
    name = re.sub(r"^\s*\|[^|]*\|\s*", "", name)
    s = re.split(r"[.|,\[\]【】]", name)[0]
    s = re.sub(r"\b(từ\s*)?\d+\s*[-–]\s*\d+\s*(kg|tuổi|t)\b", " ", s, flags=re.I)
    s = re.sub(r"\b\d+\s*(kg|tuổi)\b", " ", s, flags=re.I)
    s = re.sub(r"\b[A-Z]{1,3}\d{1,4}\b", " ", s)          # mã như D28, M01
    s = re.sub(r"\(\s*\)", " ", s)                     # ngoặc rỗng còn lại sau khi bỏ cân nặng
    s = re.sub(r"\s+", " ", s).strip(" -_–")
    return s[:80] or "sản phẩm"


# ---- cài đặt mặc định ----------------------------------------------------------------

def _pick(names: list[str], key: str, prefer: str | None) -> str | None:
    if prefer and prefer in names:
        return prefer
    return next((n for n in names if key in n), None)


def suggest(job: dict) -> dict:
    """Cài đặt tự động cho job. Lựa chọn mẫu prompt lần trước được nhớ trong config.json (AUTO)."""
    last = load_config().get("AUTO") or {}
    prev = job.get("tu_dong") or {}                 # ảnh/mô tả/màu đã dùng lần trước cho chính sản phẩm này
    tpls, refs = wf.templates(job), wf.motion_refs(job)
    imgs = {p.name: p for p in wf.product_images(job)}
    img = imgs.get(prev.get("anh")) or pick_product_image(job)
    same_img = bool(prev.get("anh")) and img.name == prev.get("anh") if img else False
    return {
        "anh": img.name if img else None,
        "anh_them": [n for n in prev.get("anh_them") or [] if same_img and n in imgs and n != img.name][:fr.MAX_EXTRA],
        "san_pham": prev.get("san_pham") or short_description(job),
        "mau": prev.get("mau") if same_img and prev.get("mau") else guess_color(job, img),
        "mau_hinh_anh": _pick(tpls, "hinh_anh", last.get("mau_hinh_anh") or "hinh_anh_chan_that.txt"),
        "mau_hanh_dong": _pick(tpls, "hanh_dong", last.get("mau_hanh_dong") or "hanh_dong_4_shot_en.txt"),
        "video_mau": _pick(refs, "", last.get("video_mau")) if refs else None,
        "provider": last.get("provider") or "muse",
        "nhom_nen": last.get("nhom_nen") if last.get("nhom_nen") in background_groups(job["model_dir"]) else ALL_BG,
        "boi_canh": _pick_context(job["model_dir"], last.get("boi_canh")),
        "dong_tac": _pick_motion_name(job),
    }


def _pick_motion_name(job: dict) -> str | None:
    """Động tác hợp với sản phẩm (theo loại đoán từ tên)."""
    m = mo.pick_motion(job["model_dir"], (job.get("san_pham") or {}).get("product_name", ""))
    return m.name if m else None


def _pick_context(model_dir, prefer: str | None) -> str | None:
    values = [v for _, v in context_choices(model_dir)]
    return prefer if prefer in values else (values[0] if values else None)


def remember(settings: dict) -> None:
    cfg = load_config()
    cfg["AUTO"] = {**(cfg.get("AUTO") or {}),       # giữ các khóa khác (vd. kieu_video)
                   **{k: settings.get(k) for k in ("mau_hinh_anh", "mau_hanh_dong", "video_mau", "provider", "nhom_nen",
                                                    "boi_canh")},
                   **({"kieu_video": settings["kieu_video"]} if settings.get("kieu_video") else {})}
    save_config(cfg)


# ---- chạy --------------------------------------------------------------------------

PRODUCT_URL = "https://shop.tiktok.com/view/product/{id}?region=VN&locale=vi-VN"


def product_id(job: dict) -> str:
    return str((job.get("san_pham") or {}).get("product_id") or "").strip()


def product_url(job: dict) -> str:
    pid = product_id(job)
    return PRODUCT_URL.format(id=pid) if pid else ""


def drive_name(job: dict, video: Path) -> str:
    """Tên video BẮT ĐẦU BẰNG MÃ SẢN PHẨM TikTok Shop (người dùng yêu cầu 01/12, để gắn link không nhầm).
    Tên file không chứa được cả đường dẫn (Windows cấm '/' và ':'), nên kèm file .url cùng tên mở thẳng sản phẩm."""
    slug = normalize(short_description(job)).replace(" ", "_")
    slug = re.sub(r"[^a-z0-9_]", "", slug)[:40].strip("_") or "video"
    secs = re.search(r"_(\d+)s\.mp4$", video.name)
    pid = product_id(job) or "khong_ma"
    return f"{pid}_{datetime.now():%H%M}_{slug}_{secs.group(1) if secs else ''}s.mp4"


def write_link(job: dict, video: Path) -> Path | None:
    """File lối tắt .url cạnh video (cùng tên): bấm đúp là mở trang sản phẩm."""
    url = product_url(job)
    if not url:
        return None
    dest = video.with_suffix(".url")
    dest.write_text(f"[InternetShortcut]\r\nURL={url}\r\n", encoding="utf-8")
    return dest


def product_folder(job: dict) -> str:
    """Tên thư mục sản phẩm: <mã sản phẩm>_<mô tả ngắn không dấu>."""
    slug = normalize(short_description(job)).replace(" ", "_")
    slug = re.sub(r"[^a-z0-9_]", "", slug)[:40].strip("_") or "san_pham"
    return f"{product_id(job) or 'khong_ma'}_{slug}"


def drive_dir(job: dict, root: Path | None = None, day: str | None = None) -> Path:
    """Cấu trúc thư mục (07/12, người dùng yêu cầu): <VIDEO_OUT_DIR>/<tên model>/<ngày>/<thư mục sản phẩm>/."""
    root = root or out_root()
    model = re.sub(r'[<>:"/\\|?*]', "_", str(job.get("model_id") or "khong_model"))
    return root / model / (day or datetime.now().strftime("%Y-%m-%d")) / product_folder(job)


def save_to_drive(job: dict, video: Path, root: Path | None = None) -> Path:
    root = root or out_root()
    if not root.parent.exists():
        raise UserError(f"Không thấy ổ Drive `{root.parent}`. Mở Google Drive for Desktop rồi thử lại, "
                        f"hoặc đổi thư mục lưu ở tab Cài đặt.")
    day = drive_dir(job, root)
    day.mkdir(parents=True, exist_ok=True)
    dest = day / drive_name(job, video)
    i = 2
    while dest.exists():
        dest = dest.with_name(f"{dest.stem}_{i}.mp4")
        i += 1
    shutil.copy2(video, dest)
    write_link(job, dest)
    return dest


def run(job_id: str, settings: dict) -> Iterator[tuple[str, Path | None]]:
    """Chạy từ đầu tới lúc video nằm trong Drive. Mỗi bước trả về (dòng tiến độ, video nếu đã xong)."""
    job = load_job(job_id)
    prov = get(settings["provider"])
    ok, msg = prov.available()
    if not ok:
        raise UserError(msg)
    m = wf.model_of(job)
    if not m.check().usable:
        raise UserError("Model chưa dùng được (xem tab Model).")
    if not settings.get("anh"):
        raise UserError("Sản phẩm này chưa có ảnh nào.")
    img = job_path(job) / "san_pham" / settings["anh"]
    if (settings.get("boi_canh") or "").startswith(NEN):
        settings["nhom_nen"] = settings["boi_canh"][len(NEN):]
    remember(settings)
    job["tu_dong"] = {k: settings.get(k) for k in ("anh", "san_pham", "mau", "anh_them")}
    from core.jobs import save_job
    save_job(job)

    if video_kind(settings) == TREO:
        yield from _run_hanger(job_id, settings, img, prov)
        return
    bc = settings.get("boi_canh") or ""
    if bc.startswith(GOC):
        yield from _run_frames(job_id, settings, img, prov, bc[len(GOC):])
        return

    if prov.does_try_on:
        yield "1/4 Mặc thử (try-on)...", None
        wf.run_try_on(job, prov.key, img, 3)
        rows = wf.score_try_on(load_job(job_id))
        good = [r["path"] for r in rows if r["lech_mau"] < 25][:2] or [rows[0]["path"]]
        wf.choose_images(load_job(job_id), good)
        yield f"   ✅ Chọn {len(good)} ảnh try-on khớp màu nhất.", None
    else:
        wf.run_try_on(job, prov.key, img)        # đánh dấu bỏ qua bước 1-2 (Muse tự mặc thử)
        yield "1/4 Bỏ qua try-on: Muse tự mặc thử khi tạo video.", None

    bg = random_background(job["model_dir"], settings.get("nhom_nen"))
    if bg is None:   # người dùng chốt: chỉ dùng nền trong Drive, không có thì dừng
        raise UserError(f"Chưa có ảnh nền nào trong `{background_dir(job['model_dir'])}`"
                        + (f" (bối cảnh `{settings['nhom_nen']}`)" if settings.get("nhom_nen") not in (None, ALL_BG) else "")
                        + ". Thêm ảnh nền (không có người) vào thư mục con, ví dụ `street`, rồi chạy lại.")
    yield f"   🖼️ Ảnh nền (chọn ngẫu nhiên): `{bg.parent.name}/{bg.name}`", None
    # Chỉ tạo 1 video (người dùng chốt 29/11): mỗi lần Muse tạo ra 1 kiểu tóc hơi khác,
    # nên ghép đoạn từ nhiều video làm tóc bé đổi giữa các cảnh.
    yield (f"2/4 Tạo video bằng {prov.label}... (thường 3-30 phút, Muse quá tải thì tool tự chờ và thử lại; "
           "không bấm vào cửa sổ Chrome của tool)"), None
    job = load_job(job_id)
    req = wf.build_request(job, img, settings.get("mau_hinh_anh"), settings.get("mau_hanh_dong"),
                           settings.get("video_mau"), settings.get("san_pham"), settings.get("mau"),
                           background=bg, ref_frames=bool(settings.get("khung_hinh")))   # mặc định chỉ gửi video mẫu
    set_step(job, "tao_clip", job["buoc"].get("tao_clip", "chua_lam"), anh_nen=str(bg))
    clips = wf.run_clips(job, prov.key, req)
    yield f"   ✅ Đã tạo {len(clips)} clip.", None

    yield from _finish(job_id, job)


def _run_frames(job_id: str, settings: dict, product: Path, prov, base_name: str):
    """Cách khung hình gốc: Muse thay đồ trên ảnh gốc rồi làm ảnh đó cử động (2 lượt Muse)."""
    job = load_job(job_id)
    mdir = Path(job["model_dir"])
    base = fr.base_dir(mdir) / base_name
    if not base.exists():
        raise UserError(f"Không thấy ảnh gốc `{base}`. Tạo ảnh gốc ở mục 'Tạo ảnh gốc mới' trước.")
    if not hasattr(prov, "frames"):
        raise UserError(f"{prov.label} chưa hỗ trợ cách khung hình gốc. Chọn Muse.")
    for s in ("try_on", "loc_anh"):
        if job["buoc"].get(s) != "xong":
            job["buoc"][s] = "bo_qua"
    set_step(job, "tao_clip", "dang_lam", provider=prov.key, anh_goc=str(base))
    jdir = job_path(job)
    sp, mau = settings.get("san_pham") or "", settings.get("mau") or ""
    try:
        yield (f"1/4 Ảnh gốc: `{base.name}`. Muse thay đồ trên ảnh gốc, giữ nguyên tóc, bối cảnh, ánh sáng, "
               "góc máy... (thường 2-10 phút; không bấm vào cửa sổ Chrome của tool)"), None
        dressed = fr.dress(jdir, mdir, base, product, sp, mau, prov)
        set_step(load_job(job_id), "tao_clip", "dang_lam", anh_thay_do=str(dressed))
        yield f"   ✅ Đã thay đồ: `{dressed.name}`", None
        motion = mo.get_motion(mdir, settings["dong_tac"]) if settings.get("dong_tac") else \
            mo.pick_motion(mdir, (job.get("san_pham") or {}).get("product_name", ""))
        # video mẫu: của chính động tác (nếu có), không thì video chọn trong Tùy chỉnh
        vname = (motion.video if motion and motion.video else "") or settings.get("video_mau") or ""
        ref = mdir / "motion_refs" / vname if vname else None
        yield (f"2/4 Muse làm ảnh cử động thành video ~10s, động tác `{motion.name if motion else 'mặc định'}`"
               + (f" (video mẫu `{vname}`)" if vname else "") + "... (thường 3-30 phút)"), None
        set_step(load_job(job_id), "tao_clip", "dang_lam", dong_tac=motion.name if motion else None)
        clip = fr.animate(jdir, mdir, dressed, ref, sp, mau, prov, motion.body if motion else "",
                          full_prompt=bool(motion and motion.full),
                          template=motion.template if motion else "cu_dong")
    except Exception:
        set_step(load_job(job_id), "tao_clip", "chua_lam")
        raise
    set_step(load_job(job_id), "tao_clip", "xong", provider=prov.key, clip=[str(clip)], cach="khung_goc")
    yield f"   ✅ Đã tạo video: `{clip.name}`", None
    yield from _finish(job_id, job)


# 17/12 người dùng: video có model trẻ em AI có vẻ bị vi phạm → kiểu mới "TREO SẢN PHẨM" (như video mẫu
# motion_refs/tay_cham_ao_treo.mp4): sản phẩm treo trên móc trước tường đá tối, bàn tay người lớn chạm khoe cổ,
# cúc, tay áo, gấu. Không có trẻ em trong video. Bật bằng config AUTO.kieu_video = "treo" (hoặc settings["kieu_video"]).
TREO = "treo"
KINDS = [("🧥 Treo sản phẩm, bàn tay chạm khoe (không người mẫu)", TREO), ("🧒 Người mẫu mặc sản phẩm", "model")]
HANGER_VIDEO = "tay_cham_ao_treo.mp4"


SIZE_CHILD = "CỠ TRẺ EM (sản phẩm dành cho trẻ em)"
SIZE_ADULT = "CỠ NGƯỜI LỚN (sản phẩm dành cho người lớn, không phải đồ trẻ em)"


def size_hint(product_name: str) -> str:
    """18/12 người dùng: kiểu treo làm cả đồ người lớn. Tên có từ trẻ em (cho bé, bé trai, kids…) hoặc khoảng cân
    nặng/tuổi của trẻ → cỡ trẻ em; còn lại → cỡ người lớn."""
    from kalodata.fit import CHILD, parse_age_ranges, parse_kg_ranges
    t = re.sub(r"baby (blue|pink)|baby ?tee", " ", normalize(product_name or ""))   # tên màu/kiểu áo, không phải đồ trẻ em
    kg, age = parse_kg_ranges(t), parse_age_ranges(t)
    child = (re.search(CHILD, t) is not None or (kg and max(b for _, b in kg) <= 45)
             or (age and max(b for _, b in age) <= 14))
    return SIZE_CHILD if child else SIZE_ADULT


def with_size(san_pham: str, product_name: str) -> str:
    """Thêm câu cỡ (trẻ em/người lớn) vào mô tả sản phẩm, trừ khi mô tả đã nói rõ."""
    n = normalize(san_pham or "")
    if "nguoi lon" in n or "tre em" in n:
        return san_pham
    hint = size_hint(product_name)
    return f"{san_pham}. {hint}" if san_pham else hint


# 21/12 người dùng: động tác tay tỷ lệ 7/3 giữa CŨ (5 động tác của 7_tay_cham.txt) và MỚI (tay_cham_moi/).
# 28/12 người dùng: bối cảnh phải ĐỔI MỖI VIDEO, không lặp (bỏ tỷ lệ 7/3 cho bối cảnh): lấy cái lâu chưa dùng nhất.
NEW_RATE = 0.3
SCENE_LOG = "da_dung.json"      # khung_treo/da_dung.json (trên Drive nên hai máy dùng chung): tên ảnh → lần dùng gần nhất


def scenes_for(mdir: Path, scenes: list[Path], name: str, chosen: str = "") -> list[Path]:
    """26/12: bối cảnh hợp với từng loại sản phẩm (khung_treo/hop_loai.json: tên ảnh → các loại).
    `chosen` (job["boi_canh"]) = chỉ định sẵn. Ảnh không ghi trong file là dùng chung cho mọi loại.
    Giày/mũ/túi/kính/phụ kiện: có bối cảnh kệ riêng thì chỉ dùng kệ (tủ gỗ làm món nhỏ trông quá bé)."""
    if chosen:
        one = [s for s in scenes if s.stem == chosen]
        if not one:
            raise UserError(f"Không thấy bối cảnh `{chosen}` trong `{fr.hanger_dir(mdir)}`.")
        return one
    try:
        fit = json.loads((fr.hanger_dir(mdir) / "hop_loai.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return scenes
    kind = (mo.product_types(name) or [""])[0]
    own = [s for s in scenes if kind in fit.get(s.stem, [])]
    if own and kind in ("giay", "mu", "tui", "kinh", "phu_kien"):
        return own
    return [s for s in scenes if s.stem not in fit] + own or scenes


def used_scenes(mdir: Path) -> dict[str, float]:
    try:
        return {k: float(v) for k, v in json.loads((fr.hanger_dir(mdir) / SCENE_LOG).read_text(encoding="utf-8")).items()}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def mark_scene(mdir: Path, scene: Path) -> None:
    try:
        (fr.hanger_dir(mdir) / SCENE_LOG).write_text(
            json.dumps({**used_scenes(mdir), scene.stem: time.time()}, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError as e:            # Drive chưa sẵn sàng: chỉ mất nhật ký, không làm hỏng video
        log_exception("mark_scene", e)


# 29/12 người dùng: nền không được trùng màu sản phẩm (áo đen trong tủ tối thì chìm mất).
# Màu gần đúng (LAB) của các chữ chỉ màu; cụm dài đứng trước để "xanh rêu" không bị hiểu là "xanh".
COLOR_LAB = {"xanh navy": (15, 3, -18), "xanh rêu": (38, -4, 18), "xanh xám": (42, -2, -8), "xanh lá": (50, -35, 28),
             "xanh đen": (15, 3, -18), "xanh than": (15, 3, -18), "đỏ đô": (27, 38, 18), "navy": (15, 3, -18),
             "rêu": (38, -4, 18), "olive": (42, -4, 22), "đen": (12, 0, 0), "trắng": (93, 0, 2), "kem": (88, 2, 12),
             "be": (78, 4, 16), "xám": (58, 0, 0), "ghi": (58, 0, 0), "nâu": (38, 15, 22), "xanh": (50, 0, -35),
             "đỏ": (45, 62, 40), "hồng": (72, 30, 0), "vàng": (82, 5, 65), "tím": (40, 35, -35), "cam": (62, 40, 50)}
MIN_CONTRAST = 25      # khoảng cách màu tối thiểu giữa nền và sản phẩm (dưới mức này là dễ chìm)


def color_lab(mau: str) -> tuple[float, float, float] | None:
    """Màu chính của sản phẩm = màu được nhắc ĐẦU TIÊN trong ô Màu ("trắng kem phối đỏ đô" → trắng)."""
    text = (mau or "").lower()
    hits = [(m.start(), -len(k), k) for k in COLOR_LAB for m in [re.search(rf"\b{k}\b", text)] if m]
    if not hits:
        return None
    at, _, key = min(hits)
    L, a, b = COLOR_LAB[key]
    after = text[at + len(key):at + len(key) + 6]
    L += -14 if after.startswith(" đậm") and L > 20 else 12 if after.startswith(" nhạt") and L < 80 else 0
    return L, a, b


def scene_lab(scene: Path) -> tuple[float, float, float] | None:
    """Màu phần nền nằm sau lưng sản phẩm (giữa ảnh bối cảnh)."""
    try:
        img = cv2.imdecode(np.fromfile(str(scene), np.uint8), cv2.IMREAD_COLOR)      # đường dẫn có dấu vẫn đọc được
    except (OSError, cv2.error):
        return None
    if img is None:
        return None
    h, w = img.shape[:2]
    c = img[int(h * .2):int(h * .6), int(w * .3):int(w * .7)].astype(np.float32) / 255
    return tuple(float(x) for x in np.median(cv2.cvtColor(c, cv2.COLOR_BGR2LAB).reshape(-1, 3), axis=0))


def contrast_scenes(scenes: list[Path], mau: str) -> list[Path]:
    """Bỏ các bối cảnh gần trùng màu sản phẩm. Trùng hết thì lấy cái khác màu nhất; không rõ màu thì giữ nguyên."""
    want = color_lab(mau)
    if want is None or len(scenes) < 2:
        return scenes
    far = [(float(np.linalg.norm(np.subtract(lab, want))) if (lab := scene_lab(s)) else 1e9, s) for s in scenes]
    return [s for d, s in far if d >= MIN_CONTRAST] or [max(far, key=lambda x: x[0])[1]]


def pick_scene(scenes: list[Path], used: dict[str, float] | None = None, rng=random) -> Path:
    """Bối cảnh chưa dùng bao giờ trước, rồi tới cái lâu chưa dùng nhất; hòa thì bốc ngẫu nhiên."""
    used = used or {}
    oldest = min(used.get(s.stem, 0) for s in scenes)
    return rng.choice([s for s in scenes if used.get(s.stem, 0) == oldest])


def pick_held(mdir: Path, job: dict, kind: str) -> bool:
    """31/12 người dùng: quần áo làm SO LE 2 kiểu. True = tay cầm móc giơ lên, False = treo có tay chạm (món nhỏ luôn False).
    Nhớ kiểu trong job để làm lại không đổi; kiểu gần nhất nằm trên Drive nên hai máy dùng chung."""
    if kind in fr.SMALL_KINDS:
        return False
    if "cam_moc" not in job:
        log = fr.hanger_dir(mdir) / "kieu_gan_nhat.txt"
        try:
            last = log.read_text(encoding="utf-8").strip()
        except OSError:
            last = ""
        job["cam_moc"] = last != "cam_moc"
        try:
            log.write_text("cam_moc" if job["cam_moc"] else "treo", encoding="utf-8")
        except OSError as e:
            log_exception("pick_held", e)
        save_job(job)
    return job["cam_moc"]


def pick_hand_variant(mdir: Path, rng=random) -> Path | None:
    """None = động tác cũ (7_tay_cham.txt); ngược lại là file biến thể."""
    variants = fr.hand_variants(mdir)
    return rng.choice(variants) if variants and rng.random() < NEW_RATE else None


def video_kind(settings: dict | None = None) -> str:
    return (settings or {}).get("kieu_video") or (load_config().get("AUTO") or {}).get("kieu_video") or "model"


def _run_hanger(job_id: str, settings: dict, product: Path, prov):
    """Kiểu treo sản phẩm: Muse treo sản phẩm lên móc trong ảnh bối cảnh (khung_treo/) rồi làm video tay chạm khoe."""
    job = load_job(job_id)
    mdir = Path(job["model_dir"])
    scenes = fr.hanger_frames(mdir)
    if not scenes:
        raise UserError(f"Chưa có ảnh bối cảnh treo nào trong `{fr.hanger_dir(mdir)}`. Tạo bằng `fr.make_hanger_base` trước.")
    if not hasattr(prov, "frames"):
        raise UserError(f"{prov.label} chưa hỗ trợ kiểu treo sản phẩm. Chọn Muse.")
    kind = (mo.product_types((job.get("san_pham") or {}).get("product_name") or "") or [""])[0]
    held = pick_held(mdir, job, kind)
    ready = job_path(job) / "khung" / (job.get("anh_treo_san") or "-")  # 27/12: ảnh treo làm sẵn lúc hết lượt video
    if ready.name.startswith("treo_tay_") != held:                      # ảnh làm sẵn khác kiểu thì bỏ
        ready = ready.with_name("-")
    done_in = [s for s in scenes if ready.is_file() and s.stem == job.get("anh_treo_canh")]
    scene = done_in[0] if done_in else pick_scene(contrast_scenes(
        scenes_for(mdir, scenes, (job.get("san_pham") or {}).get("product_name") or "", job.get("boi_canh") or ""),
        settings.get("mau") or ""), used_scenes(mdir))
    if not ready.is_file():
        mark_scene(mdir, scene)
    hand = None if held else pick_hand_variant(mdir)
    move = "9_xoay_moc_tay" if held else hand.stem if hand else "7_tay_cham (cũ)"
    for s in ("try_on", "loc_anh"):
        if job["buoc"].get(s) != "xong":
            job["buoc"][s] = "bo_qua"
    set_step(job, "tao_clip", "dang_lam", provider=prov.key, anh_goc=str(scene),
             dong_tac=move)
    jdir = job_path(job)
    sp, mau = settings.get("san_pham") or "", settings.get("mau") or ""
    sp = with_size(sp, (job.get("san_pham") or {}).get("product_name") or sp)
    extra = [p for p in (jdir / "san_pham" / n for n in (settings.get("anh_them") or [])[:fr.MAX_EXTRA])
             if p.is_file() and p != product]      # ảnh mặt trước/sau/nghiêng gửi kèm
    try:
        yield (f"1/4 Bối cảnh `{scene.name}`. Muse treo sản phẩm lên móc (thường 2-10 phút; "
               "không bấm vào cửa sổ Chrome của tool)"), None
        hung = ready if ready.is_file() else fr.hang(jdir, mdir, scene, kind, held, product, sp, mau, prov, extra=extra)
        set_step(load_job(job_id), "tao_clip", "dang_lam", anh_thay_do=str(hung))
        yield f"   ✅ Đã treo sản phẩm: `{hung.name}`", None
        ref = None if held else mdir / "motion_refs" / HANGER_VIDEO   # video mẫu là kiểu tay chạm áo treo
        if extra:
            yield f"   📷 Gửi kèm {len(extra) + 1} ảnh sản phẩm: {product.name}, " + ", ".join(p.name for p in extra), None
        yield f"2/4 Muse làm video khoe sản phẩm ~10s (động tác `{move}`)... (thường 3-30 phút)", None
        clip = fr.animate(jdir, mdir, hung, ref, sp, mau, prov, template="treo_tay_quay" if held else "tay_cham",
                          dong_tac=fr.read_variant(hand) if hand else "", extra=[product, *extra] if extra else ())
    except Exception:
        set_step(load_job(job_id), "tao_clip", "chua_lam")
        raise
    set_step(load_job(job_id), "tao_clip", "xong", provider=prov.key, clip=[str(clip)], cach=TREO)
    yield f"   ✅ Đã tạo video: `{clip.name}`", None
    yield from _finish(job_id, job)


# Người dùng chốt 03/12: KHÔNG cắt đầu video; chống khựng bằng prompt (cử động ngay từ khung đầu).
# Đặt > 0 nếu muốn cắt lại (ví dụ 0.6).
TRIM_START = 0.0
# 07/12: mỗi video lưu xong tự có thêm bản cắt ghép kiểu Douyin (video/catghep.py) cùng thư mục sản phẩm.
CAT_GHEP = True


# 07/12 người dùng yêu cầu: cắt ghép chạy NỀN để Muse làm ngay sản phẩm tiếp theo (tiết kiệm thời gian).
# 1 luồng làm lần lượt; tiến trình chỉ thoát khi các việc cắt ghép đã xong (luồng của executor được join khi thoát).
_CG_POOL = None
_CG_JOBS: list = []


def _cat_ghep_job(job_id: str, dest: Path) -> str:
    from video.catghep import cat_ghep
    try:
        cg, info = cat_ghep(dest)
        j = load_job(job_id)
        j.setdefault("dau_ra", {}).setdefault("ghep_video", {})["drive_catghep"] = str(cg)
        save_job(j)
        return f"✂️ Cắt ghép xong `{cg.name}`"
    except Exception as e:      # lỗi cắt ghép không làm hỏng video chính
        log_exception("cat_ghep", e)
        return f"⚠️ Không cắt ghép được `{dest.name}` ({e}); video chính vẫn đã lưu."


def start_cat_ghep(job_id: str, dest: Path):
    global _CG_POOL
    from concurrent.futures import ThreadPoolExecutor
    if _CG_POOL is None:
        _CG_POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="catghep")
    fut = _CG_POOL.submit(_cat_ghep_job, job_id, Path(dest))
    _CG_JOBS.append(fut)
    return fut


def wait_cat_ghep() -> list[str]:
    """Chờ mọi việc cắt ghép đang chạy nền; trả về các dòng kết quả."""
    out = [f.result() for f in _CG_JOBS]
    _CG_JOBS.clear()
    return out


# 23/12 người dùng yêu cầu: lưu xong lên Drive thì XOÁ video trên máy (jobs/<job>/ và bản tải gốc trong clips/)
# để đỡ tốn ổ D. Giữ job.json + ảnh: tool dựa vào đó và tên video trên Drive để không làm trùng sản phẩm.
DELETE_LOCAL_VIDEOS = True
VIDEO_EXT = {".mp4", ".mov", ".webm"}
CLIPS_DIR = Path(__file__).resolve().parent.parent / "clips"


def _md5(p: Path) -> str:
    import hashlib
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def delete_local_videos(job_id: str, clips_dir: Path | None = None) -> tuple[int, int]:
    """Xoá mọi video trong thư mục job, và video trong clips/ trùng md5 với chúng. Trả về (số file, số byte)."""
    jdir = job_path(load_job(job_id))
    vids = [p for p in jdir.rglob("*") if p.is_file() and p.suffix.lower() in VIDEO_EXT]
    hashes = {_md5(p) for p in vids}
    clips_dir = clips_dir or CLIPS_DIR
    if clips_dir.exists() and hashes:
        vids += [p for p in clips_dir.rglob("*")
                 if p.is_file() and p.suffix.lower() in VIDEO_EXT and _md5(p) in hashes]
    n = size = 0
    for p in vids:
        try:
            s = p.stat().st_size
            p.unlink()
            n, size = n + 1, size + s
        except OSError as e:
            log_exception("xoa_video_local", e)
    return n, size


def post_to_app(job: dict, dest: Path) -> str:
    """25/12 người dùng yêu cầu: video xong thì đăng lên App Video AI để mở bằng điện thoại. Trả về dòng thông báo
    ('' nếu chưa cài địa chỉ app hoặc là dữ liệu giả). Lỗi đăng không làm hỏng video trên Drive."""
    from core import app_video as av
    base = av.app_url(load_config())
    if not base or job.get("du_lieu_gia"):
        return ""
    warn = ""
    try:                                        # 02/01: thấy khác thì CẢNH BÁO, người dùng tự kiểm tra trên app
        from core import kiem_tra
        warn = ". ".join(x for x in (kiem_tra.check_video(job, dest), kiem_tra.picture_warning(job)) if x)
    except Exception as e:
        log_exception("kiem_tra", e)
        warn = "Máy chưa tự kiểm tra được video này, xem kỹ"
    try:
        kq = av.upload(dest, short_description(job), base)
        note = ""
        try:                                    # 30/12: ảnh sản phẩm để đối chiếu với video ngay trên app
            from core.chon_app import post_compare
            note = " (kèm ảnh để đối chiếu)" if post_compare(job, dest, warn) else ""
        except Exception as e:
            log_exception("doi_chieu", e)
            note = f" (chưa gửi được ảnh đối chiếu: {e})"
        note += f" ⚠️ {warn}" if warn else ""
        return f"📱 {'Đã đăng lên' if kq == 'moi' else 'Đã có sẵn trên'} app: {base}{note}"
    except Exception as e:
        log_exception("app_video", e)
        return (f"⚠️ Chưa đăng được lên app ({e}). Video trên Drive vẫn đủ. "
                f'Đăng lại: `python -m core.app_video "{dest}"`')


def _finish(job_id: str, job: dict):
    yield "3/4 Xuất video (1080x1920, 30fps, bỏ tiếng)...", None
    j = load_job(job_id)
    frames_way = ((j.get("dau_ra") or {}).get("tao_clip") or {}).get("cach") == "khung_goc"
    video, note = wf.assemble(j, keep_sequence=True, grain=False, trim_start=TRIM_START if frames_way else 0.0)
    yield f"   ✅ {note}", None

    yield "4/4 Lưu vào Drive...", None
    dest = save_to_drive(load_job(job_id), video)
    set_step(load_job(job_id), "ghep_video", "xong", drive=str(dest))
    if DELETE_LOCAL_VIDEOS and dest.is_file() and dest.stat().st_size > 0:
        n, size = delete_local_videos(job_id)   # cắt ghép đọc bản trên Drive nên xoá ngay được
        if n:
            yield f"🧹 Đã xoá {n} video trên máy ({size / 2**20:.0f} MB); bản trên Drive giữ nguyên.", None
    line = post_to_app(load_job(job_id), dest)
    if line:
        yield line, None
    hanger =((load_job(job_id).get("dau_ra") or {}).get("tao_clip") or {}).get("cach") == TREO
    if CAT_GHEP and not hanger:      # cắt ghép dựa vào mặt/góc người: không dùng cho video treo sản phẩm
        start_cat_ghep(job_id, dest)
        yield ("➕ Đang cắt ghép bản Douyin **chạy nền** (khoảng 1 phút), tool không chờ: lưu cùng thư mục "
               "`…_catghep_<n>s.mp4`.", None)
    tail = CHILD_NOTICE if job.get("la_tre_em") and not hanger else "Khi đăng TikTok: bật nhãn nội dung AI."
    link = product_url(load_job(job_id))
    yield (f"🎉 Xong. Video đã lưu ở `{dest}`.\n\n"
           + (f"🔗 Sản phẩm (mã `{product_id(job)}`): {link} (file `{dest.with_suffix('.url').name}` cạnh video mở link này).\n\n"
              if link else "")
           + "Video **chưa duyệt**: xem kỹ (mặt, tay, màu, hình in) trước khi đăng; "
           f"muốn đánh dấu đã duyệt thì vào tab 🎬 Tạo video, Bước 5.\n\n{tail}"), dest

"""Điều phối 5 bước của một job: try-on → lọc ảnh → tạo clip → ghép 15s → duyệt.
Trạng thái lưu trong job.json để tắt tool rồi mở lại vẫn làm tiếp được."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from core.config import ffmpeg_path
from core.errors import UserError
from core.jobs import job_path, set_step
from models.profile import load_model
from models.safety import CHILD_NOTICE, clean_child_prompt
from providers import ClipRequest, get
from video.assemble import plan_shots, render, write_scores
from video.filter import score_images
from video.scoring import video_info

IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}
REVIEW_ITEMS = ["Màu áo khớp ảnh sản phẩm gốc", "Form áo đúng (cổ, khóa, túi, bo tay)",
                "Tay và ngón tay không méo, mặt không biến dạng", "Mặt và tóc model giữ nguyên giữa các cảnh",
                "Không có chữ, logo lạ", "Sẽ bật nhãn nội dung AI khi đăng TikTok"]


def product_images(job: dict) -> list[Path]:
    d = job_path(job) / "san_pham"
    return sorted(p for p in d.iterdir() if p.suffix.lower() in IMG_EXT) if d.exists() else []


def model_of(job: dict):
    return load_model(Path(job["model_dir"]))


def templates(job: dict) -> list[str]:
    d = Path(job["model_dir"]) / "templates"
    return sorted(p.name for p in d.glob("*.txt")) if d.exists() else []


def motion_refs(job: dict) -> list[str]:
    d = Path(job["model_dir"]) / "motion_refs"
    return sorted(p.name for p in d.iterdir() if p.suffix.lower() in {".mp4", ".mov", ".webm"}) if d.exists() else []


DEFAULT_MOTIONS = ["đứng xoay người chậm", "bước đi tự nhiên về phía máy", "chỉ vào áo và cười",
                   "cận chi tiết vải và cổ áo, máy lướt chậm"]


def motion_prompts_from(template: Path | None, model_data: dict, min_n: int = 4, max_n: int = 5) -> list[str]:
    """Lấy các câu chuyển động (mỗi clip 1 câu): dòng '- a-b giây ...: ...' trong mẫu; thiếu thì bổ sung
    từ chuyen_dong_phu_hop của model rồi danh sách mặc định. Luôn 4-5 câu (4-5 clip 5s)."""
    out = []
    if template and template.exists():
        for line in template.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*-\s*[\d,\.]+\s*-\s*[\d,\.]+\s*giây[^:]*:\s*(.+)", line)
            if m:
                out.append(m.group(1).strip())
    for extra in list(model_data.get("chuyen_dong_phu_hop") or []) + DEFAULT_MOTIONS:
        if len(out) >= min_n:
            break
        if extra not in out:
            out.append(extra)
    return out[:max_n]


# ---- bước 1: try-on ----------------------------------------------------------------

def run_try_on(job: dict, provider_key: str, product_img: Path, n: int = 3) -> list[Path]:
    prov = get(provider_key)
    m = model_of(job)
    if not m.check().usable:
        raise UserError("Model chưa dùng được (xem tab Model).")
    if not prov.does_try_on:
        set_step(job, "try_on", "bo_qua", ghi_chu=f"{prov.label} tự mặc thử khi tạo clip")
        set_step(job, "loc_anh", "bo_qua")
        return []
    front = m.front_photo()
    if not front:
        raise UserError("Model thiếu ảnh chính diện.")
    outs = prov.try_on(front, product_img, job_path(job) / "tryon", n)
    set_step(job, "try_on", "xong", provider=provider_key, anh_san_pham=str(product_img),
             anh=[str(p) for p in outs])
    return outs


# ---- bước 2: lọc ảnh ---------------------------------------------------------------

def score_try_on(job: dict) -> list[dict]:
    out = (job.get("dau_ra") or {}).get("try_on") or {}
    imgs = [Path(p) for p in out.get("anh", []) if Path(p).exists()]
    if not imgs:
        raise UserError("Chưa có ảnh try-on. Làm bước 1 trước.")
    return score_images(imgs, Path(out["anh_san_pham"]))


def choose_images(job: dict, paths: list[str]) -> None:
    if not paths:
        raise UserError("Chọn ít nhất 1 ảnh.")
    set_step(job, "loc_anh", "xong", anh_chon=paths)


# ---- bước 3: tạo clip --------------------------------------------------------------

def build_request(job: dict, product_img: Path, image_tpl: str | None, motion_tpl: str | None,
                  ref_video: str | None, san_pham: str, mau: str, background: Path | None = None,
                  ref_frames: bool = True) -> ClipRequest:
    m = model_of(job)
    tdir = Path(job["model_dir"]) / "templates"
    mtpl = tdir / motion_tpl if motion_tpl else None
    prompts = motion_prompts_from(mtpl, m.data)
    if m.is_child:
        prompts = [p for p in (clean_child_prompt(p)[0] for p in prompts) if p]
        for extra in DEFAULT_MOTIONS:          # bị loại bớt thì bổ sung cho đủ 4 clip
            if len(prompts) >= 4:
                break
            if extra not in prompts:
                prompts.append(extra)
    ref = Path(job["model_dir"]) / "motion_refs" / ref_video if ref_video else None
    frames = []
    if ref and ref_frames:
        fd = ref.parent / f"{ref.stem}_phan_tich"
        frames = sorted(fd.glob("doan*_1_*.jpg")) if fd.exists() else []
    if background is None:
        # Người dùng chốt 29/11: CHỈ dùng nền trong thư mục backgrounds/ của model (Drive), không phông mặc định
        from core.auto import background_dir, random_background
        background = random_background(job["model_dir"])
        if background is None:
            raise UserError(f"Chưa có ảnh nền nào trong `{background_dir(job['model_dir'])}`. Tạo thư mục con "
                            "(ví dụ `street`) rồi thêm ảnh nền (không có người) vào đó trước khi tạo video.")
    chosen = ((job.get("dau_ra") or {}).get("loc_anh") or {}).get("anh_chon", [])
    return ClipRequest(job_dir=job_path(job), model_dir=Path(job["model_dir"]), is_child=m.is_child,
                       product_image=product_img, images=[Path(p) for p in chosen],
                       motion_prompts=prompts, image_prompt_file=tdir / image_tpl if image_tpl else None,
                       motion_prompt_file=mtpl, motion_ref_video=ref, motion_ref_frames=frames,
                       san_pham=san_pham or "áo", mau=mau or "", background=background)


def run_clips(job: dict, provider_key: str, req: ClipRequest) -> list[Path]:
    prov = get(provider_key)
    if prov.does_try_on and job["buoc"].get("loc_anh") != "xong":
        raise UserError("Làm bước 1 (try-on) và bước 2 (chọn ảnh) trước.")
    set_step(job, "tao_clip", "dang_lam", provider=provider_key)
    try:
        outs = prov.make_clips(req, job_path(job) / "clips")
    except Exception:
        set_step(job, "tao_clip", "chua_lam")
        raise
    if not prov.does_try_on:   # Muse tự mặc thử: bước 1-2 là "bỏ qua", không phải "chưa làm"
        for s in ("try_on", "loc_anh"):
            if job["buoc"].get(s) != "xong":
                job["buoc"][s] = "bo_qua"
    set_step(job, "tao_clip", "xong", provider=provider_key, clip=[str(p) for p in outs],
             prompt_chuyen_dong=req.motion_prompts)
    return outs


# ---- bước 4: ghép ------------------------------------------------------------------

def job_clips(job: dict) -> list[Path]:
    return [Path(p) for p in ((job.get("dau_ra") or {}).get("tao_clip") or {}).get("clip", []) if Path(p).exists()]


SINGLE_MIN = 6.0   # 1 video liền mạch (Muse) dài ít nhất chừng này thì dùng nguyên, không cắt ghép


def full_sequence(clips: list[Path], total: float = 15.0) -> Path | None:
    """Video có diễn biến liền mạch thì giữ nguyên thứ tự:
    - video đã ghép sẵn dài gần đúng `total`, hoặc
    - chỉ có 1 video (Muse tạo 1 video ~10s) dài từ SINGLE_MIN giây."""
    for c in clips:
        if abs(video_info(c)[0] - total) <= 1.5:
            return c
    if len(clips) == 1 and video_info(clips[0])[0] >= SINGLE_MIN:
        return clips[0]
    return None


def assemble(job: dict, keep_sequence: bool, grain: bool, total: float = 15.0,
             trim_start: float = 0.0) -> tuple[Path, str]:
    """trim_start: bỏ bấy nhiêu giây đầu (video ảnh gốc: khoảng 0,5s đầu Muse đứng khựng rồi vẽ lại tóc)."""
    clips = job_clips(job)
    if not clips:
        raise UserError("Chưa có clip. Làm bước 3 trước.")
    out_dir = job_path(job) / "ket_qua"
    out_dir.mkdir(parents=True, exist_ok=True)
    seq = full_sequence(clips, total) if keep_sequence else None
    if seq:
        dur = video_info(seq)[0]
        start = trim_start if dur - trim_start >= SINGLE_MIN else 0.0
        length = min(dur - start, total)
        dest = out_dir / f"{job['id']}_{round(length)}s.mp4"
        ff = ffmpeg_path()
        vf = "scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,fps=30,setsar=1"
        if grain:
            vf += ",noise=alls=5:allf=t"
        r = subprocess.run([ff, "-v", "error", "-y", "-ss", f"{start}", "-i", str(seq), "-t", f"{total}", "-vf", vf,
                            "-an", "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p",
                            "-movflags", "+faststart", str(dest)], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"ffmpeg lỗi: {r.stderr[-500:]}")
        cut = f" Bỏ {start:g} giây đầu (đoạn khựng)." if start else ""
        note = (f"Giữ nguyên diễn biến của `{seq.name}` ({length:.1f} giây), chỉ đổi khung 1080x1920, 30fps, bỏ tiếng."
                f"{cut} Không cắt ghép để khỏi phá diễn biến.")
    else:
        singles = [c for c in clips if c != full_sequence(clips, total)] or clips
        plan = plan_shots(singles, total)
        dest = out_dir / f"{job['id']}_{round(total)}s.mp4"
        render(plan, dest, total, grain)
        write_scores(plan, dest.with_suffix(".csv"))
        note = "Chấm điểm và chọn: " + "; ".join(f"{s['clip']} {s['start']}-{s['end']}s" for s in plan.shots)
    set_step(job, "ghep_video", "xong", video=str(dest))
    return dest, note


# ---- bước 5: duyệt -----------------------------------------------------------------

def approve(job: dict, checked: list[str]) -> tuple[Path, str]:
    missing = [c for c in REVIEW_ITEMS if c not in (checked or [])]
    if missing:
        raise UserError("Chưa tick đủ bảng kiểm tra: " + "; ".join(missing))
    video = Path(((job.get("dau_ra") or {}).get("ghep_video") or {}).get("video", ""))
    if not video.exists():
        raise UserError("Chưa có video ghép. Làm bước 4 trước.")
    final = video.with_name(video.stem + "_DA_DUYET.mp4")
    shutil.copy2(video, final)
    set_step(job, "duyet", "xong", video_cuoi=str(final), da_kiem=checked)
    note = CHILD_NOTICE if job.get("la_tre_em") else "Khi đăng TikTok: bật nhãn nội dung AI."
    return final, note

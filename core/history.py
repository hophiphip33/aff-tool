"""Lịch sử job: tóm tắt trạng thái, lọc, lấy file kết quả để xem lại."""

from __future__ import annotations

import json
from pathlib import Path

from core import jobs as cj
from core.jobs import STATUS_LABELS, STEP_LABELS, STEPS

LOC_TAT_CA, LOC_DANG_DO, LOC_DA_DUYET = "Tất cả", "Đang làm dở", "Đã duyệt"
HISTORY_COLS = ["Job", "Model", "Sản phẩm", "Tạo lúc", "Tiến độ", "Bước tiếp theo", "Video cuối"]
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}


def _ok_file(p) -> Path | None:
    if not p:
        return None
    p = Path(p)
    return p if p.exists() else None


def summarize(job: dict) -> dict:
    """Tóm tắt 1 job: bao nhiêu bước xong, bước tiếp theo, đã duyệt chưa."""
    buoc = job.get("buoc") or {}
    done = [s for s in STEPS if buoc.get(s) in ("xong", "bo_qua")]
    nxt = next((s for s in STEPS if buoc.get(s) not in ("xong", "bo_qua")), None)
    final = _ok_file(((job.get("dau_ra") or {}).get("duyet") or {}).get("video_cuoi"))
    sp = job.get("san_pham") or {}
    return {
        "id": job.get("id", ""),
        "model": job.get("model_id", ""),
        "san_pham": (sp.get("product_name") or str(sp.get("product_id") or ""))[:60],
        "tao_luc": (job.get("tao_luc") or "").replace("T", " "),
        "so_xong": len(done),
        "buoc_tiep": STEP_LABELS[nxt] if nxt else "Hoàn tất",
        "da_duyet": buoc.get("duyet") == "xong" and final is not None,
        "video_cuoi": final,
        "du_lieu_gia": bool(job.get("du_lieu_gia")),
    }


def load_all() -> tuple[list[dict], list[str]]:
    """Đọc mọi job. Job hỏng (job.json lỗi) không làm hỏng cả danh sách, chỉ báo lại."""
    jobs, broken = [], []
    for d in cj.list_jobs():
        try:
            jobs.append(json.loads((d / "job.json").read_text(encoding="utf-8")))
        except Exception:
            broken.append(d.name)
    return jobs, broken


def filter_jobs(jobs: list[dict], status: str = LOC_TAT_CA, text: str = "") -> list[dict]:
    out = []
    t = (text or "").strip().lower()
    for j in jobs:
        s = summarize(j)
        if status == LOC_DA_DUYET and not s["da_duyet"]:
            continue
        if status == LOC_DANG_DO and s["da_duyet"]:
            continue
        if t and t not in f"{s['id']} {s['model']} {s['san_pham']}".lower():
            continue
        out.append(j)
    return out


def table_rows(jobs: list[dict]) -> list[list]:
    rows = []
    for j in jobs:
        s = summarize(j)
        name = s["san_pham"] + (" (dữ liệu giả)" if s["du_lieu_gia"] else "")
        rows.append([s["id"], s["model"], name, s["tao_luc"], f"{s['so_xong']}/{len(STEPS)}",
                     s["buoc_tiep"], "✅ có" if s["da_duyet"] else "chưa"])
    return rows


def detail(job: dict) -> dict:
    """Mọi thứ cần để xem lại 1 job: bảng bước, ảnh, clip, video. Bỏ qua file đã bị xóa."""
    buoc = job.get("buoc") or {}
    dau_ra = job.get("dau_ra") or {}
    d = cj.jobs_dir() / job["id"]
    steps = [(STEP_LABELS[s], STATUS_LABELS.get(buoc.get(s), buoc.get(s) or "?")) for s in STEPS]
    prod_imgs = [p for p in sorted((d / "san_pham").glob("*")) if p.suffix.lower() in IMG_EXT] \
        if (d / "san_pham").exists() else []
    try_on = [p for p in (_ok_file(x) for x in (dau_ra.get("try_on") or {}).get("anh") or []) if p]
    chosen = {str(p) for p in (_ok_file(x) for x in (dau_ra.get("loc_anh") or {}).get("anh_chon") or []) if p}
    clips = [p for p in (_ok_file(x) for x in (dau_ra.get("tao_clip") or {}).get("clip") or []) if p]
    ghep = _ok_file((dau_ra.get("ghep_video") or {}).get("video"))
    final = _ok_file((dau_ra.get("duyet") or {}).get("video_cuoi"))
    missing = []
    for step, key in (("try_on", "anh"), ("tao_clip", "clip")):
        for x in (dau_ra.get(step) or {}).get(key) or []:
            if not _ok_file(x):
                missing.append(str(x))
    for step, key in (("ghep_video", "video"), ("duyet", "video_cuoi")):
        x = (dau_ra.get(step) or {}).get(key)
        if x and not _ok_file(x):
            missing.append(str(x))
    return {
        "folder": d,
        "steps": steps,
        "product_images": prod_imgs,
        "try_on": try_on,
        "chosen": chosen,
        "clips": clips,
        "prompts": (dau_ra.get("tao_clip") or {}).get("prompt_chuyen_dong") or [],
        "provider": (dau_ra.get("tao_clip") or {}).get("provider") or (dau_ra.get("try_on") or {}).get("provider"),
        "video_ghep": ghep,
        "video_cuoi": final,
        "missing": missing,
    }

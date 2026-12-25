"""Job = model + sản phẩm + mẫu prompt. Lưu ở jobs/<ngày>_<model>_<mã sản phẩm>/job.json."""

from __future__ import annotations

import json
import shutil
import urllib.request
from datetime import datetime
from pathlib import Path

from core.config import jobs_dir
from models.profile import Model
from models.safety import CHILD_NOTICE

STEPS = ["try_on", "loc_anh", "tao_clip", "ghep_video", "duyet"]
STEP_LABELS = {"try_on": "Try-on", "loc_anh": "Lọc ảnh", "tao_clip": "Ảnh thành clip",
               "ghep_video": "Chọn cảnh và ghép 15s", "duyet": "Duyệt cuối"}
PRODUCT_FIELDS = ["product_id", "product_name", "unit_price", "sales_volumn", "revenue",
                  "revenue_growth_rate", "commission_rate", "launch_date", "seller_name",
                  "master_image_url", "win_score", "fit_score", "fit_ly_do", "tong_diem"]


STATUS_LABELS = {"chua_lam": "⚪ chưa làm", "dang_lam": "🟡 đang làm", "xong": "✅ xong", "bo_qua": "⏭️ bỏ qua"}


def list_jobs() -> list[Path]:
    d = jobs_dir()
    return sorted((j for j in d.iterdir() if (j / "job.json").exists()), reverse=True) if d.exists() else []


def load_job(job_id: str) -> dict:
    return json.loads((jobs_dir() / job_id / "job.json").read_text(encoding="utf-8"))


def save_job(job: dict) -> None:
    job["cap_nhat_luc"] = datetime.now().isoformat(timespec="seconds")
    (jobs_dir() / job["id"] / "job.json").write_text(json.dumps(job, ensure_ascii=False, indent=2),
                                                     encoding="utf-8")


def set_step(job: dict, step: str, status: str, **outputs) -> dict:
    job["buoc"][step] = status
    if outputs:
        job.setdefault("dau_ra", {}).setdefault(step, {}).update(outputs)
    save_job(job)
    return job


def job_path(job: dict) -> Path:
    return jobs_dir() / job["id"]


def job_dir_for(model: Model, product_id: str) -> Path:
    return jobs_dir() / f"{datetime.now():%Y%m%d}_{model.id}_{product_id}"


def _download(src: str, dest: Path) -> bool:
    try:
        if Path(src).exists():  # dữ liệu giả: ảnh nằm sẵn trên máy
            shutil.copy2(src, dest)
            return True
        req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            dest.write_bytes(resp.read())
        return True
    except Exception:
        return False


def create_job(model: Model, product: dict, image_urls: list[str], mock: bool) -> tuple[Path, int]:
    """Tạo (hoặc mở lại) job, tải ảnh sản phẩm. Trả về (thư mục job, số ảnh tải được)."""
    d = job_dir_for(model, str(product["product_id"]))
    img_dir = d / "san_pham"
    img_dir.mkdir(parents=True, exist_ok=True)
    saved = []
    for i, u in enumerate(u for u in image_urls if u):
        ext = ".webp" if "webp" in u.split("~")[-1].lower() and not Path(u).exists() else Path(u).suffix or ".jpg"
        if ext.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
            ext = ".jpg"
        dest = img_dir / f"{i:02d}{ext}"
        if _download(u, dest):
            saved.append(dest.name)
    jf = d / "job.json"
    job = json.loads(jf.read_text(encoding="utf-8")) if jf.exists() else {
        "id": d.name,
        "tao_luc": datetime.now().isoformat(timespec="seconds"),
        "model_id": model.id,
        "model_dir": str(model.folder),
        "la_tre_em": model.is_child,
        "du_lieu_gia": mock,
        "buoc": {s: "chua_lam" for s in STEPS},
        "mau_prompt": None,
    }
    job["san_pham"] = {k: product.get(k) for k in PRODUCT_FIELDS}
    job["anh_san_pham"] = saved
    job["cap_nhat_luc"] = datetime.now().isoformat(timespec="seconds")
    if model.is_child:
        job["ghi_chu_tre_em"] = CHILD_NOTICE
    jf.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
    return d, len(saved)

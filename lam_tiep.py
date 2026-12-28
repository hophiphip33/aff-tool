"""Làm nốt các món treo đang chờ (job có "cho_lam": true), lần lượt; hết lượt Muse thì dừng.

.venv\\Scripts\\python.exe lam_tiep.py          làm ảnh treo (nếu chưa có) + video, lưu Drive, đăng app
.venv\\Scripts\\python.exe lam_tiep.py --anh    chỉ làm sẵn ảnh treo (dùng khi hết lượt video)
"""
import ctypes
import sys
import time
from pathlib import Path

from core import auto, frames as fr, motions as mo
from core.jobs import job_path, list_jobs, load_job, save_job
from providers import get as get_provider

STOP = ("hết mức", "hết lượt", "không tải về được", "dang_nhap")
SMALL = ("giay", "mu", "tui", "kinh", "phu_kien")


def make_picture(job: dict) -> Path:
    """Giống bước 1 của auto._run_hanger, rồi ghi tên ảnh vào job["anh_treo_san"]."""
    s, name = auto.suggest(job), (job.get("san_pham") or {}).get("product_name") or ""
    mdir, jdir = Path(job["model_dir"]), job_path(job)
    kind = (mo.product_types(name) or [""])[0]
    scene = auto.pick_scene(auto.scenes_for(mdir, fr.hanger_frames(mdir), name, job.get("boi_canh") or ""))
    out = fr.dress(jdir, mdir, fr.close_scene(scene, jdir / "khung", kind), jdir / "san_pham" / s["anh"],
                   auto.with_size(s["san_pham"], name), s["mau"], get_provider(s["provider"]), template="treo")
    job = load_job(jdir.name)
    job["anh_treo_san"] = out.name
    save_job(job)
    return out


def main() -> int:
    only_pictures, bad = "--anh" in sys.argv, 0
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # không cho máy ngủ khi đang làm
    usual = auto.pick_hand_variant
    for d in sorted(p.name for p in list_jobs()):
        try:
            job = load_job(d)
        except Exception:
            continue
        if not job.get("cho_lam") or (only_pictures and job.get("anh_treo_san")):
            continue
        t, code = time.time(), d.split("_")[-1]
        try:
            if only_pictures:
                print(time.strftime("%H:%M"), code, "ảnh:", make_picture(job), flush=True)
            else:
                kind = (mo.product_types((job.get("san_pham") or {}).get("product_name") or "") or [""])[0]
                auto.pick_hand_variant = (lambda *a, **k: None) if kind in SMALL else usual
                s = auto.suggest(job)
                s.update(kieu_video="treo")   # dịch vụ: theo mặc định ở tab Cài đặt
                for line, _ in auto.run(d, s):
                    print(time.strftime("%H:%M"), code[-6:], line, flush=True)
                job = load_job(d)
                job.pop("cho_lam", None)
                save_job(job)
        except Exception as e:
            bad += 1
            print("LOI", code, str(e)[:500], flush=True)
            if any(x in str(e).lower() for x in STOP):
                print("DUNG LOAT", flush=True)
                break
        print(code, f"{(time.time() - t) / 60:.1f} phut", flush=True)
    return bad


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

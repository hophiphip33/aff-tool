"""Chờ sản phẩm được chọn hoặc gửi link trên điện thoại (App Video AI → Chọn sản phẩm) rồi tự làm video, lần lượt từng món.

chay_tool.bat tự bật file này ở một cửa sổ thu nhỏ. Đóng cửa sổ là dừng; mở lại thì làm tiếp món đang dở.
Hết lượt Muse thì trả món về hàng chờ và dừng hẳn, không thử lại liên tục.
"""
import ctypes
import json
import msvcrt
import sys
import time
import urllib.request
from pathlib import Path

import chay_loat as cl
from core import auto, chon_app as ca
from core.config import ROOT, load_config, local_video_api, models_dir
from core.errors import UserError, log_exception
from core.jobs import PRODUCT_FIELDS, create_job, list_jobs, load_job, save_job
from models.profile import list_models
from models.safety import product_violation

POLL = 20
WHY = {"dung": "Hết lượt Muse hoặc bị chặn. Khi có lượt, mở lại tool là làm tiếp",
       "hut": "Muse đã tạo video nhưng tải về hụt. Nhờ Claude lấy lại từ chat, đừng bấm Làm lại kẻo tốn lượt",
       "bo": "Muse từ chối sản phẩm này"}


def server_ready() -> bool:
    """API video local đang chạy (chưa chạy thì bật lên). Dịch vụ khác thì khỏi cần."""
    if ((load_config().get("AUTO") or {}).get("provider") or "muse") != "local_video_api":
        return True
    try:
        with urllib.request.urlopen(local_video_api()["URL"].rstrip("/") + "/readyz", timeout=5) as r:
            if json.loads(r.read()).get("ready"):
                return True
    except (OSError, ValueError):
        pass
    cl.say("bật server API local")
    return cl.restart_server()


def video_of(job: dict) -> Path | None:
    d = ((job.get("dau_ra") or {}).get("ghep_video") or {}).get("drive")
    return Path(d) if d and Path(d).is_file() else None


def from_link(ma: str) -> dict:
    """Món người dùng gửi bằng link: hỏi Kalodata tên, giá, ảnh (2 lần gọi, khoảng 0,2 credit) rồi gửi lên app."""
    from kalodata import search as ks
    prod = ks.client(False).product_detail(ma)
    if not prod.get("product_name"):
        raise UserError("Kalodata không có thông tin sản phẩm này, thử link khác")
    prod = {k: prod.get(k) for k in PRODUCT_FIELDS} | {"product_id": ma}
    urls = ks.product_image_urls(prod, False)
    prod["master_image_url"] = prod["master_image_url"] or (urls[0] if urls else None)
    try:
        ca.send_info(ma, prod, prod["master_image_url"] or "")
    except UserError as e:                       # chỉ để hiện trên app, không chặn việc làm video
        cl.say("⚠️ chưa gửi được tên, ảnh lên app:", e)
    return prod | {"_anh": urls}


def with_model(v: dict) -> dict:
    """Món gửi bằng link không ghi model: dùng AUTO.model trong config, không có thì model đầu tiên."""
    if v["model"]:
        return v
    ids = [m.id for m in list_models(models_dir())[0]]
    want = (load_config().get("AUTO") or {}).get("model")
    if not ids:
        raise UserError("Thư viện chưa có model nào")
    return v | {"model": want if want in ids else ids[0]}


def prepare(v: dict) -> str:
    """Tìm hoặc tạo job, đánh dấu cần làm. Trả về tên job."""
    model = next((m for m in list_models(models_dir())[0] if m.id == v["model"]), None)
    if not model:
        raise UserError(f"Máy này không có model {v['model']}")
    prod = v["duLieu"] | {"product_id": v["ma"]}
    if not prod.get("product_name"):
        prod = from_link(v["ma"])
    urls = prod.pop("_anh", None)
    bad = product_violation(prod.get("product_name") or "", model.is_child,
                            (model.data.get("tim_san_pham") or {}).get("tu_khoa_loai_tru", []))
    if bad:
        raise UserError(f"Tên sản phẩm chứa '{bad}', trái quy tắc của model")
    name = next((d.name for d in list_jobs() if d.name.endswith(f"_{model.id}_{v['ma']}")), None)
    if not name:
        from kalodata import search as ks
        d, n = create_job(model, prod, urls or ks.product_image_urls(prod, False), False)
        name = d.name
        if not n:
            raise UserError("Không tải được ảnh sản phẩm")
    job = load_job(name)
    if not job.get("anh_san_pham"):
        raise UserError("Sản phẩm chưa có ảnh nào")
    if not job.get("cho_lam") and video_of(job):      # bấm làm lại: làm lại cả ảnh treo
        job.pop("anh_treo_san", None)
        job.pop("cam_moc", None)
    job["cho_lam"] = True
    save_job(job)
    return name


def finished_before(v: dict) -> str | None:
    """Tool bị tắt sau khi có video nhưng trước khi báo lên app: chỉ cần đăng nốt."""
    if v["trangThai"] != "dang_lam":
        return None
    for d in list_jobs():
        if d.name.endswith(f"_{v['model']}_{v['ma']}"):
            job = load_job(d.name)
            return d.name if not job.get("cho_lam") and job.get("lam_tu_app") and video_of(job) else None
    return None


def make(v: dict) -> str:
    """Làm 1 món. Trả về 'xong' | 'loi' | 'dung' (dừng cả tool)."""
    ma, last = v["ma"], [""]
    try:
        v = with_model(v)
        name = finished_before(v)
        if not name and ca.has_video(ma):
            cl.say(ma, "đã có video trên app, không làm lại")
            ca.report(ma, "xong")
            return "xong"
        if not name:
            name = prepare(v)
            job = load_job(name)
            job["lam_tu_app"] = True
            save_job(job)
            if not server_ready():
                ca.report(ma, "chon", "Server API local không bật được")
                return "dung"

            def one(n, deadline):
                last[0] = cl.one(n, deadline)
                return last[0]
            done, _ = cl.run([name], one, cl.restart_server, time.time(), net=cl.wait_net)
            if not done:
                ca.report(ma, "chon" if last[0] == "dung" else "loi",
                          WHY.get(last[0], "Làm nhiều lần không ra video, xem logs/chay_loat.log"))
                return "dung" if last[0] == "dung" else "loi"
        job = load_job(name)
        line = auto.post_to_app(job, video_of(job))
        cl.say(ma, line)
        ca.report(ma, "xong", "" if line.startswith("📱") else "Video ở trên Drive, chưa đăng được lên app")
        return "xong"
    except Exception as e:
        log_exception("cho_chon", e)
        cl.say(ma, "LỖI", e)
        ca.report(ma, "loi", str(e))
        return "loi"


def main() -> int:
    if not ca.enabled():
        print(f"Máy này chưa có {ca.KEY} trong .env: không nhận sản phẩm chọn trên điện thoại.")
        return 0
    (ROOT / "cache").mkdir(exist_ok=True)
    lock = open(ROOT / "cache" / "cho_chon.lock", "w")
    try:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        print("Đã có một cửa sổ chờ chọn đang chạy.")
        return 0
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)   # máy ngủ thì không nhận được việc
    print("Đang chờ bạn chọn sản phẩm trên điện thoại. Đóng cửa sổ này là dừng; khi đang mở, máy không tự ngủ.")
    before = ""
    while True:
        err = ""
        try:
            for v in ca.waiting()[:1]:
                if ca.claim(v["ma"]):
                    cl.say("nhận", v["ma"], v["duLieu"].get("product_name") or "")
                    if make(v) == "dung":
                        cl.say("DỪNG: xem lý do trên app. Khi xử lý xong thì mở lại chay_tool.bat.")
                        return 1
        except Exception as e:
            err = str(e)
            if err != before:
                cl.say("⚠️", err)
        before = err
        time.sleep(POLL)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

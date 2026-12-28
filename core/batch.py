"""Chạy hàng loạt (người dùng yêu cầu 01/12): tối đa 20 sản phẩm, làm LẦN LƯỢT, xong sản phẩm này mới sang sản phẩm sau.

Mỗi sản phẩm: (tạo job + tải ảnh nếu là sản phẩm mới) → tự chọn ảnh/màu/mô tả → bốc ngẫu nhiên 1 ảnh gốc →
tự chọn động tác → Muse → lưu Drive (tên có mã sản phẩm + file .url).
- 1 sản phẩm lỗi: ghi lại, làm tiếp sản phẩm sau.
- Muse hết lượt: DỪNG cả loạt (làm tiếp cũng không được).
- Nút Dừng: tạo file cờ, tool dừng SAU sản phẩm đang làm (không cắt ngang Muse).
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

from core import auto
from core import frames as fr
from core.config import ROOT
from core.errors import UserError
from core.jobs import create_job, list_jobs, load_job
from models.profile import Model

MAX_PRODUCTS = 50          # 07/12 người dùng yêu cầu chạy 50 video
SRC_NEW = "Tìm mới trên Kalodata (top chưa có video)"
SRC_JOBS = "Sản phẩm đã có job nhưng chưa có video"
STOP_FLAG = ROOT / "cache" / "dung_hang_loat.flag"
QUOTA_WORDS = ("hết mức sử dụng", "hết lượt")


@dataclass
class Item:
    stt: int
    ten: str
    product_id: str
    job_id: str = ""
    ket_qua: str = "chờ"
    video: str = ""
    ghi_chu: str = ""


@dataclass
class Report:
    items: list[Item] = field(default_factory=list)

    def rows(self) -> list[list]:
        return [[i.stt, i.ten[:50], i.product_id, i.ket_qua, i.video, i.ghi_chu] for i in self.items]


COLS = ["#", "Sản phẩm", "Mã sản phẩm", "Kết quả", "Video", "Ghi chú"]


def _has_video(job: dict) -> bool:
    d = ((job.get("dau_ra") or {}).get("ghep_video") or {}).get("drive")
    return bool(d) and Path(d).exists()


def done_product_ids() -> set[str]:
    """Mã sản phẩm đã có job (dù làm xong hay chưa) HOẶC đã có video trên Drive (tên video bắt đầu bằng mã
    sản phẩm) — tìm mới thì bỏ qua để không làm trùng, kể cả khi job cũ đã bị xoá."""
    out = set()
    for d in list_jobs():
        try:
            out.add(str(load_job(d.name)["san_pham"]["product_id"]))
        except Exception:
            continue
    root = auto.out_root()
    if root.exists():
        for v in root.rglob("*.mp4"):
            pid = v.name.split("_", 1)[0]
            if pid.isdigit() and len(pid) >= 12:
                out.add(pid)
    return out


def pending_jobs(model: Model, n: int) -> list[dict]:
    return [j for j in auto.jobs_of_model(model.id) if not _has_video(j)][:n]


def search_params(model: Model):
    from kalodata import search as ks
    t = model.data.get("tim_san_pham") or {}
    return ks.SearchParams(keywords=t.get("tu_khoa") or [], category_ids=t.get("category_ids") or [],
                           price=t.get("khoang_gia") or "", commission=t.get("hoa_hong_toi_thieu") or "",
                           date_range="last7Day", pool=50, min_sales=20, mock=False)


def estimate(model: Model, source: str, n: int, provider_key: str = "muse") -> str:
    n = max(1, min(int(n), MAX_PRODUCTS))
    lines = []
    if source == SRC_NEW:
        from kalodata import search as ks
        pl = ks.plan(search_params(model))
        img_lo, img_hi = 0.01 * n, 0.4 * n
        lines.append(f"**Kalodata:** tìm {pl['calls']} lần (đã có sẵn kết quả hôm nay thì 0) + tải ảnh {n} sản phẩm: "
                     f"ước tính **{pl['credit_lo'] + img_lo:.2f}–{pl['credit_hi'] + img_hi:.1f} credit** "
                     f"(thực tế thường ~{0.1 * pl['calls'] + 0.01 * n:.2f}).")
    else:
        lines.append("**Kalodata:** 0 credit (dùng sản phẩm đã có job).")
    if provider_key == "muse":
        lines.append(f"**Muse:** {2 * n}–{6 * n} lượt ({n} sản phẩm × 2 lượt, thêm tối đa 2 lượt sửa mỗi bước nếu Muse "
                     f"tự báo lỗi). Tài khoản hết lượt giữa chừng thì tool dừng cả loạt.")
        lines.append(f"**Thời gian:** khoảng {8 * n}–{20 * n} phút. Trong lúc chạy **không bấm vào cửa sổ Chrome** của tool "
                     "và không tắt máy.")
    elif provider_key == "local_video_api":
        lines.append(f"**Muse (qua API local):** {2 * n} lượt ({n} sản phẩm × 2 lượt), sản phẩm lỗi được thử lại 1 lần. "
                     "Hết lượt giữa chừng thì tool dừng cả loạt. Không tắt cửa sổ server và không tắt máy.")
    return "\n\n".join(lines)


def request_stop() -> None:
    STOP_FLAG.parent.mkdir(parents=True, exist_ok=True)
    STOP_FLAG.write_text("dung", encoding="utf-8")


def _stop_requested() -> bool:
    return STOP_FLAG.exists()


def run_batch(model: Model, source: str, n: int, provider_key: str = "muse", base: str | None = None,
              rng: random.Random | None = None, kind: str | None = None) -> Iterator[tuple[str, Report]]:
    """Generator: (dòng tiến độ, bảng tổng kết hiện tại). base=None → mỗi sản phẩm bốc ngẫu nhiên 1 ảnh gốc.
    kind: kiểu video (auto.KINDS); None = theo config.json."""
    video_kind = auto.video_kind({"kieu_video": kind})
    rng = rng or random.Random()
    n = max(1, min(int(n), MAX_PRODUCTS))
    STOP_FLAG.unlink(missing_ok=True)
    rep = Report()

    # 1. danh sách sản phẩm
    if source == SRC_NEW:
        from kalodata import search as ks
        yield "🔎 Tìm sản phẩm trên Kalodata...", rep
        res = ks.search(model, search_params(model))
        have = done_product_ids()
        rows = [r for r in res["rows"] if str(r["product_id"]) not in have][:n]
        yield (f"   Gọi API {res['calls']} lần (từ bộ nhớ tạm {res['from_cache']}); {len(res['rows'])} sản phẩm qua lọc, "
               f"lấy **{len(rows)}** sản phẩm chưa làm."), rep
        todo = [("new", r) for r in rows]
    else:
        jobs = pending_jobs(model, n)
        yield f"📋 Có **{len(jobs)}** sản phẩm đã có job nhưng chưa có video.", rep
        todo = [("job", j) for j in jobs]
    for k, (_, x) in enumerate(todo, 1):
        sp = x if isinstance(x, dict) and "product_name" in x else x.get("san_pham", {})
        rep.items.append(Item(k, sp.get("product_name", ""), str(sp.get("product_id", "")),
                              job_id=x.get("id", "") if "buoc" in x else ""))
    if not todo:
        yield "Không còn sản phẩm nào để làm.", rep
        return
    bases = [p.name for p in fr.base_frames(model.folder)]

    # 2. lần lượt từng sản phẩm
    def one(kind, x, it):
        """Làm 1 sản phẩm. Trả về 'ok' | 'loi' | 'tu_choi' | 'het_luot'."""
        tag = f"[{it.stt}/{len(rep.items)}]"
        it.ket_qua = "⏳ đang làm"
        yield f"\n### {tag} {it.ten[:70]}", rep
        t0 = time.time()
        try:
            if kind == "new" and not it.job_id:
                from kalodata import search as ks
                urls = ks.product_image_urls(x, False)
                d, nimg = create_job(model, x, urls, False)
                it.job_id = d.name
                yield f"   {tag} Đã tạo job, tải {nimg} ảnh.", rep
            s = auto.suggest(load_job(it.job_id))
            s["provider"], s["kieu_video"] = provider_key, video_kind
            if bases and video_kind != auto.TREO:
                s["boi_canh"] = auto.GOC + (base if base in bases else rng.choice(bases))
            img = s.get("anh")
            job = load_job(it.job_id)
            note = ""
            if img and auto.face_count(auto.job_path(job) / "san_pham" / img) > 0:
                note = "⚠️ mọi ảnh sản phẩm đều có người: xem kỹ video"
                yield f"   {tag} ⚠️ Mọi ảnh sản phẩm đều có người mẫu, tool dùng ảnh tốt nhất: nhớ xem kỹ video.", rep
            yield (f"   {tag} Ảnh `{img}`, màu **{s['mau'] or '(theo ảnh)'}**, " + ("kiểu treo sản phẩm."
                   if video_kind == auto.TREO else f"bối cảnh `{s.get('boi_canh')}`, động tác `{s.get('dong_tac')}`.")), rep
            video = None
            for line, v in auto.run(it.job_id, s):
                yield f"   {tag} {line}", rep
                video = v or video
            mins = f"{round((time.time() - t0) / 60, 1)} phút"
            it.ket_qua, it.video = "✅ xong", Path(video).name if video else ""
            it.ghi_chu = f"{mins}; {note}" if note else mins
            yield f"   {tag} ✅ Xong sau {mins}.", rep
            return "ok"
        except Exception as e:
            msg = str(e)
            low = msg.lower()
            it.ket_qua, it.ghi_chu = "❌ lỗi", msg[:160]
            yield f"   {tag} ❌ {msg[:300]}", rep
            if any(w in low for w in QUOTA_WORDS):
                return "het_luot"
            if "không tải về được" in low:      # video đã có, chỉ tải hụt: làm lại là tốn thêm lượt
                it.ket_qua = "📥 đã tạo, chưa tải về"
                return "tai_loi"
            if "từ chối" in low or "chính sách" in low:
                it.ket_qua = "🚫 Muse từ chối (bỏ qua)"
                return "tu_choi"
            return "loi"

    def quota_stop(from_idx):
        for rest in rep.items[from_idx:]:
            if not rest.ket_qua.startswith("✅"):
                rest.ket_qua = "⏹️ chưa làm (Muse hết lượt)"

    stopped = False
    for k, ((kind, x), it) in enumerate(zip(todo, rep.items)):
        if _stop_requested():
            for rest in rep.items[k:]:
                rest.ket_qua = "⏹️ dừng"
            yield "⏹️ Đã dừng theo yêu cầu.", rep
            stopped = True
            break
        res = yield from one(kind, x, it)
        if res == "het_luot":
            quota_stop(k + 1)
            yield "⛔ **Muse đã hết lượt: dừng cả loạt.** Các sản phẩm còn lại để lần sau (chọn nguồn 'đã có job').", rep
            stopped = True
            break

    # 3. tự thử lại 1 lần các sản phẩm lỗi tạm thời (không thử lại sản phẩm bị Muse từ chối)
    if not stopped:
        retry = [(kind, x, it) for (kind, x), it in zip(todo, rep.items) if it.ket_qua == "❌ lỗi"]
        if retry:
            yield f"\n🔁 **Tự thử lại {len(retry)} sản phẩm bị lỗi tạm thời.**", rep
        for kind, x, it in retry:
            if _stop_requested():
                yield "⏹️ Đã dừng theo yêu cầu.", rep
                break
            res = yield from one(kind, x, it)
            if res == "het_luot":
                quota_stop(0)
                yield "⛔ **Muse đã hết lượt: dừng.**", rep
                break

    STOP_FLAG.unlink(missing_ok=True)
    if auto._CG_JOBS:
        yield "\n⏳ Chờ các bản cắt ghép đang chạy nền...", rep
        for line in auto.wait_cat_ghep():
            yield "   " + line, rep
    ok = sum(1 for i in rep.items if i.ket_qua.startswith("✅"))
    yield f"\n🏁 **Xong loạt: {ok}/{len(rep.items)} sản phẩm có video.** Video nằm trong `{auto.out_root()}`.", rep

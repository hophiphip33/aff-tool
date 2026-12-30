"""Tab Tìm sản phẩm: chọn model → bộ lọc tự điền → ước tính credit → xác nhận → kết quả → tạo job."""

from __future__ import annotations

import gradio as gr

from core.config import models_dir
from core.errors import friendly, log_exception
from core.jobs import create_job
from kalodata import search as ks
from models.profile import list_models, load_model
from models.safety import CHILD_NOTICE

MODE_MOCK = "Dữ liệu giả (miễn phí, để thử)"
MODE_REAL = "Kalodata thật (tốn credit)"
RANGES = [("1 ngày qua", "lastDay"), ("7 ngày qua", "last7Day"), ("30 ngày qua", "last30Day")]
TABLE_COLS = ["#", "Tên sản phẩm", "Giá (đ)", "Đã bán", "Tăng trưởng %", "Hoa hồng %",
              "Điểm win", "Điểm phù hợp", "Điểm tổng", "Lý do phù hợp"]


def _split(text: str) -> list[str]:
    return [x.strip() for x in (text or "").replace("\n", ",").split(",") if x.strip()]


def _model_choices() -> list[tuple[str, str]]:
    models, _ = list_models(models_dir())
    out = []
    for m in models:
        r = m.check()
        tag = "" if r.usable else f"  [{r.status}]"
        out.append((f"{m.data.get('ten_hien_thi') or m.id} ({m.id}){tag}", m.id))
    return out


def _params(keywords, cats, price, comm, rng, pool, min_sales, mode) -> ks.SearchParams:
    return ks.SearchParams(keywords=_split(keywords), category_ids=_split(cats), price=price or "",
                           commission=comm or "", date_range=rng, pool=int(pool or 50),
                           min_sales=int(min_sales or 0), mock=(mode == MODE_MOCK))


def _fmt_money(v) -> str:
    try:
        return f"{float(v):,.0f}".replace(",", ".")
    except (TypeError, ValueError):
        return str(v)


def _post_to_phone(model_id: str, rows: list[dict]) -> str:
    """Tìm xong thì đăng lên app để chọn trên điện thoại. Lỗi đăng không làm mất kết quả tìm."""
    from core import chon_app
    from core.batch import done_product_ids
    if not rows or not chon_app.enabled():
        return ""
    try:
        n = chon_app.post_products(model_id, rows, done_product_ids())
        return (f"\n\n📱 Đã đăng **{n}** sản phẩm chưa làm lên app: mở **Chọn sản phẩm** trên điện thoại, bấm "
                "**Làm video** là máy này tự làm.") if n else "\n\n📱 Mọi sản phẩm tìm được đều đã làm, không đăng lên app."
    except Exception as e:
        log_exception("search.post_app", e)
        return f"\n\n⚠️ Chưa đăng được lên app: {friendly(e)}"


def build_tab() -> None:
    rows_state = gr.State([])
    plan_ok = gr.State(False)
    img_plan_ok = gr.State(False)

    with gr.Row():
        model_dd = gr.Dropdown(_model_choices(), value=None, label="Chọn model", scale=3)
        reload_btn = gr.Button("🔄", scale=0, min_width=60)
    model_info = gr.Markdown()

    with gr.Row():
        keywords = gr.Textbox(label="Từ khóa (dấu phẩy)", info="Không có mã danh mục thì mỗi từ khóa = 1 lần gọi API")
        cats = gr.Textbox(label="Mã danh mục (dấu phẩy)", info="Có mã danh mục: chỉ 1 lần gọi API")
    with gr.Row():
        price = gr.Textbox(label="Khoảng giá (đ)", placeholder="80000-300000")
        comm = gr.Textbox(label="Hoa hồng tối thiểu", placeholder=">=8")
        rng = gr.Dropdown(RANGES, value="last7Day", label="Xét doanh số trong")
        pool = gr.Number(label="Số sản phẩm lấy về", value=50, precision=0)
        min_sales = gr.Number(label="Bỏ sản phẩm bán ít hơn", value=20, precision=0)
    mode = gr.Radio([MODE_MOCK, MODE_REAL], value=MODE_MOCK, label="Nguồn dữ liệu")
    excl_info = gr.Markdown()

    with gr.Row():
        est_btn = gr.Button("1️⃣ Ước tính chi phí")
        go_btn = gr.Button("2️⃣ Xác nhận và tìm", variant="primary", interactive=False)
    est_md = gr.Markdown()

    result_md = gr.Markdown()
    gallery = gr.Gallery(label="Kết quả (xếp theo điểm tổng)", columns=5, height=420, preview=False,
                         object_fit="contain")
    table = gr.Dataframe(headers=TABLE_COLS, interactive=False, wrap=True)
    pick = gr.CheckboxGroup(label="Tick chọn sản phẩm để tạo job")
    with gr.Row():
        img_est_btn = gr.Button("3️⃣ Ước tính chi phí tải ảnh")
        job_btn = gr.Button("4️⃣ Tải ảnh và tạo job", variant="primary", interactive=False)
    job_md = gr.Markdown()

    filter_inputs = [keywords, cats, price, comm, rng, pool, min_sales, mode]

    # ---------------------------------------------------------------------------
    def on_model(mid):
        if not mid:
            return ["", "", "", "", "", "", False, gr.update(interactive=False)]
        try:
            m = load_model(models_dir() / mid)
            r = m.check()
            t = m.data.get("tim_san_pham") or {}
            d = m.data
            info = (f"**{d.get('ten_hien_thi')}** · {d['do_tuoi'][0]}-{d['do_tuoi'][1]} tuổi · "
                    f"{d.get('gioi_tinh')} · {r.status}")
            if not r.usable:
                info += "\n\n❌ Model chưa dùng được: " + (r.locked or "; ".join(r.errors)) + \
                        " Sửa ở tab Model."
            extra = t.get("tu_khoa_loai_tru") or []
            excl = ("🔒 **Model trẻ em**: luôn loại đồ bơi, đồ lót, nội y, đồ ngủ hai dây, đồ xuyên thấu... "
                    "(cố định, không tắt được).") if m.is_child else ""
            if extra:
                excl += f"\n\nLoại thêm theo model: {', '.join(extra)}"
            return [info, ", ".join(t.get("tu_khoa") or []), ", ".join(t.get("category_ids") or []),
                    t.get("khoang_gia") or "", t.get("hoa_hong_toi_thieu") or "", excl, False,
                    gr.update(interactive=False)]
        except Exception as e:
            log_exception("search.on_model", e)
            return ["❌ " + friendly(e), "", "", "", "", "", False, gr.update(interactive=False)]

    def invalidate(*_):
        return False, gr.update(interactive=False), ""

    def on_estimate(mid, *vals):
        try:
            if not mid:
                return False, gr.update(interactive=False), "Chọn model trước."
            m = load_model(models_dir() / mid)
            r = m.check()
            if not r.usable:
                return False, gr.update(interactive=False), "❌ Model chưa dùng được, sửa ở tab Model."
            p = _params(*vals)
            pl = ks.plan(p)
            if p.mock:
                return True, gr.update(interactive=True), "🧪 Dữ liệu giả: **không tốn credit**. Bấm 2️⃣ để tìm."
            remain = ks.credit_remaining(False)
            lines = [f"- Số lần gọi API: **{pl['calls']}** (đã có sẵn kết quả hôm nay cho {pl['cached']}/{pl['total_requests']} lần)",
                     f"- Credit ước tính: **{pl['credit_lo']} - {pl['credit_hi']}** (thực tế thường thấp hơn)",
                     f"- Credit còn lại: **{remain if remain is not None else 'không rõ'}**"]
            if pl["over_limit"]:
                lines.append(f"\n❌ Vượt giới hạn credit mỗi lần chạy (tối đa {pl['max_calls']} lần gọi). "
                             "Thêm mã danh mục, bớt từ khóa, hoặc tăng giới hạn ở tab Cài đặt.")
                return False, gr.update(interactive=False), "\n".join(lines)
            if remain is not None and remain < pl["credit_hi"]:
                lines.append("\n⚠️ Credit còn lại có thể không đủ.")
            lines.append("\nKiểm tra kỹ rồi bấm **2️⃣ Xác nhận và tìm**.")
            return True, gr.update(interactive=True), "\n".join(lines)
        except Exception as e:
            log_exception("search.estimate", e)
            return False, gr.update(interactive=False), "❌ " + friendly(e)

    def on_search(mid, ok, *vals):
        empty = [[], "", [], None, gr.update(choices=[], value=[]), False, gr.update(interactive=False)]
        if not ok:
            return ["Bấm 1️⃣ Ước tính chi phí trước.", *empty]
        try:
            m = load_model(models_dir() / mid)
            p = _params(*vals)
            res = ks.search(m, p)
            rows = res["rows"]
            head = (f"Lấy về {res['raw_count']} sản phẩm "
                    f"({'dữ liệu giả' if p.mock else f'{res['calls']} lần gọi API, {res['from_cache']} lần dùng kết quả đã lưu'}). "
                    f"Còn **{len(rows)}** sản phẩm hợp lệ.")
            if res["excluded"]:
                head += "\n\n<details><summary>Đã loại " + str(len(res["excluded"])) + " sản phẩm (bấm để xem)</summary>\n\n" + \
                        "\n".join(f"- {n[:70]}: {why}" for n, why in res["excluded"]) + "\n</details>"
            if m.is_child:
                head += "\n\n" + CHILD_NOTICE
            if not p.mock:
                head += _post_to_phone(m.id, rows)
            gal = [(r.get("master_image_url"), f"#{i + 1} · {r['tong_diem']} điểm · {_fmt_money(r.get('unit_price'))}đ")
                   for i, r in enumerate(rows) if r.get("master_image_url")]
            tbl = [[i + 1, r.get("product_name"), _fmt_money(r.get("unit_price")), r.get("sales_volumn"),
                    r.get("revenue_growth_rate"), r.get("commission_rate"), r["win_score"], r["fit_score"],
                    r["tong_diem"], "; ".join(r.get("fit_ly_do") or [])] for i, r in enumerate(rows)]
            choices = [(f"#{i + 1} {r.get('product_name', '')[:60]} ({r['tong_diem']} điểm)", str(r["product_id"]))
                       for i, r in enumerate(rows)]
            return [head, rows, "", gal, tbl, gr.update(choices=choices, value=[]), False, gr.update(interactive=False)]
        except Exception as e:
            log_exception("search.run", e)
            return ["❌ " + friendly(e), *empty]

    def on_img_estimate(picked, mode_v):
        if not picked:
            return False, gr.update(interactive=False), "Tick chọn ít nhất 1 sản phẩm."
        ip = ks.image_plan(len(picked), mode_v == MODE_MOCK)
        if mode_v == MODE_MOCK:
            return True, gr.update(interactive=True), f"🧪 Dữ liệu giả: không tốn credit. Sẽ tạo {len(picked)} job."
        return True, gr.update(interactive=True), (
            f"Tải bộ ảnh của {len(picked)} sản phẩm = **{ip['calls']} lần gọi API**, "
            f"khoảng **{ip['credit_lo']} - {ip['credit_hi']} credit**. Bấm 4️⃣ để xác nhận.")

    def on_jobs(mid, ok, picked, rows, mode_v):
        if not ok:
            return "Bấm 3️⃣ Ước tính chi phí tải ảnh trước.", False, gr.update(interactive=False)
        try:
            m = load_model(models_dir() / mid)
            mock = mode_v == MODE_MOCK
            by_id = {str(r["product_id"]): r for r in rows}
            out = []
            for pid in picked:   # 1 sản phẩm lỗi không làm hỏng các sản phẩm khác
                prod = by_id[pid]
                name = (prod.get("product_name") or pid)[:50]
                try:
                    urls = ks.product_image_urls(prod, mock)
                    d, n = create_job(m, prod, urls, mock)
                    note = " (Kalodata không có bộ ảnh, dùng ảnh chính)" if n <= 1 and not mock else ""
                    out.append(f"- ✅ `{d.name}`: {n} ảnh{note}")
                except Exception as e:
                    log_exception("search.jobs", e)
                    out.append(f"- ❌ {name}: {friendly(e)}")
            msg = "**Kết quả tạo job:**\n" + "\n".join(out) + \
                  "\n\nJob nằm trong thư mục `jobs/`. Sang tab 🎬 Tạo video hoặc 🗂️ Lịch sử để làm tiếp."
            return msg, False, gr.update(interactive=False)
        except Exception as e:
            log_exception("search.jobs", e)
            return "❌ " + friendly(e), False, gr.update(interactive=False)

    reload_btn.click(lambda: gr.update(choices=_model_choices()), None, model_dd)
    model_dd.change(on_model, model_dd, [model_info, keywords, cats, price, comm, excl_info, plan_ok, go_btn])
    for comp in filter_inputs:
        comp.change(invalidate, None, [plan_ok, go_btn, est_md])
    est_btn.click(on_estimate, [model_dd, *filter_inputs], [plan_ok, go_btn, est_md])
    go_btn.click(on_search, [model_dd, plan_ok, *filter_inputs],
                 [result_md, rows_state, est_md, gallery, table, pick, plan_ok, go_btn])
    pick.change(lambda *_: (False, gr.update(interactive=False)), None, [img_plan_ok, job_btn])
    img_est_btn.click(on_img_estimate, [pick, mode], [img_plan_ok, job_btn, job_md])
    job_btn.click(on_jobs, [model_dd, img_plan_ok, pick, rows_state, mode], [job_md, img_plan_ok, job_btn])

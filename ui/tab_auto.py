"""Tab Chạy tự động: chọn model + quần áo + bối cảnh, bấm 1 nút, tool làm tới lúc video nằm trong Drive.

Bối cảnh có 2 cách:
- 🖼️ Ảnh gốc cố định (khuyên dùng): video nào cũng bắt đầu từ cùng 1 ảnh gốc, nên tóc, nền, ánh sáng,
  góc máy giống nhau giữa các lần. 2 lượt Muse (thay đồ + cử động).
- 🎲 Nền ngẫu nhiên: Muse vẽ cả cảnh từ đầu với 1 ảnh nền ngẫu nhiên. 1 lượt Muse, mỗi lần mỗi khác.
"""

from __future__ import annotations

from pathlib import Path

import gradio as gr

from core import auto
from core import batch as bt
from core import frames as fr
from core import motions as mo
from core import workflow as wf
from core.config import load_config, models_dir
from core.errors import friendly, log_exception
from core.jobs import job_path, load_job
from models.profile import list_models
from providers import PROVIDERS

PROVIDER_CHOICES = [(p.label, k) for k, p in PROVIDERS.items()]


def _model_choices():
    models, _ = list_models(models_dir())
    return [(m.data.get("ten") or m.id, m.id) for m in models]


def _product_choices(model_id):
    out = []
    for j in auto.jobs_of_model(model_id or ""):
        name = (j.get("san_pham") or {}).get("product_name", "") or j["id"]
        done = "✅ " if (j.get("dau_ra") or {}).get("ghep_video", {}).get("drive") else ""
        out.append((f"{done}{name[:70]}", j["id"]))
    return out


def _model_dir(mid):
    return models_dir() / mid if mid else None


def _bg_files(mid):
    d = _model_dir(mid)
    return [(f"{p.parent.name}/{p.name}", str(p)) for p in auto.backgrounds(d)] if d else []


def _default_provider():
    key = (load_config().get("AUTO") or {}).get("provider")
    return key if key in PROVIDERS else "muse"


def build_tab():
    gr.Markdown("### ⚡ Chạy tự động\nChọn **model**, **quần áo** và **bối cảnh**, bấm **Chạy tự động**. Tool tạo video "
                f"rồi lưu vào Drive: `{auto.out_root()}\\<tên model>\\<năm-tháng-ngày>\\<mã sản phẩm>_<mô tả>\\`.\n\n"
                "- **🧥 Treo sản phẩm** (mặc định): quần áo xen kẽ 2 kiểu (tay cầm móc giơ lên / treo có tay chạm), giày/mũ/túi đặt trên kệ, không có người mẫu. Tool tự chọn "
                "bối cảnh và động tác tay (2 lượt Muse).\n"
                "- **🧒 Người mẫu mặc sản phẩm**, có 2 cách:\n"
                "- **🖼️ Ảnh gốc cố định** (khuyên dùng): video nào cũng bắt đầu từ cùng 1 ảnh gốc, nên **tóc, nền, ánh "
                "sáng, góc máy giống nhau** giữa các lần. Muse thay đồ trên ảnh gốc rồi cho ảnh cử động (2 lượt Muse).\n"
                "- **🎲 Nền ngẫu nhiên**: Muse vẽ cả cảnh từ đầu (1 lượt Muse), mỗi lần mỗi khác.\n\n"
                "Quần áo ở đây là các sản phẩm đã tải ảnh (tạo job) ở tab 🔎 Tìm sản phẩm. ✅ là sản phẩm đã từng có video.")
    with gr.Row():
        model_dd = gr.Dropdown(_model_choices(), value=None, label="1. Model", scale=2)   # value=None: lỗi Gradio 6
        prod_dd = gr.Dropdown([], value=None, label="2. Quần áo", scale=4)
        refresh = gr.Button("🔄", scale=0, min_width=60)
    treo = auto.video_kind() == auto.TREO
    kind_rd = gr.Radio(auto.KINDS, value=auto.TREO if treo else "model", label="Kiểu video")
    with gr.Row(visible=not treo) as model_row:
        with gr.Column(scale=3):
            ctx_dd = gr.Dropdown([], value=None, label="3. Bối cảnh")
            bg_md = gr.Markdown()
            motion_dd = gr.Dropdown([], value=None, label="4. Động tác (tool tự chọn theo loại sản phẩm, đổi được)")
            motion_md = gr.Markdown()
            with gr.Row():
                tpl_img = gr.Dropdown([], label="Prompt HÌNH ẢNH (chỉ dùng với Nền ngẫu nhiên)")
                tpl_mot = gr.Dropdown([], label="Prompt HÀNH ĐỘNG (chỉ dùng với Nền ngẫu nhiên)")
        base_img = gr.Image(label="Ảnh gốc", height=300, interactive=False, scale=1)

    with gr.Row():
        prod_img = gr.Image(label="Ảnh sản phẩm tool chọn", height=260, interactive=False, scale=1)
        with gr.Column(scale=2):
            summary = gr.Markdown()
            with gr.Accordion("Tùy chỉnh thêm (không bắt buộc, tool đã tự điền)", open=False):
                provider = gr.Radio(PROVIDER_CHOICES, value=_default_provider(), label="Dịch vụ tạo video")
                img_dd = gr.Dropdown([], label="Ảnh sản phẩm chính (mặt quay ra máy)")
                extra_dd = gr.Dropdown([], value=[], multiselect=True, max_choices=fr.MAX_EXTRA,
                                       label=f"Ảnh góc khác gửi kèm: mặt trước/sau/nghiêng (tối đa {fr.MAX_EXTRA}, "
                                             "phải CÙNG MÀU; chỉ dùng với Treo sản phẩm)")
                with gr.Row():
                    san_pham = gr.Textbox(label="Mô tả sản phẩm (có chữ in thì ghi rõ chữ)")
                    mau = gr.Textbox(label="Màu")
                ref_vid = gr.Dropdown([], label="Video mẫu chuyển động")
                frames_cb = gr.Checkbox(value=False, label="Gửi thêm khung hình động tác cắt từ video mẫu "
                                        "(chỉ với Nền ngẫu nhiên; mặc định tắt)")
    run_btn = gr.Button("▶️ Chạy tự động", variant="primary", interactive=False, size="lg")
    log_md = gr.Markdown()
    result = gr.Video(label="Video đã lưu vào Drive", height=560)

    with gr.Accordion("🖼️ Tạo ảnh gốc mới (làm 1 lần cho mỗi bối cảnh)", open=False):
        gr.Markdown("Muse tạo 1 **ảnh** người mẫu đứng trong bối cảnh (đúng tóc, ánh sáng, góc máy, mặc đồ trơn). "
                    "Bạn xem, **ưng thì Lưu**; chưa ưng thì tạo lại. Mỗi lần tạo tốn **1 lượt Muse**. "
                    "Ảnh gốc lưu ở `<model>/khung_goc/`.")
        with gr.Row():
            new_bg = gr.Dropdown([], value=None, label="Ảnh nền cho ảnh gốc", scale=3)
            new_name = gr.Textbox(label="Tên ảnh gốc (không dấu)", placeholder="street_02", scale=2)
        with gr.Row():
            make_btn = gr.Button("Tạo ảnh gốc (1 lượt Muse)")
            save_btn = gr.Button("💾 Lưu làm ảnh gốc", variant="primary", interactive=False)
        new_md = gr.Markdown()
        new_img = gr.Image(label="Ảnh gốc vừa tạo", height=480, interactive=False)
        new_path = gr.State(None)

    # -----------------------------------------------------------------------------
    def _summary(prov_key, sp, mu, ti, tm, ctx, kind):
        p = PROVIDERS[prov_key]
        ok, msg = p.available()
        if kind == auto.TREO:
            how = "treo sản phẩm, bàn tay chạm khoe (tool tự chọn bối cảnh và động tác tay)"
            cost = "**2 lượt Muse** (1 ảnh + 1 video). " + p.estimate("tao_clip", 1)
            if not hasattr(p, "frames"):
                ok, msg = False, f"{p.label} chưa hỗ trợ kiểu treo sản phẩm. Chọn Muse hoặc API video local."
        elif (ctx or "").startswith(auto.GOC):
            how = f"ảnh gốc `{ctx[len(auto.GOC):]}`"
            cost = (f"Muse: **2 lượt** (thay đồ trên ảnh gốc + cho ảnh cử động), **thêm tối đa 2 lượt mỗi bước** nếu Muse "
                    "tự báo còn lỗi (tool tự yêu cầu sửa hết, lấy bản đã sửa). Mất khoảng 5-60 phút "
                    "(lâu hơn nếu Muse quá tải, tool tự thử lại). Trong lúc đó **không bấm vào cửa sổ Chrome** của tool.")
            if prov_key == "local_video_api":
                cost = p.estimate("tao_clip", 1)
            if not hasattr(p, "frames"):
                ok, msg = False, f"{p.label} chưa hỗ trợ ảnh gốc cố định. Chọn Muse."
        else:
            how = f"nền ngẫu nhiên, mẫu `{ti or '-'}` + `{tm or '-'}`"
            cost = p.estimate("tao_clip", 1)
        if not ctx and kind != auto.TREO:
            ok, msg = False, "Chưa có bối cảnh: tạo ảnh gốc mới (mục bên dưới) hoặc thêm ảnh nền vào `backgrounds/`."
        lines = [f"**Sẽ làm:** {sp or '?'} · màu **{mu or '(theo ảnh)'}** · {how}", f"**Chi phí:** {cost}"]
        if not ok:
            lines.append(f"\n❌ **Chưa chạy được:** {msg}")
        return "\n\n".join(lines), gr.update(interactive=ok)

    def _ctx_info(mid, ctx):
        d = _model_dir(mid)
        if not d or not ctx:
            return ("❌ Model chưa có ảnh gốc hay ảnh nền nào. Tạo ảnh gốc ở mục **Tạo ảnh gốc mới** bên dưới "
                    "(cần ảnh nền trong `backgrounds/`)." if d else ""), None
        if ctx.startswith(auto.GOC):
            p = fr.base_dir(d) / ctx[len(auto.GOC):]
            return ("🖼️ Video sẽ bắt đầu từ ảnh gốc này: giữ **tóc, bối cảnh, ánh sáng, góc máy** như ảnh. "
                    "Muse chỉ thay đồ và cho bé cử động."), str(p)
        group = ctx[len(auto.NEN):]
        n = len(auto.backgrounds(d, group))
        where = "mọi thư mục" if group == auto.ALL_BG else f"thư mục `{group}`"
        return f"🎲 Ảnh nền chọn ngẫu nhiên 1 trong **{n} ảnh** ({where} trong `{auto.background_dir(d)}`).", None

    def _motion_choices(mid):
        d = _model_dir(mid)
        return [(m.label(), m.name) for m in mo.list_motions(d)] if d else []

    def _motion_md(mid, name):
        d = _model_dir(mid)
        if not d or not name:
            return ("Chưa có động tác nào trong thư viện: tool dùng động tác mặc định. Thêm động tác ở tab 🎞️ Học từ video."
                    if d else "")
        try:
            m = mo.get_motion(d, name)
        except Exception as e:
            return "❌ " + friendly(e)
        vid = f" · video mẫu `{m.video}`" if m.video else ""
        if m.full:
            return (f"**Động tác `{m.name}`** 🚶 có di chuyển{vid}\n\n{m.mo_ta}\n\n"
                    f"Dùng prompt đầy đủ trong `{m.path.name}` (thay cho mẫu đứng tại chỗ). Máy lia nhẹ đi theo bé.")
        if m.moving:
            return (f"**Động tác `{m.name}`** 🚶 có di chuyển (mẫu chung `4_di_chuyen.txt`, máy lia nhẹ đi theo bé)"
                    f"{vid}\n\n" + m.body)
        return f"**Động tác `{m.name}`**{vid}\n\n" + m.body

    def on_model(mid, keep=None):
        d = _model_dir(mid)
        choices = auto.context_choices(d) if d else []
        values = [v for _, v in choices]
        last = auto._pick_context(d, keep) if d else None
        info, img = _ctx_info(mid, last)
        bgs = _bg_files(mid)
        return (gr.update(choices=_product_choices(mid), value=None),
                gr.update(choices=choices, value=last if last in values else None), info, img,
                gr.update(choices=bgs, value=bgs[0][1] if bgs else None),
                gr.update(choices=_motion_choices(mid), value=None))

    def on_ctx(mid, ctx, prov_key, sp, mu, ti, tm, kind):
        info, img = _ctx_info(mid, ctx)
        return (info, img, *_summary(prov_key, sp, mu, ti, tm, ctx, kind))

    def on_product(jid, prov_key, ctx, mid, kind):
        blank = [None, gr.update(choices=[], value=None), "", "", gr.update(choices=[], value=None),
                 gr.update(choices=[], value=None), gr.update(choices=[], value=None), "", gr.update(interactive=False),
                 gr.update(), "", gr.update(choices=[], value=[])]
        if not jid:
            return blank
        try:
            job = load_job(jid)
            s = auto.suggest(job)
            imgs = [p.name for p in wf.product_images(job)]
            tpls, refs = wf.templates(job), wf.motion_refs(job)
            pv = s["provider"] if s["provider"] in PROVIDERS else prov_key
            md, btn = _summary(pv, s["san_pham"], s["mau"], s["mau_hinh_anh"], s["mau_hanh_dong"], ctx, kind)
            return [str(job_path(job) / "san_pham" / s["anh"]) if s["anh"] else None,
                    gr.update(choices=imgs, value=s["anh"]), s["san_pham"], s["mau"],
                    gr.update(choices=tpls, value=s["mau_hinh_anh"]), gr.update(choices=tpls, value=s["mau_hanh_dong"]),
                    gr.update(choices=refs, value=s["video_mau"]), md, btn,
                    gr.update(choices=_motion_choices(mid), value=s.get("dong_tac")),
                    _motion_md(mid, s.get("dong_tac")), gr.update(choices=imgs, value=s["anh_them"])]
        except Exception as e:
            log_exception("auto.product", e)
            blank[7] = "❌ " + friendly(e)
            return blank

    def on_img(jid, name):
        return str(job_path(load_job(jid)) / "san_pham" / name) if jid and name else None

    def on_go(jid, prov_key, img, sp, mu, ti, tm, rv, ctx, frm, mot, kind, them):
        if not jid:
            yield "❌ Chọn model và quần áo trước.", None, gr.update(interactive=True)
            return
        settings = {"provider": prov_key, "anh": img, "san_pham": sp, "mau": mu, "mau_hinh_anh": ti,
                    "mau_hanh_dong": tm, "video_mau": rv, "boi_canh": ctx, "khung_hinh": frm, "dong_tac": mot,
                    "kieu_video": kind, "anh_them": [n for n in them or [] if n != img]}
        lines = []
        try:
            for line, video in auto.run(jid, settings):
                lines.append(line)
                yield "\n\n".join(lines), (str(video) if video else None), gr.update(interactive=False)
            yield "\n\n".join(lines), gr.update(), gr.update(interactive=True)
        except Exception as e:
            log_exception("auto.run", e)
            lines.append("❌ " + friendly(e))
            yield "\n\n".join(lines), None, gr.update(interactive=True)

    def on_make(mid, bg):
        if not mid or not bg:
            yield "❌ Chọn model và ảnh nền trước.", None, None, gr.update(interactive=False), gr.update(interactive=True)
            return
        yield ("⏳ Muse đang tạo ảnh gốc (thường 2-10 phút; không bấm vào cửa sổ Chrome của tool)...",
               None, None, gr.update(interactive=False), gr.update(interactive=False))
        try:
            img = fr.make_base(_model_dir(mid), Path(bg), PROVIDERS["muse"])
            yield ("✅ Xong. Xem kỹ tóc, mặt, bối cảnh, ánh sáng, góc máy. Ưng thì đặt tên rồi bấm **Lưu làm ảnh gốc**; "
                   "chưa ưng thì bấm Tạo lại."), str(img), str(img), gr.update(interactive=True), gr.update(interactive=True)
        except Exception as e:
            log_exception("auto.make_base", e)
            yield "❌ " + friendly(e), None, None, gr.update(interactive=False), gr.update(interactive=True)

    def on_save(mid, path, name):
        try:
            dest = fr.save_base(_model_dir(mid), Path(path), name)
            prod, ctxu, info, img, _, _m = on_model(mid, keep=auto.GOC + dest.name)
            return f"✅ Đã lưu ảnh gốc `{dest.name}`. Đã chọn sẵn ở ô **3. Bối cảnh**.", ctxu, info, img, \
                gr.update(interactive=False)
        except Exception as e:
            return "❌ " + friendly(e), gr.update(), gr.update(), gr.update(), gr.update()

    sum_in = [provider, san_pham, mau, tpl_img, tpl_mot, ctx_dd, kind_rd]
    refresh.click(lambda m: (gr.update(choices=_model_choices()), *on_model(m)), model_dd,
                  [model_dd, prod_dd, ctx_dd, bg_md, base_img, new_bg, motion_dd])
    model_dd.change(on_model, model_dd, [prod_dd, ctx_dd, bg_md, base_img, new_bg, motion_dd])
    ctx_dd.change(on_ctx, [model_dd, ctx_dd, provider, san_pham, mau, tpl_img, tpl_mot, kind_rd],
                  [bg_md, base_img, summary, run_btn])
    prod_dd.change(on_product, [prod_dd, provider, ctx_dd, model_dd, kind_rd],
                   [prod_img, img_dd, san_pham, mau, tpl_img, tpl_mot, ref_vid, summary, run_btn, motion_dd, motion_md,
                    extra_dd])
    motion_dd.change(_motion_md, [model_dd, motion_dd], motion_md)
    img_dd.change(on_img, [prod_dd, img_dd], prod_img)
    for comp in (provider, san_pham, mau, tpl_img, tpl_mot):
        comp.change(_summary, sum_in, [summary, run_btn])
    run_btn.click(lambda: gr.update(interactive=False), None, run_btn).then(
        on_go, [prod_dd, provider, img_dd, san_pham, mau, tpl_img, tpl_mot, ref_vid, ctx_dd, frames_cb, motion_dd,
                kind_rd, extra_dd],
        [log_md, result, run_btn])
    make_btn.click(on_make, [model_dd, new_bg], [new_md, new_img, new_path, save_btn, make_btn])
    save_btn.click(on_save, [model_dd, new_path, new_name], [new_md, ctx_dd, bg_md, base_img, save_btn])

    # ---- Chạy hàng loạt -----------------------------------------------------------
    with gr.Accordion(f"🔁 Chạy hàng loạt (tối đa {bt.MAX_PRODUCTS} sản phẩm cho model đang chọn ở ô 1)", open=False):
        gr.Markdown("Tool làm **lần lượt từng sản phẩm** (xong sản phẩm này mới sang sản phẩm sau): tải ảnh, tự chọn ảnh "
                    "(ưu tiên ảnh không có người), màu, mô tả, bối cảnh và động tác, tạo video theo **Kiểu video** ở trên, "
                    "lưu Drive. Sản phẩm lỗi thì bỏ qua làm tiếp; **Muse hết lượt thì dừng cả loạt**. "
                    "Mô tả sản phẩm lấy tự động từ tên, nên sản phẩm có chữ in nên xem kỹ video.")
        with gr.Row():
            b_src = gr.Radio([bt.SRC_NEW, bt.SRC_JOBS], value=bt.SRC_NEW, label="Nguồn sản phẩm", scale=3)
            b_n = gr.Slider(1, bt.MAX_PRODUCTS, value=5, step=1, label="Số sản phẩm", scale=2)
            b_base = gr.Dropdown([], value=None, label="Ảnh gốc (để trống = ngẫu nhiên mỗi sản phẩm)", scale=2,
                                 visible=not treo)
        with gr.Row():
            b_est = gr.Button("1️⃣ Ước tính chi phí")
            b_go = gr.Button("2️⃣ Chạy hàng loạt", variant="primary", interactive=False)
            b_stop = gr.Button("⏹️ Dừng sau sản phẩm đang làm")
        b_md = gr.Markdown()
        b_table = gr.Dataframe(headers=bt.COLS, interactive=False, wrap=True, label="Tổng kết")
        b_log = gr.Markdown()

    def on_b_est(mid, src, n, prov_key):
        if not mid:
            return "❌ Chọn model ở ô 1 trước.", gr.update(interactive=False)
        try:
            from models.profile import load_model
            m = load_model(_model_dir(mid))
            if not m.check().usable:
                return "❌ Model chưa dùng được (xem tab Model).", gr.update(interactive=False)
            return bt.estimate(m, src, n, prov_key) + "\n\nBấm **2️⃣ Chạy hàng loạt** để bắt đầu.", \
                gr.update(interactive=True)
        except Exception as e:
            log_exception("batch.est", e)
            return "❌ " + friendly(e), gr.update(interactive=False)

    def on_b_go(mid, src, n, base, prov_key, kind):
        from models.profile import load_model
        lines: list[str] = []
        try:
            m = load_model(_model_dir(mid))
            for line, rep in bt.run_batch(m, src, int(n), prov_key, base or None, kind=kind):
                lines.append(line)
                yield "\n\n".join(lines[-60:]), rep.rows(), gr.update(interactive=False)
            yield "\n\n".join(lines[-60:]), rep.rows(), gr.update(interactive=False)
        except Exception as e:
            log_exception("batch.run", e)
            lines.append("❌ " + friendly(e))
            yield "\n\n".join(lines[-60:]), gr.update(), gr.update(interactive=False)

    def on_b_stop():
        bt.request_stop()
        return "⏹️ Đã ghi nhận: tool sẽ dừng **sau khi xong sản phẩm đang làm** (không cắt ngang Muse)."

    def on_b_model(mid):
        d = _model_dir(mid)
        names = [p.name for p in fr.base_frames(d)] if d else []
        return gr.update(choices=names, value=None), gr.update(interactive=False)

    model_dd.change(on_b_model, model_dd, [b_base, b_go])
    kind_rd.change(lambda jid, k, *a: (gr.update(visible=k != auto.TREO), gr.update(visible=k != auto.TREO),
                                       *(_summary(*a, k) if jid else ("", gr.update(interactive=False)))),
                   [prod_dd, kind_rd, *sum_in[:-1]], [model_row, b_base, summary, run_btn])
    for comp in (b_src, b_n, provider):
        comp.change(lambda *_: gr.update(interactive=False), None, b_go)
    b_est.click(on_b_est, [model_dd, b_src, b_n, provider], [b_md, b_go])
    b_go.click(lambda: gr.update(interactive=False), None, b_go).then(
        on_b_go, [model_dd, b_src, b_n, b_base, provider, kind_rd], [b_log, b_table, b_go])
    b_stop.click(on_b_stop, None, b_md)

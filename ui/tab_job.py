"""Tab Tạo video, phần Quy trình job: 5 bước, mỗi bước 1 nút, có ước tính chi phí và duyệt."""

from __future__ import annotations

from pathlib import Path

import gradio as gr

from core import workflow as wf
from core.errors import friendly, log_exception
from core.jobs import STATUS_LABELS, STEP_LABELS, STEPS, list_jobs, load_job
from models.safety import CHILD_NOTICE
from providers import PROVIDERS

PROVIDER_CHOICES = [(p.label, k) for k, p in PROVIDERS.items()]


def _job_choices():
    out = []
    for j in list_jobs():
        try:
            job = load_job(j.name)
            out.append((f"{j.name} · {(job.get('san_pham') or {}).get('product_name', '')[:40]}", j.name))
        except Exception:
            continue
    return out


def _status_md(job: dict) -> str:
    sp = job.get("san_pham") or {}
    lines = [f"**{sp.get('product_name', '')}** · model `{job.get('model_id')}`"
             + (" · 🧪 dữ liệu giả" if job.get("du_lieu_gia") else "")]
    lines += [f"{i + 1}. {STEP_LABELS[s]}: {STATUS_LABELS.get(job['buoc'].get(s, 'chua_lam'))}" for i, s in enumerate(STEPS)]
    if job.get("la_tre_em"):
        lines.append("\n" + CHILD_NOTICE)
    return "\n".join(lines)


def _guess_color(name: str) -> str:
    for c in ("nâu", "đen", "trắng", "be", "kem", "xám", "xanh", "đỏ", "hồng", "vàng", "tím", "cam"):
        if c in (name or "").lower().split():
            return c
    return ""


def build_tab():
    gr.Markdown("### Quy trình job: try-on → lọc ảnh → tạo clip → ghép 15s → duyệt\n"
                "Job tạo ở tab **Tìm sản phẩm**. Trạng thái tự lưu, tắt tool mở lại vẫn làm tiếp được.")
    with gr.Row():
        # value=None: Gradio 6 mặc định tự chọn mục đầu tiên mà không chạy sự kiện change
        job_dd = gr.Dropdown(_job_choices(), value=None, label="Chọn job", scale=4)
        refresh = gr.Button("🔄", scale=0, min_width=60)
    status = gr.Markdown()
    provider = gr.Radio(PROVIDER_CHOICES, value="mock", label="Dịch vụ try-on / tạo clip")
    prov_md = gr.Markdown()
    with gr.Row():
        prod_dd = gr.Dropdown([], label="Ảnh áo dùng (chỉ 1 ảnh)")
        prod_img = gr.Image(label="Ảnh áo", height=200, interactive=False)

    with gr.Accordion("Bước 1: Try-on", open=True):
        n_try = gr.Slider(1, 4, value=3, step=1, label="Số ảnh try-on")
        with gr.Row():
            b1_est = gr.Button("Ước tính")
            b1_go = gr.Button("Chạy try-on", variant="primary", interactive=False)
        b1_md = gr.Markdown()
        b1_gal = gr.Gallery(label="Ảnh try-on", columns=4, height=300, preview=False, object_fit="contain")

    with gr.Accordion("Bước 2: Lọc ảnh (so màu với ảnh áo gốc, độ nét)", open=False):
        b2_go = gr.Button("Chấm điểm ảnh try-on")
        b2_tbl = gr.Dataframe(headers=["Ảnh", "Lệch màu ΔE", "Độ nét", "Điểm", "Nhận xét"], interactive=False)
        b2_pick = gr.CheckboxGroup(label="Chọn ảnh dùng tiếp")
        b2_save = gr.Button("Lưu lựa chọn", variant="primary")
        b2_md = gr.Markdown()

    with gr.Accordion("Bước 3: Tạo clip", open=False):
        with gr.Row():
            tpl_img = gr.Dropdown([], label="Mẫu prompt HÌNH ẢNH (độ chân thật)")
            tpl_mot = gr.Dropdown([], label="Mẫu prompt HÀNH ĐỘNG (học từ video)")
            ref_vid = gr.Dropdown([], label="Video mẫu chuyển động (Muse dùng)")
        with gr.Row():
            san_pham = gr.Textbox(label="Mô tả sản phẩm cho prompt", placeholder="áo khoác kaki 2 lớp cổ bẻ")
            mau = gr.Textbox(label="Màu", placeholder="nâu")
        with gr.Row():
            b3_est = gr.Button("Ước tính")
            b3_go = gr.Button("Tạo clip", variant="primary", interactive=False)
        b3_md = gr.Markdown()
        b3_vid = gr.Video(label="Clip đầu tiên", height=420)

    with gr.Accordion("Bước 4: Ghép video 15s", open=False):
        with gr.Row():
            keep_seq = gr.Checkbox(value=True, label="Nếu đã có video ghép sẵn ~15s (Muse) thì giữ nguyên diễn biến")
            grain = gr.Checkbox(value=False, label="Thêm hạt phim nhẹ")
        b4_go = gr.Button("Ghép 15s", variant="primary")
        b4_md = gr.Markdown()

    with gr.Accordion("Bước 5: Duyệt cuối", open=False):
        b5_vid = gr.Video(label="Video 15s", height=560)
        b5_check = gr.CheckboxGroup(wf.REVIEW_ITEMS, label="Bảng kiểm tra (tick đủ mới duyệt được)")
        b5_go = gr.Button("✅ Duyệt và xuất file", variant="primary")
        b5_md = gr.Markdown()

    b1_ok, b3_ok = gr.State(False), gr.State(False)

    # -----------------------------------------------------------------------------
    def on_job(jid):
        empty = [gr.update(choices=[], value=None)] * 4
        if not jid:
            return ["", *empty, None, "", "", [], None, None]
        try:
            job = load_job(jid)
            prods = [p.name for p in wf.product_images(job)]
            tpls = wf.templates(job)
            img_t = next((t for t in tpls if "hinh_anh" in t), None)
            mot_t = next((t for t in tpls if "hanh_dong" in t), None)
            refs = wf.motion_refs(job)
            name = (job.get("san_pham") or {}).get("product_name", "")
            d = job.get("dau_ra") or {}
            tryon = [(p, Path(p).name) for p in (d.get("try_on") or {}).get("anh", []) if Path(p).exists()]
            clips = wf.job_clips(job)
            final = (d.get("ghep_video") or {}).get("video")
            first_prod = str(wf.product_images(job)[0]) if prods else None
            return [_status_md(job), gr.update(choices=prods, value=prods[0] if prods else None),
                    gr.update(choices=tpls, value=img_t), gr.update(choices=tpls, value=mot_t),
                    gr.update(choices=refs, value=refs[0] if refs else None), first_prod,
                    name[:60], _guess_color(name), tryon, str(clips[0]) if clips else None,
                    final if final and Path(final).exists() else None]
        except Exception as e:
            log_exception("job.load", e)
            return ["❌ " + friendly(e), *empty, None, "", "", [], None, None]

    def on_prod(jid, name):
        if not jid or not name:
            return None
        from core.jobs import job_path
        return str(job_path(load_job(jid)) / "san_pham" / name)

    def on_provider(key):
        p = PROVIDERS[key]
        ok, msg = p.available()
        tail = "" if ok else f"\n\n❌ **Chưa dùng được:** {msg}"
        note = "" if p.does_try_on else "\n\nℹ️ Dịch vụ này tự mặc thử khi tạo clip: **bỏ qua bước 1-2**, làm thẳng bước 3."
        return f"**{p.label}**{note}{tail}", False, gr.update(interactive=False), False, gr.update(interactive=False)

    def est(key, step, n):
        p = PROVIDERS[key]
        ok, msg = p.available()
        if not ok:
            return False, gr.update(interactive=False), "❌ " + msg
        return True, gr.update(interactive=True), p.estimate(step, int(n)) + "\n\nBấm nút bên cạnh để chạy."

    def on_b1(jid, ok, key, prod, n):
        if not ok:
            return "Bấm Ước tính trước.", [], gr.update(), False, gr.update(interactive=False)
        if not jid or not prod:
            return "❌ Chọn job và ảnh áo trước.", [], gr.update(), False, gr.update(interactive=False)
        try:
            job = load_job(jid)
            from core.jobs import job_path
            outs = wf.run_try_on(job, key, job_path(job) / "san_pham" / prod, int(n))
            msg = "✅ Xong. Sang bước 2 để chấm điểm và chọn ảnh." if outs else \
                "⏭️ Dịch vụ này tự mặc thử: đã bỏ qua bước 1-2. Sang bước 3."
            return msg, [(str(p), p.name) for p in outs], _status_md(load_job(jid)), False, gr.update(interactive=False)
        except Exception as e:
            log_exception("job.b1", e)
            return "❌ " + friendly(e), [], gr.update(), False, gr.update(interactive=False)

    def on_b2(jid):
        if not jid:
            return None, gr.update(), "❌ Chọn job trước."
        try:
            rows = wf.score_try_on(load_job(jid))
            tbl = [[r["anh"], r["lech_mau"], r["do_net"], r["diem"], r["nhan_xet"]] for r in rows]
            good = [r["path"] for r in rows if r["lech_mau"] < 25][:2] or [rows[0]["path"]]
            return tbl, gr.update(choices=[(f"{r['anh']} ({r['diem']} điểm)", r["path"]) for r in rows], value=good), \
                "ΔE dưới 12 là màu khớp, 12-25 hơi lệch, trên 25 lệch rõ. Đã chọn sẵn ảnh tốt, sửa nếu cần."
        except Exception as e:
            log_exception("job.b2", e)
            return None, gr.update(), "❌ " + friendly(e)

    def on_b2_save(jid, picked):
        try:
            wf.choose_images(load_job(jid), picked)
            return f"✅ Đã chọn {len(picked)} ảnh.", _status_md(load_job(jid))
        except Exception as e:
            return "❌ " + friendly(e), gr.update()

    def on_b3(jid, ok, key, prod, ti, tm, rv, sp, mu):
        if not ok:
            return "Bấm Ước tính trước.", None, gr.update(), False, gr.update(interactive=False)
        if not jid or not prod:
            return "❌ Chọn job và ảnh áo trước.", None, gr.update(), False, gr.update(interactive=False)
        try:
            job = load_job(jid)
            from core.jobs import job_path
            req = wf.build_request(job, job_path(job) / "san_pham" / prod, ti, tm, rv, sp, mu)
            outs = wf.run_clips(job, key, req)
            lines = [f"✅ Đã tạo {len(outs)} clip:"] + [f"- `{p.name}`" for p in outs]
            if PROVIDERS[key].does_try_on:
                lines.append("\nPrompt chuyển động từng clip:\n" + "\n".join(f"{i + 1}. {m}" for i, m in enumerate(req.motion_prompts)))
            return "\n".join(lines), str(outs[0]), _status_md(load_job(jid)), False, gr.update(interactive=False)
        except Exception as e:
            log_exception("job.b3", e)
            return "❌ " + friendly(e), None, _status_md(load_job(jid)) if jid else gr.update(), False, gr.update(interactive=False)

    def on_b4(jid, keep, gr_):
        try:
            dest, note = wf.assemble(load_job(jid), bool(keep), bool(gr_))
            return f"✅ Đã xuất `{dest.name}`. {note}", str(dest), _status_md(load_job(jid))
        except Exception as e:
            log_exception("job.b4", e)
            return "❌ " + friendly(e), None, gr.update()

    def on_b5(jid, checked):
        try:
            final, note = wf.approve(load_job(jid), checked)
            return f"✅ Đã duyệt. File để đăng: `{final}`\n\n{note}", _status_md(load_job(jid))
        except Exception as e:
            return "❌ " + friendly(e), gr.update()

    refresh.click(lambda: gr.update(choices=_job_choices()), None, job_dd)
    job_dd.change(on_job, job_dd, [status, prod_dd, tpl_img, tpl_mot, ref_vid, prod_img, san_pham, mau, b1_gal,
                                   b3_vid, b5_vid])
    prod_dd.change(on_prod, [job_dd, prod_dd], prod_img)
    provider.change(on_provider, provider, [prov_md, b1_ok, b1_go, b3_ok, b3_go])
    b1_est.click(lambda k, n: est(k, "try_on", n), [provider, n_try], [b1_ok, b1_go, b1_md])
    b1_go.click(on_b1, [job_dd, b1_ok, provider, prod_dd, n_try], [b1_md, b1_gal, status, b1_ok, b1_go])
    b2_go.click(on_b2, job_dd, [b2_tbl, b2_pick, b2_md])
    b2_save.click(on_b2_save, [job_dd, b2_pick], [b2_md, status])
    b3_est.click(lambda k: est(k, "tao_clip", 4), provider, [b3_ok, b3_go, b3_md])
    b3_go.click(on_b3, [job_dd, b3_ok, provider, prod_dd, tpl_img, tpl_mot, ref_vid, san_pham, mau],
                [b3_md, b3_vid, status, b3_ok, b3_go])
    b4_go.click(on_b4, [job_dd, keep_seq, grain], [b4_md, b5_vid, status])
    b5_go.click(on_b5, [job_dd, b5_check], [b5_md, status])
    return job_dd   # để tab Lịch sử mở lại job ở đây

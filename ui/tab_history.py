"""Tab Lịch sử: danh sách job, trạng thái, xem lại kết quả, mở lại để làm tiếp."""

from __future__ import annotations

import os

import gradio as gr

from core import history as hs
from core.errors import friendly, log_exception
from core.jobs import load_job

TAB_TAO_VIDEO = "tab_tao_video"


def _choices(jobs):
    return [(f"{r[0]} · {r[2][:40]}", r[0]) for r in hs.table_rows(jobs)]


def build_tab(tabs: gr.Tabs, job_dd_tao_video: gr.Dropdown):
    """Trả về (hàm tải danh sách, đầu vào, đầu ra) để app tự tải khi mở tab."""
    gr.Markdown("### Lịch sử job\nMọi job đã tạo, kể cả job làm dở. Chọn 1 job để xem lại kết quả, "
                "hoặc bấm **Làm tiếp** để mở job đó ở tab 🎬 Tạo video.")
    with gr.Row():
        loc = gr.Radio([hs.LOC_TAT_CA, hs.LOC_DANG_DO, hs.LOC_DA_DUYET], value=hs.LOC_TAT_CA, label="Lọc", scale=3)
        tim = gr.Textbox(label="Tìm (mã job, model, tên sản phẩm)", scale=3)
        reload_btn = gr.Button("🔄 Tải lại", scale=0, min_width=100)
    count_md = gr.Markdown()
    table = gr.Dataframe(headers=hs.HISTORY_COLS, interactive=False, wrap=True)

    with gr.Row():
        job_dd = gr.Dropdown([], value=None, label="Xem job", scale=4)   # value=None: lỗi Gradio 6
        open_btn = gr.Button("▶️ Làm tiếp ở tab Tạo video", scale=1)
        folder_btn = gr.Button("📂 Mở thư mục job", scale=1)
    info = gr.Markdown()
    with gr.Row():
        final_vid = gr.Video(label="Video cuối (đã duyệt)", height=420)
        ghep_vid = gr.Video(label="Video ghép 15s (trước khi duyệt)", height=420)
    imgs = gr.Gallery(label="Ảnh sản phẩm và ảnh try-on", columns=6, height=240, preview=False, object_fit="contain")
    clips = gr.Gallery(label="Clip đã tạo", columns=5, height=260, preview=False, object_fit="contain")

    # ---------------------------------------------------------------------------
    def on_list(status, text):
        try:
            all_jobs, broken = hs.load_all()
            jobs = hs.filter_jobs(all_jobs, status, text)
            n_ok = sum(hs.summarize(j)["da_duyet"] for j in all_jobs)
            msg = f"Có **{len(all_jobs)} job**, {n_ok} job đã duyệt. Đang hiện {len(jobs)} job."
            if broken:
                msg += f"\n\n⚠️ Không đọc được {len(broken)} job (file job.json bị hỏng): " + ", ".join(broken)
            return msg, hs.table_rows(jobs), gr.update(choices=_choices(jobs), value=None)
        except Exception as e:
            log_exception("history.list", e)
            return "❌ " + friendly(e), None, gr.update(choices=[], value=None)

    def on_job(jid):
        empty = ["", None, None, [], []]
        if not jid:
            return empty
        try:
            job = load_job(jid)
            s = hs.summarize(job)
            d = hs.detail(job)
            sp = job.get("san_pham") or {}
            lines = [f"**{sp.get('product_name') or jid}**",
                     f"Model `{s['model']}` · tạo lúc {s['tao_luc']} · dịch vụ: {d['provider'] or 'chưa chọn'}"
                     + (" · 🧪 dữ liệu giả" if s["du_lieu_gia"] else ""),
                     "", "| Bước | Trạng thái |", "|---|---|"]
            lines += [f"| {a} | {b} |" for a, b in d["steps"]]
            lines.append(f"\n**Bước tiếp theo:** {s['buoc_tiep']}")
            if d["prompts"]:
                lines.append("\n**Câu chuyển động đã dùng:**\n" + "\n".join(f"{i + 1}. {p}" for i, p in enumerate(d["prompts"])))
            if d["missing"]:
                lines.append(f"\n⚠️ {len(d['missing'])} file kết quả đã bị xóa hoặc di chuyển, không hiện được.")
            if job.get("ghi_chu_tre_em"):
                lines.append("\n" + job["ghi_chu_tre_em"])
            gal = [(str(p), f"sản phẩm · {p.name}") for p in d["product_images"]]
            gal += [(str(p), ("✅ đã chọn · " if str(p) in d["chosen"] else "try-on · ") + p.name) for p in d["try_on"]]
            cl = [(str(p), p.name) for p in d["clips"]]
            return ["\n".join(lines), str(d["video_cuoi"]) if d["video_cuoi"] else None,
                    str(d["video_ghep"]) if d["video_ghep"] else None, gal, cl]
        except Exception as e:
            log_exception("history.job", e)
            return ["❌ " + friendly(e), None, None, [], []]

    def on_open(jid):
        if not jid:
            return gr.update(), gr.update(), "Chọn job trước."
        from ui.tab_job import _job_choices
        return gr.Tabs(selected=TAB_TAO_VIDEO), gr.update(choices=_job_choices(), value=jid), gr.update()

    def on_folder(jid):
        if not jid:
            return "Chọn job trước."
        try:
            folder = hs.detail(load_job(jid))["folder"]
            os.startfile(folder)   # chỉ có trên Windows; tool chạy trên máy của bạn
            return gr.update()
        except Exception as e:
            log_exception("history.folder", e)
            return f"Không mở được thư mục. Đường dẫn: `{hs.cj.jobs_dir() / jid}`"

    outs = [count_md, table, job_dd]
    reload_btn.click(on_list, [loc, tim], outs)
    loc.change(on_list, [loc, tim], outs)
    tim.submit(on_list, [loc, tim], outs)
    job_dd.change(on_job, job_dd, [info, final_vid, ghep_vid, imgs, clips])
    open_btn.click(on_open, job_dd, [tabs, job_dd_tao_video, info])
    folder_btn.click(on_folder, job_dd, info)
    return on_list, [loc, tim], outs

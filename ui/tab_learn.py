"""Tab Học từ video: video mẫu → tách cảnh → mô tả (Claude Haiku hoặc tự điền) → prompt hành động → lưu mẫu."""

from __future__ import annotations

import re
import shutil
import urllib.request
from pathlib import Path

import gradio as gr

from core import motions as mo
from core.config import models_dir
from core.errors import UserError, friendly, log_exception
from models.profile import list_models, load_model
from video import learn
from video.assemble import VIDEO_EXT

SRC_UPLOAD, SRC_MODEL, SRC_LINK = "Tải video lên", "Video trong motion_refs/ của model", "Link TikTok (qua Kalodata, tốn credit)"


def _model_choices():
    ms, _ = list_models(models_dir())
    return [(f"{m.data.get('ten_hien_thi') or m.id} ({m.id})", m.id) for m in ms if m.check().usable]


def _ref_videos(mid: str):
    if not mid:
        return []
    d = models_dir() / mid / "motion_refs"
    return sorted(p.name for p in d.iterdir() if p.suffix.lower() in VIDEO_EXT) if d.exists() else []


def video_id_from_link(link: str) -> str | None:
    m = re.search(r"/video/(\d{8,25})", link or "")
    return m.group(1) if m else None


def build_tab() -> None:
    gr.Markdown("### Học từ video mẫu\nTool chỉ học **cách quay, nhịp, chuyển động**. Không chép mặt, người, logo, chữ, "
                "nhạc hay thương hiệu của video gốc. Kết quả là **prompt hành động**, dùng chung với prompt hình ảnh của model.")
    an_state = gr.State(None)       # learn.Analysis
    link_ok = gr.State(False)
    ai_ok = gr.State(False)

    with gr.Row():
        model_dd = gr.Dropdown(_model_choices(), value=None, label="Model", scale=3)
        reload_btn = gr.Button("🔄", scale=0, min_width=60)
    src = gr.Radio([SRC_UPLOAD, SRC_MODEL, SRC_LINK], value=SRC_UPLOAD, label="Nguồn video mẫu")
    with gr.Row():
        up = gr.File(label="Video mp4", file_types=["video"])
        ref_dd = gr.Dropdown([], value=None, label="Video trong motion_refs/")
        with gr.Column():
            link = gr.Textbox(label="Link TikTok đầy đủ", placeholder="https://www.tiktok.com/@ten/video/1234567890")
            link_est = gr.Button("Ước tính chi phí lấy video", size="sm")
            link_go = gr.Button("Xác nhận lấy video", size="sm", interactive=False)
    link_md = gr.Markdown()

    step1 = gr.Button("1️⃣ Tách cảnh và lấy khung hình", variant="primary")
    info = gr.Markdown()
    frames_gal = gr.Gallery(label="Khung hình đại diện", columns=8, height=260, preview=False, object_fit="contain")

    with gr.Row():
        ai_est = gr.Button("2️⃣ Ước tính chi phí mô tả bằng Claude Haiku")
        ai_go = gr.Button("Xác nhận và mô tả", variant="primary", interactive=False)
    ai_md = gr.Markdown()
    table = gr.Dataframe(headers=learn.TABLE_COLS, interactive=True, wrap=True,
                         label="Bảng phân cảnh (sửa trực tiếp được; không có key thì tự điền cột Hành động)")
    the_thai = gr.Textbox(label="Thần thái chung của video", lines=2)

    step3 = gr.Button("3️⃣ Viết prompt hành động", variant="primary")
    prompt = gr.Textbox(label="Prompt hành động (sửa thoải mái)", lines=16)
    warn = gr.Markdown()
    with gr.Accordion("Lưu thành mẫu cho cách cũ 'Nền ngẫu nhiên'", open=False):
        with gr.Row():
            tpl_name = gr.Textbox(label="Tên mẫu (không dấu)", placeholder="hanh_dong_cong_tu")
            save_btn = gr.Button("💾 Lưu vào templates/ của model")
        save_md = gr.Markdown()

    gr.Markdown("### 💃 Lưu vào THƯ VIỆN ĐỘNG TÁC (dùng cho ảnh gốc cố định)\n"
                "Động tác được viết lại dạng **đứng tại chỗ** (bước đi đổi thành đung đưa tại chỗ) để bé luôn thấy toàn thân. "
                "Tick các **loại sản phẩm hợp** với động tác này: khi chạy, tool tự chọn động tác hợp với sản phẩm. "
                "Video mẫu được lưu kèm để Muse học phong thái.")
    motion_body = gr.Textbox(label="Động tác theo từng giây (sửa thoải mái)", lines=8)
    motion_tags = gr.CheckboxGroup(mo.TYPE_CHOICES, value=[mo.TAT_CA], label="Hợp với loại sản phẩm")
    with gr.Row():
        motion_name = gr.Textbox(label="Tên động tác (không dấu)", placeholder="cong_tu_dut_tui", scale=2)
        motion_desc = gr.Textbox(label="Ghi chú ngắn", placeholder="đút tay túi, gãi đầu cười", scale=3)
        motion_save = gr.Button("💾 Lưu vào thư viện động tác", variant="primary", scale=1)
    motion_msg = gr.Markdown()

    # ---------------------------------------------------------------------------
    def on_model(mid):
        return gr.update(choices=_ref_videos(mid), value=None)

    def on_link_est(mid, lk):
        vid = video_id_from_link(lk)
        if not mid:
            return False, gr.update(interactive=False), "Chọn model trước."
        if not vid:
            return False, gr.update(interactive=False), (
                "❌ Không đọc được mã video. Cần link đầy đủ dạng `tiktok.com/@ten/video/123...`. "
                "Link rút gọn (vt.tiktok.com) hãy mở trên trình duyệt rồi copy link đầy đủ.")
        return True, gr.update(interactive=True), (
            f"Mã video `{vid}`. Lấy link tải qua Kalodata `/tiktok/video/url`: **1 lần gọi API, khoảng 0,2-0,4 credit**. "
            "⚠️ Chức năng này **chưa thử với API thật**; nếu lỗi, hãy tự lưu video rồi tải lên.")

    def on_link_go(mid, lk, ok):
        if not ok:
            return False, gr.update(interactive=False), "Bấm ước tính trước.", gr.update()
        try:
            from kalodata.search import client
            vid = video_id_from_link(lk)
            url = client(False).video_url(vid)
            if not url:
                raise UserError("Kalodata không trả về link video. Hãy tự lưu video rồi tải lên.")
            dest = models_dir() / mid / "motion_refs" / f"tiktok_{vid}.mp4"
            dest.parent.mkdir(parents=True, exist_ok=True)
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                dest.write_bytes(r.read())
            return False, gr.update(interactive=False), f"✅ Đã lưu `{dest.name}` vào motion_refs/. Chọn nguồn 'Video trong motion_refs/'.", \
                gr.update(choices=_ref_videos(mid), value=dest.name)
        except Exception as e:
            log_exception("learn.link", e)
            return False, gr.update(interactive=False), "❌ " + friendly(e), gr.update()

    def on_step1(mid, source, upf, refname):
        try:
            if not mid:
                raise UserError("Chọn model trước.")
            m = load_model(models_dir() / mid)
            if source == SRC_UPLOAD:
                if not upf:
                    raise UserError("Chưa tải video lên.")
                src_p = Path(upf if isinstance(upf, str) else upf.name)
                video = m.folder / "motion_refs" / src_p.name
                video.parent.mkdir(parents=True, exist_ok=True)
                if not video.exists():
                    shutil.copy2(src_p, video)   # lưu lại vào thư viện model để dùng lần sau
            elif source == SRC_MODEL:
                if not refname:
                    raise UserError("Chọn một video trong motion_refs/.")
                video = m.folder / "motion_refs" / refname
            else:
                raise UserError("Lấy video từ link trước (nút 'Xác nhận lấy video'), rồi chọn nguồn motion_refs/.")
            an = learn.analyze_video(video, m)
            rows = learn.to_table(an.segs, None)
            gal = [(f["file"], f"{f['t']}s · đoạn {f['doan']}") for f in an.frames]
            text = (f"Video `{video.name}`: {an.duration}s, **{len(an.scenes)} cảnh**, chia thành **{len(an.segs)} đoạn** "
                    f"để mô tả, {len(an.frames)} khung hình. Đã lưu ở `{an.out_dir}`.")
            return an, text, gal, rows, False, gr.update(interactive=False), ""
        except Exception as e:
            log_exception("learn.step1", e)
            return None, "❌ " + friendly(e), [], None, False, gr.update(interactive=False), ""

    def on_ai_est(an):
        if an is None:
            return False, gr.update(interactive=False), "Làm bước 1️⃣ trước."
        if not learn.has_api_key():
            return False, gr.update(interactive=False), (
                "⚪ Chưa có `ANTHROPIC_API_KEY` trong `.env`. Hãy **tự điền cột Hành động** trong bảng (xem khung hình ở trên), "
                "rồi bấm 3️⃣. Muốn tự động: thêm key vào `.env` và mở lại tool.")
        c = learn.estimate_cost(an.frames)
        return True, gr.update(interactive=True), (
            f"Gửi {len(an.frames)} khung hình cho **Claude Haiku** (`{learn.VISION_MODEL}`): khoảng {c['token_vao']:,} token vào, "
            f"{c['token_ra']:,} token ra, ước tính **~{c['usd']} USD (~{c['vnd']:,}đ)**. Bấm 'Xác nhận và mô tả'.")

    def on_ai_go(an, ok):
        if not ok or an is None:
            return gr.update(), gr.update(), "Bấm ước tính trước.", False, gr.update(interactive=False)
        try:
            pc = learn.describe_with_claude(an.frames, an.segs)
            return learn.to_table(an.segs, pc), pc.tong_quan_the_thai, "✅ Đã mô tả xong. Kiểm tra, sửa bảng nếu cần, rồi bấm 3️⃣.", \
                False, gr.update(interactive=False)
        except Exception as e:
            log_exception("learn.ai", e)
            return gr.update(), gr.update(), "❌ " + friendly(e), False, gr.update(interactive=False)

    def on_step3(mid, an, rows, tt):
        try:
            if not mid or an is None:
                raise UserError("Làm bước 1️⃣ trước.")
            m = load_model(models_dir() / mid)
            data = rows.values.tolist() if hasattr(rows, "values") else (rows or [])
            p, removed = learn.build_motion_prompt(data, tt or "", m, an.video.name)
            body = learn.build_standing_motion(data, tt or "")
            if m.is_child:
                from models.safety import clean_child_prompt
                body, rm2 = clean_child_prompt(body)
                removed += rm2
            w = ""
            if removed:
                w = "⚠️ **Đã tự bỏ các câu trái quy tắc trẻ em:**\n" + "\n".join(f"- {r}" for r in removed)
            from models.profile import slugify
            return p, w, body, mo.suggest_tags(body), slugify(an.video.stem)[:40]
        except Exception as e:
            log_exception("learn.step3", e)
            return gr.update(), "❌ " + friendly(e), gr.update(), gr.update(), gr.update()

    def on_motion_save(mid, an, body, tags, name, desc):
        try:
            if not mid:
                raise UserError("Chọn model trước.")
            video = an.video.name if an is not None else ""
            dest, removed = mo.save_motion(models_dir() / mid, name, body, tags or [mo.TAT_CA], video, desc)
            note = f" Đã bỏ {len(removed)} câu trái quy tắc trẻ em." if removed else ""
            return (f"✅ Đã lưu động tác `{dest.stem}` (video mẫu `{video or '-'}`) vào `{dest.parent}`.{note} "
                    "Ở tab ⚡ Chạy tự động, tool sẽ tự chọn động tác này cho sản phẩm hợp loại.")
        except Exception as e:
            log_exception("learn.motion_save", e)
            return "❌ " + friendly(e)

    def on_save(mid, text, name):
        try:
            if not mid:
                raise UserError("Chọn model trước.")
            if not (text or "").strip():
                raise UserError("Prompt đang trống.")
            from models.profile import slugify
            from models.safety import clean_child_prompt
            m = load_model(models_dir() / mid)
            note = ""
            if m.is_child:   # kiểm tra lại cả phần người dùng tự sửa
                text, removed = clean_child_prompt(text)
                if removed:
                    note = f" Đã bỏ {len(removed)} câu trái quy tắc trẻ em."
            fname = (slugify(name) or "hanh_dong_moi") + ".txt"
            dest = m.folder / "templates" / fname
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text, encoding="utf-8")
            return f"✅ Đã lưu `{dest}`.{note}"
        except Exception as e:
            log_exception("learn.save", e)
            return "❌ " + friendly(e)

    reload_btn.click(lambda: gr.update(choices=_model_choices()), None, model_dd)
    model_dd.change(on_model, model_dd, ref_dd)
    link.change(lambda *_: (False, gr.update(interactive=False)), None, [link_ok, link_go])
    link_est.click(on_link_est, [model_dd, link], [link_ok, link_go, link_md])
    link_go.click(on_link_go, [model_dd, link, link_ok], [link_ok, link_go, link_md, ref_dd])
    step1.click(on_step1, [model_dd, src, up, ref_dd], [an_state, info, frames_gal, table, ai_ok, ai_go, ai_md])
    ai_est.click(on_ai_est, an_state, [ai_ok, ai_go, ai_md])
    ai_go.click(on_ai_go, [an_state, ai_ok], [table, the_thai, ai_md, ai_ok, ai_go])
    step3.click(on_step3, [model_dd, an_state, table, the_thai],
                [prompt, warn, motion_body, motion_tags, motion_name])
    motion_save.click(on_motion_save, [model_dd, an_state, motion_body, motion_tags, motion_name, motion_desc],
                      motion_msg)
    save_btn.click(on_save, [model_dd, prompt, tpl_name], save_md)

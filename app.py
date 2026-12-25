"""Ứng dụng tạo video AI affiliate. Chạy: python app.py (hoặc bấm đúp chay_tool.bat).

Giao diện mở ở http://127.0.0.1:7860, chỉ chạy trên máy này (không có link công khai).
"""

from __future__ import annotations

import os
import sys

# Tắt gửi thống kê sử dụng của Gradio ra ngoài (phải đặt TRƯỚC khi import gradio)
os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr  # noqa: E402

from core.config import ROOT, jobs_dir, load_env, models_dir
from core.errors import log, log_exception
from models.sample import create_sample
from core.auto import out_root
from ui import tab_auto, tab_history, tab_job, tab_learn, tab_model, tab_search, tab_settings, tab_video


def build_app() -> gr.Blocks:
    with gr.Blocks(title="Tool video AI affiliate", analytics_enabled=False) as app:
        gr.Markdown("# 🎬 Tool tạo video AI affiliate")
        with gr.Tabs() as tabs:
            with gr.Tab("👦 Model"):
                refresh, outs = tab_model.build_tab()
            with gr.Tab("⚡ Chạy tự động"):
                tab_auto.build_tab()
            with gr.Tab("🔎 Tìm sản phẩm"):
                tab_search.build_tab()
            with gr.Tab("🎞️ Học từ video"):
                tab_learn.build_tab()
            with gr.Tab("🎬 Tạo video", id=tab_history.TAB_TAO_VIDEO):
                job_dd = tab_job.build_tab()
                with gr.Accordion("Ghép video 15s từ clip có sẵn (không cần job)", open=False):
                    tab_video.build_tab()
            with gr.Tab("🗂️ Lịch sử") as hist_tab:
                h_list, h_in, h_out = tab_history.build_tab(tabs, job_dd)
            with gr.Tab("⚙️ Cài đặt"):
                tab_settings.build_tab()
        app.load(refresh, None, list(outs))
        hist_tab.select(h_list, h_in, h_out)   # mở tab là tự tải lại danh sách job
    return app


def main() -> int:
    load_env()
    mdir = models_dir()
    try:
        has_model = mdir.exists() and any((d / "model.json").exists() for d in mdir.iterdir() if d.is_dir())
        if (mdir.parent.exists() or mdir.exists()) and not has_model:
            create_sample(mdir)  # chỉ tạo model mẫu be_trai_7t (ảnh giả) khi thư viện còn trống
    except Exception as e:
        log_exception("create_sample", e)
    log.info("Khởi động app, MODELS_DIR=%s", mdir)
    app = build_app()
    # AFF_NO_BROWSER=1: không tự mở trình duyệt (dùng khi chạy thử tự động)
    open_browser = os.environ.get("AFF_NO_BROWSER") != "1"
    app.launch(server_name="127.0.0.1", server_port=7860, share=False, inbrowser=open_browser,
               allowed_paths=[str(mdir), str(ROOT / "assets"), str(ROOT / "kalodata" / "mock_data"),
                              str(jobs_dir()), str(ROOT / "output"), str(ROOT / "clips"), str(out_root())])
    return 0


if __name__ == "__main__":
    sys.exit(main())

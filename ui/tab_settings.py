"""Tab Cài đặt: đường dẫn, trạng thái key (chỉ có/chưa có), ffmpeg."""

from __future__ import annotations

from pathlib import Path

import gradio as gr

from core.config import KEY_NAMES, ROOT, ffmpeg_path, key_status, load_config, save_config
from core.errors import friendly, log_exception


def status_md() -> str:
    cfg = load_config()
    ks = key_status()
    lines = ["### Key (lưu trong file `.env`, không bao giờ hiển thị)"]
    for name, label in KEY_NAMES.items():
        lines.append(f"- {label}: {'✅ Đã có key' if ks[name] else '⚪ Chưa có key'}")
    ff = ffmpeg_path()
    lines.append("\n### ffmpeg")
    lines.append(f"- ✅ Đã có: `{ff}`" if ff else
                 "- ❌ Chưa có ffmpeg. Tải bản Windows tại https://www.gyan.dev/ffmpeg/builds/ , "
                 "giải nén vào `C:\\ffmpeg` (để có `C:\\ffmpeg\\bin\\ffmpeg.exe`), rồi mở lại tool.")
    md = Path(cfg["MODELS_DIR"])
    lines.append("\n### Thư mục")
    lines.append(f"- Model: `{md}` {'✅' if md.exists() else '❌ chưa tồn tại (kiểm tra Google Drive for Desktop)'}")
    lines.append(f"- Job: `{cfg['JOBS_DIR']}`")
    lines.append("\nMuốn thêm hoặc đổi key: mở file `.env` trong thư mục tool bằng Notepad, "
                 "thêm dòng dạng `TEN_KEY=giá_trị`, lưu lại rồi mở lại tool.")
    return "\n".join(lines)


def build_tab() -> None:
    cfg = load_config()
    md = gr.Markdown(status_md())
    with gr.Row():
        models_dir = gr.Textbox(label="Thư mục model (MODELS_DIR)", value=cfg["MODELS_DIR"])
        jobs_dir = gr.Textbox(label="Thư mục job (JOBS_DIR)", value=cfg["JOBS_DIR"])
        out_dir = gr.Textbox(label="Thư mục lưu video tự động (VIDEO_OUT_DIR)",
                             value=cfg.get("VIDEO_OUT_DIR") or "G:/My Drive/AI_Videos")
    with gr.Row():
        region = gr.Textbox(label="Khu vực Kalodata", value=cfg["KALODATA"]["region"])
        language = gr.Textbox(label="Ngôn ngữ", value=cfg["KALODATA"]["language"])
        currency = gr.Textbox(label="Tiền tệ", value=cfg["KALODATA"]["currency"])
        credit = gr.Number(label="Credit tối đa mỗi lần chạy", value=cfg["CREDIT_TOI_DA_MOI_LAN"])
    save = gr.Button("💾 Lưu cài đặt", variant="primary")
    msg = gr.Markdown()

    def on_save(mdir, jdir, odir, reg, lang, cur, cred):
        try:
            c = load_config()
            c.update({"MODELS_DIR": mdir.strip(), "JOBS_DIR": jdir.strip(), "VIDEO_OUT_DIR": odir.strip(),
                      "CREDIT_TOI_DA_MOI_LAN": float(cred or 0)})
            c["KALODATA"] = {"region": reg.strip(), "language": lang.strip(), "currency": cur.strip()}
            save_config(c)
            return "✅ Đã lưu. Bấm 'Tải lại danh sách' ở tab Model để thấy thay đổi.", status_md()
        except Exception as e:
            log_exception("settings.save", e)
            return "❌ " + friendly(e), gr.update()

    save.click(on_save, [models_dir, jobs_dir, out_dir, region, language, currency, credit], [msg, md])

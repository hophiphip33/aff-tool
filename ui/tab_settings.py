"""Tab Cài đặt: đường dẫn, trạng thái key (chỉ có/chưa có), ffmpeg."""

from __future__ import annotations

from pathlib import Path

import gradio as gr

from core.config import (KEY_NAMES, LOCAL_KEY, ffmpeg_path, key_status, load_config, local_video_api,
                         local_video_api_key, save_config, save_env_key)
from core.errors import UserError, friendly, log_exception
from providers import PROVIDERS


def status_md() -> str:
    cfg = load_config()
    ks = key_status()
    lines = ["### Key (lưu trong file `.env`, không bao giờ hiển thị)"]
    for name, label in KEY_NAMES.items():
        lines.append(f"- {label}: {'✅ Đã có key' if ks[name] else '⚪ Chưa có key'}")
    lines.append(f"- API video local: {'✅ Đã có key' if local_video_api_key() else '⚪ Chưa có key'}")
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


def _default_provider(cfg: dict) -> str:
    key = (cfg.get("AUTO") or {}).get("provider")
    return key if key in PROVIDERS else "muse"


def save_video_service(cfg: dict, provider: str, url: str, key: str, timeout: float, poll: float) -> None:
    """Điền phần dịch vụ tạo video vào cfg (chưa ghi config.json); API key mới thì ghi vào .env của tool."""
    url = (url or "").strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        raise UserError("URL API video local phải bắt đầu bằng http:// hoặc https://")
    if provider not in PROVIDERS:
        raise UserError("Chọn dịch vụ tạo video mặc định.")
    cfg["LOCAL_VIDEO_API"] = {**(cfg.get("LOCAL_VIDEO_API") or {}), "URL": url, "TIMEOUT_GIAY": max(float(timeout or 0), 60),
                              "POLL_GIAY": max(float(poll or 0), 1)}
    cfg["AUTO"] = {**(cfg.get("AUTO") or {}), "provider": provider}
    if (key or "").strip():
        try:
            save_env_key(LOCAL_KEY, key)
        except ValueError as e:
            raise UserError(f"{e}.") from e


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
    api = local_video_api()
    gr.Markdown("### Dịch vụ tạo video")
    with gr.Row():
        provider = gr.Dropdown([(p.label, k) for k, p in PROVIDERS.items()], label="Dịch vụ mặc định (Chạy tự động)",
                               value=_default_provider(cfg))
        api_url = gr.Textbox(label="URL API video local", value=api["URL"])
        api_key = gr.Textbox(label="API key của API video local", type="password", value="",
                             placeholder="Để trống = giữ key đang dùng (tự đọc từ .env của server)")
    with gr.Row():
        api_timeout = gr.Number(label="Chờ tối đa (giây)", value=api["TIMEOUT_GIAY"], minimum=60)
        api_poll = gr.Number(label="Hỏi trạng thái mỗi (giây)", value=api["POLL_GIAY"], minimum=1)
        test_api = gr.Button("🔌 Kiểm tra kết nối (dùng cài đặt đã lưu)")
    save = gr.Button("💾 Lưu cài đặt", variant="primary")
    msg = gr.Markdown()

    def on_save(mdir, jdir, odir, reg, lang, cur, cred, prov, url, key, timeout, poll):
        try:
            c = load_config()
            c.update({"MODELS_DIR": mdir.strip(), "JOBS_DIR": jdir.strip(), "VIDEO_OUT_DIR": odir.strip(),
                      "CREDIT_TOI_DA_MOI_LAN": float(cred or 0)})
            c["KALODATA"] = {"region": reg.strip(), "language": lang.strip(), "currency": cur.strip()}
            save_video_service(c, prov, url, key, timeout, poll)
            save_config(c)
            return "✅ Đã lưu. Bấm 'Tải lại danh sách' ở tab Model để thấy thay đổi.", status_md(), ""
        except Exception as e:
            log_exception("settings.save", e)
            return "❌ " + friendly(e), gr.update(), gr.update()

    save.click(on_save, [models_dir, jobs_dir, out_dir, region, language, currency, credit,
                         provider, api_url, api_key, api_timeout, api_poll], [msg, md, api_key])

    def on_test():
        ok, text = PROVIDERS["local_video_api"].available()
        return "✅ API video local đang chạy và key đúng." if ok else "❌ " + text

    test_api.click(on_test, None, msg)

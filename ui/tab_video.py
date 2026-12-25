"""Tab Tạo video. Giai đoạn 3: ghép video 15s từ clip có sẵn (không tốn tiền)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import gradio as gr

from core.config import ROOT, jobs_dir
from core.errors import friendly, log_exception
from models.safety import CHILD_NOTICE
from video.assemble import VIDEO_EXT, has_audio, plan_shots, render, write_scores
from video.scoring import video_info

OUT_DIR = ROOT / "output" / "videos"
SHOT_CHOICES = [("Tự động", 0), ("3 shot x 5s", 3), ("4 shot x 3,75s", 4), ("5 shot x 3s", 5)]
TABLE_COLS = ["Clip", "Từ (s)", "Đến (s)", "Điểm", "Độ nét", "Độ giật", "Nhấp nháy", "Chuyển động", "Chọn"]

CHECKLIST = (
    "**Duyệt trước khi đăng** (tự kiểm bằng mắt):\n"
    "- [ ] Màu áo khớp ảnh sản phẩm gốc\n"
    "- [ ] Form áo đúng (cổ, khóa, túi, bo tay)\n"
    "- [ ] Tay và ngón tay không méo, mặt không biến dạng\n"
    "- [ ] Mặt và tóc của model giữ nguyên giữa các cảnh\n"
    "- [ ] Không có chữ, logo lạ\n"
    "- [ ] Khi đăng TikTok: **bật nhãn nội dung AI**\n"
)


def _job_choices() -> list[tuple[str, str]]:
    d = jobs_dir()
    if not d.exists():
        return []
    out = []
    for j in sorted(d.iterdir(), reverse=True):
        jf = j / "job.json"
        if jf.exists():
            try:
                job = json.loads(jf.read_text(encoding="utf-8"))
                name = (job.get("san_pham") or {}).get("product_name") or ""
                out.append((f"{j.name} · {name[:40]}", j.name))
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
    return out


def _collect(files, folder: str) -> list[Path]:
    paths = [Path(f if isinstance(f, str) else f.name) for f in (files or [])]
    if folder and folder.strip():
        d = Path(folder.strip().strip('"'))
        if not d.is_absolute():
            d = ROOT / d
        if d.is_dir():
            paths += [p for p in d.iterdir() if p.suffix.lower() in VIDEO_EXT]
    return sorted({p.resolve() for p in paths}, key=lambda p: p.name)


def build_tab() -> None:
    gr.Markdown("### Ghép video 15 giây từ clip có sẵn\nTải lên 3-5 clip (hoặc chỉ đường dẫn thư mục chứa clip). "
                "Tool chấm điểm từng đoạn, chọn đoạn đẹp nhất mỗi clip, cắt thẳng và xuất 1080x1920, 30fps, "
                "**không âm thanh**. Phần này **không tốn tiền**.")
    with gr.Row():
        files = gr.File(label="Clip video", file_count="multiple", file_types=["video"])
        with gr.Column():
            folder = gr.Textbox(label="Hoặc thư mục chứa clip", placeholder=r"clips\20261126_203108_embons_nau_pose")
            job_dd = gr.Dropdown(_job_choices(), label="Gắn vào job (không bắt buộc)", value=None)
            refresh_jobs = gr.Button("🔄 Tải lại danh sách job", size="sm")
    with gr.Row():
        shots = gr.Dropdown(SHOT_CHOICES, value=0, label="Số shot")
        total = gr.Number(label="Tổng thời lượng (giây)", value=15, precision=1)
        grain = gr.Checkbox(label="Thêm hạt phim nhẹ (giảm cảm giác 'nhựa', giống máy quay thật)", value=False)
    name = gr.Textbox(label="Tên file xuất (không dấu)", placeholder="embons_nau")
    go = gr.Button("🎬 Chấm điểm và ghép video", variant="primary")
    msg = gr.Markdown()
    with gr.Row():
        out_video = gr.Video(label="Video 15s", height=560)
        with gr.Column():
            check = gr.Markdown()
    table = gr.Dataframe(headers=TABLE_COLS, interactive=False, label="Bảng điểm từng đoạn")

    def on_go(fs, fold, job, n_shots, tot, use_grain, nm):
        try:
            clips = _collect(fs, fold)
            if not clips:
                return "❌ Chưa có clip nào. Tải clip lên hoặc nhập thư mục chứa clip.", None, "", None
            infos = []
            for c in clips:
                dur, fps, w, h = video_info(c)
                infos.append(f"- `{c.name}`: {dur:.1f}s, {w}x{h}, {fps:.0f}fps"
                             + (" (có âm thanh, sẽ bỏ)" if has_audio(c) else ""))
            tot = float(tot or 15)
            plan = plan_shots(clips, tot, int(n_shots) or None)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            base = (nm or "video").strip().replace(" ", "_")
            if job:
                out_dir = jobs_dir() / job / "ket_qua"
            else:
                out_dir = OUT_DIR
            dest = out_dir / f"{stamp}_{base}_{int(tot)}s.mp4"
            render(plan, dest, tot, bool(use_grain))
            write_scores(plan, dest.with_suffix(".csv"))
            dur = video_info(dest)[0]
            child_note = ""
            if job:
                jf = jobs_dir() / job / "job.json"
                data = json.loads(jf.read_text(encoding="utf-8"))
                data["buoc"]["ghep_video"] = "xong"
                data.setdefault("ket_qua", []).append(str(dest))
                jf.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                if data.get("la_tre_em"):
                    child_note = "\n\n" + CHILD_NOTICE
            shots_md = "\n".join(f"{i + 1}. `{s['clip']}` từ {s['start']}s đến {s['end']}s (điểm {s['diem']})"
                                 for i, s in enumerate(plan.shots))
            text = (f"✅ Đã xuất `{dest}` ({dur:.2f}s, {len(plan.shots)} shot x {plan.shot_len:g}s"
                    f"{', có hạt phim' if use_grain else ''}).\n\n**Clip đầu vào:**\n" + "\n".join(infos) +
                    f"\n\n**Các đoạn được chọn:**\n{shots_md}{child_note}")
            rows = [[w["clip"], w["start"], w["end"], w["diem"], round(w["net"], 1), round(w["giat"], 2),
                     round(w["nhap_nhay"], 2), round(w["chuyen_dong"], 2), w["chon"]]
                    for w in sorted(plan.windows, key=lambda x: (x["clip_idx"], x["start"]))]
            return text, str(dest), CHECKLIST, rows
        except Exception as e:
            log_exception("video.assemble", e)
            return "❌ " + friendly(e), None, "", None

    refresh_jobs.click(lambda: gr.update(choices=_job_choices()), None, job_dd)
    go.click(on_go, [files, folder, job_dd, shots, total, grain, name], [msg, out_video, check, table])

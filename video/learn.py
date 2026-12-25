"""Giai đoạn 4: học CẤU TRÚC của video mẫu (cách quay, nhịp, chuyển động) để viết prompt hành động.

Chỉ học cấu trúc. KHÔNG sao chép khuôn mặt, người, logo, chữ trên màn hình, nhạc hay thương hiệu
của video gốc. Model trẻ em: prompt sinh ra được lọc bằng models/safety.py.

Luồng: tách cảnh (OpenCV, so histogram) → lấy khung đại diện → Claude Haiku mô tả từng đoạn
(hoặc người dùng tự điền) → bảng phân cảnh → prompt hành động → lưu vào templates/ của model.
"""

from __future__ import annotations

import base64
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import cv2
from pydantic import BaseModel

from core.config import load_env
from core.errors import UserError
from models.profile import Model
from models.safety import clean_child_prompt

VISION_MODEL = "claude-haiku-5-5"          # theo yêu cầu: mặc định Claude Haiku
PRICE_IN, PRICE_OUT = 0.10, 0.50            # USD / 1 triệu token (đầu vào ≤100K token)
FRAME_MAX_SIDE = 768                        # thu nhỏ khung trước khi gửi (đủ để thấy tư thế)
SEGMENT_SEC = 2.0                           # cảnh dài thì chia nhỏ ~2s để mô tả diễn biến
SCENE_CORR = 0.55                           # tương quan histogram dưới mức này = cắt cảnh


# ---- tách cảnh và lấy khung hình -----------------------------------------------------

def detect_scenes(path: Path, sample_fps: float = 6.0, min_len: float = 0.6) -> tuple[list[tuple[float, float]], float]:
    """Trả về ([(bắt đầu, kết thúc)...], thời lượng). Cắt cảnh khi histogram màu đổi mạnh."""
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise UserError(f"Không mở được video {path.name}. Thử file mp4 khác.")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    dur = n / fps if fps else 0
    step = max(1, round(fps / sample_fps))
    cuts, prev, i = [0.0], None, 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if i % step == 0:
            hsv = cv2.cvtColor(cv2.resize(frame, (160, 284)), cv2.COLOR_BGR2HSV)
            hist = cv2.calcHist([hsv], [0, 1], None, [32, 32], [0, 180, 0, 256])
            cv2.normalize(hist, hist)
            if prev is not None and cv2.compareHist(prev, hist, cv2.HISTCMP_CORREL) < SCENE_CORR:
                t = i / fps
                if t - cuts[-1] >= min_len:
                    cuts.append(t)
            prev = hist
        i += 1
    cap.release()
    cuts.append(dur)
    return [(round(a, 2), round(b, 2)) for a, b in zip(cuts, cuts[1:]) if b - a > 0.05], round(dur, 2)


def segments_from_scenes(scenes: list[tuple[float, float]]) -> list[dict]:
    """Chia cảnh dài thành đoạn ~2s (để mô tả diễn biến theo giây). Mỗi đoạn có số cảnh."""
    segs = []
    for si, (a, b) in enumerate(scenes):
        k = max(1, round((b - a) / SEGMENT_SEC))
        for j in range(k):
            s, e = a + (b - a) * j / k, a + (b - a) * (j + 1) / k
            segs.append({"canh": si + 1, "tu": round(s, 2), "den": round(e, 2)})
    return segs


def extract_frames(path: Path, segs: list[dict], out_dir: Path, per_seg: int = 2) -> list[dict]:
    """Lấy per_seg khung/đoạn (2-3 khung mỗi cảnh ngắn). Trả về [{'file','t','doan'}]."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(path))
    frames = []
    for di, s in enumerate(segs):
        for k in range(per_seg):
            t = s["tu"] + (s["den"] - s["tu"]) * (k + 0.5) / per_seg
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
            ok, frame = cap.read()
            if not ok:
                continue
            h, w = frame.shape[:2]
            sc = FRAME_MAX_SIDE / max(h, w)
            if sc < 1:
                frame = cv2.resize(frame, (int(w * sc), int(h * sc)))
            f = out_dir / f"doan{di + 1:02d}_{k + 1}_{t:05.2f}s.jpg"
            cv2.imwrite(str(f), frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
            frames.append({"file": str(f), "t": round(t, 2), "doan": di + 1})
    cap.release()
    return frames


# ---- mô tả bằng Claude ----------------------------------------------------------------

class Doan(BaseModel):
    doan: int
    khung_hinh: str          # toàn thân / nửa người / cận
    may_quay: str            # đứng yên / lia / zoom / cầm tay rung nhẹ...
    hanh_dong: str           # người trong video làm gì (tư thế, dáng đi, tay, đầu, nét mặt)
    the_thai: str            # thần thái, phong cách
    boi_canh: str
    anh_sang: str


class PhanCanh(BaseModel):
    tong_quan_the_thai: str  # thần thái chung của cả video
    cac_doan: list[Doan]


SYSTEM = (
    "Bạn là trợ lý phân tích video thời trang ngắn để học CÁCH QUAY và CHUYỂN ĐỘNG. "
    "Chỉ mô tả cấu trúc: khung hình, chuyển động máy quay, hành động/tư thế/dáng đi, thần thái, "
    "bối cảnh, ánh sáng. KHÔNG mô tả danh tính, khuôn mặt, kiểu tóc, chữ trên màn hình, logo, "
    "thương hiệu hay nhạc. Gọi người trong video là 'người mẫu'. Viết tiếng Việt, ngắn gọn, cụ thể. "
    "Nếu người mẫu là trẻ em, chỉ mô tả bằng từ ngữ trong sáng, đời thường."
)


def has_api_key() -> bool:
    load_env()
    return bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())


def estimate_cost(frames: list[dict]) -> dict:
    """Ước tính chi phí: ảnh ~ (rộng x cao)/750 token, cộng chữ và phần trả lời."""
    tok_in = 600
    for f in frames:
        im = cv2.imread(f["file"])
        if im is not None:
            h, w = im.shape[:2]
            tok_in += int(w * h / 750) + 20
    tok_out = 300 + 180 * len({f["doan"] for f in frames})
    usd = tok_in / 1e6 * PRICE_IN + tok_out / 1e6 * PRICE_OUT
    return {"token_vao": tok_in, "token_ra": tok_out, "usd": round(usd, 4), "vnd": round(usd * 26000)}


def describe_with_claude(frames: list[dict], segs: list[dict]) -> PhanCanh:
    import anthropic

    if not has_api_key():
        raise UserError("Chưa có ANTHROPIC_API_KEY trong file .env. Hãy tự điền mô tả cảnh, hoặc thêm key.")
    content: list[dict] = []
    for s_i, s in enumerate(segs):
        content.append({"type": "text", "text": f"Đoạn {s_i + 1} (cảnh {s['canh']}, {s['tu']}-{s['den']} giây):"})
        for f in (f for f in frames if f["doan"] == s_i + 1):
            data = base64.standard_b64encode(Path(f["file"]).read_bytes()).decode()
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}})
    content.append({"type": "text", "text": (
        f"Có {len(segs)} đoạn theo thứ tự thời gian. Với MỖI đoạn, mô tả: khung hình, chuyển động máy quay, "
        "hành động của người mẫu (tư thế, dáng đi, tay, đầu, ánh mắt, nét mặt) thật cụ thể để người khác diễn lại "
        "được, thần thái, bối cảnh, ánh sáng. Cuối cùng tóm tắt thần thái chung của cả video.")})
    client = anthropic.Anthropic()
    try:
        resp = client.messages.parse(
            model=VISION_MODEL,
            max_tokens=4000,
            system=SYSTEM,
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": content}],
            output_format=PhanCanh,
        )
    except anthropic.AuthenticationError:
        raise UserError("Key Anthropic không hợp lệ. Kiểm tra lại ANTHROPIC_API_KEY trong .env.")
    except anthropic.RateLimitError:
        raise UserError("Anthropic đang giới hạn số lần gọi. Đợi 1 phút rồi thử lại.")
    except anthropic.APIConnectionError:
        raise UserError("Không kết nối được Anthropic. Kiểm tra mạng.")
    if resp.stop_reason == "refusal":
        raise UserError("Claude từ chối phân tích video này. Hãy tự điền mô tả cảnh.")
    return resp.parsed_output


# ---- bảng phân cảnh → prompt hành động -----------------------------------------------

TABLE_COLS = ["Đoạn", "Cảnh", "Từ (s)", "Đến (s)", "Khung hình", "Máy quay", "Hành động", "Thần thái",
              "Bối cảnh", "Ánh sáng"]


def to_table(segs: list[dict], pc: PhanCanh | None) -> list[list]:
    by = {d.doan: d for d in (pc.cac_doan if pc else [])}
    rows = []
    for i, s in enumerate(segs, 1):
        d = by.get(i)
        rows.append([i, s["canh"], s["tu"], s["den"], d.khung_hinh if d else "", d.may_quay if d else "",
                     d.hanh_dong if d else "", d.the_thai if d else "", d.boi_canh if d else "",
                     d.anh_sang if d else ""])
    return rows


def _fmt_t(x) -> str:
    x = float(x)
    return f"{x:.0f}" if x.is_integer() else f"{x:.1f}".replace(".", ",")


def build_motion_prompt(rows: list[list], the_thai_chung: str, model: Model, video_name: str,
                        clip_max: float = 10.0) -> tuple[str, list[str]]:
    """Ghép bảng phân cảnh thành PROMPT HÀNH ĐỘNG (dùng chung với prompt hình ảnh của model).
    Trả về (prompt, các câu bị loại vì trái quy tắc trẻ em)."""
    rows = [r for r in rows if r and str(r[6] or "").strip()]
    if not rows:
        raise UserError("Bảng phân cảnh chưa có mô tả hành động nào.")
    total = float(rows[-1][3])
    # Muse chỉ tạo 1 video (~10 giây): video mẫu dài hơn thì co toàn bộ diễn biến lại cho vừa
    k = min(1.0, clip_max / total) if total > 0 else 1.0
    out_total = total * k
    note = "" if k == 1.0 else f", rút gọn còn khoảng {_fmt_t(round(out_total))} giây"
    lines = [
        f"# PROMPT HÀNH ĐỘNG học từ video mẫu: {video_name} ({_fmt_t(total)} giây{note}).",
        "# Chỉ học tư thế, dáng đi, nhịp và góc máy. Không lấy người, mặt, tóc, quần áo, chữ, logo, bối cảnh của video gốc.",
        "",
        f"HÀNH ĐỘNG (bắt chước phong thái và nhịp của video tham chiếu đính kèm, đúng thứ tự, trong 1 video duy nhất "
        f"khoảng {_fmt_t(round(out_total))} giây)",
        f"Thần thái: {the_thai_chung.strip() or 'tự nhiên, hồn nhiên'}. Người mẫu là {model.data.get('mo_ta_ngoai_hinh') or 'người mẫu của tôi'}.",
        "",
        "Diễn biến theo thời gian:",
    ]
    for r in rows:
        extra = f" Thần thái: {r[7]}." if str(r[7] or "").strip() else ""
        a, b = round(float(r[2]) * k * 2) / 2, round(float(r[3]) * k * 2) / 2   # làm tròn 0,5 giây
        lines.append(f"- {_fmt_t(a)}-{_fmt_t(b)} giây ({r[4] or 'toàn thân'}, máy {r[5] or 'đứng yên'}): "
                     f"{str(r[6]).strip().rstrip('.')}.{extra}")
    lines.append("Luôn quay mặt hoặc nghiêng về phía máy quay. Sản phẩm luôn nằm trong khung hình và nhìn rõ; "
                 "động tác tay tự điều chỉnh theo sản phẩm (không có túi thì không đút túi).")
    cams = sorted({str(r[5]).strip() for r in rows if str(r[5] or "").strip()})
    frames = sorted({str(r[4]).strip() for r in rows if str(r[4] or "").strip()})
    lines += ["", f"GÓC MÁY: góc quay phụ huynh, như bố hoặc mẹ cầm điện thoại quay con: người quay hơi khom người "
                  f"ngang tầm bé, tay cầm rung nhẹ tự nhiên, xoay máy và bước theo chuyển động của bé để bé luôn ở giữa "
                  f"khung ({', '.join(cams) or 'máy theo bé'}); khung hình {', '.join(frames) or 'toàn thân'}, "
                  "giống video tham chiếu. Không zoom, không chuyển động máy kiểu điện ảnh."]
    lines += ["", "Chỉ tạo đúng 1 video, không chia thành nhiều clip."]
    if model.is_child:
        lines += ["", "Người mẫu là trẻ em: chỉ chuyển động trong sáng, đời thường (đứng, xoay người, bước đi, "
                      "chỉ vào sản phẩm, cười). Cận cảnh chỉ dành cho chi tiết vải, cổ áo, hình in của sản phẩm."]
    prompt = "\n".join(lines)
    removed: list[str] = []
    if model.is_child:
        prompt, removed = clean_child_prompt(prompt)
    return prompt, removed


WALK = re.compile(r"\b(bước đi|bước tới|bước lên|bước về|sải bước|đi tới|đi về phía|tiến về|tiến lại|chạy|đi bộ)\b",
                  re.IGNORECASE)


def build_standing_motion(rows: list[list], the_thai_chung: str = "", clip_max: float = 10.0) -> str:
    """Bảng phân cảnh → ĐỘNG TÁC cho cách ảnh gốc: diễn biến từng giây, co về ~10s, làm TẠI CHỖ
    (động tác đi/bước được đổi thành cử động tại chỗ để người mẫu luôn thấy toàn thân)."""
    rows = [r for r in rows if r and str(r[6] or "").strip()]
    if not rows:
        raise UserError("Bảng phân cảnh chưa có mô tả hành động nào.")
    total = float(rows[-1][3])
    k = min(1.0, clip_max / total) if total > 0 else 1.0
    lines = []
    for r in rows:
        a, b = round(float(r[2]) * k * 2) / 2, round(float(r[3]) * k * 2) / 2
        act = str(r[6]).strip().rstrip(".")
        if WALK.search(act):
            act = WALK.sub("đung đưa người tại chỗ", act) + " (không bước đi, hai bàn chân giữ nguyên chỗ)"
        extra = f" Thần thái: {str(r[7]).strip().rstrip('.')}." if str(r[7] or "").strip() else ""
        lines.append(f"- {_fmt_t(a)}-{_fmt_t(b)} giây: {act}.{extra}")
    if the_thai_chung.strip():
        lines.append(f"- Thần thái chung: {the_thai_chung.strip().rstrip('.')}.")
    lines.append("- Động tác tay tự điều chỉnh theo sản phẩm (không có túi thì không đút túi).")
    return "\n".join(lines)


@dataclass
class Analysis:
    video: Path
    duration: float
    scenes: list[tuple[float, float]]
    segs: list[dict]
    frames: list[dict] = field(default_factory=list)
    out_dir: Path | None = None


def analyze_video(video: Path, model: Model) -> Analysis:
    scenes, dur = detect_scenes(video)
    if dur <= 0:
        raise UserError("Video không có thời lượng hợp lệ.")
    if dur > 90:
        raise UserError("Video dài quá 90 giây. Hãy dùng video ngắn (TikTok 10-60 giây).")
    segs = segments_from_scenes(scenes)
    out_dir = model.folder / "motion_refs" / f"{video.stem}_phan_tich"
    frames = extract_frames(video, segs, out_dir, per_seg=2 if len(segs) > 4 else 3)
    (out_dir / "phan_canh.json").write_text(json.dumps({"video": str(video), "thoi_luong": dur,
                                                        "canh": scenes, "doan": segs}, ensure_ascii=False, indent=2),
                                            encoding="utf-8")
    return Analysis(video=video, duration=dur, scenes=scenes, segs=segs, frames=frames, out_dir=out_dir)

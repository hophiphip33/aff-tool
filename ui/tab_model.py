"""Tab Model: danh sách model dạng thẻ, kiểm tra hồ sơ, sửa hồ sơ, thêm ảnh, thêm model mới."""

from __future__ import annotations

import shutil
from pathlib import Path

import gradio as gr

from core.config import ROOT, models_dir
from core.errors import friendly, log_exception
from models.profile import GIOI_TINH, NGUON_ANH, Model, create_model, list_models, load_model, save_model
from models.safety import CHILD_ALLOWED_MOTIONS, CHILD_NOTICE

NO_PHOTO = ROOT / "assets" / "chua_co_anh.png"
PHOTO_KINDS = [("Toàn thân chính diện", "chinh_dien"), ("Nghiêng", "nghieng"),
               ("Sau lưng", "sau_lung"), ("Cận mặt", "can_mat"), ("Khác", "khac")]

CHILD_RULES_MD = (
    "**Quy tắc bắt buộc cho model trẻ em** (không tắt được):\n"
    "- Chỉ quần áo mặc thường ngày phù hợp lứa tuổi. Luôn loại đồ bơi, đồ lót, nội y, "
    "đồ ngủ hai dây, đồ xuyên thấu...\n"
    f"- Chỉ chuyển động trong sáng, đời thường: {', '.join(CHILD_ALLOWED_MOTIONS[:6])}... "
    "Không tạo dáng gợi cảm, không trang điểm kiểu người lớn. Cận cảnh chỉ cho chi tiết vải, cổ áo, hình in.\n"
    "- Ảnh một em bé có thật thì bắt buộc có sự đồng ý của cha mẹ hoặc người giám hộ.\n"
    f"- {CHILD_NOTICE}"
)


def _ensure_placeholder() -> Path:
    if not NO_PHOTO.exists():
        from PIL import Image, ImageDraw
        NO_PHOTO.parent.mkdir(exist_ok=True)
        im = Image.new("RGB", (400, 600), (230, 230, 230))
        ImageDraw.Draw(im).text((120, 290), "Chua co anh", fill=(120, 120, 120))
        im.save(NO_PHOTO)
    return NO_PHOTO


def _split(text: str) -> list[str]:
    return [x.strip() for x in (text or "").replace("\n", ",").split(",") if x.strip()]


def _join(items) -> str:
    return ", ".join(str(x) for x in (items or []))


def _num(v):
    if v in (None, ""):
        return None
    f = float(v)
    return int(f) if f.is_integer() else f


# ---- form dùng chung cho Sửa và Thêm mới ---------------------------------------

FIELD_ORDER = ["ten_hien_thi", "gioi_tinh", "tuoi_min", "tuoi_max", "la_tre_em", "chieu_cao_cm",
               "can_nang_kg", "size_goi_y", "nguon_anh", "dong_y_phu_huynh", "mo_ta_ngoai_hinh",
               "phong_cach", "chuyen_dong_phu_hop", "tu_khoa", "category_ids", "khoang_gia",
               "hoa_hong_toi_thieu", "tu_khoa_loai_tru", "background_mac_dinh", "ghi_chu"]


def build_form() -> dict[str, gr.components.Component]:
    f: dict[str, gr.components.Component] = {}
    with gr.Row():
        f["ten_hien_thi"] = gr.Textbox(label="Tên hiển thị", placeholder="Bé Bin")
        f["gioi_tinh"] = gr.Dropdown([(v, k) for k, v in GIOI_TINH.items()], value="nam", label="Giới tính")
        f["tuoi_min"] = gr.Number(label="Tuổi nhỏ nhất", precision=0, value=5)
        f["tuoi_max"] = gr.Number(label="Tuổi lớn nhất", precision=0, value=11)
    with gr.Row():
        f["la_tre_em"] = gr.Checkbox(label="Là trẻ em (dưới 18 tuổi)", value=True)
        f["chieu_cao_cm"] = gr.Number(label="Chiều cao (cm)")
        f["can_nang_kg"] = gr.Number(label="Cân nặng (kg)")
        f["size_goi_y"] = gr.Textbox(label="Size gợi ý", placeholder="size 6-8 tuổi")
    with gr.Row():
        f["nguon_anh"] = gr.Dropdown([(v, k) for k, v in NGUON_ANH.items()], value="ai_tao_hoan_toan",
                                     label="Nguồn ảnh")
        f["dong_y_phu_huynh"] = gr.Checkbox(label="Đã có đồng ý của phụ huynh / người giám hộ")
    f["mo_ta_ngoai_hinh"] = gr.Textbox(label="Mô tả ngoại hình", lines=2,
                                       placeholder="bé trai Việt Nam 7 tuổi, tóc ngắn, gương mặt tươi tắn")
    with gr.Row():
        f["phong_cach"] = gr.Textbox(label="Phong cách (cách nhau bằng dấu phẩy)")
        f["chuyen_dong_phu_hop"] = gr.Textbox(label="Chuyển động phù hợp (dấu phẩy)")
    gr.Markdown("**Tìm sản phẩm** (dùng ở tab Tìm sản phẩm)")
    with gr.Row():
        f["tu_khoa"] = gr.Textbox(label="Từ khóa (dấu phẩy)", placeholder="áo thun bé trai, bộ đồ bé trai")
        f["category_ids"] = gr.Textbox(label="Mã danh mục Kalodata (dấu phẩy)", placeholder="802952, 803080")
    with gr.Row():
        f["khoang_gia"] = gr.Textbox(label="Khoảng giá (VND)", placeholder="80000-300000")
        f["hoa_hong_toi_thieu"] = gr.Textbox(label="Hoa hồng tối thiểu", placeholder=">=8")
        f["tu_khoa_loai_tru"] = gr.Textbox(label="Từ khóa loại trừ thêm (dấu phẩy)")
    with gr.Row():
        f["background_mac_dinh"] = gr.Textbox(label="Bối cảnh mặc định", placeholder="backgrounds/phong_khach.jpg")
        f["ghi_chu"] = gr.Textbox(label="Ghi chú")
    return f


def data_to_values(d: dict) -> list:
    t = d.get("tim_san_pham") or {}
    tuoi = d.get("do_tuoi") or [None, None]
    return [d.get("ten_hien_thi", ""), d.get("gioi_tinh", "nam"), tuoi[0], tuoi[1],
            bool(d.get("la_tre_em")), d.get("chieu_cao_cm"), d.get("can_nang_kg"), d.get("size_goi_y", ""),
            d.get("nguon_anh", "ai_tao_hoan_toan"), bool(d.get("dong_y_phu_huynh")),
            d.get("mo_ta_ngoai_hinh", ""), _join(d.get("phong_cach")), _join(d.get("chuyen_dong_phu_hop")),
            _join(t.get("tu_khoa")), _join(t.get("category_ids")), t.get("khoang_gia", ""),
            t.get("hoa_hong_toi_thieu", ""), _join(t.get("tu_khoa_loai_tru")),
            d.get("background_mac_dinh", ""), d.get("ghi_chu", "")]


def values_to_data(vals: list) -> dict:
    v = dict(zip(FIELD_ORDER, vals))
    return {
        "ten_hien_thi": (v["ten_hien_thi"] or "").strip(),
        "gioi_tinh": v["gioi_tinh"],
        "do_tuoi": [_num(v["tuoi_min"]), _num(v["tuoi_max"])],
        "la_tre_em": bool(v["la_tre_em"]),
        "chieu_cao_cm": _num(v["chieu_cao_cm"]),
        "can_nang_kg": _num(v["can_nang_kg"]),
        "size_goi_y": v["size_goi_y"] or "",
        "nguon_anh": v["nguon_anh"],
        "dong_y_phu_huynh": bool(v["dong_y_phu_huynh"]),
        "mo_ta_ngoai_hinh": (v["mo_ta_ngoai_hinh"] or "").strip(),
        "phong_cach": _split(v["phong_cach"]),
        "chuyen_dong_phu_hop": _split(v["chuyen_dong_phu_hop"]),
        "tim_san_pham": {
            "tu_khoa": _split(v["tu_khoa"]),
            "category_ids": _split(v["category_ids"]),
            "khoang_gia": (v["khoang_gia"] or "").strip(),
            "hoa_hong_toi_thieu": (v["hoa_hong_toi_thieu"] or "").strip(),
            "tu_khoa_loai_tru": _split(v["tu_khoa_loai_tru"]),
        },
        "background_mac_dinh": v["background_mac_dinh"] or "",
        "ghi_chu": v["ghi_chu"] or "",
    }


# ---- hiển thị ---------------------------------------------------------------------

def _card_caption(m: Model) -> str:
    d = m.data
    tuoi = d.get("do_tuoi") or ["?", "?"]
    return (f"{d.get('ten_hien_thi') or m.id} · {tuoi[0]}-{tuoi[1]} tuổi · "
            f"{GIOI_TINH.get(d.get('gioi_tinh'), '?')} · {m.check().status}")


def gallery_items() -> tuple[list, list[str], str]:
    models, problems = list_models(models_dir())
    items = [(str(m.avatar() or _ensure_placeholder()), _card_caption(m)) for m in models]
    ids = [m.folder.name for m in models]
    msg = f"Thư mục model: `{models_dir()}` · {len(models)} model."
    if problems:
        msg += "\n\n" + "\n".join(f"- ⚠️ {p}" for p in problems)
    return items, ids, msg


def check_md(m: Model) -> str:
    r = m.check()
    lines = [f"### {m.data.get('ten_hien_thi') or m.id}  —  {r.status}", f"Mã: `{m.id}` · Thư mục: `{m.folder}`"]
    if r.locked:
        lines.append(f"\n🔒 **Model đang bị khóa:** {r.locked}")
    if r.errors:
        lines.append("\n**Cần bổ sung trước khi dùng:**\n" + "\n".join(f"- ❌ {e}" for e in r.errors))
    if r.warnings:
        lines.append("\n**Nên bổ sung:**\n" + "\n".join(f"- ⚠️ {w}" for w in r.warnings))
    if r.usable and not r.warnings:
        lines.append("\nHồ sơ đầy đủ, dùng được.")
    if m.is_child:
        lines.append("\n---\n" + CHILD_RULES_MD)
    return "\n".join(lines)


def photo_items(m: Model) -> list:
    return [(str(p), p.name) for p in m.photos()]


# ---- dựng tab ---------------------------------------------------------------------

def build_tab() -> None:
    ids_state = gr.State([])
    sel_state = gr.State("")

    with gr.Row():
        info = gr.Markdown()
        refresh_btn = gr.Button("🔄 Tải lại danh sách", scale=0)
    cards = gr.Gallery(label="Danh sách model (bấm vào thẻ để xem và sửa)", columns=6, height=300,
                       allow_preview=False, preview=False, object_fit="cover", fit_columns=False)

    with gr.Accordion("Chi tiết model đang chọn", open=True):
        detail = gr.Markdown("Chọn một model ở trên.")
        with gr.Row():
            photos = gr.Gallery(label="Ảnh model (photos/)", columns=4, height=260, object_fit="contain",
                                preview=False)
            with gr.Column(scale=1):
                up_files = gr.File(label="Thêm ảnh", file_count="multiple", file_types=["image"])
                up_kind = gr.Dropdown(PHOTO_KINDS, value="chinh_dien", label="Loại ảnh")
                up_btn = gr.Button("Thêm ảnh vào model")
        with gr.Accordion("Sửa hồ sơ", open=False):
            edit = build_form()
            save_btn = gr.Button("💾 Lưu thay đổi", variant="primary")
        edit_msg = gr.Markdown()

    with gr.Accordion("➕ Thêm model mới", open=False):
        new_id = gr.Textbox(label="Mã model (tên thư mục, không dấu)", placeholder="be_trai_7t  (để trống sẽ tự tạo từ tên)")
        new = build_form()
        create_btn = gr.Button("Tạo model", variant="primary")
        create_msg = gr.Markdown()

    edit_comps = [edit[k] for k in FIELD_ORDER]
    new_comps = [new[k] for k in FIELD_ORDER]

    # -- xử lý sự kiện (mọi lỗi đều báo tiếng Việt, chi tiết vào logs/) --

    def refresh():
        try:
            items, ids, msg = gallery_items()
            return items, ids, msg
        except Exception as e:
            log_exception("refresh", e)
            return [], [], "❌ " + friendly(e)

    def show(model_id: str):
        m = load_model(models_dir() / model_id)
        return [check_md(m), photo_items(m), *data_to_values(m.data)]

    def on_select(ids: list[str], evt: gr.SelectData):
        try:
            mid = ids[evt.index]
            return [mid, *show(mid), ""]
        except Exception as e:
            log_exception("on_select", e)
            return ["", "❌ " + friendly(e), [], *[gr.update()] * len(FIELD_ORDER), ""]

    def on_save(mid: str, *vals):
        if not mid:
            return ["Chọn một model trước.", gr.update(), gr.update(), gr.update(), gr.update()]
        try:
            m = load_model(models_dir() / mid)
            m.data.update(values_to_data(list(vals)))
            save_model(m)
            items, ids, msg = gallery_items()
            return ["✅ Đã lưu.", check_md(m), items, ids, msg]
        except Exception as e:
            log_exception("on_save", e)
            return ["❌ " + friendly(e), gr.update(), gr.update(), gr.update(), gr.update()]

    def on_upload(mid: str, files, kind: str):
        if not mid:
            return ["Chọn một model trước.", gr.update(), gr.update()]
        if not files:
            return ["Chưa chọn ảnh nào.", gr.update(), gr.update()]
        try:
            m = load_model(models_dir() / mid)
            dest_dir = m.folder / "photos"
            dest_dir.mkdir(parents=True, exist_ok=True)
            for f in files:
                src = Path(f if isinstance(f, str) else f.name)
                dest = dest_dir / f"{kind}{src.suffix.lower()}"
                n = 2
                while dest.exists():
                    dest = dest_dir / f"{kind}_{n}{src.suffix.lower()}"
                    n += 1
                shutil.copy2(src, dest)
            return [f"✅ Đã thêm {len(files)} ảnh.", check_md(m), photo_items(m)]
        except Exception as e:
            log_exception("on_upload", e)
            return ["❌ " + friendly(e), gr.update(), gr.update()]

    def on_create(mid_text: str, *vals):
        try:
            data = values_to_data(list(vals))
            data["id"] = mid_text.strip() or data["ten_hien_thi"]
            if not data["ten_hien_thi"]:
                return ["❌ Cần nhập Tên hiển thị.", gr.update(), gr.update(), gr.update()]
            m = create_model(models_dir(), data)
            items, ids, msg = gallery_items()
            return [f"✅ Đã tạo model `{m.id}` tại `{m.folder}`. Giờ hãy thêm ảnh ở phần Chi tiết.",
                    items, ids, msg]
        except Exception as e:
            log_exception("on_create", e)
            return ["❌ " + friendly(e), gr.update(), gr.update(), gr.update()]

    refresh_btn.click(refresh, None, [cards, ids_state, info])
    cards.select(on_select, [ids_state], [sel_state, detail, photos, *edit_comps, edit_msg])
    save_btn.click(on_save, [sel_state, *edit_comps], [edit_msg, detail, cards, ids_state, info])
    up_btn.click(on_upload, [sel_state, up_files, up_kind], [edit_msg, detail, photos])
    create_btn.click(on_create, [new_id, *new_comps], [create_msg, cards, ids_state, info])

    return refresh, (cards, ids_state, info)

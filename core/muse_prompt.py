"""Phần prompt và từ khóa dùng chung cho hai cách gọi Muse: trình duyệt (muse_generate.py) và API local
(providers/local_video_api.py). Chỉ dùng thư viện chuẩn, vì muse_generate.py chạy bằng Python hệ thống."""

from __future__ import annotations

from pathlib import Path

MAX_FILES = 12   # Muse nhận tối đa 12 file mỗi tin nhắn

NO_ASK = "Không cần hỏi lại hay chờ xác nhận: hãy tạo video ngay theo đúng yêu cầu trên."
REFUSAL = ("không được phép", "chính sách", "vi phạm", "nguyên tắc cộng đồng", "tiêu chuẩn cộng đồng", "không phù hợp",
           "từ chối", "policy", "guideline", "not allowed", "blocked", "an toàn của trẻ")
REGION = ("quốc gia hoặc khu vực", "quốc gia/khu vực", "không khả dụng ở quốc gia", "không khả dụng tại quốc gia",
          "not available in your country", "not available in your region")

# 08/12: Muse báo hết lượt bằng CHỮ trong chat (không hiện "hết mức sử dụng" dưới avatar) → tool tưởng quá tải,
# nhắn "thử lại" mãi. Gặp câu này thì dừng cả loạt.
DAILY = ("hết lượt tạo video", "hết lượt tạo", "giới hạn lượt tạo", "lượt tạo video theo ngày",
         # 19/12: giới hạn TUẦN (7 ngày) của tài khoản 5
         "giới hạn video 7 ngày", "giới hạn video trong 7 ngày", "giới hạn tạo video hàng tuần", "giới hạn tạo video trong 7 ngày",
         "giới hạn tuần", "weekly limit",
         "hết hạn mức", "qua ngày mới", "daily limit", "reached your limit", "out of video generations")


def load_prompt(path: Path, **vars) -> str:
    lines = [l for l in path.read_text(encoding="utf-8").splitlines() if not l.lstrip().startswith("#")]
    text = "\n".join(lines).strip()
    for k, v in vars.items():
        text = text.replace("{" + k + "}", v)
    return text


def background_note(n: int) -> str:
    """Câu dặn Muse chỉ lấy bối cảnh từ n ảnh nền gửi kèm."""
    names = ", ".join(f"ANH_BOI_CANH_{i + 1}.jpg" for i in range(n))
    return (f"\n\nẢNH BỐI CẢNH (quan trọng): bối cảnh của video lấy DUY NHẤT từ file {names}. Quay video "
               "trong ĐÚNG bối cảnh đó (mặt sàn/mặt đường, tường, đồ vật, hướng ánh sáng), thay cho phông nền "
               "trong ảnh người mẫu và ảnh sản phẩm. Các khung hình tham chiếu (file tên doan...) và video "
               "tham chiếu CHỈ dùng để học động tác: KHÔNG lấy tường, sàn, phòng hay ánh sáng từ chúng. "
               "Ánh sáng theo đúng ảnh bối cảnh: ngoài trời thì là ánh sáng ban ngày tự nhiên ngoài trời. "
               "Người mẫu đứng và đi trên đúng mặt sàn/mặt đường trong "
               "ảnh, bóng đổ khớp hướng sáng. Không thêm người lạ, không thêm chữ.")

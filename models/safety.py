"""Quy tắc BẮT BUỘC cho model trẻ em (mục 5 của yêu cầu).

Danh sách ở đây đặt cứng trong code, KHÔNG cho sửa trên giao diện và KHÔNG có nút tắt.
"""

from __future__ import annotations

import re
import unicodedata

# Sản phẩm luôn bị loại khi model là trẻ em
CHILD_EXCLUDED_PRODUCT_TERMS: tuple[str, ...] = (
    # tiếng Việt
    "đồ bơi", "bộ bơi", "áo bơi", "quần bơi", "bikini", "áo tắm", "đồ tắm",
    "đồ lót", "quần lót", "áo lót", "nội y", "quần chip", "quần sịp", "áo ngực",
    "đồ ngủ hai dây", "váy ngủ hai dây", "hai dây sexy", "xuyên thấu", "lưới xuyên",
    "đồ ngủ hở", "váy ngủ hở", "đồ ngủ ren", "váy ngủ ren", "quần đùi bơi",
    "sexy", "gợi cảm", "cosplay người lớn",
    # tiếng Anh
    "swimwear", "swimsuit", "bikini", "bathing suit", "underwear", "lingerie",
    "bra", "bralette", "panties", "panty", "briefs", "thong", "see-through",
    "sheer", "nightie", "sexy", "adult cosplay", "swim trunks", "babydoll", "negligee",
)

# Chuyển động / cách quay KHÔNG được dùng với trẻ em
CHILD_FORBIDDEN_PROMPT_TERMS: tuple[str, ...] = (
    "gợi cảm", "quyến rũ", "khiêu gợi", "sexy", "seductive", "sensual", "flirt",
    "lả lơi", "uốn éo", "lắc hông", "đánh hông", "ưỡn", "nằm trên giường",
    "trang điểm đậm", "son đỏ", "makeup đậm", "heavy makeup", "lipstick",
    "cận cơ thể", "cận ngực", "cận mông", "cận đùi", "cận chân", "body close-up",
    "close-up of body", "cởi áo", "thay đồ", "undress", "bikini", "đồ bơi", "đồ lót",
)

# Chuyển động/bối cảnh được phép với trẻ em (dùng để gợi ý)
CHILD_ALLOWED_MOTIONS: tuple[str, ...] = (
    "đứng", "xoay người", "bước đi", "chỉ vào áo", "cười", "vẫy tay", "đút tay túi",
    "kéo khóa áo", "chỉnh cổ áo", "cận chi tiết vải", "cận cổ áo", "cận hình in",
)

CHILD_NOTICE = (
    "⚠️ Video có trẻ em: khi đăng TikTok phải BẬT NHÃN NỘI DUNG AI, và kiểm tra chính sách "
    "của TikTok về nội dung có trẻ em vị thành niên trước khi đăng."
)


def normalize(text: str) -> str:
    """Chữ thường, bỏ dấu tiếng Việt, gộp khoảng trắng (để so khớp ổn định)."""
    text = unicodedata.normalize("NFD", (text or "").lower())
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    text = text.replace("đ", "d")
    return re.sub(r"\s+", " ", text).strip()


def _contains(haystack: str, term: str) -> bool:
    h, t = normalize(haystack), normalize(term)
    if not t:
        return False
    # Luôn khớp NGUYÊN TỪ: tránh "bra" trong "brand", "uon" (ưỡn) trong "khuon" (khuôn)
    return re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", h) is not None


def excluded_terms_for(is_child: bool, model_extra: list[str] | None = None) -> list[str]:
    terms = list(model_extra or [])
    if is_child:
        terms = list(CHILD_EXCLUDED_PRODUCT_TERMS) + terms
    return terms


def product_violation(product_name: str, is_child: bool, model_extra: list[str] | None = None) -> str | None:
    """Trả về từ khóa vi phạm (để báo người dùng), hoặc None nếu sản phẩm dùng được."""
    for term in excluded_terms_for(is_child, model_extra):
        if _contains(product_name, term):
            return term
    return None


def prompt_violations(prompt: str) -> list[str]:
    """Các cụm trong prompt trái quy tắc trẻ em (để tự loại và báo người dùng)."""
    return [t for t in CHILD_FORBIDDEN_PROMPT_TERMS if _contains(prompt, t)]


def clean_child_prompt(prompt: str) -> tuple[str, list[str]]:
    """Bỏ các dòng/câu có nội dung trái quy tắc. Trả về (prompt sạch, danh sách đã bỏ)."""
    kept, removed = [], []
    for sentence in re.split(r"(?<=[.!?\n])", prompt):
        bad = prompt_violations(sentence)
        if bad:
            removed.append(sentence.strip())
        else:
            kept.append(sentence)
    return "".join(kept).strip(), [r for r in removed if r]

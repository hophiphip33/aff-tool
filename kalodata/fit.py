"""Điểm phù hợp giữa sản phẩm và model (0-100), đọc từ tên sản phẩm.

Cộng điểm khi tên khớp giới tính, độ tuổi, cân nặng/size của model; trừ điểm khi sai
giới tính hoặc sai lứa tuổi (ví dụ model bé trai mà sản phẩm ghi "bé gái", "người lớn").
"""

from __future__ import annotations

import re

from models.safety import normalize

BOY = r"\b(be trai|cho trai|con trai|boy|boys|nam sinh)\b"
GIRL = r"\b(be gai|con gai|girl|girls|vay|dam|chan vay|cong chua|nu sinh)\b"
UNISEX = r"\b(trai gai|be trai be gai|unisex|ca trai va gai)\b"
# "be" một mình có thể là "màu be", nên chỉ tính khi đi kèm trai/gái/sơ sinh hoặc "cho bé"
CHILD = (r"\b(cho be|be trai|be gai|be so sinh|em be|tre em|tre con|kid|kids|baby|thieu nhi|"
         r"hoc sinh|so sinh|cho con)\b")
ADULT = r"\b(nguoi lon|adult|nam nu|women|men|nu form|form rong han quoc|cong so|cho me|ba bau)\b"
ADULT_FEMALE = r"\b(nu|women|ladies)\b"
ADULT_MALE = r"\b(nam|men)\b"


def _has(pattern: str, text: str) -> bool:
    return re.search(pattern, text) is not None


def parse_age_ranges(text_norm: str) -> list[tuple[float, float]]:
    """Khoảng tuổi ghi trong tên: '4-12 tuoi', '5 tuoi', '6m - 5 tuoi', '0-12 thang'."""
    out = []
    for a, b in re.findall(r"(\d{1,2})\s*m\s*(?:-|den|~)\s*(\d{1,2})\s*(?:tuoi|y)\b", text_norm):
        out.append((int(a) / 12, float(b)))
    for a, b in re.findall(r"(\d{1,2})\s*(?:-|den|toi|~)\s*(\d{1,2})\s*(?:tuoi|y|years?)\b", text_norm):
        out.append((float(a), float(b)))
    for a, b in re.findall(r"(\d{1,2})\s*(?:-|den|~)\s*(\d{1,2})\s*thang\b", text_norm):
        out.append((int(a) / 12, int(b) / 12))
    if not out:
        for a in re.findall(r"(\d{1,2})\s*tuoi\b", text_norm):
            out.append((float(a), float(a)))
    return out


def parse_kg_ranges(text_norm: str) -> list[tuple[float, float]]:
    """Khoảng cân nặng: '15-35kg', 'size 20-32kg', 'tu 8-30kg'."""
    return [(float(a), float(b)) for a, b in
            re.findall(r"(\d{1,3})\s*(?:-|den|~)\s*(\d{1,3})\s*kg\b", text_norm)]


def model_kg_range(model_data: dict) -> tuple[float, float]:
    """Cân nặng của model: dùng can_nang_kg nếu có, không thì ước từ tuổi (~2*tuổi + 8 kg)."""
    w = model_data.get("can_nang_kg")
    if w:
        return float(w) - 3, float(w) + 3
    lo, hi = (model_data.get("do_tuoi") or [5, 11])[:2]
    return 2 * float(lo) + 8, 2 * float(hi) + 8


def _overlap(a: tuple[float, float], b: tuple[float, float]) -> bool:
    return a[0] <= b[1] and b[0] <= a[1]


def fit_score(product_name: str, model_data: dict, is_child: bool) -> tuple[float, list[str]]:
    """Trả về (điểm 0-100, các lý do để hiện cho người dùng)."""
    t = normalize(product_name)
    score, why = 50.0, []
    gender = model_data.get("gioi_tinh", "khac")

    # Giới tính
    boy, girl, uni = _has(BOY, t), _has(GIRL, t), _has(UNISEX, t)
    if uni or (boy and girl):
        score += 5; why.append("+ đồ cả trai và gái")
    elif gender == "nam":
        if boy:
            score += 20; why.append("+ đúng đồ bé trai")
        elif girl:
            score -= 40; why.append("− đồ bé gái, không hợp model nam")
    elif gender == "nu":
        if girl:
            score += 20; why.append("+ đúng đồ bé gái")
        elif boy:
            score -= 40; why.append("− đồ bé trai, không hợp model nữ")

    # Trẻ em / người lớn
    child_word, adult_word = _has(CHILD, t), _has(ADULT, t)
    if is_child:
        if adult_word and not child_word:
            score -= 40; why.append("− có vẻ là đồ người lớn")
        elif child_word:
            score += 10; why.append("+ đồ trẻ em")
        else:
            score -= 10; why.append("− tên không ghi rõ đồ trẻ em")
    else:
        if child_word:
            score -= 40; why.append("− đồ trẻ em, không hợp model người lớn")
        if gender == "nu" and _has(ADULT_MALE, t) and not _has(ADULT_FEMALE, t):
            score -= 30; why.append("− đồ nam")
        if gender == "nam" and _has(ADULT_FEMALE, t) and not _has(ADULT_MALE, t):
            score -= 30; why.append("− đồ nữ")

    # Độ tuổi / cân nặng
    m_age = tuple(float(x) for x in (model_data.get("do_tuoi") or [0, 99])[:2])
    ages, kgs = parse_age_ranges(t), parse_kg_ranges(t)
    if ages:
        if any(_overlap(a, m_age) for a in ages):
            score += 20; why.append("+ hợp độ tuổi")
        else:
            score -= 35; why.append("− sai lứa tuổi")
    if kgs:
        if any(_overlap(k, model_kg_range(model_data)) for k in kgs):
            score += 15; why.append("+ hợp cân nặng/size")
        else:
            score -= 30; why.append("− sai cân nặng/size")

    # Khớp từ khóa của model
    kws = [normalize(k) for k in (model_data.get("tim_san_pham") or {}).get("tu_khoa", [])]
    if any(k and all(w in t for w in k.split()[:2]) for k in kws):
        score += 5; why.append("+ khớp từ khóa của model")

    # Trần điểm cho trường hợp rõ ràng không hợp, để sản phẩm bán chạy cũng không vượt lên được
    if any(w.startswith("− đồ bé gái") or w.startswith("− đồ bé trai") or w in ("− đồ nam", "− đồ nữ")
           for w in why):
        score = min(score, 20)
    if any("đồ người lớn" in w or "đồ trẻ em, không hợp" in w for w in why):
        score = min(score, 15)
    if any("sai lứa tuổi" in w or "sai cân nặng" in w for w in why):
        score = min(score, 30)
    return float(max(0.0, min(100.0, round(score, 1)))), why

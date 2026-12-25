"""Tự cắt ghép 1 video Muse ~10s thành kiểu:
  Phần 1 (~7,5s): 3-4 cảnh cắt thẳng, mỗi cảnh >= 1,5s, lấy ở bất kỳ đâu trong video, không chồng nhau,
          mỗi cảnh 1 kiểu khác nhau: đối diện, di chuyển, sau lưng, xoay người, hành động (plan_cuts).
          (Kiểu cũ 4 cảnh x 1,2s trong 0-7s vẫn giữ ở plan_shots.)
  Phần 2: 4-7 ảnh tĩnh cắt từ chính video, mỗi ảnh 0,5s.

Nhận góc quay bằng YuNet (không tốn API):
  - không thấy mặt          -> "lung"   (quay lưng)
  - thấy mặt, mũi lệch nhiều -> "ngang" (đi ngang / nghiêng)
  - thấy mặt, nhìn thẳng     -> "doi_dien"
  - miệng rộng so với mắt    -> cộng điểm "cuoi"
Chỉ là ước lượng; nên xem lại video trước khi đăng.

Dòng lệnh: python -m video.catghep <video.mp4> [--stills 7] [--out file.mp4]
"""
from __future__ import annotations

import argparse
import subprocess
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
FACE_MODEL = ROOT / "assets" / "face_detection_yunet_2023mar.onnx"
FFMPEG = r"C:\ffmpeg\bin\ffmpeg.exe"

STEP = 0.1          # lấy mẫu 10 khung/giây để phân loại
SHOT_LEN = 1.2      # độ dài mỗi cảnh phần 1
SHOT_MIN = 1.0
GAP = 0.1           # 2 cảnh cách nhau tối thiểu
STILL_SEC = 0.5     # mỗi ảnh tĩnh
STILL_GAP = 1.0     # 2 ảnh tĩnh cách nhau tối thiểu (tránh ảnh trùng)
ORDER = ["doi_dien", "ngang", "lung", "cuoi"]      # kiểu cảnh mong muốn cho phần 1
NAMES = {"doi_dien": "đối diện", "ngang": "đi ngang", "lung": "quay lưng", "cuoi": "cười"}


@dataclass
class Frame:
    t: float
    kind: str           # doi_dien | ngang | lung
    smile: float        # độ rộng miệng / khoảng cách 2 mắt (0 nếu không thấy mặt)
    sharp: float        # độ nét (phương sai Laplacian vùng giữa)
    edge: float = 0.0   # thay đổi ở viền khung so với mẫu trước (máy lia theo / bé di chuyển)
    center: float = 0.0  # thay đổi ở giữa khung (tay, người cử động)


# Phần 1 kiểu mới (07/12): 3-4 cảnh, mỗi cảnh >= 1,5s, tổng ~7,5s, lấy ở bất kỳ đâu trong video.
KINDS = ["doi_dien", "di_chuyen", "lung", "xoay", "hanh_dong"]
NAMES.update({"di_chuyen": "di chuyển", "xoay": "xoay người", "hanh_dong": "hành động", "lung": "sau lưng"})
PART1_TOTAL = 7.5
CUT_MIN = 1.5
CUT_GAP = (1.0, 1.5)   # 2 cảnh liền nhau cách nhau ~1s trong video gốc (07/12, người dùng yêu cầu)


# ---------------------------------------------------------------- phân tích
def _detector(w, h):
    det = cv2.FaceDetectorYN.create(str(FACE_MODEL), "", (w, h), 0.6)
    det.setInputSize((w, h))
    return det


def classify_face(face) -> tuple[str, float]:
    """face = 1 dòng YuNet: x,y,w,h, mắt phải, mắt trái, mũi, miệng phải, miệng trái, điểm."""
    rex, rey, lex, ley, nx, ny, mrx, mry, mlx, mly = face[4:14]
    eye = max(1.0, float(np.hypot(lex - rex, ley - rey)))
    smile = float(np.hypot(mlx - mrx, mly - mry)) / eye
    # Mặt "lạ" (điểm thấp, miệng hẹp/rộng bất thường) thường là gáy tóc khi bé quay lưng.
    if face[-1] < 0.75 or not (0.6 <= smile <= 1.4):
        return "lung", 0.0
    yaw = abs(nx - (rex + lex) / 2) / eye
    narrow = eye / max(1.0, float(face[2]))          # mắt sát nhau so với bề ngang mặt = mặt nghiêng
    kind = "ngang" if (yaw > 0.22 or narrow < 0.33) else "doi_dien"
    return kind, smile


def analyze(video: str | Path, step: float = STEP) -> tuple[list[Frame], float, float]:
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    dur = n / fps
    frames, det, prev = [], None, None
    every = max(1, round(step * fps))
    i = 0
    while True:
        ok, img = cap.read()
        if not ok:
            break
        if i % every == 0:
            h, w = img.shape[:2]
            s = 540 / w
            small = cv2.resize(img, (540, int(h * s)))
            if det is None:
                det = _detector(small.shape[1], small.shape[0])
            _, faces = det.detect(small)
            if faces is None or len(faces) == 0:
                kind, smile = "lung", 0.0
            else:
                kind, smile = classify_face(max(faces, key=lambda f: f[-1]))
            sh, sw = small.shape[:2]
            g = cv2.cvtColor(small[sh // 8: sh * 7 // 8, sw // 6: sw * 5 // 6], cv2.COLOR_BGR2GRAY)
            tiny = cv2.cvtColor(cv2.resize(small, (90, 160)), cv2.COLOR_BGR2GRAY).astype(np.float32)
            edge = center = 0.0
            if prev is not None:
                d = np.abs(tiny - prev)
                mask = np.zeros_like(d, bool)
                mask[24:136, 22:68] = True          # vùng giữa ~ thân người
                center, edge = float(d[mask].mean()), float(d[~mask].mean())
            prev = tiny
            frames.append(Frame(i / fps, kind, smile, float(cv2.Laplacian(g, cv2.CV_64F).var()), edge, center))
        i += 1
    cap.release()
    return frames, dur, fps


# ---------------------------------------------------------------- lên kế hoạch
def _smile_cut(frames: list[Frame]) -> float:
    """Ngưỡng 'cười': top 35% độ rộng miệng trong các khung thấy mặt."""
    s = sorted(f.smile for f in frames if f.kind != "lung")
    return s[int(len(s) * 0.65)] if s else 9e9


def _fits(kind: str, f: Frame, cut: float) -> float:
    if kind == "cuoi":
        return 1.0 if (f.kind != "lung" and f.smile >= cut) else 0.0
    return 1.0 if f.kind == kind else 0.0


def plan_shots(frames: list[Frame], end: float, n: int = 4, length: float = SHOT_LEN) -> list[tuple[float, float, str]]:
    """Chọn n cảnh không chồng nhau trong [0, end], mỗi cảnh đúng 1 kiểu trong ORDER nếu có.
    Trả về [(bắt đầu, kết thúc, kiểu)] theo thứ tự thời gian."""
    fr = [f for f in frames if f.t < end]
    cut = _smile_cut(fr)
    starts = [round(x, 2) for x in np.arange(0, max(0.0, end - length) + 1e-6, STEP)]
    chosen: list[tuple[float, float, str]] = []

    def free(a, b):
        return all(b + GAP <= c or a >= d + GAP for c, d, _ in chosen)

    def score(kind, a, b):
        win = [f for f in fr if a <= f.t < b]
        if not win:
            return 0.0
        if kind == "cuoi":     # đoạn thấy mặt rõ, miệng rộng nhất (độ rộng trung bình so với cả video)
            faced = [f for f in win if f.kind != "lung"]
            if len(faced) < 0.7 * len(win):
                return 0.0
            return 0.5 + float(np.mean([f.smile for f in faced])) - mean_smile
        return sum(_fits(kind, f, cut) for f in win) / len(win)

    mean_smile = float(np.mean([f.smile for f in fr if f.kind != "lung"] or [0]))
    # Kiểu hiếm chọn trước (quay lưng, đi ngang thường ít khung hơn); "cười" chọn sau cùng.
    rarity = sorted(["doi_dien", "ngang", "lung"], key=lambda k: sum(_fits(k, f, cut) for f in fr)) + ["cuoi"]
    for kind in rarity:
        need = 0.4 if kind == "lung" else 0.5
        best = max(((score(kind, a, a + length), -a) for a in starts if free(a, a + length)), default=None)
        if best and best[0] >= need:
            chosen.append((-float(best[1]), round(-float(best[1]) + length, 2), kind))
    # Thiếu cảnh thì lấp bằng đoạn rảnh có nhiều khung nét nhất.
    while len(chosen) < n:
        cands = [a for a in starts if free(a, a + length)]
        if not cands:
            length = max(SHOT_MIN, length - 0.1)
            starts = [round(x, 2) for x in np.arange(0, max(0.0, end - length) + 1e-6, STEP)]
            if not [a for a in starts if free(a, a + length)] and length <= SHOT_MIN:
                break
            continue
        a = max(cands, key=lambda a: np.mean([f.sharp for f in fr if a <= f.t < a + length] or [0]))
        chosen.append((float(a), round(float(a) + length, 2), "them"))
    return sorted(chosen)[:n]


def _pct(vals: list[float]) -> list[float]:
    """Đổi giá trị thành thứ hạng 0..1 trong cả video."""
    order = np.argsort(np.argsort(vals)) if vals else []
    return [float(o) / max(1, len(vals) - 1) for o in order]


def kind_scores(frames: list[Frame], a: float, b: float, pe: dict, pc: dict) -> dict[str, float]:
    """Điểm 0..1 của đoạn [a,b) cho từng kiểu cảnh (pe/pc = thứ hạng edge/center theo t)."""
    win = [f for f in frames if a <= f.t < b]
    if not win:
        return {k: 0.0 for k in KINDS}
    n = len(win)
    face = [f for f in win if f.kind != "lung"]
    lung = (n - len(face)) / n
    # làm mượt nhãn 3 khung để đếm số lần đổi góc (xoay người)
    lab = ["L" if f.kind == "lung" else ("N" if f.kind == "ngang" else "D") for f in win]
    sm = [max(set(lab[max(0, i - 1):i + 2]), key=lab[max(0, i - 1):i + 2].count) for i in range(n)]
    switches = sum(1 for x, y in zip(sm, sm[1:]) if x != y)
    both = lung >= 0.15 and len(face) / n >= 0.15
    edge = float(np.mean([pe[f.t] for f in win]))
    center = float(np.mean([pc[f.t] for f in win]))
    ngang = sum(f.kind == "ngang" for f in win) / n
    return {
        "doi_dien": sum(f.kind == "doi_dien" for f in win) / n,
        "lung": lung,
        "xoay": min(1.0, switches / 2) * (1.0 if both or "N" in sm else 0.6),
        "di_chuyen": 0.65 * edge + 0.35 * ngang,
        "hanh_dong": (len(face) / n) * max(0.0, center - 0.5 * edge + 0.25),
    }


NEED = {"doi_dien": 0.6, "lung": 0.5, "xoay": 0.5, "di_chuyen": 0.6, "hanh_dong": 0.45}


def plan_cuts(frames: list[Frame], dur: float, total: float = PART1_TOTAL,
              n_range=(3, 4)) -> list[tuple[float, float, str]]:
    """Phần 1: 3-4 cảnh không chồng nhau ở bất kỳ đâu trong video, mỗi cảnh >= 1,5s, tổng ~total,
    mỗi cảnh 1 kiểu khác nhau (đối diện / di chuyển / sau lưng / xoay người / hành động).
    Chọn tối ưu bằng quy hoạch động. Trả về [(bắt đầu, kết thúc, kiểu)] theo thời gian."""
    from functools import lru_cache
    pe = dict(zip([f.t for f in frames], _pct([f.edge for f in frames])))
    pc = dict(zip([f.t for f in frames], _pct([f.center for f in frames])))
    end = dur - 0.2
    best_plan, best_key = [], None
    for gaps in (CUT_GAP, (CUT_GAP[0], 99.0), (GAP, 99.0)):   # khoảng cách 1-1,5s; không được thì nới
        for n in n_range:
            L = round(max(CUT_MIN, min(total / n, (end - (n - 1) * gaps[0]) / n)) - 0.049, 1)
            if L < CUT_MIN - 1e-6 or n * L + (n - 1) * gaps[0] > end + 1e-6:
                continue
            starts = [round(x, 2) for x in np.arange(0, end - L + 1e-6, STEP)]
            sc = [kind_scores(frames, a, a + L, pe, pc) for a in starts]
            jmin = int(round((L + gaps[0]) / STEP))
            jmax = int(round((L + gaps[1]) / STEP))

            @lru_cache(maxsize=None)
            def f(i, mask, left):
                """Đặt 1 cảnh tại starts[i] rồi left-1 cảnh nữa sau đó (cách 1 khoảng trong gaps)."""
                opts = [(k_i, k, 1 + sc[i][k]) for k_i, k in enumerate(KINDS)
                        if not mask >> k_i & 1 and sc[i][k] >= NEED[k]] + [(-1, "them", 0.05)]
                res = (-1e9, ())
                for k_i, k, gain in opts:
                    m = mask | (1 << k_i if k_i >= 0 else 0)
                    if left == 1:
                        v, p = 0.0, ()
                    else:
                        v, p = max((f(j, m, left - 1) for j in range(i + jmin, min(len(starts), i + jmax + 1))),
                                   default=(-1e9, ()))
                    if v + gain > res[0]:
                        res = (v + gain, ((starts[i], k),) + p)
                return res

            val, plan = max((f(i, 0, n) for i in range(len(starts))), default=(-1e9, ()))
            f.cache_clear()
            if val < 0:
                continue
            real = sum(k != "them" for _, k in plan)
            key = (real, -(n - real), -abs(n - 4), val)      # tránh cảnh "thêm" (không đúng kiểu nào)
            if best_key is None or key > best_key:
                best_key, best_plan = key, [(a, round(a + L, 2), k) for a, k in plan]
        if best_plan:
            break
    return sorted(best_plan)


def plan_stills_from_cuts(frames: list[Frame], cuts: list[tuple[float, float, str]],
                          n: int | None = None) -> list[tuple[float, str]]:
    """Ảnh tĩnh kiểu Douyin: mỗi cảnh hành động ở phần 1 lấy 1 khung CHẤT LƯỢNG TỐT NHẤT
    (nét nhất, ít nhòe chuyển động, thấy rõ mặt trừ cảnh sau lưng); thiếu thì lấy thêm khung đẹp
    ở đoạn khác, các ảnh cách nhau >= 1s. Trả về [(t, kiểu)] theo thứ tự cảnh."""
    if not frames:
        return []
    if n is None:
        n = max(4, min(7, len(cuts) + 2))
    last = frames[-1].t
    pool = [f for f in frames if 0.2 <= f.t <= last - 0.5] or frames
    ps = dict(zip([f.t for f in frames], _pct([f.sharp for f in frames])))
    pm = dict(zip([f.t for f in frames], _pct([f.edge + f.center for f in frames])))

    def quality(f, kind):
        q = ps[f.t] - 0.6 * pm[f.t]                     # nét + đứng hình (ít nhòe)
        if kind != "lung":
            q += 0.4 if f.kind != "lung" else -0.4      # cảnh có mặt thì phải thấy mặt
            q += 0.15 if f.kind == "doi_dien" else 0
            q += 0.2 * f.smile
        return q

    picked: list[tuple[float, str]] = []

    def ok(f):
        return all(abs(f.t - t) >= STILL_GAP for t, _ in picked)

    for a, b, k in cuts:
        c = [f for f in pool if a + 0.1 <= f.t <= b - 0.1 and ok(f)]
        if c:
            picked.append((max(c, key=lambda f: quality(f, k)).t, k))
    while len(picked) < n:
        c = [f for f in pool if ok(f)]
        if not c:
            break
        f = max(c, key=lambda f: quality(f, f.kind))
        picked.append((f.t, "them"))
    return picked[:n]


def plan_stills(frames: list[Frame], n: int = 7) -> list[tuple[float, str]]:
    """n ảnh tĩnh đa dạng (đối diện, cười, đi ngang, quay lưng), nét, không trùng nhau; theo thứ tự thời gian."""
    cut = _smile_cut(frames)
    if frames:   # bỏ 0,2s đầu và 0,7s cuối (cuối video bé hay đi xa / máy lùi)
        last = frames[-1].t
        frames = [f for f in frames if 0.2 <= f.t <= last - 0.7] or frames
    wish = ["cuoi", "doi_dien", "ngang", "lung", "cuoi", "doi_dien", "ngang"][:n]
    picked: list[tuple[float, str]] = []

    def ok(f):
        return all(abs(f.t - t) >= STILL_GAP for t, _ in picked)

    for kind in wish:
        cands = [f for f in frames if ok(f) and _fits(kind, f, cut)]
        if not cands:
            cands = [f for f in frames if ok(f)]
            kind = "them"
        if not cands:
            break
        f = max(cands, key=lambda f: f.sharp * (1 + f.smile * 0.5 if kind == "cuoi" else 1))
        picked.append((f.t, kind))
    return sorted(picked)


# ---------------------------------------------------------------- dựng
STILL_SEARCH = 0.3   # tìm khung ảnh tĩnh trong ±0,3s quanh mốc


def _local_motion(a, b) -> float:
    """Chuyển động lớn nhất theo ô (bắt được cả bàn tay đang vẫy -> ảnh nhòe)."""
    d = np.abs(a - b)
    h, w = d.shape
    blocks = d[: h // 10 * 10, : w // 6 * 6].reshape(10, h // 10, 6, w // 6).mean(axis=(1, 3))
    return float(np.sort(blocks.ravel())[-3:].mean())     # trung bình 3 ô động nhất


def _sharpest_frame(cap, fps, t, kind: str = "", window: tuple[float, float] | None = None):
    """Khung đẹp nhất quanh mốc t (hoặc trong cả đoạn window): ít nhòe chuyển động nhất
    (so khung trước/sau theo từng ô), rồi nét nhất; cảnh không phải sau lưng thì ưu tiên khung thấy mặt."""
    lo, hi = window if window else (t - STILL_SEARCH, t + STILL_SEARCH)
    first = max(0, round(lo * fps) - 1)
    count = round(hi * fps) + 2 - first
    cap.set(cv2.CAP_PROP_POS_FRAMES, first)
    imgs, grays = [], []
    for _ in range(count):
        ok, img = cap.read()
        if not ok:
            break
        imgs.append(img)
        grays.append(cv2.cvtColor(cv2.resize(img, (120, 210)), cv2.COLOR_BGR2GRAY).astype(np.float32))
    if len(imgs) < 3:
        return imgs[-1] if imgs else None
    det = None
    cands = []
    for i in range(1, len(imgs) - 1):
        mot = max(_local_motion(grays[i], grays[i - 1]), _local_motion(grays[i], grays[i + 1]))
        h, w = imgs[i].shape[:2]
        g = cv2.cvtColor(imgs[i][h // 8: h * 7 // 8, w // 6: w * 5 // 6], cv2.COLOR_BGR2GRAY)
        sharp = cv2.Laplacian(g, cv2.CV_64F).var()
        face = True
        if kind and kind != "lung":
            small = cv2.resize(imgs[i], (360, int(h * 360 / w)))
            if det is None:
                det = _detector(small.shape[1], small.shape[0])
            _, fs = det.detect(small)
            face = fs is not None and len(fs) > 0 and float(max(f[-1] for f in fs)) >= 0.75
        cands.append((mot, sharp, face, imgs[i]))
    if any(c[2] for c in cands):
        cands = [c for c in cands if c[2]]
    still = min(c[0] for c in cands)
    calm = [c for c in cands if c[0] <= still * 1.15 + 0.3]   # những khung gần như đứng yên nhất
    return max(calm, key=lambda c: c[1])[3]


def shuffle_shots(shots: list, seed: str = "") -> list:
    """07/12 người dùng yêu cầu: cảnh phần 1 KHÔNG chiếu theo thứ tự thời gian mà ĐẢO THỨ TỰ
    (tool tự làm khi cắt ghép, không phải yêu cầu Muse). Cùng 1 video thì luôn ra cùng thứ tự."""
    import itertools
    import random
    if len(shots) < 2:
        return list(shots)
    base = sorted(shots)
    n = len(base)

    def bad(p):   # (học từ editkid) cảnh không ở vị trí cũ, 2 cảnh liền nhau trong gốc không đứng cạnh nhau
        return (sum(p[i] == i for i in range(n)) + sum(abs(p[i] - p[i + 1]) == 1 for i in range(n - 1)),
                p == tuple(range(n)))

    perms = [p for p in itertools.permutations(range(n)) if p != tuple(range(n))]
    best = min(bad(p) for p in perms)
    cands = [p for p in perms if bad(p) == best]
    return [base[i] for i in random.Random(seed).choice(cands)]


def render(video, shots, stills, out, fps, workdir: Path):
    workdir.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(video))
    imgs = []
    for old in workdir.glob("anh_*.png"):
        old.unlink()
    for i, (t, kind) in enumerate(stills):
        p = workdir / f"anh_{i:02d}.png"
        # ảnh của 1 cảnh phần 1: tìm khung đẹp nhất trong cả cảnh đó
        win = next(((a + 0.05, b - 0.05) for a, b, k in shots if k == kind and a <= t <= b), None)
        cv2.imwrite(str(p), _sharpest_frame(cap, fps, t, kind if kind != "them" else "", win))
        imgs.append(p)
    cap.release()
    V = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,setsar=1,format=yuv420p"
    args = [FFMPEG, "-v", "error", "-y", "-i", str(video)]
    for p in imgs:
        args += ["-loop", "1", "-framerate", "30", "-t", str(STILL_SEC), "-i", str(p)]
    parts = [f"[0:v]trim=start={a}:end={b},setpts=PTS-STARTPTS,{V}[s{i}]" for i, (a, b, _) in enumerate(shots)]
    parts += [f"[{j + 1}:v]{V},trim=end_frame={round(STILL_SEC * 30)},setpts=PTS-STARTPTS[p{j}]" for j in range(len(imgs))]
    labels = "".join(f"[s{i}]" for i in range(len(shots))) + "".join(f"[p{j}]" for j in range(len(imgs)))
    parts.append(f"{labels}concat=n={len(shots) + len(imgs)}:v=1:a=0[v]")
    args += ["-filter_complex", ";".join(parts), "-map", "[v]", "-an", "-c:v", "libx264", "-crf", "18",
             "-preset", "medium", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
    subprocess.run(args, check=True)


def cat_ghep(video, out=None, n_stills: int | None = None, part1_total: float = PART1_TOTAL) -> tuple[Path, str]:
    """Tự cắt ghép; trả về (file ra, bảng mô tả)."""
    video = Path(video)
    frames, dur, fps = analyze(video)
    shots = plan_cuts(frames, dur, part1_total)
    stills = plan_stills_from_cuts(frames, shots, n_stills)
    shots = shuffle_shots(shots, video.name)
    total = sum(b - a for a, b, _ in shots) + len(stills) * STILL_SEC
    if out is None:
        stem = video.stem
        if stem.endswith("s") and stem.rsplit("_", 1)[-1][:-1].isdigit():
            stem = stem.rsplit("_", 1)[0]
        out = video.with_name(f"{stem}_catghep_{round(total)}s.mp4")
    out = Path(out)
    render(video, shots, stills, out, fps, ROOT / "cache" / "catghep" / video.stem[:40])
    lines = ["Phần 1 (cảnh cắt thẳng):"]
    lines += [f"  {i + 1}. {NAMES.get(k, 'thêm')}: {a:.1f}-{b:.1f}s" for i, (a, b, k) in enumerate(shots)]
    lines.append(f"Phần 2 ({len(stills)} ảnh tĩnh x {STILL_SEC}s):")
    lines += [f"  {i + 1}. {NAMES.get(k, 'thêm')}: lấy ở {t:.1f}s" for i, (t, k) in enumerate(stills)]
    lines.append(f"Tổng {total:.1f}s -> {out}")
    return out, "\n".join(lines)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--stills", type=int, default=None, help="số ảnh tĩnh (mặc định = số cảnh + 2, 4-7)")
    ap.add_argument("--part1", type=float, default=PART1_TOTAL, help="tổng độ dài phần 1 (giây)")
    ap.add_argument("--out")
    a = ap.parse_args()
    _, info = cat_ghep(a.video, a.out, a.stills, a.part1)
    print(info)

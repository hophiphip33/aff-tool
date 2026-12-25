"""Gửi ảnh model + ảnh áo + prompt lên Muse (muse.ai) và tải video về.

Ví dụ:
  python muse_generate.py --model "G:/My Drive/AI_Models/model_betrai_01" ^
      --product output/products/1738320418679981397/08.jpg ^
      --san-pham "áo khoác kaki 2 lớp cổ bẻ" --mau "nâu" --name embons_nau
  python muse_generate.py --message "Bạn thử lại nhé" --name thulai   # chỉ nhắn thêm
  python muse_generate.py --wait-only --name cho                      # chờ Muse làm xong rồi tải
  python muse_generate.py --download-only --name taive                # tải video mới có trong chat

Cần đăng nhập trước bằng: python muse_browser.py login
Mỗi lần tạo video dùng 1 lượt của tài khoản Muse.
Video đã tải trước đây (trùng nội dung) sẽ được bỏ qua, nên không bị lẫn clip cũ.
"""

from __future__ import annotations

import argparse
import hashlib
import random
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

from muse_browser import open_context

MAX_FILES = 12   # Muse nhận tối đa 12 file mỗi tin nhắn (đã thấy 13 file thì mất 4 file .webp)

ROOT = Path(__file__).parent
DRIVE = Path("G:/My Drive/AI_Models/model_betrai_01")
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}
VID = "[role=log] video"  # chỉ video trong khung chat (avatar Astro cũng là video)


def human_pause(a: float = 1.0, b: float = 2.5) -> None:
    time.sleep(random.uniform(a, b))


def load_prompt(path: Path, **vars) -> str:
    lines = [l for l in path.read_text(encoding="utf-8").splitlines() if not l.lstrip().startswith("#")]
    text = "\n".join(lines).strip()
    for k, v in vars.items():
        text = text.replace("{" + k + "}", v)
    return text


def snapshot(page, out: Path, tag: str) -> None:
    """Ảnh chụp chỉ để ghi lại; chụp lỗi (07/12: Page.screenshot timeout khi cửa sổ bị che) thì bỏ qua."""
    try:
        page.screenshot(path=str(out / f"{tag}.png"), timeout=15000, animations="disabled")
    except Exception as e:
        print(f"(bỏ qua ảnh chụp {tag}: {type(e).__name__})", flush=True)
    try:
        (out / f"{tag}_aria.yaml").write_text(page.locator("body").aria_snapshot(timeout=15000), encoding="utf-8")
    except Exception as e:
        print(f"(bỏ qua aria {tag}: {type(e).__name__})", flush=True)


def to_jpg(src: Path, dest: Path) -> Path:
    """Đổi ảnh sang JPEG (Muse từ 29/11 không nhận .webp: file bị bỏ khỏi khay đính kèm mà không báo)."""
    ff = shutil.which("ffmpeg") or "C:/ffmpeg/bin/ffmpeg.exe"
    r = subprocess.run([ff, "-v", "error", "-y", "-i", str(src), "-vf", "scale='min(2048,iw)':-2",
                        "-q:v", "2", str(dest)], capture_output=True, text=True)
    if r.returncode != 0 or not dest.exists():
        raise RuntimeError(f"Không đổi được {src.name} sang JPG: {r.stderr[-300:]}")
    return dest


ATTACH_ITEM = re.compile(r'- img "([^"]+)"\s*\n\s*- button "Gỡ file đính kèm"')


def attached_names(page) -> list[str]:
    """Tên các file đang nằm trong khay đính kèm (trước khi gửi)."""
    try:
        return ATTACH_ITEM.findall(page.locator("body").aria_snapshot())
    except Exception:
        return []


def wait_attached(page, files: list[Path], timeout_s: int = 180) -> list[str]:
    """Chờ tới khi khay có đủ file. Trả về tên các file còn thiếu ([] là đủ)."""
    want = [f.name for f in files]
    deadline = time.time() + timeout_s
    missing = want
    while time.time() < deadline:
        have = attached_names(page)
        missing = [n for n in want if n not in have]
        if not missing:
            return []
        dismiss_popups(page, rounds=1)   # 20/12: cửa sổ quảng cáo bật lên giữa chừng che khay → tưởng thiếu file
        time.sleep(3)
    return missing


def md5(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


SEEN_FILE = ROOT / "cache" / "muse_da_tai.txt"   # md5 mọi ảnh/video Muse đã tải (còn khi xoá clips/)


def remember_hash(data: bytes) -> None:
    SEEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(SEEN_FILE, "a", encoding="utf-8") as f:
        f.write(md5(data) + "\n")


def seen_hashes() -> set[str]:
    return set(SEEN_FILE.read_text(encoding="utf-8").split()) if SEEN_FILE.exists() else set()


def known_hashes(exclude: Path) -> set[str]:
    """Mã nội dung của mọi clip đã tải trước đây, để không tải trùng."""
    return seen_hashes() | {md5(p.read_bytes()) for p in (ROOT / "clips").rglob("*.mp4") if exclude not in p.parents}


def dismiss_popups(page, rounds: int = 3) -> int:
    """Đóng các cửa sổ nổi (quảng cáo, giới thiệu tính năng) che trang chat. CHỈ bấm nút 'Đóng'/Escape,
    không bấm 'Kết nối' hay đồng ý gì. Trả về số cửa sổ đã đóng."""
    closed = 0
    for _ in range(rounds):
        try:
            dlg = page.get_by_role("dialog")
            if dlg.count() == 0:
                break
            btn = dlg.first.get_by_role("button", name="Đóng")
            if btn.count():
                btn.first.click(timeout=3000)
            else:
                page.keyboard.press("Escape")
            page.wait_for_timeout(1200)
            closed += 1
        except Exception:
            page.keyboard.press("Escape")
            page.wait_for_timeout(800)
    if closed:
        print(f"  Đã đóng {closed} cửa sổ nổi của Muse.")
    return closed


def quota_exhausted(page) -> bool:
    """Tài khoản Muse hết lượt (dưới avatar hiện 'Đã hết mức sử dụng')."""
    try:
        return page.get_by_text("hết mức sử dụng", exact=False).count() > 0
    except Exception:
        return False


def is_busy(page) -> bool:
    """Muse đang làm việc: trạng thái không còn 'Đã kết nối' (vd 'Creating clips'). Hết lượt thì không coi là bận."""
    try:
        return page.get_by_text("Đã kết nối", exact=True).count() == 0 and not quota_exhausted(page)
    except Exception:
        return False


NO_ASK = "Không cần hỏi lại hay chờ xác nhận: hãy tạo video ngay theo đúng yêu cầu trên."
AUTO_ANSWER = ("Đồng ý. Bạn cứ làm đúng như yêu cầu ở trên, nếu có nhiều phương án thì chọn phương án hợp lý nhất, "
               "và tạo video ngay, không cần hỏi thêm.")
RETRY_ANSWER = "Bạn thử lại nhé."
# Muse từ chối hoặc báo vi phạm: KHÔNG tự trả lời ép làm tiếp, để người dùng xem và quyết định
# Chỉ coi là TỪ CHỐI khi Muse nói rõ về chính sách/vi phạm (không ép Muse làm tiếp). "Không thể tạo lúc này"
# chung chung là lỗi tạm thời → chờ rồi thử lại, không phải từ chối.
REFUSAL = ("không được phép", "chính sách", "vi phạm", "nguyên tắc cộng đồng", "tiêu chuẩn cộng đồng", "không phù hợp",
           "từ chối", "policy", "guideline", "not allowed", "blocked", "an toàn của trẻ")
OVERLOAD = ("quá tải", "thử lại sau", "đã xảy ra lỗi", "có lỗi", "báo lỗi", "gặp lỗi", "bị lỗi", "không tạo được",
            "không tạo lại", "thử tạo lại", "sau một lúc", "tạm thời", "lúc này", "overload", "try again",
            "something went wrong", "502", "503")


# Tài khoản cũ: nút 'Mở video có hoạt ảnh <tên>.mp4'. Tài khoản mới (01/12): img "media-generation-<...>.mp4"
VIDEO_NAME = re.compile(r'Mở video[^"\n]*?([\w.\-]+\.mp4)|img "(media-generation-[\w.\-]+\.mp4)"')


def video_names(page) -> set[str]:
    """Tên các video Muse đã tạo đang hiện trong chat (nút 'Mở video có hoạt ảnh <tên>.mp4').
    Dùng tên chứ không đếm số lượng, vì chat chỉ giữ các tin gần nhất (tin cũ bị gỡ khi có tin mới)."""
    names: set[str] = set()
    try:
        names |= {a or b for a, b in VIDEO_NAME.findall(page.locator("[role=log]").aria_snapshot())}
        for v in page.locator(VID).all():
            s = v.get_attribute("src")
            if s:
                names.add(s.split("?")[0][-80:])
    except Exception:
        pass
    return names


def last_reply(page, n: int = 700) -> str:
    """Phần cuối đoạn chat (thường là câu trả lời mới nhất của Muse)."""
    try:
        text = page.locator("[role=log]").inner_text()
    except Exception:
        return ""
    return " ".join(text.split())[-n:]


def reply_after(page, sent: str, n: int = 1500) -> str:
    """Chỉ phần Muse trả lời SAU tin nhắn mình gửi gần nhất (để prompt của mình, vốn có chữ 'sửa', 'làm lại',
    không bị hiểu nhầm là Muse báo lỗi)."""
    try:
        text = " ".join(page.locator("[role=log]").inner_text().split())
    except Exception:
        return ""
    tail = " ".join((sent or "").split())[-60:]
    i = text.rfind(tail) if tail else -1
    return text[i + len(tail):].strip()[-n:] if i >= 0 else text[-n:]


# Muse tự nhận sản phẩm còn lỗi và hỏi có muốn làm lại không → tool tự yêu cầu sửa hết (người dùng chốt 30/11)
FIX_KEYS = ("còn lệch", "chưa đúng", "chưa chuẩn", "còn lỗi", "chưa khớp", "chưa giống", "chỗ chưa", "bị cắt",
            "bị méo", "bị lệch", "bị lỗi", "nói thật", "muốn mình làm lại", "làm lại một bản", "làm lại bản",
            "sửa chỗ", "sửa lại", "chưa hoàn hảo", "chưa được như")
FIX_ROUNDS = 2


FIX_STRONG = ("nói thật", "còn lệch", "chưa đúng hẳn", "muốn mình làm lại", "làm lại một bản", "chỗ nhỏ còn")
FIX_DONE = ("không còn lỗi", "không còn chỗ", "đã sửa hết", "đã sửa xong", "không cần làm lại", "đạt các điểm")


def needs_fix(reply: str) -> bool:
    t = (reply or "").lower()
    if any(k in t for k in REFUSAL):      # từ chối/chính sách: không ép
        return False
    strong = any(k in t for k in FIX_STRONG)
    if any(k in t for k in FIX_DONE) and not strong:   # "không còn lỗi nào" ≠ "còn lỗi"
        return False
    return strong or any(k in t for k in FIX_KEYS)


def fix_answer(what: str) -> str:
    return (f"Có. Hãy sửa hết tất cả các lỗi bạn vừa nêu và mọi lỗi khác bạn thấy, giữ nguyên mọi thứ đã đúng "
            f"(khuôn mặt, kiểu tóc, sản phẩm, bối cảnh, ánh sáng, góc máy). Tạo lại ngay 1 {what} hoàn chỉnh "
            f"đã sửa xong, không cần hỏi lại.")


# Muse báo đã làm xong (lỗi 03/12: mạng chậm, ô video hiện "Không tìm thấy video" → tool tưởng Muse hỏi lại,
# nhắn "Đồng ý" → Muse tạo thêm video, tốn lượt). Gặp câu này thì CHỈ thử tải lại, không nhắn gì.
DONE = ("đã tạo xong", "đã xong", "đã hoàn thành", "đã chỉnh xong", "đã sẵn sàng", "video của bạn đây",
        "is ready", "here is your", "here's your", "created")


REGION = ("quốc gia hoặc khu vực", "quốc gia/khu vực", "không khả dụng ở quốc gia", "không khả dụng tại quốc gia",
          "not available in your country", "not available in your region")
REGION_MSG = ("MUSE_CAN_NGUOI_DUNG: het_luot | Muse chặn tạo video theo quốc gia/khu vực của tài khoản "
              "(không phải hết mức sử dụng, nhưng làm tiếp cũng không được): dừng cả loạt.")


# 08/12: Muse báo hết lượt bằng CHỮ trong chat (không hiện "hết mức sử dụng" dưới avatar) → tool tưởng quá tải,
# nhắn "thử lại" mãi. Gặp câu này thì dừng cả loạt.
DAILY = ("hết lượt tạo video", "hết lượt tạo", "giới hạn lượt tạo", "lượt tạo video theo ngày",
         # 19/12: giới hạn TUẦN (7 ngày) của tài khoản 5
         "giới hạn video 7 ngày", "giới hạn video trong 7 ngày", "giới hạn tạo video hàng tuần", "giới hạn tạo video trong 7 ngày",
         "giới hạn tuần", "weekly limit",
         "hết hạn mức", "qua ngày mới", "daily limit", "reached your limit", "out of video generations")
QUOTA_MSG = "MUSE_CAN_NGUOI_DUNG: het_luot | Tài khoản Muse đã hết lượt tạo video (giới hạn ngày hoặc 7 ngày)."


def stop_msg(kind: str) -> str | None:
    return {"khu_vuc": REGION_MSG, "het_luot": QUOTA_MSG}.get(kind)


def classify_reply(text: str) -> str:
    """05/12: Muse báo 'tính năng tạo video không khả dụng ở quốc gia/khu vực' → khu_vuc (dừng cả loạt).
    08/12: Muse báo hết lượt trong ngày → het_luot (dừng cả loạt)."""
    t = text.lower()
    if any(k in t for k in DAILY):
        return "het_luot"
    if any(k in t for k in REGION):
        return "khu_vuc"
    if any(k in t for k in REFUSAL):
        return "tu_choi"
    if any(k in t for k in OVERLOAD):
        return "qua_tai"
    if any(k in t for k in DONE) and "?" not in t:
        return "da_xong"
    return "hoi"


def collect_video_srcs(page) -> list[str]:
    """Lấy link mọi video trong khung chat, cuộn lên/xuống để trang tải hết video cũ."""
    srcs: list[str] = []

    def grab():
        for v in page.locator(VID).all():
            s = v.get_attribute("src")
            if not s and v.locator("source").count():
                s = v.locator("source").first.get_attribute("src")
            if s and s not in srcs:
                srcs.append(s)

    log = page.locator("[role=log]")
    grab()
    for direction in (-1, 1):
        for _ in range(40):
            log.evaluate(f"""el => {{ let s = el; while (s && s.scrollHeight <= s.clientHeight) s = s.parentElement;
                                       if (s) s.scrollBy(0, {direction} * 600); }}""")
            page.wait_for_timeout(400)
            grab()
    return srcs


def download_new(page, out: Path, max_new: int = 6) -> int:
    """Tải video mới bằng nút 'Tải xuống' trong menu 'Lựa chọn khác' của từng khối media.
    Đi từ tin mới nhất lên, bỏ video đã tải trước đây (so theo nội dung)."""
    seen = known_hashes(out)
    found: list[bytes] = []
    shares = page.get_by_role("button", name="Chia sẻ")  # chỉ khối media mới có nút Chia sẻ
    dup_streak = 0
    for i in reversed(range(shares.count())):
        btn = shares.nth(i)
        data = None
        for attempt in range(3):
            try:
                btn.scroll_into_view_if_needed()
                # Ô video chỉ tải hình khi nằm trong màn hình: chờ một lúc trước khi bấm tải
                page.wait_for_timeout(3000 + attempt * 5000)
                btn.hover()
                more = btn.locator("xpath=following::button[@aria-label='Lựa chọn khác'][1]")
                more.first.click()
                item = page.get_by_role("menuitem", name="Tải xuống")
                item.wait_for(timeout=4000)
                # Menu liên tục vẽ lại nên click thường bị "not stable": bắn sự kiện click thẳng
                with page.expect_download(timeout=25000) as dl:
                    item.dispatch_event("click")
                data = Path(dl.value.path()).read_bytes()
                break
            except Exception as e:
                page.keyboard.press("Escape")
                msg = str(e).splitlines()[0][:100]
                if "menuitem" in msg or "Lựa chọn khác" in msg:
                    break  # khối này không có nút Tải xuống, không thử lại
                print(f"  - khối {i}, lần {attempt + 1}: chưa tải được ({msg})")
        if data is None:
            continue
        h = md5(data)
        if h in seen:
            dup_streak += 1
            if dup_streak >= 2:  # đã chạm tới các video cũ, dừng
                break
            continue
        dup_streak = 0
        seen.add(h)
        found.append(data)
        human_pause(0.8, 1.6)
        if len(found) >= max_new:
            break
    # Đảo lại để clip_01 là clip đầu tiên Muse tạo
    for n, data in enumerate(reversed(found), 1):
        (out / f"clip_{n:02d}.mp4").write_bytes(data)
        remember_hash(data)
        print(f"  Đã lưu clip_{n:02d}.mp4")
    if found:
        print(f"  ({len(found)} video mới)")
        return len(found)
    print("  Nút Tải xuống không cho video mới, thử đọc thẻ <video>...")
    return download_new_by_src(page, out, seen)


def download_new_by_src(page, out: Path, seen: set[str]) -> int:
    """Cách dự phòng: đọc link trong thẻ <video> của khung chat."""
    srcs = collect_video_srcs(page)
    saved = 0
    for src in srcs:
        try:
            if src.startswith("blob:"):
                data = bytes(page.evaluate(
                    """async (u) => { const b = await (await fetch(u)).blob();
                       return Array.from(new Uint8Array(await b.arrayBuffer())); }""", src))
            else:
                data = page.request.get(src).body()
        except Exception as e:
            print(f"  ! Không tải được 1 video: {e}")
            continue
        h = md5(data)
        if h in seen:
            continue
        seen.add(h)
        saved += 1
        dest = out / f"clip_{saved:02d}.mp4"
        dest.write_bytes(data)
        remember_hash(data)
        print("  Đã lưu", dest.name)
        human_pause(0.8, 1.6)
    print(f"  ({len(srcs)} video trong chat, {saved} video mới)")
    return saved


def wait_until_done(page, out: Path, timeout_min: int, known: set[str] | None = None) -> bool:
    """Chờ Muse làm xong: hết bận liên tục 60s, hoặc không hề bận sau 3 phút.
    Trả về True nếu trong lúc chờ có thêm khối video mới (so với `known`, các video đã có trước khi gửi)."""
    start = time.time()
    deadline = start + timeout_min * 60
    seen0 = set(known or ()) | video_names(page)
    new: set[str] = set()
    was_busy, idle_since, last_shot = False, None, 0.0
    while time.time() < deadline:
        time.sleep(10)
        busy = is_busy(page)
        fresh = video_names(page) - seen0 - new
        if fresh:
            print(f"  Thấy video mới: {', '.join(sorted(fresh))}")
            new |= fresh
        if busy:
            if not was_busy:
                print("  Muse đang tạo...")
            was_busy, idle_since = True, None
        else:
            idle_since = idle_since or time.time()
            if was_busy and time.time() - idle_since > 60:
                print("  Muse đã xong.")
                break
            if not was_busy and time.time() - start > 180:
                print("  Muse không bắt đầu tạo video sau 3 phút.")
                break
        if time.time() - last_shot > 60:
            snapshot(page, out, "3_dang_cho")
            last_shot = time.time()
    else:
        print(f"  Hết {timeout_min} phút chờ.")
    return bool(new)


SEND_FAIL = "Không xác nhận là đã gửi"
SEND_FAIL_MSG = ("MUSE_CAN_NGUOI_DUNG: gui_that_bai | Muse báo 'Không xác nhận là đã gửi' (tin nhắn chưa tới Muse, "
                 "thường do mạng hoặc phiên Muse lỗi). Tool không nhắn lại; chạy lại sau.")


def send_fail_count(page) -> int:
    try:
        return page.get_by_text(SEND_FAIL).count()
    except Exception:
        return 0


def send_failed(page, before: int, wait_s: int = 90) -> bool:
    """22/12: có lúc tin nhắn không tới Muse, dưới tin hiện chữ đỏ 'Không xác nhận là đã gửi'. Tool cũ tưởng Muse
    đang trả lời/hỏi lại nên chờ mãi. Chờ tối đa wait_s giây: xuất hiện thêm dòng báo lỗi = gửi thất bại;
    Muse bắt đầu bận/trả lời thì thôi kiểm tra."""
    end = time.time() + wait_s
    while time.time() < end:
        if send_fail_count(page) > before:
            return True
        time.sleep(5)
    return False


def unsent(after: str) -> bool:
    """25/12: dòng 'Không xác nhận là đã gửi' có khi hiện MUỘN hơn 90s → tool tưởng Muse hỏi lại, nhắn "Đồng ý",
    Muse hiểu là làm tiếp sản phẩm TRƯỚC → video sai sản phẩm. `after` = phần chat nằm sau tin vừa gửi:
    mở đầu bằng dòng báo lỗi nghĩa là chính tin đó chưa tới Muse."""
    return " ".join((after or "").split()).lower().startswith(SEND_FAIL.lower())


def send_message(page, text: str) -> None:
    dismiss_popups(page)
    box = page.get_by_role("textbox", name="Nhắn tin")
    box.click()
    human_pause(0.5, 1.2)
    box.fill(text)
    human_pause(1, 2)
    box.press("Enter")


def videos_after(snapshot_text: str, sent: str) -> list[str]:
    """Tên các video Muse tạo nằm SAU tin nhắn mình gửi gần nhất. Video của các lần trước luôn nằm phía trên,
    nên không bao giờ bị lấy nhầm (lỗi 01/12: tải nhầm video của sản phẩm trước)."""
    flat = " ".join(snapshot_text.split())
    tail = " ".join((sent or "").split())[-45:]
    i = flat.rfind(tail) if tail else -1
    if i < 0:
        return []
    return [a or b for a, b in VIDEO_NAME.findall(flat[i + len(tail):])]


BLOB_JS = """async v => { const r = await fetch(v.currentSrc || v.src); const u = new Uint8Array(await r.arrayBuffer());
  let s = ''; for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000));
  return btoa(s); }"""


def _video_from_blob(el) -> bytes | None:
    """18/12 (tài khoản 5): menu 'Lựa chọn khác' của video không còn mục 'Tải xuống' (chỉ có Trả lời, Lưu).
    Video đã nằm sẵn trong trình duyệt dưới dạng blob:, nên đọc thẳng từ thẻ <video> bên trong khối (không tải lại)."""
    import base64
    v = el.locator("video")
    if v.count() == 0:
        return None
    v = v.first
    if not (v.evaluate("v => v.duration") or 0) > 1:
        return None
    data = base64.b64decode(v.evaluate(BLOB_JS))
    return data if len(data) > 100_000 else None


def _video_from_viewer(page, el, wait_s: int = 180) -> bytes | None:
    """25/12: Muse không nạp sẵn video trong chat nữa (khối chỉ có ảnh bìa, data-hatch-video-ready="false"); bấm vào
    khối thì cửa sổ xem to mới tải video (~20 MB, thường 20-60 giây; có lúc kết nối bị treo, chờ 15 phút vẫn không về). Mở đúng khối đó, đọc blob rồi đóng lại."""
    import base64
    el.click(timeout=8000)
    try:
        v = page.locator("[role=dialog] video").first
        for _ in range(wait_s):
            page.wait_for_timeout(1000)
            if v.count() and (v.evaluate("v => v.duration") or 0) > 1:
                data = base64.b64decode(v.evaluate(BLOB_JS))
                return data if len(data) > 100_000 and data[4:8] == b"ftyp" else None
        return None
    finally:
        page.keyboard.press("Escape")
        page.wait_for_timeout(1000)


def download_named(page, out: Path, name: str, tries: int = 4) -> bool:   # 25/12: mỗi lần chờ tới 3 phút
    """Tải đúng khối video có tên `name` vào clip_01.mp4: đọc blob của thẻ <video> trong khối; không được thì
    menu 'Lựa chọn khác' → 'Tải xuống' ngay sau khối đó."""
    def is_old(data: bytes) -> bool:
        # 22/12: Muse gửi lại video của sản phẩm TRƯỚC ngay sau tin nhắn mới (cùng md5) → tool tải nhầm.
        if md5(data) in seen_hashes():
            print(f"  ⚠️ Video {name[:50]} TRÙNG video đã tải trước đây (Muse gửi lại video cũ) → không nhận.")
            return True
        return False

    for attempt in range(tries):
        try:
            if attempt:      # 25/12: kết nối của trang bị treo → chỉ tải lại trang mới tải tiếp được video
                page.reload(wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(10000)
                dismiss_popups(page)
            el = page.get_by_role("img", name=name, exact=True)
            if el.count() == 0:
                el = page.get_by_role("button", name=re.compile(re.escape(name)))
            el = el.last
            el.scroll_into_view_if_needed()
            page.wait_for_timeout(3000 + attempt * 4000)
            try:
                data = _video_from_blob(el)
            except Exception:
                data = None
            if not data:
                try:
                    data = _video_from_viewer(page, el)
                except Exception as e:
                    print(f"  - mở video to chưa đọc được: {str(e).splitlines()[0][:90]}")
            if data and is_old(data):
                return False
            if data:
                (out / "clip_01.mp4").write_bytes(data)
                remember_hash(data)
                print(f"  Đã lưu clip_01.mp4 (đọc từ trình duyệt, đúng video sau tin nhắn vừa gửi: {name[:70]})")
                return True
            el.hover()
            el.locator("xpath=following::button[@aria-label='Lựa chọn khác'][1]").first.click()
            item = page.get_by_role("menuitem", name="Tải xuống")
            item.wait_for(timeout=6000)
            with page.expect_download(timeout=300000) as dl:   # mạng chậm (03/12: 0,6 Mbps) → chờ tới 5 phút
                item.dispatch_event("click")
            data = Path(dl.value.path()).read_bytes()
            if is_old(data):
                return False
            (out / "clip_01.mp4").write_bytes(data)
            remember_hash(data)
            print(f"  Đã lưu clip_01.mp4 (đúng video sau tin nhắn vừa gửi: {name[:70]})")
            return True
        except Exception as e:
            page.keyboard.press("Escape")
            print(f"  - tải video {name[:40]}… lần {attempt + 1} chưa được: {str(e).splitlines()[0][:90]}")
    return False


def wait_and_answer(page, out: Path, timeout_min: int, auto_reply: int, known: set[str] | None = None,
                    sent: str = "") -> int:
    """Chờ Muse rồi tải video mới. Nếu không có video mới thật (Muse trả lời bằng chữ: hỏi lại, quá tải;
    hoặc chỉ gửi kèm lại video CŨ) thì tự trả lời, tối đa auto_reply lần. Trả về số video mới đã lưu.
    Có `sent` (tin nhắn vừa gửi) thì CHỈ lấy video nằm sau tin nhắn đó."""
    known = set(known or ())
    kind, reply = "", ""
    for i in range(auto_reply + 1):
        names = []
        if wait_until_done(page, out, timeout_min, known):
            snapshot(page, out, "4_ket_qua")
            if sent:
                page.wait_for_timeout(4000)
                try:
                    names = videos_after(page.locator("[role=log]").aria_snapshot(), sent)
                except Exception:
                    names = []
                if names and download_named(page, out, names[-1]):
                    return 1
                print("  Chưa thấy video nằm sau tin nhắn vừa gửi (hoặc chưa tải được).")
            else:
                saved = download_new(page, out)
                if saved:
                    return saved
                print("  Video thấy trong chat là video CŨ (Muse gửi kèm lại), chưa có video mới.")
        if quota_exhausted(page):
            print("MUSE_CAN_NGUOI_DUNG: het_luot | Tài khoản Muse đã hết mức sử dụng.")
            return 0
        known |= video_names(page)
        reply = last_reply(page)
        kind = classify_reply((reply_after(page, sent) if sent else "") or reply[-300:])
        (out / f"muse_tra_loi_{i + 1}.txt").write_text(reply, encoding="utf-8")
        if sent and unsent(reply_after(page, sent)):
            print(SEND_FAIL_MSG)
            return 0
        snapshot(page, out, f"muse_tra_loi_{i + 1}")
        if names and kind not in ("het_luot", "khu_vuc", "tu_choi"):
            # 22/12: video ĐÃ có sau tin nhắn, chỉ tải hụt → tool cũ nhắn "Đồng ý" làm Muse tạo thêm video (tốn lượt)
            kind = "da_xong"
        print(f"  Muse trả lời bằng chữ, không có video ({kind}): ...{reply[-200:]}")
        if stop_msg(kind):
            print(stop_msg(kind))
            return 0
        if kind == "da_xong":
            # Video đã có phía Muse, chỉ là trang chưa tải xong (mạng chậm). Chờ rồi tải lại, KHÔNG nhắn gì.
            for k in range(3):
                print(f"  Muse báo đã xong nhưng chưa tải được video, chờ {60 * (k + 1)}s rồi tải lại...")
                page.wait_for_timeout(60000 * (k + 1))
                try:
                    names = videos_after(page.locator("[role=log]").aria_snapshot(), sent) if sent else []
                except Exception:
                    names = []
                if names and download_named(page, out, names[-1]):
                    return 1
                if not sent and download_new(page, out):
                    return 1
            print("MUSE_CAN_NGUOI_DUNG: tai_that_bai | Muse đã tạo xong video nhưng không tải về được "
                  "(thường do mạng chậm). Không nhắn lại để khỏi tốn lượt.")
            return 0
        if kind == "tu_choi" or i == auto_reply:
            break
        answer = RETRY_ANSWER if kind == "qua_tai" else AUTO_ANSWER
        if kind == "qua_tai":   # quá tải: chờ lâu dần (2, 4, 6... phút) rồi mới nhắn thử lại
            print(f"  Muse quá tải, chờ {2 * (i + 1)} phút rồi thử lại...")
            time.sleep(120 * (i + 1))
        else:
            human_pause(2, 4)
        print(f"  Tự trả lời Muse (lần {i + 1}/{auto_reply}): {answer}")
        send_message(page, answer)
        if sent:
            sent = answer                       # video mới phải nằm sau tin nhắn trả lời này
    print("MUSE_CAN_NGUOI_DUNG:", kind, "|", reply.replace("\n", " "))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Tạo video trên Muse")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--download-only", action="store_true", help="Chỉ tải video mới có trong chat")
    mode.add_argument("--wait-only", action="store_true", help="Chờ Muse làm xong rồi tải video mới")
    mode.add_argument("--message", help="Chỉ nhắn tin này trong đoạn chat hiện tại, không đính kèm ảnh")
    ap.add_argument("--model", help="Thư mục ảnh model (các góc)")
    ap.add_argument("--background", help="Thư mục ảnh nền (không bắt buộc)")
    ap.add_argument("--product", nargs="+", default=[], help="Ảnh sản phẩm")
    ap.add_argument("--pose", help="Thư mục khung hình tư thế (tạo bằng pose_ref.py)")
    ap.add_argument("--pose-glob", default="pose_*.jpg", help="Mẫu tên khung hình trong --pose")
    ap.add_argument("--ref-video", help="Gửi kèm video mẫu chuyển động (file mp4)")
    ap.add_argument("--skip", nargs="*", default=[],
                    help="Bỏ ảnh model có tên chứa các chữ này, vd: --skip 'sau lưng'")
    ap.add_argument("--prompt", nargs="+", default=[str(DRIVE / "templates" / "hinh_anh_chan_that.txt"),
                             str(DRIVE / "templates" / "hanh_dong_tiktok_cong_tu.txt")],
                    help="1 hoặc nhiều file prompt, ghép theo thứ tự (vd: prompt hình ảnh + prompt hành động)")
    ap.add_argument("--san-pham", default="áo")
    ap.add_argument("--mau", default="")
    ap.add_argument("--name", default="test")
    ap.add_argument("--timeout-min", type=int, default=25, help="Chờ Muse tối đa bao lâu")
    ap.add_argument("--auto-reply", type=int, default=4,
                    help="Muse hỏi lại / báo quá tải mà không tạo video thì tự trả lời tối đa bấy nhiêu lần")
    a = ap.parse_args()

    files: list[Path] = []
    bg_files: list[Path] = []
    prompt = None
    if a.message:
        prompt = a.message
    elif not (a.download_only or a.wait_only):
        if not a.model or not a.product:
            print("Cần --model và --product (hoặc --message / --wait-only / --download-only).")
            return 1
        # Thư viện model mới: ảnh nằm trong photos/, model.json ở thư mục model
        photo_dir = Path(a.model) / "photos" if (Path(a.model) / "photos").is_dir() else Path(a.model)
        files = sorted(p for p in photo_dir.iterdir() if p.suffix.lower() in IMG_EXT
                       and not any(s in p.stem for s in a.skip))
        if a.background:
            bg = Path(a.background)
            bg_files = [bg] if bg.is_file() else sorted(p for p in bg.iterdir() if p.suffix.lower() in IMG_EXT)
        files += [Path(p) for p in a.product]
        files += bg_files                     # ảnh nền đi ngay sau ảnh sản phẩm
        if a.pose:
            frames = sorted(Path(a.pose).glob(a.pose_glob))
            room = MAX_FILES - len(files) - (1 if a.ref_video else 0)
            if len(frames) > room:
                # Muse chỉ nhận tối đa 12 file/lần, thừa thì âm thầm bỏ (từng mất ảnh model và ảnh nền).
                # Bớt khung hình động tác, giữ rải đều từ đầu tới cuối.
                keep = sorted({round(i * (len(frames) - 1) / max(room - 1, 1)) for i in range(max(room, 0))})
                print(f"  Muse nhận tối đa {MAX_FILES} file: giữ {len(keep)}/{len(frames)} khung hình động tác.")
                frames = [frames[i] for i in keep] if room > 0 else []
            files += frames
        if a.ref_video:
            files.append(Path(a.ref_video))
        if len(files) > MAX_FILES:
            print(f"Quá {MAX_FILES} file ({len(files)}): Muse sẽ bỏ bớt file. Giảm số ảnh model hoặc ảnh sản phẩm.")
            return 1
        for f in files:
            if not f.exists():
                print("Không thấy file:", f)
                return 1
        prompt = "\n\n".join(load_prompt(Path(pf), san_pham=a.san_pham, mau=a.mau) for pf in a.prompt)
        # Quy tắc trẻ em (models/safety.py): model trẻ em thì loại câu vi phạm và báo
        mj = Path(a.model) / "model.json"
        if mj.exists():
            from models.profile import load_model
            from models.safety import clean_child_prompt
            mdl = load_model(Path(a.model))
            if mdl.is_child:
                prompt, removed = clean_child_prompt(prompt)
                for r in removed:
                    print("  ! Đã bỏ câu trái quy tắc trẻ em:", r[:100])
        if bg_files:
            names = ", ".join(f"ANH_BOI_CANH_{i + 1}.jpg" for i in range(len(bg_files)))
            prompt += (f"\n\nẢNH BỐI CẢNH (quan trọng): bối cảnh của video lấy DUY NHẤT từ file {names}. Quay video "
                       "trong ĐÚNG bối cảnh đó (mặt sàn/mặt đường, tường, đồ vật, hướng ánh sáng), thay cho phông nền "
                       "trong ảnh người mẫu và ảnh sản phẩm. Các khung hình tham chiếu (file tên doan...) và video "
                       "tham chiếu CHỈ dùng để học động tác: KHÔNG lấy tường, sàn, phòng hay ánh sáng từ chúng. "
                       "Ánh sáng theo đúng ảnh bối cảnh: ngoài trời thì là ánh sáng ban ngày tự nhiên ngoài trời. "
                       "Người mẫu đứng và đi trên đúng mặt sàn/mặt đường trong "
                       "ảnh, bóng đổ khớp hướng sáng. Không thêm người lạ, không thêm chữ.")
        prompt += "\n\n" + NO_ASK   # giảm việc Muse hỏi lại

    out = ROOT / "clips" / f"{datetime.now():%Y%m%d_%H%M%S}_{a.name}"
    out.mkdir(parents=True, exist_ok=True)
    if files and not a.message:
        # Ảnh nền đổi tên ANH_BOI_CANH_n.jpg để Muse nhận ra đúng file bối cảnh (Muse đọc được tên file).
        # Ảnh .webp đổi sang .jpg vì Muse không nhận .webp.
        send_dir = out / "da_gui"
        send_dir.mkdir(exist_ok=True)
        for i, bgf in enumerate(bg_files):
            files[files.index(bgf)] = to_jpg(bgf, send_dir / f"ANH_BOI_CANH_{i + 1}.jpg")
        for i, f in enumerate(files):
            if f.suffix.lower() in IMG_EXT and f.suffix.lower() not in (".jpg", ".jpeg"):
                # Muse (29/11) bỏ âm thầm ảnh .webp và .png: đổi hết sang .jpg, tên không dấu cách/ngoặc
                safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", f.stem).strip("_")
                files[i] = to_jpg(f, send_dir / f"{safe}.jpg")
    if prompt:
        (out / "prompt_da_gui.txt").write_text(prompt, encoding="utf-8")
    if files:
        (out / "anh_da_gui.txt").write_text("\n".join(map(str, files)), encoding="utf-8")
        print(f"Gửi {len(files)} ảnh.")
    print("Kết quả lưu ở", out)

    with sync_playwright() as p:
        ctx = open_context(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            page.goto("https://muse.ai/", wait_until="domcontentloaded", timeout=120000)
        except Exception as e:
            print("  Trang Muse tải chậm:", str(e).splitlines()[0][:80])
        page.wait_for_timeout(4000)
        dismiss_popups(page)
        box = page.get_by_role("textbox", name="Nhắn tin")
        try:
            box.wait_for(timeout=30000)
        except Exception:
            snapshot(page, out, "loi_khong_thay_o_chat")
            print("Không thấy ô chat: có thể chưa đăng nhập hoặc Muse bắt xác minh. Xem ảnh trong", out)
            ctx.close()
            return 1
        human_pause(3, 5)  # chờ đoạn chat cũ tải xong
        known = video_names(page)   # video đã có trước khi gửi: không tính là video mới

        if prompt:
            if files:
                file_input = page.locator("input[type=file]")
                if file_input.count() > 0:
                    file_input.first.set_input_files([str(f) for f in files])
                else:
                    with page.expect_file_chooser(timeout=15000) as fc:
                        page.get_by_role("button", name="Đính kèm file").click()
                    fc.value.set_files([str(f) for f in files])
                print("Đang tải ảnh lên...")
                human_pause(6, 9)
                missing = wait_attached(page, files)
                snapshot(page, out, "1_da_dinh_kem")
                if missing:
                    # Không gửi khi thiếu file: tránh phí 1 lượt Muse cho video sai (thiếu mặt model, sai nền)
                    print(f"Khay đính kèm thiếu {len(missing)}/{len(files)} file: {', '.join(missing)}")
                    print("MUSE_CAN_NGUOI_DUNG: loi_dinh_kem | Muse không nhận các file: " + ", ".join(missing))
                    ctx.close()
                    return 1
                print(f"  Đã đính kèm đủ {len(files)} file.")
            dismiss_popups(page)
            box.click()
            human_pause(0.5, 1.2)
            box.fill(prompt)
            human_pause(1.5, 3)
            snapshot(page, out, "2_truoc_khi_gui")
            fail_before = send_fail_count(page)
            box.press("Enter")
            print("Đã gửi. Chờ Muse (có thể vài phút)...")
            if send_failed(page, fail_before):
                snapshot(page, out, "loi_gui")
                print(SEND_FAIL_MSG, flush=True)
                ctx.close()
                return 1

        if a.download_only:
            snapshot(page, out, "4_ket_qua")
            saved = download_new(page, out)
        else:
            saved = wait_and_answer(page, out, a.timeout_min, a.auto_reply, known, prompt or "")
            sent = prompt or ""
            for r in range(1, (FIX_ROUNDS if saved and prompt else 0) + 1):
                page.wait_for_timeout(3000)
                reply = reply_after(page, sent)
                if not needs_fix(reply):
                    break
                (out / f"muse_bao_loi_{r}.txt").write_text(reply, encoding="utf-8")
                print(f"  Muse tự báo còn lỗi → tự yêu cầu sửa hết (lần {r}/{FIX_ROUNDS}): ...{reply[-220:]}")
                backup = out / f"clip_01_truoc_sua_{r}.mp4"
                (out / "clip_01.mp4").replace(backup)
                sent = fix_answer("video")
                known |= video_names(page)
                send_message(page, sent)
                if wait_and_answer(page, out, a.timeout_min, a.auto_reply, known, sent) == 0 or \
                        not (out / "clip_01.mp4").exists():
                    backup.replace(out / "clip_01.mp4")
                    print("  Không nhận được bản sửa, giữ bản trước.")
                    break
                print(f"  ✅ Đã nhận bản sửa lần {r}.")
        ctx.close()

    print(f"Xong: lưu {saved} video mới vào {out}")
    if saved == 0:
        print("Không có video mới. Xem ảnh 4_ket_qua.png.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

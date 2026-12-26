"""Muse theo cách "khung hình gốc cố định" (chạy bằng Python hệ thống, nơi có Playwright).

  python muse_frames.py image --out DIR --prompt FILE file1 [file2 ...]   # Muse tạo/sửa 1 ẢNH
  python muse_frames.py video --out DIR --prompt FILE file1 [file2 ...]   # Muse làm ảnh cử động thành VIDEO

Kết quả:
  image: DIR/anh_moi.jpg  (in dòng "ANH_MOI: <đường dẫn>")
  video: DIR/clip_01.mp4  (in dòng "Kết quả lưu ở <DIR>")
Không đủ file trong khay đính kèm thì KHÔNG gửi (không tốn lượt). Muse quá tải/hỏi lại thì tự trả lời;
Muse từ chối thì dừng, in "MUSE_CAN_NGUOI_DUNG: <loại> | <câu của Muse>".
"""

from __future__ import annotations

import argparse
import hashlib
import re
from collections import Counter
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

import muse_generate as mg
from muse_browser import open_context

ROOT = Path(__file__).resolve().parent
NO_ASK_IMAGE = "Không cần hỏi lại hay chờ xác nhận: hãy tạo ảnh ngay theo đúng yêu cầu trên."
IMG_JS = """() => Array.from(document.querySelectorAll('img')).map(i => ({src: i.currentSrc || i.src,
          w: i.naturalWidth, h: i.naturalHeight})).filter(i => i.w >= 700).sort((a, b) => b.w * b.h - a.w * a.h)"""


def md5(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def fetch(page, src: str) -> bytes:
    if src.startswith(("blob:", "data:")):
        return bytes(page.evaluate("""async (u) => { const b = await (await fetch(u)).blob();
            return Array.from(new Uint8Array(await b.arrayBuffer())); }""", src))
    return page.request.get(src).body()


IMG_BTN = re.compile(r'button "(Mở hình ảnh đã tạo[^"]*)"')
# Ảnh ĐANG HIỂN THỊ to nhất trên màn hình (trong trang xem ảnh), không phải ảnh lớn nhất trong cả trang:
# trang xem ảnh của Muse giữ cả các ảnh cũ, lấy "ảnh lớn nhất" từng ra nhầm ảnh cũ (01/12).
SHOWN_JS = """() => Array.from(document.querySelectorAll('img')).map(i => { const r = i.getBoundingClientRect();
    const vis = Math.max(0, Math.min(r.right, innerWidth) - Math.max(r.left, 0)) *
                Math.max(0, Math.min(r.bottom, innerHeight) - Math.max(r.top, 0));
    return {src: i.currentSrc || i.src, w: i.naturalWidth, h: i.naturalHeight, vis,
            alt: i.alt || '', dialog: !!i.closest('[role=dialog]')}; })
    .filter(i => i.w >= 700 && i.vis > 0).sort((a, b) => b.vis - a.vis)"""


def pick_shown(shown: list[dict], title: str) -> list[dict]:
    """26/12: bấm đúng ô ảnh giày nhưng trang xem còn hiện ảnh quần của sản phẩm TRƯỚC → lấy nhầm ảnh.
    Trang xem ghi tiêu đề ảnh ở `alt`: chỉ nhận ảnh có tiêu đề trùng với ô vừa bấm. Ảnh nào cũng không ghi
    tiêu đề (giao diện khác) thì mới dùng cách cũ là ảnh hiển thị to nhất."""
    title = " ".join(title.replace("Mở hình ảnh đã tạo", "", 1).split())
    same = [i for i in shown if " ".join((i.get("alt") or "").split()) == title]
    if title and same:
        return [i for i in same if i.get("dialog")] or same
    if any((i.get("alt") or "").strip() for i in shown):
        return []
    return shown


def sent_hashes(files: list[Path]) -> set[str]:
    """Ảnh mình vừa gửi đi (Muse có thể hiện lại chúng): không bao giờ coi là ảnh mới."""
    return {md5(f.read_bytes()) for f in files if f.exists()}


def image_buttons(page) -> list[str]:
    """Tên các ô ảnh Muse đã tạo đang có trong chat ('Mở hình ảnh đã tạo <tiêu đề>'), theo thứ tự."""
    try:
        return IMG_BTN.findall(page.locator("[role=log]").aria_snapshot())
    except Exception:
        return []


def new_image_button(before: list[str], after: list[str]) -> str | None:
    """Ô ảnh MỚI xuất hiện sau khi gửi (so theo số lần xuất hiện, vì Muse có thể đặt trùng tiêu đề)."""
    grown = Counter(after) - Counter(before)
    for name in reversed(after):
        if grown.get(name):
            return name
    return None


def buttons_after(snapshot: str, sent: str) -> list[str]:
    """Các ô ảnh nằm SAU tin nhắn mình gửi gần nhất trong chat. Ô ảnh của các lần trước luôn nằm phía trên
    nên không bao giờ bị lấy nhầm (lỗi 01/12: chat chỉ vẽ tin gần nhất, so 'trước/sau' không đủ)."""
    flat = " ".join(snapshot.split())
    tail = " ".join((sent or "").split())[-45:]
    i = flat.rfind(tail) if tail else -1
    return IMG_BTN.findall(flat[i + len(tail):]) if i >= 0 else []


def new_image_after(page, sent: str) -> str | None:
    try:
        names = buttons_after(page.locator("[role=log]").aria_snapshot(), sent)
    except Exception:
        return None
    return names[-1] if names else None


def reload_chat(page) -> None:
    """25/12: kết nối của trang Muse có lúc bị treo (ô ảnh 'Không tìm thấy hình ảnh', chờ mãi không về):
    chỉ tải lại trang mới tải tiếp được. Không nhắn gì nên không tốn lượt."""
    try:
        page.reload(wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(10000)
        mg.dismiss_popups(page)
    except Exception as e:
        print("  Tải lại trang Muse chưa được:", str(e).splitlines()[0][:80])


def download_new_image(page, out: Path, skip: set[str], sent: str, tries: int = 4) -> Path | None:
    """Thử vài lần (ô ảnh/ảnh có thể hiện chậm vài giây sau khi Muse báo xong)."""
    for t in range(tries):
        img = _download_new_image_once(page, out, skip, sent)
        if img:
            return img
        if t < tries - 1:
            page.wait_for_timeout(6000 + 4000 * t)
    return None


def _download_new_image_once(page, out: Path, skip: set[str], sent: str) -> Path | None:
    """Bấm đúng Ô ẢNH MỚI (nằm sau tin nhắn vừa gửi), rồi lấy ảnh đang hiển thị to nhất trong trang xem."""
    name = new_image_after(page, sent)
    if not name:
        return None
    btns = page.get_by_role("button", name=name, exact=True)
    if btns.count() == 0:
        return None
    btn = btns.nth(btns.count() - 1)
    try:
        btn.scroll_into_view_if_needed()
        # Ô ảnh mới có thể còn "đang tải" (disabled, aria-busy=true): chờ tới khi bấm được, tối đa ~60s
        for _ in range(20):
            if btn.is_enabled() and btn.get_attribute("aria-busy") != "true":
                break
            page.wait_for_timeout(3000)
        btn.click(timeout=15000)
    except Exception as e:
        print("  Ô ảnh mới chưa bấm được (còn đang tải?):", str(e).splitlines()[0][:100])
        return None
    found = None
    shown = []
    for _ in range(5):                 # chờ ảnh trong trang xem tải xong
        page.wait_for_timeout(3000)
        shown = pick_shown(page.evaluate(SHOWN_JS), name)
        if shown:
            break
    for i in shown[:2]:
        try:
            data = fetch(page, i["src"])
        except Exception as e:
            print("  ! Không tải được 1 ảnh:", str(e)[:100])
            continue
        if md5(data) in skip:
            continue
        found = out / "anh_moi.jpg"
        found.write_bytes(data)
        mg.remember_hash(data)
        print(f"  Đã lưu ảnh mới ({name[:70]}) {i['w']}x{i['h']} ({len(data) // 1024} KB)")
        break
    page.keyboard.press("Escape")
    return found


def wait_image(page, out: Path, files: list[Path], timeout_min: int, auto_reply: int, sent: str) -> Path | None:
    """Chờ Muse tạo ảnh và tải ô ảnh MỚI (nằm sau tin nhắn `sent` mình vừa gửi)."""
    skip = sent_hashes(files) | mg.seen_hashes()   # ảnh mình gửi + mọi ảnh Muse đã tạo trước đây (trùng file)
    kind, reply = "", ""
    for i in range(auto_reply + 1):
        mg.wait_until_done(page, out, timeout_min)
        page.wait_for_timeout(4000)
        mg.snapshot(page, out, f"ket_qua_{i + 1}")
        img = download_new_image(page, out, skip, sent)
        if img:
            return img
        if mg.quota_exhausted(page):
            print("MUSE_CAN_NGUOI_DUNG: het_luot | Tài khoản Muse đã hết mức sử dụng.")
            return None
        reply = mg.last_reply(page)
        kind = mg.classify_reply((mg.reply_after(page, sent) if sent else "") or reply[-300:])
        (out / f"muse_tra_loi_{i + 1}.txt").write_text(reply, encoding="utf-8")
        if sent and mg.unsent(mg.reply_after(page, sent)):
            print(mg.SEND_FAIL_MSG)
            return None
        print(f"  Muse chưa trả ảnh mới ({kind}): ...{reply[-200:]}")
        if mg.stop_msg(kind):
            print(mg.stop_msg(kind))
            return None
        if kind == "hoi" and new_image_after(page, sent):
            kind = "da_xong"          # 26/12: ô ảnh mới đã có, chỉ là chưa tải được: chờ rồi tải lại, KHÔNG nhắn
        if kind == "da_xong":
            # Muse báo đã xong nhưng ảnh chưa tải về được (mạng chậm, "Không tìm thấy hình ảnh"):
            # KHÔNG nhắn gì (nhắn là tốn lượt), chỉ chờ rồi tải lại
            for w in (10, 60, 120, 180):
                print(f"  Muse báo đã xong nhưng chưa tải được ảnh, chờ {w}s rồi tải lại...")
                page.wait_for_timeout(w * 1000)
                reload_chat(page)
                img = download_new_image(page, out, skip, sent, tries=2)
                if img:
                    return img
            print("MUSE_CAN_NGUOI_DUNG: tai_that_bai | Muse đã tạo ảnh nhưng không tải về được (mạng chậm?).")
            return None
        if kind == "tu_choi" or i == auto_reply:
            break
        if kind == "hoi" and "?" not in reply:
            # Muse không hỏi gì, chỉ gửi lại ảnh cũ: đừng nhắn tiếp, tránh tốn lượt
            print("  Muse không hỏi gì và không có ảnh mới: dừng chờ.")
            break
        if kind == "qua_tai":
            print(f"  Muse quá tải/lỗi, chờ {2 * (i + 1)} phút rồi thử lại...")
            time.sleep(120 * (i + 1))
            answer = mg.RETRY_ANSWER
        else:
            mg.human_pause(2, 4)
            answer = mg.AUTO_ANSWER.replace("tạo video", "tạo ảnh")
        print(f"  Tự trả lời Muse (lần {i + 1}/{auto_reply}): {answer}")
        mg.send_message(page, answer)
        sent = answer                          # ảnh mới phải nằm sau tin nhắn trả lời này
    print("MUSE_CAN_NGUOI_DUNG:", kind or "hoi", "|", reply.replace("\n", " "))
    return None


def fix_loop(page, out: Path, a, files: list[Path], sent: str, known: set[str]) -> int:
    """Muse tự nhận còn lỗi và hỏi có làm lại không → tự trả lời 'Có, sửa hết' và lấy bản đã sửa làm thành phẩm.
    Tối đa a.fix_rounds lần. Bản trước khi sửa giữ ở *_truoc_sua_N; sửa không thành thì dùng lại bản trước."""
    what = "ảnh" if a.mode == "image" else "video"
    result = out / ("anh_moi.jpg" if a.mode == "image" else "clip_01.mp4")
    for r in range(1, a.fix_rounds + 1):
        page.wait_for_timeout(3000)
        reply = mg.reply_after(page, sent)
        if not mg.needs_fix(reply):
            if r > 1:
                print("  Muse không báo thêm lỗi sau khi sửa.")
            return r - 1
        (out / f"muse_bao_loi_{r}.txt").write_text(reply, encoding="utf-8")
        print(f"  Muse tự báo còn lỗi → tự yêu cầu sửa hết (lần {r}/{a.fix_rounds}): ...{reply[-220:]}", flush=True)
        backup = result.with_name(f"{result.stem}_truoc_sua_{r}{result.suffix}")
        result.replace(backup)
        sent = mg.fix_answer(what)
        known |= mg.video_names(page)
        mg.send_message(page, sent)
        if a.mode == "image":
            got = wait_image(page, out, files, a.timeout_min, a.auto_reply, sent) is not None
        else:
            got = mg.wait_and_answer(page, out, a.timeout_min, a.auto_reply, known, sent) > 0
        if not got or not result.exists():
            backup.replace(result)
            print(f"  Không nhận được bản sửa, giữ bản trước.")
            return r - 1
        print(f"  ✅ Đã nhận bản sửa lần {r}.", flush=True)
    return a.fix_rounds


def main() -> int:
    ap = argparse.ArgumentParser(description="Muse: tạo ảnh / làm ảnh cử động")
    ap.add_argument("mode", choices=["image", "video"])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--prompt", required=True, help="File prompt (đã điền sẵn, đã lọc quy tắc trẻ em)")
    ap.add_argument("--timeout-min", type=int, default=35)
    ap.add_argument("--auto-reply", type=int, default=4)
    ap.add_argument("--fix-rounds", type=int, default=mg.FIX_ROUNDS,
                    help="Muse tự báo lỗi thì tự yêu cầu sửa tối đa bấy nhiêu lần (0 = tắt)")
    a = ap.parse_args()

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    send = out / "da_gui"
    send.mkdir(exist_ok=True)
    files = []
    for f in map(Path, a.files):
        if not f.exists():
            print("Không thấy file:", f)
            return 1
        if f.suffix.lower() in mg.IMG_EXT and f.suffix.lower() not in (".jpg", ".jpeg"):
            f = mg.to_jpg(f, send / f"{f.stem}.jpg")   # Muse bỏ âm thầm .webp/.png
        files.append(f)
    prompt = Path(a.prompt).read_text(encoding="utf-8").strip()
    prompt += "\n\n" + (NO_ASK_IMAGE if a.mode == "image" else mg.NO_ASK)
    (out / "prompt_da_gui.txt").write_text(prompt, encoding="utf-8")
    (out / "anh_da_gui.txt").write_text("\n".join(map(str, files)), encoding="utf-8")
    print("Kết quả lưu ở", out)
    print("Gửi:", ", ".join(f.name for f in files), flush=True)

    with sync_playwright() as p:
        ctx = open_context(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            page.goto("https://muse.ai/", wait_until="domcontentloaded", timeout=120000)
        except Exception as e:
            print("  Trang Muse tải chậm:", str(e).splitlines()[0][:80])
        page.wait_for_timeout(4000)
        mg.dismiss_popups(page)
        box = page.get_by_role("textbox", name="Nhắn tin")
        try:
            box.wait_for(timeout=60000)
        except Exception:
            mg.snapshot(page, out, "loi_khong_thay_o_chat")
            print("Không thấy ô chat: có thể chưa đăng nhập Muse.")
            ctx.close()
            return 1
        mg.human_pause(3, 5)
        known = mg.video_names(page)
        page.locator("input[type=file]").first.set_input_files([str(f) for f in files])
        print("Đang tải file lên...")
        mg.human_pause(6, 9)
        missing = mg.wait_attached(page, files)
        mg.snapshot(page, out, "1_da_dinh_kem")
        if missing:
            print(f"Khay đính kèm thiếu {len(missing)}/{len(files)} file: {', '.join(missing)}")
            print("MUSE_CAN_NGUOI_DUNG: loi_dinh_kem | Muse không nhận các file: " + ", ".join(missing))
            ctx.close()
            return 1
        mg.dismiss_popups(page)
        box.click()
        mg.human_pause(0.5, 1.2)
        box.fill(prompt)
        mg.human_pause(1.5, 3)
        fail_before = mg.send_fail_count(page)
        box.press("Enter")
        print("Đã gửi lúc", time.strftime("%H:%M:%S"), flush=True)
        if mg.send_failed(page, fail_before):
            mg.snapshot(page, out, "loi_gui")
            print(mg.SEND_FAIL_MSG, flush=True)
            ctx.close()
            return 1
        if a.mode == "image":
            ok = wait_image(page, out, files, a.timeout_min, a.auto_reply, prompt) is not None
        else:
            ok = mg.wait_and_answer(page, out, a.timeout_min, a.auto_reply, known, prompt) > 0
        if ok:
            fix_loop(page, out, a, files, prompt, known)
        if a.mode == "image" and (out / "anh_moi.jpg").exists():
            print("ANH_MOI:", out / "anh_moi.jpg")
        (out / "tra_loi_cuoi.txt").write_text(mg.last_reply(page, 1500), encoding="utf-8")
        ctx.close()
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())

"""Chạy lần lượt các món đang chờ (job có "cho_lam"); 30 phút không ra video nào thì khởi động lại server API local.

.venv\\Scripts\\python.exe chay_loat.py [mã sp]...        chỉ lưu Drive + soi_tay.jpg, CHƯA đăng app (như lam_tiep --kiem-tra)
.venv\\Scripts\\python.exe chay_loat.py --cho <PID>       đợi tiến trình <PID> xong rồi mới tiếp quản
Không đụng tới VPN. Hết lượt Muse hoặc 2 video liền tải hụt thì dừng hẳn, không khởi động lại để thử tiếp.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

from core.jobs import job_path, list_jobs, load_job, save_job

ROOT = Path(__file__).resolve().parent
SERVER = ROOT.parent / "local-video-api"   # nằm cạnh thư mục tool
LIMIT = 30 * 60        # giây không có video nào thì khởi động lại server
VIDEO_GRACE = 5 * 60   # vừa gửi bước video thì chờ thêm, khỏi mất lượt
MAX_RESTARTS = 3       # khởi động lại liên tiếp mà vẫn không ra video thì dừng
MAX_TRIES = 3          # mỗi món
UNSENT = 90            # trang Muse báo "Delivery not confirmed"/"Still sending" (Muse chưa nhận) quá chừng này giây thì gửi lại


def say(*a):
    print(time.strftime("%H:%M"), *a, flush=True)


MIN_DOWN, MIN_UP = 150_000, 50_000     # byte/giây; chậm hơn thì Muse hay không nhận tin và video tải hụt


def speed(*args: str) -> float:
    try:
        return float(subprocess.run(["curl", "-s", "-m", "10", "-o", os.devnull, *args], capture_output=True, text=True).stdout)
    except (OSError, ValueError):
        return 0.0


def net_ok() -> bool:
    down = speed("-w", "%{speed_download}", "https://speed.cloudflare.com/__down?bytes=1500000")
    if down < MIN_DOWN:
        return False
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "a.bin"
        f.write_bytes(os.urandom(300_000))
        return speed("-w", "%{speed_upload}", "--data-binary", f"@{f}", "https://speed.cloudflare.com/__up") >= MIN_UP


def wait_net(ok=net_ok, sleep=time.sleep) -> None:
    """31/12: mạng yếu thì đứng chờ, không gửi (khỏi mất lượt). Chỉ báo lúc bắt đầu chờ và lúc mạng ổn lại."""
    if ok():
        return
    say("mạng yếu, chờ mạng ổn mới gửi")
    good = 0
    while good < 2:
        sleep(30 if not good else 5)
        good = good + 1 if ok() else 0
    say("mạng ổn, làm tiếp")


def run(ids, one, restart, last_ok, clock=time.time, net=lambda: None):
    """one(mã, hạn chót) → "ok" | "loi" | "qua_gio" | "bo" | "hut" | "chua_gui" | "dung". Trả về (xong, chưa xong)."""
    queue, tries, done, skipped, restarts, lost, stuck = list(ids), {}, [], [], 0, 0, 0
    while queue:
        t = clock()
        net()
        last_ok += clock() - t       # thời gian chờ mạng không tính vào 30 phút
        if clock() - last_ok >= LIMIT or stuck >= 2:   # 2 lần liền không gửi được: chờ thêm cũng vô ích
            if restarts >= MAX_RESTARTS:
                say(f"đã khởi động lại {restarts} lần mà vẫn không ra video, DỪNG")
                break
            restarts += 1
            say(("2 lần liền không gửi được tới Muse" if stuck >= 2 else "30 phút không ra video")
                + f": khởi động lại server (lần {restarts})")
            stuck = 0
            if not restart():
                say("server không lên lại được, DỪNG")
                break
            last_ok = clock()
        c = queue.pop(0)
        tries[c] = tries.get(c, 0) + 1
        kq = one(c, last_ok + LIMIT)
        if kq == "ok":
            done.append(c)
            last_ok, restarts, lost, stuck = clock(), 0, 0, 0
        elif kq == "hut":            # video còn trong chat Muse: để lại lấy tay, không làm lại (tốn lượt)
            skipped.append(c)
            lost += 1
            if lost >= 2:
                say("2 video liền tải hụt, DỪNG để khỏi mất lượt")
                break
        elif kq == "chua_gui":       # Muse chưa nhận: gửi lại ngay, không tính là 1 lần thử
            tries[c] -= 1
            stuck += 1
            queue.insert(0, c)
        elif kq == "dung":
            queue.insert(0, c)
            break
        elif kq == "bo" or tries[c] >= MAX_TRIES:
            skipped.append(c)
        else:
            queue.append(c)      # để cuối hàng, thử lại sau
    return done, skipped + queue


def pending(ids):
    out = []
    for p in sorted(list_jobs(), key=lambda p: p.name):
        try:
            if load_job(p.name).get("cho_lam") and (not ids or p.name.split("_")[-1] in ids):
                out.append(p.name)
        except Exception:
            continue
    return out


UNSENT_PY = r"""
import asyncio, json, sys, urllib.request, websockets
JS = "(()=>{const t=document.body.innerText.normalize('NFC');return t.includes(" + sys.argv[1] + ")&&(t.includes('Delivery not confirmed')||t.includes('Still sending'))})()"
async def bad(t):
    try:
        async with websockets.connect(t['webSocketDebuggerUrl'], max_size=None) as c:
            await c.send(json.dumps({'id': 1, 'method': 'Runtime.evaluate', 'params': {'expression': JS, 'returnByValue': True}}))
            while True:
                m = json.loads(await asyncio.wait_for(c.recv(), 5))
                if m.get('id') == 1:
                    return t['id'] if m['result']['result'].get('value') is True else None
    except Exception:
        return None
async def main():
    ts = json.load(urllib.request.urlopen('http://127.0.0.1:19210/json', timeout=5))
    r = await asyncio.gather(*[bad(t) for t in ts if t['type'] == 'page' and '/thread/new' in t['url']])
    print(json.dumps([x for x in r if x]))
asyncio.run(main())
"""


def unsent_tabs(mark: str = "") -> set:
    """Các tab của server đang báo tin nhắn chưa tới Muse. Chỉ hỏi có/không, không đọc nội dung chat.
    mark: một đoạn mô tả sản phẩm, vì server hay dùng lại tab còn kẹt của món trước."""
    try:
        return set(json.loads(subprocess.run([str(SERVER / ".venv/Scripts/python.exe"), "-c", UNSENT_PY, json.dumps(mark)],
                                             capture_output=True, text=True, timeout=20).stdout))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return set()


def recover(name: str, mark: str) -> bool:
    """31/12: Muse đã làm xong video mà server không lấy được file: mở lại đúng chat đó để tải, không tốn lượt."""
    code, py = name.split("_")[-1], str(SERVER / ".venv/Scripts/python.exe")
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    say(code, "Muse đã làm xong nhưng server lấy hụt, tìm video trong chat")
    try:
        with tempfile.TemporaryDirectory() as d:
            found, url, mp4 = Path(d) / "chat.json", Path(d) / "url.txt", Path(d) / f"{code}.mp4"
            subprocess.run([py, "lay_lai_video/tim_chat.py", str(found), f"{code}={mark}"], cwd=ROOT, env=env,
                           capture_output=True, timeout=400)
            for u in reversed(json.loads(found.read_text()).get(code) or []):
                url.write_text(u)
                subprocess.run([py, "lay_lai_video/lay_video.py", str(url), str(mp4), "300", f"{found}.all"], cwd=ROOT, env=env,
                               capture_output=True, timeout=420)
                if mp4.exists():
                    out = subprocess.run([sys.executable, "lay_lai_video/gan_vao_job.py", code, str(mp4)], cwd=ROOT, env=env,
                                         capture_output=True, timeout=600).stdout.decode("utf-8", "replace")
                    return "SOI TAY" in out
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        say(code, "không lấy lại được:", str(e)[:150])
    return False


def one(name, deadline):
    code, t0 = name.split("_")[-1], time.time()
    text = ((load_job(name).get("tu_dong") or {}).get("san_pham") or "").strip()
    mark = unicodedata.normalize("NFC", text.split(",")[0][:60])
    with tempfile.TemporaryFile() as f:
        p = subprocess.Popen([sys.executable, "lam_tiep.py", "--kiem-tra", code], cwd=ROOT, stdout=f, stderr=f,
                             env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        late = unsent = False
        old, since, seen = unsent_tabs(mark), {}, time.time()   # old: tab kẹt từ yêu cầu trước, bỏ qua
        while p.poll() is None:
            time.sleep(3)
            if time.time() - seen >= 15:
                bad, seen = unsent_tabs(mark), time.time()
                old &= bad
                since = {t: since.get(t, seen) for t in bad - old}
                unsent = any(seen - x >= UNSENT for x in since.values())
            pics = [x.stat().st_mtime for x in (ROOT / "jobs" / name / "khung").glob("treo_*")]
            if unsent or time.time() > max(deadline, max(pics, default=0) + VIDEO_GRACE):
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
                p.wait()
                late = not unsent
        f.seek(0)
        out = f.read().decode("utf-8", "replace")
    (ROOT / "logs").mkdir(exist_ok=True)
    with open(ROOT / "logs" / "chay_loat.log", "a", encoding="utf-8") as log:
        log.write(out)
    mins = f"{(time.time() - t0) / 60:.1f} phút"
    if "SOI TAY" in out:
        say(code, "XONG", mins)
        return "ok"
    pic = re.findall(r"Đã treo sản phẩm: `(treo_[^`]+)`", out)
    if pic:                      # giữ ảnh treo, lần sau chỉ làm video
        job = load_job(name)
        if job.get("cho_lam"):
            job["anh_treo_san"] = pic[-1]
            save_job(job)
    if unsent:
        say(code, "Muse chưa nhận được yêu cầu, gửi lại", mins)
        return "chua_gui"
    err = " ".join(out[out.find("LOI "):][:300].split()) if "LOI " in out else "bị ngắt" if late else out[-200:]
    say(code, "QUÁ GIỜ" if late else "LỖI", mins, err)
    lost = "không tải về được" in out
    if (lost or (pic and "bằng chữ" in out)) and recover(name, mark):
        say(code, "XONG, đã lấy lại video từ chat (không tốn thêm lượt)")
        return "ok"
    if lost:
        return "hut"
    if re.search(r"country/region|quốc gia|khu vực", out):   # tài khoản bị chặn theo khu vực: không gửi lại
        return "dung"
    if "DUNG LOAT" in out:
        return "dung"
    if "từ chối" in out.lower() or "chính sách" in out.lower():
        return "bo"
    return "qua_gio" if late else "loi"


STOP_PS = r"""
Get-CimInstance Win32_Process -Filter "name='python.exe'" | Where-Object { $_.CommandLine -match '-m muse2api' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep 2
Get-CimInstance Win32_Process -Filter "name='chrome.exe'" | Where-Object { $_.CommandLine -match 'local-video-api[\\/]+data[\\/]+browser-profile' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
"""


def spawn_server() -> None:
    with open(ROOT / "logs" / f"server_{time.strftime('%m%d_%H%M')}.log", "ab") as log:
        subprocess.Popen([str(SERVER / ".venv/Scripts/python.exe"), "-m", "muse2api"], cwd=SERVER, stdout=log, stderr=log,
                         env={**os.environ, "MUSE2API_IMAGE_FULLRES_WAIT": "120", "PYTHONUTF8": "1"},
                         creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)


def restart_server() -> bool:
    """Chỉ tắt server muse2api và Chrome riêng của nó, rồi bật lại (chờ tải video 120 giây)."""
    if not (SERVER / ".venv/Scripts/python.exe").exists():
        return False
    subprocess.run(["powershell", "-NoProfile", "-Command", STOP_PS], capture_output=True)
    time.sleep(2)
    # qua một tiến trình trung gian thoát ngay, để dừng tool không kéo server tắt theo
    subprocess.run([sys.executable, str(Path(__file__).resolve()), "--bat-server"])
    for _ in range(30):
        time.sleep(3)
        r = subprocess.run(["curl", "-s", "-m", "3", "http://127.0.0.1:18610/readyz"], capture_output=True, text=True).stdout
        try:
            if json.loads(r).get("ready"):
                return True
        except ValueError:
            pass
    return False


def alive(pid):
    out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, errors="replace").stdout
    return str(pid) in out


def main():
    args, start = sys.argv[1:], time.time()
    if "--bat-server" in args:
        spawn_server()
        return 0
    if "--cho" in args:
        i = args.index("--cho")
        pid = int(args[i + 1])
        del args[i:i + 2]
        say("đợi tiến trình", pid)
        while alive(pid):
            time.sleep(5)
    names = pending([a for a in args if a.isdigit()])
    last = max([p.stat().st_mtime for p in (ROOT / "jobs").glob("*/soi_tay.jpg")] + [start])
    say(len(names), "món")
    done, left = run(names, one, restart_server, last, net=wait_net)
    say(f"HẾT: xong {len(done)}, chưa xong {len(left)}:", *[n.split("_")[-1] for n in left])
    return bool(left)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

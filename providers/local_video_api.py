"""Provider gọi API tạo video chạy trên máy này (muse2api, http://127.0.0.1:18610).

Đặc tả: D:/local-video-api/API_SPEC.txt. Gửi ảnh dạng JSON data URL (đúng thứ tự), hỏi trạng thái tới khi xong,
rồi tải file .mp4. API này vẫn dùng tài khoản muse.ai, nên mỗi lần tạo vẫn tốn lượt Muse.

Khác cách điều khiển trình duyệt (providers/muse.py):
- API chỉ nhận ẢNH, không nhận video mẫu: động tác làm theo phần chữ trong prompt.
- API không gửi tên file, nên prompt được thêm bảng "ảnh 1 = ANH_DAU.jpg..." vì các mẫu prompt gọi ảnh theo tên.
- Không có bước tự yêu cầu Muse sửa khi Muse tự báo còn lỗi.
"""

from __future__ import annotations

import base64
import http.client
import io
import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from core.config import ROOT, local_video_api, local_video_api_key
from core.errors import UserError, log
from core.muse_prompt import DAILY, MAX_FILES, NO_ASK, REFUSAL, REGION, background_note, load_prompt
from providers.base import ClipRequest, Provider

IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}
SKIP_PHOTOS = ("sau_lung", "phia_sau", "sau lưng")   # như luồng Muse: không gửi ảnh sau lưng
MAX_IMAGE_REFS = 4        # giới hạn của server khi tạo ẢNH (video thì không giới hạn)
SIZE, SECONDS = "9:16", 10
RETRY_429 = (5, 15, 30)   # chờ bao nhiêu giây trước mỗi lần gửi lại khi server báo 429
POLL_ERRORS = 6           # mất kết nối liên tiếp bấy nhiêu lần khi đang chờ thì mới báo lỗi
NET_ERRORS = (OSError, http.client.HTTPException)   # URLError và TimeoutError đều là OSError
VIDEO_PATH, IMAGE_PATH = "/v1/videos", "/v1/images/generations"

# Server ở ngay trên máy: không đi qua proxy của Windows.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class ApiError(UserError):
    """Server trả mã lỗi HTTP."""

    def __init__(self, status: int, code: str, message: str, retry_after: str = ""):
        super().__init__(explain(status, code, message))
        self.status, self.code, self.retry_after = status, code, retry_after


def explain(status: int, code: str, message: str) -> str:
    """Đổi lỗi của server thành câu dễ hiểu. Chạy hàng loạt dựa vào chữ 'hết lượt' (dừng cả loạt) và
    'từ chối' (bỏ qua, không thử lại), nên giữ đúng các chữ này."""
    said = f"\n\n> Server: {message[-500:]}" if message else ""
    low = message.lower()
    if code == "upstream_quota_exhausted" or any(k in low for k in DAILY):
        return "Tài khoản Muse trong API local **đã hết lượt**. Chờ Muse cấp lượt mới rồi chạy lại." + said
    if any(k in low for k in REGION):
        return ("Muse chặn tạo video theo quốc gia/khu vực của tài khoản; làm tiếp cũng không được "
                "(tool dừng như khi hết lượt)." + said)
    if code == "upstream_refused":
        if any(k in low for k in REFUSAL):
            return "Muse **từ chối**. Tool không ép làm tiếp; hãy sửa prompt hoặc ảnh rồi chạy lại." + said
        return "Muse chỉ trả lời bằng chữ, không tạo file nào. Chạy lại." + said
    if status == 401:
        return ("API local báo **sai API key** (401). Vào tab Cài đặt nhập lại API key, hoặc xem dòng "
                "MUSE2API_API_KEY trong file `.env` của server.")
    if status == 429:
        return "API local đang bận (429), đã thử lại vài lần mà chưa được. Chờ ít phút rồi chạy lại." + said
    if code == "upstream_download_failed":
        return ("Muse **đã tạo xong** video nhưng không tải về được (thường do mạng chậm). Video vẫn còn trong chat Muse; "
                "chạy lại sẽ tốn thêm lượt." + said)
    if code == "upstream_auth_failed":
        return "Phiên đăng nhập Muse của server **đã hết hạn**. Mở dashboard của API local và nhập lại cookie." + said
    if code == "no_account_available":
        return ("API local không còn tài khoản Muse nào dùng được lúc này. Mở dashboard của API local để kiểm tra "
                "tài khoản." + said)
    if code == "upstream_timeout":
        return "Muse làm quá lâu, API local đã ngừng chờ. Thử lại sau." + said
    if code == "interrupted":
        return "API local bị tắt hoặc khởi động lại giữa chừng. Chạy lại." + said
    return f"API local báo lỗi ({code or status or 'không rõ'})." + said


def _image_bytes(path: Path) -> bytes:
    """JPG giữ nguyên; .webp/.png đổi sang JPG tối đa 2048px, vì Muse bỏ âm thầm các file đó (xem muse_generate)."""
    if path.suffix.lower() in (".jpg", ".jpeg"):
        return path.read_bytes()
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGBA")
    im.thumbnail((2048, 2048))
    flat = Image.new("RGB", im.size, "white")
    flat.paste(im, mask=im.getchannel("A"))
    buf = io.BytesIO()
    flat.save(buf, "JPEG", quality=95)
    return buf.getvalue()


def _sent_name(path: Path) -> str:
    return re.sub(r"[^\w.-]+", "_", path.stem).strip("_") + ".jpg"


def _attach_note(names: list[str]) -> str:
    lines = [f"- Ảnh {i}: {n}" for i, n in enumerate(names, 1)]
    return "ẢNH ĐÍNH KÈM (đúng thứ tự gửi, tên dùng trong yêu cầu bên dưới):\n" + "\n".join(lines) + "\n\n"


NO_VIDEO = ("\n\nKhông có video mẫu đính kèm: nếu yêu cầu trên nhắc tới video mẫu/video tham chiếu thì làm theo phần "
            "mô tả động tác bằng chữ.")


class LocalVideoApiProvider(Provider):
    key = "local_video_api"
    label = "API video local (muse2api)"
    paid = True                 # vẫn tốn lượt của tài khoản Muse trong server
    does_try_on = False

    # ---- HTTP -----------------------------------------------------------------------

    def _open(self, path: str, body: dict | None = None, timeout: float = 60) -> dict:
        url = local_video_api()["URL"].rstrip("/") + path
        req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode("utf-8"),
                                     headers={"Authorization": f"Bearer {local_video_api_key()}",
                                              "Content-Type": "application/json"})
        try:
            with _OPENER.open(req, timeout=timeout) as r:
                data = json.loads(r.read())
        except urllib.error.HTTPError as e:
            with e:
                try:
                    err = json.loads(e.read())["error"]
                    code, message = str(err.get("code") or ""), str(err.get("message") or "")
                except (ValueError, KeyError, TypeError, AttributeError, *NET_ERRORS):
                    code = message = ""
                raise ApiError(e.code, code, message, e.headers.get("Retry-After") or "") from None
        except ValueError as e:
            raise UserError(f"`{url}` không trả về dữ liệu đúng dạng. Kiểm tra URL API local ở tab Cài đặt.") from e
        if not isinstance(data, dict):
            raise UserError(f"`{url}` không trả về dữ liệu đúng dạng. Kiểm tra URL API local ở tab Cài đặt.")
        return data

    @staticmethod
    def _offline() -> str:
        cfg = local_video_api()
        return (f"Không kết nối được API video local ở `{cfg['URL']}`. Server chưa bật: chạy "
                f"`{Path(cfg['SERVER_DIR']) / 'start_server.bat'}` (hoặc mở lại tool bằng `chay_tool.bat`), chờ vài giây rồi thử lại.")

    def _submit(self, path: str, body: dict) -> dict:
        """Gửi yêu cầu. Chỉ gửi lại khi 429 (server chưa nhận). Hết giờ chờ thì KHÔNG gửi lại, vì server có thể
        đã nhận và gửi lần nữa sẽ tốn thêm lượt."""
        for wait in (*RETRY_429, None):
            try:
                return self._open(path, body, timeout=180)
            except ApiError as e:
                if e.status != 429 or e.code == "upstream_quota_exhausted" or wait is None:
                    raise
                time.sleep(min(int(e.retry_after), 60) if e.retry_after.isdigit() else wait)
            except NET_ERRORS as e:
                reason = getattr(e, "reason", e)
                if isinstance(reason, ConnectionRefusedError):
                    raise UserError(self._offline()) from e
                raise UserError("Mất kết nối với API local lúc đang gửi ảnh. Server có thể đã nhận yêu cầu, nên tool "
                                "không tự gửi lại để khỏi tốn thêm lượt. Xem dashboard của API local trước khi chạy lại.") from e
        raise AssertionError("không tới đây")

    def _wait(self, path: str, task: dict) -> dict:
        cfg = local_video_api()
        end, errors, tid = time.monotonic() + cfg["TIMEOUT_GIAY"], 0, task.get("id")
        if not tid:
            raise UserError("API local không trả về mã công việc. Kiểm tra URL API local ở tab Cài đặt.")
        while task.get("status") in ("queued", "running"):
            if time.monotonic() >= end:
                raise UserError(f"Chờ API local quá {cfg['TIMEOUT_GIAY'] / 60:.0f} phút mà chưa xong (mã `{tid}`). Server có "
                                "thể vẫn đang làm: xem dashboard trước khi chạy lại để khỏi tốn thêm lượt.")
            time.sleep(cfg["POLL_GIAY"])
            try:
                task, errors = self._open(f"{path}/{tid}"), 0
            except (ApiError, *NET_ERRORS) as e:
                if isinstance(e, ApiError) and e.status != 429 and e.status < 500:
                    raise
                errors += 1
                if errors >= POLL_ERRORS:
                    raise UserError(f"Mất kết nối với API local khi đang chờ (mã `{tid}`). Kiểm tra cửa sổ server.") from e
        if task.get("status") == "succeeded":
            return task.get("result") or {}
        if task.get("status") == "cancelled":
            raise UserError(f"Công việc `{tid}` đã bị huỷ trên API local.")
        err = task.get("error") or {}
        raise UserError(explain(0, str(err.get("code") or ""), str(err.get("message") or "")))

    def _download(self, url: str, kind: str) -> bytes:
        """Tải file kết quả (không gửi API key). Đã tốn lượt rồi nên thử tải lại vài lần."""
        last: Exception | None = None
        for i in range(3):
            if i:
                time.sleep(3)
            try:
                with _OPENER.open(url, timeout=300) as r:
                    data = r.read()
                if data and (kind != "video" or data[4:8] == b"ftyp"):
                    return data
                last = ValueError("file rỗng hoặc không phải mp4")
            except (ValueError, *NET_ERRORS) as e:
                last = e
        raise UserError(f"API local đã tạo xong nhưng tool không tải được file: {url}\n\nMở link này bằng trình duyệt "
                        f"để tải tay ({last}).")

    def _run(self, kind: str, images: list[tuple[str, Path]], prompt: str, out: Path) -> Path:
        """images: (tên gọi trong prompt, file) theo đúng thứ tự gửi. Trả về file đã lưu trong `out`."""
        for _, p in images:
            if not p.exists():
                raise UserError(f"Không thấy ảnh `{p}`.")
        limit = MAX_FILES if kind == "video" else MAX_IMAGE_REFS
        if len(images) > limit:
            raise UserError(f"Có {len(images)} ảnh, API local chỉ nhận tối đa {limit} ảnh khi tạo "
                            f"{'video' if kind == 'video' else 'ảnh'}. Bớt ảnh rồi chạy lại.")
        if images:
            prompt = _attach_note([n for n, _ in images]) + prompt
        out.mkdir(parents=True, exist_ok=True)
        (out / "prompt_da_gui.txt").write_text(prompt, encoding="utf-8")
        refs = ["data:image/jpeg;base64," + base64.b64encode(_image_bytes(p)).decode("ascii") for _, p in images]
        body: dict = {"prompt": prompt, "size": SIZE}
        if kind == "video":
            path = VIDEO_PATH
            body.update(images=refs, duration=SECONDS)
        else:
            path = IMAGE_PATH
            body.update({"image": refs, "async": True})
        task = self._submit(path, body)
        log.info("local_video_api: %s %s, %d ảnh: %s", kind, task.get("id"), len(images), [n for n, _ in images])
        result = self._wait(path, task)
        if kind == "image":
            result = (result.get("data") or [{}])[0]
        if not result.get("url"):
            raise UserError(f"API local báo xong nhưng không có link file (mã `{task.get('id')}`).")
        if kind == "video" and str(result.get("mime") or "").startswith("image/"):
            # 28/12: mạng chậm, server chờ khung xem to có 8 giây rồi trả ảnh bìa .webp thay cho video
            raise UserError(f"Muse **đã tạo xong** video nhưng không tải về được: mạng chậm nên API local chỉ lấy được ảnh bìa "
                            f"(mã `{task.get('id')}`). Video vẫn còn trong chat Muse; chạy lại sẽ tốn thêm lượt.")
        data = self._download(result["url"], kind)
        dest = out / ("clip_01.mp4" if kind == "video" else "anh_moi.jpg")
        if kind == "image" and data[:3] != b"\xff\xd8\xff":   # server có thể trả PNG/WebP
            raw = out / "anh_goc_tai_ve"
            raw.write_bytes(data)
            data = _image_bytes(raw)
        dest.write_bytes(data)
        return dest

    # ---- giao diện chung với các provider khác -----------------------------------------

    def available(self) -> tuple[bool, str]:
        if not local_video_api_key():
            return False, ("Chưa có API key của API local. Nhập ở tab Cài đặt, hoặc điền MUSE2API_API_KEY trong file "
                           "`.env` của server.")
        try:
            self._open(f"{VIDEO_PATH}/kiem_tra", timeout=3)   # mã không có thật: 404 = server chạy và key đúng
        except ApiError as e:
            return (True, "") if e.status == 404 else (False, str(e))
        except UserError as e:
            return False, str(e)
        except (ValueError, *NET_ERRORS):
            return False, self._offline()
        return True, ""

    def estimate(self, step: str, n: int) -> str:
        return ("API video local: vẫn tốn **lượt của tài khoản Muse** trong server. Nền ngẫu nhiên: 1 lượt; ảnh gốc cố định "
                "hoặc treo sản phẩm: 2 lượt (1 ảnh + 1 video). Khoảng 2-15 phút. Không cần mở cửa sổ Chrome của tool, "
                "nhưng **không tắt cửa sổ server**. API chỉ nhận ảnh nên **không gửi được video mẫu**, và tool không "
                "tự yêu cầu Muse sửa lỗi như dịch vụ Muse.")

    def make_clips(self, req: ClipRequest, out_dir: Path) -> list[Path]:
        ok, msg = self.available()
        if not ok:
            raise UserError(msg)
        files = [p for p in (req.image_prompt_file, req.motion_prompt_file) if p]
        if not files:
            raise UserError("Chọn ít nhất 1 mẫu prompt (hình ảnh và/hoặc hành động).")
        images = self._clip_images(req)
        prompt = "\n\n".join(load_prompt(p, san_pham=req.san_pham, mau=req.mau) for p in files)
        if req.is_child:
            from models.safety import clean_child_prompt
            prompt, _ = clean_child_prompt(prompt)
        if req.background:
            prompt += background_note(1)
        prompt += NO_VIDEO + "\n\n" + NO_ASK
        stamp = f"{datetime.now():%Y%m%d_%H%M%S}"
        clip = self._run("video", images, prompt, ROOT / "clips" / f"{stamp}_{req.job_dir.name}")
        out_dir.mkdir(parents=True, exist_ok=True)
        dest = out_dir / f"local_api_{stamp}_clip_01.mp4"
        dest.write_bytes(clip.read_bytes())
        return [dest]

    @staticmethod
    def _clip_images(req: ClipRequest) -> list[tuple[str, Path]]:
        """Cùng ảnh và cùng thứ tự với muse_generate.py: ảnh model → sản phẩm → nền → khung hình động tác."""
        photos = req.model_dir / "photos" if (req.model_dir / "photos").is_dir() else req.model_dir
        images = [(_sent_name(p), p) for p in sorted(photos.iterdir())
                  if p.suffix.lower() in IMG_EXT and not any(s in p.stem for s in SKIP_PHOTOS)]
        images.append((_sent_name(req.product_image), req.product_image))
        if req.background:
            images.append(("ANH_BOI_CANH_1.jpg", req.background))
        frames, room = req.motion_ref_frames, MAX_FILES - len(images)
        if len(frames) > room:   # bớt khung hình động tác, giữ rải đều từ đầu tới cuối
            keep = sorted({round(i * (len(frames) - 1) / max(room - 1, 1)) for i in range(max(room, 0))})
            frames = [frames[i] for i in keep]
        return images + [(_sent_name(p), p) for p in frames]

    def frames(self, mode: str, files: list[Path], prompt_text: str, log_dir: Path) -> Path:
        """Cách "khung hình gốc" và "treo sản phẩm" (như MuseProvider.frames): 'image' tạo/sửa 1 ảnh, 'video' làm ảnh
        cử động. Ảnh đi qua /v1/images/generations của cùng server; video mẫu bị bỏ vì API chỉ nhận ảnh."""
        ok, msg = self.available()
        if not ok:
            raise UserError(msg)
        files = [Path(f) for f in files]
        images = [(_sent_name(f), f) for f in files if f.suffix.lower() in IMG_EXT]
        if mode == "video":
            prompt = prompt_text + (NO_VIDEO if len(images) < len(files) else "") + "\n\n" + NO_ASK
        else:
            prompt = prompt_text + "\n\n" + NO_ASK.replace("tạo video", "tạo ảnh")
        out = ROOT / "clips" / f"{datetime.now():%Y%m%d_%H%M%S}_{mode}_{log_dir.name[:60]}"
        return self._run(mode, images, prompt, out)

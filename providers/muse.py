"""Provider Muse (Meta, muse.ai) qua điều khiển trình duyệt (muse_generate.py).

Muse tự "mặc thử" và tạo video luôn từ ảnh model + ảnh áo + prompt, nên KHÔNG có bước try-on riêng.
Mỗi lần chạy dùng 1 lượt tạo video của tài khoản Muse (người dùng đã chấp nhận rủi ro tự động hóa).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from core.config import ROOT
from core.errors import UserError
from providers.base import ClipRequest, Provider

PROFILE = ROOT / ".muse_profile"


def _system_python() -> str:
    """Python hệ thống (nơi đã cài Playwright), không phải Python của .venv."""
    return getattr(sys, "_base_executable", None) or shutil.which("python") or "python"


class MuseProvider(Provider):
    key = "muse"
    label = "Muse (Meta, điều khiển trình duyệt)"
    paid = True                 # tốn lượt tạo video của tài khoản Muse
    does_try_on = False

    def available(self) -> tuple[bool, str]:
        if not PROFILE.exists():
            return False, "Chưa đăng nhập Muse. Chạy `python muse_browser.py login` một lần rồi đóng cửa sổ."
        r = subprocess.run([_system_python(), "-c", "import playwright"], capture_output=True)
        if r.returncode != 0:
            return False, "Python hệ thống chưa có Playwright (`pip install playwright`)."
        return True, ""

    def estimate(self, step: str, n: int) -> str:
        return ("Muse: **1 lượt tạo video** của tài khoản Muse (Muse tự mặc thử và tạo clip, tự ghép nếu prompt yêu cầu). "
                "Mất khoảng 5-30 phút (tới ~1 tiếng nếu Muse quá tải, tool tự thử lại). Muse hỏi lại thì tool tự trả lời; "
                "Muse tự báo còn lỗi thì tool tự yêu cầu sửa hết (tối đa 2 lần, mỗi lần thêm 1 lượt); "
                "chỉ dừng nếu Muse từ chối vì chính sách. Trong lúc đó **không bấm vào cửa sổ Chrome** của tool và **không tắt VS Code / máy**. "
                "Muse hay quá tải buổi tối.")

    def make_clips(self, req: ClipRequest, out_dir: Path) -> list[Path]:
        ok, msg = self.available()
        if not ok:
            raise UserError(msg)
        prompts = [str(p) for p in (req.image_prompt_file, req.motion_prompt_file) if p]
        if not prompts:
            raise UserError("Chọn ít nhất 1 mẫu prompt (hình ảnh và/hoặc hành động).")
        cmd = [_system_python(), str(ROOT / "muse_generate.py"), "--model", str(req.model_dir), "--skip", "sau_lung", "phia_sau", "sau lưng",
               "--product", str(req.product_image), "--prompt", *prompts,
               "--san-pham", req.san_pham, "--mau", req.mau, "--name", req.job_dir.name, "--timeout-min", "35"]
        if req.motion_ref_frames:
            d = req.motion_ref_frames[0].parent
            cmd += ["--pose", str(d), "--pose-glob", "doan*_1_*.jpg"]   # 1 khung mỗi đoạn để bớt số ảnh
        if req.background:
            cmd += ["--background", str(req.background)]
        if req.motion_ref_video:
            cmd += ["--ref-video", str(req.motion_ref_video)]
        return self._run(cmd, out_dir)

    def frames(self, mode: str, files: list[Path], prompt_text: str, log_dir: Path) -> Path:
        """Cách "khung hình gốc": mode 'image' (Muse tạo/sửa 1 ảnh) hoặc 'video' (Muse làm ảnh cử động).
        Trả về đường dẫn ảnh mới (anh_moi.jpg) hoặc video mới (clip_01.mp4) trong clips/<thời gian>_<...>/."""
        ok, msg = self.available()
        if not ok:
            raise UserError(msg)
        from datetime import datetime
        out = ROOT / "clips" / f"{datetime.now():%Y%m%d_%H%M%S}_{mode}_{log_dir.name[:60]}"
        out.mkdir(parents=True, exist_ok=True)
        pf = out / "prompt.txt"
        pf.write_text(prompt_text, encoding="utf-8")
        cmd = [_system_python(), str(ROOT / "muse_frames.py"), mode, "--out", str(out), "--prompt", str(pf),
               *[str(f) for f in files]]
        log = self._exec(cmd, log_dir)
        result = out / ("anh_moi.jpg" if mode == "image" else "clip_01.mp4")
        if result.exists():
            return result
        self._raise_from_log(log, "ảnh" if mode == "image" else "video")

    def _exec(self, cmd: list[str], log_dir: Path) -> str:
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=env, timeout=150 * 60)   # gồm cả các lần tự thử lại khi quá tải và tự sửa lỗi
        log = (r.stdout or "") + (r.stderr or "")
        log_dir.mkdir(parents=True, exist_ok=True)
        with open(log_dir / "muse_log.txt", "a", encoding="utf-8") as f:
            f.write(log + "\n" + "=" * 60 + "\n")
        return log

    @staticmethod
    def _raise_from_log(log: str, what: str = "video"):
        ask = re.search(r"MUSE_CAN_NGUOI_DUNG: (\w+) \| (.+)", log)
        if ask:
            kind, said = ask.group(1), ask.group(2).strip()[-500:]
            head = {"tu_choi": "Muse **từ chối hoặc báo vi phạm chính sách**. Tool không ép Muse làm tiếp; "
                               "hãy xem câu của Muse và sửa prompt/ảnh rồi chạy lại.",
                    "qua_tai": "Muse vẫn **quá tải** sau nhiều lần tool tự thử lại. Chạy lại sau ít phút.",
                    "het_luot": "Tài khoản Muse **đã hết mức sử dụng** (hết lượt). Chờ Muse cấp lượt mới (thường "
                                "sang ngày hôm sau) rồi chạy lại.",
                    "tai_that_bai": "Muse **đã tạo xong** nhưng tool không tải về được (thường do mạng chậm: "
                                    "ô video hiện 'Không tìm thấy video'). Tool không nhắn lại để khỏi tốn lượt. "
                                    "Chờ mạng ổn định rồi chạy lại.",
                    "loi_dinh_kem": "Muse **không nhận đủ file đính kèm**, tool đã dừng trước khi gửi nên "
                                    "không tốn lượt. Thử lại; nếu vẫn lỗi, kiểm tra định dạng/kích thước ảnh.",
                    }.get(kind, f"Muse **hỏi lại** nhiều lần, tool đã tự trả lời nhưng Muse vẫn chưa tạo {what}. "
                                "Chạy lại.")
            raise UserError(f"{head}\n\n> Muse: …{said}")
        raise UserError(f"Muse không trả {what} nào (có thể quá tải hoặc bị chặn). Xem `muse_log.txt`; "
                        "thử lại sau ít phút.")

    def _run(self, cmd: list[str], out_dir: Path) -> list[Path]:
        log = self._exec(cmd, out_dir)
        m = re.search(r"Kết quả lưu ở (.+)", log)
        src = Path(m.group(1).strip()) if m else None
        clips = sorted(src.glob("clip_*.mp4")) if src and src.exists() else []
        if not clips:
            self._raise_from_log(log)
        outs = []
        for c in clips:
            dest = out_dir / f"muse_{src.name[:15]}_{c.name}"   # thêm thời gian để lần chạy sau không ghi đè
            shutil.copy2(c, dest)
            outs.append(dest)
        return outs

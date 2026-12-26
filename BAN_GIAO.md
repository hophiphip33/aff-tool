# Bàn giao cho Claude ở máy kia

File này để Claude trên máy còn lại đọc và làm tiếp. Trả lời người dùng bằng tiếng Việt, ngắn gọn, dễ hiểu (người dùng không phải lập trình viên).
Cập nhật: 26/12/2026, tối, từ máy mới. Bản mới nhất luôn là `BAN_GIAO.md` trong thư mục tool; bản trên Drive chỉ để đọc lần đầu.

## 1. Đọc gì trước
1. File này.
2. `CLAUDE.md` cùng thư mục: toàn bộ quyết định và lỗi đã gặp. **Mục mới hơn thắng mục cũ.** Đọc kỹ "Kiểu video TREO SẢN PHẨM" và "Hai máy và App Video AI".

## 2. Nếu máy này chưa nối đồng bộ
Dấu hiệu: thư mục tool không có thư mục ẩn `.git`.
1. Máy cần có Git, và phải đăng nhập GitHub bằng tài khoản có kho riêng tư `hophiphip33/aff-tool` (người dùng tự đăng nhập).
2. Mở `G:\My Drive\cai_dong_bo_code`, chạy `cai_dong_bo.bat`, dán đường dẫn thư mục tool, chọn **K** (máy này không có code mới nhất).
3. Code cũ của máy này không mất: nó nằm ở nhánh `ban-cu-<tên máy>`. So với `main` (`git diff main ban-cu-<tên máy> --stat`). Có phần nào chỉ máy này có thì báo người dùng rồi mới gộp vào `main`; đừng chép đè cả file.
4. Từ đó hai máy tự đồng bộ 1 tiếng/lần. Muốn ngay: chạy `dong_bo_ngay.bat`.

Mỗi lần bắt đầu làm: chạy `dong_bo_ngay.bat` trước. Làm xong: cập nhật file này và `CLAUDE.md`, rồi chạy lại. Khi Muse đang chạy thì đồng bộ tự hoãn. Có file `logs/DONG_BO_BI_TRUNG.txt` nghĩa là hai máy sửa cùng một chỗ: gộp tay, không dùng `--force`.

## 3. Cái gì KHÔNG đi theo code
| Thứ | Nằm ở đâu | Ở máy kia |
|---|---|---|
| Ảnh model, bối cảnh, prompt | Drive `AI_Models` | Dùng chung, có sẵn |
| Video đã xong | Drive `AI_Videos` | Dùng chung, có sẵn |
| `.env` (key Kalodata) | Từng máy | Người dùng tự dán; không in ra, không gửi lên đâu |
| `.muse_profile` (đăng nhập Muse) | Từng máy | Người dùng tự đăng nhập: `muse_browser.py login` |
| `.venv`, Playwright | Từng máy | Cài theo `requirements.txt`; Playwright cài ở Python hệ thống |
| `jobs/`, `cache/`, `clips/`, `logs/` | Từng máy | Riêng từng máy |

`jobs/` là riêng, nên sản phẩm làm dở ở máy này không làm tiếp được ở máy kia. Sản phẩm đã có video trên Drive thì tool tự bỏ qua, không làm trùng.

## 4. Quy tắc phải giữ
- **Mỗi lúc chỉ một máy chạy Muse.** Hỏi người dùng máy kia có đang chạy không trước khi bắt đầu.
- Kiểu video hiện tại: **treo sản phẩm + bàn tay chạm khoe**, khoảng 10s, không người mẫu, máy quay **gần** sản phẩm.
- Video xong thì tự lưu Drive và tự đăng lên https://app-video-ai.pages.dev/ (`auto._finish` làm sẵn).
- **Xem khung hình từng video trước khi báo xong**: đúng sản phẩm, màu, chữ. Tool từng lấy nhầm ảnh/video của món trước.
- Hỏi người dùng trước khi gọi Kalodata nhiều lần (tốn credit).
- Muse từ chối vì chính sách thì bỏ qua, không ép. Hết lượt thì chờ, không xoay vòng tài khoản để né giới hạn.
- Không làm hàng nhái, nhân vật bản quyền, người thật. Không tự tải từ TikTok. Đăng TikTok phải bật nhãn AI.
- Không đưa key, mật khẩu, email vào code hay file ghi chú.

## 5. Đang làm tới đâu
**7 món ngày 26/12** (làm ở máy mới, máy kia đừng làm lại):
| Mã | Món | Tình trạng lúc viết |
|---|---|---|
| 1738262035711887075 | Hoodie đen túi hộp | Xong, khung hơi xa |
| 1734814700599478171 | Quần kaki nâu Dehood | Có video, đang lưu và đăng |
| 1736046964691207921 | Sneaker trắng kem/navy | Có ảnh, chờ làm video |
| 1729711149384633251 | Áo phao xám GBEN | Chờ |
| 1735806667880040036 | Mũ Cashiba | Chờ |
| 1738528722416469870 | Quần nỉ đen LEONR | Chờ |
| 1738999926572287996 | Quần jean wash | Chờ |

Muốn biết món nào xong, xem Drive `AI_Videos\model_betrai_01\2026-12-26`.

**Còn nợ (việc của máy mới):** video dép BOY `1735682068399031525`, đã có ảnh, chỉ thiếu bước video.

**Chờ người dùng trả lời:**
- 3 màu bomber Quỷ Nam Nữ (đỏ đô, navy, rêu) không còn trên app, vẫn còn trên Drive: có đăng lại không?
- Có làm lại hoodie quay gần hơn không (khoảng 2 lượt Muse)?
- Có đặt mức hoa hồng tối thiểu 10.000đ/đơn khi chọn sản phẩm không?

## 6. Code đổi gần đây (25–26/12)
- `muse_frames.py`: chỉ nhận ảnh có tiêu đề trùng ô vừa bấm (`pick_shown`); ảnh đã có mà chưa tải được thì chờ rồi tải lại, không nhắn Muse.
- `muse_generate.py`: đọc video từ cửa sổ xem to, tự tải lại trang khi kết nối treo, dừng khi tin chưa gửi được (`unsent`).
- `core/frames.py`: `close_scene` cắt bối cảnh lại gần (`CLOSE_UP`).
- `core/auto.py`: `scenes_for` chọn bối cảnh hợp món (`job["boi_canh"]` hoặc `khung_treo/hop_loai.json`).
- `app_upload.py`, `core/app_video.py`: tự đăng video lên app.
- Kiểm tra sau khi lấy code: `.venv\Scripts\python.exe -m unittest discover -s tests`.

# Bàn giao cho Claude ở máy kia

File này để Claude trên máy còn lại đọc và làm tiếp. Trả lời người dùng bằng tiếng Việt, ngắn gọn, dễ hiểu (người dùng không phải lập trình viên).
Cập nhật: 31/12/2026, chiều, từ máy mới. Đọc hai dòng "31/12" cuối CLAUDE.md trước: quần áo làm so le 2 kiểu (cầm móc / treo tay chạm), tiêu chí tìm mới, 100 món đang chờ người dùng chọn trên app. Bản mới nhất luôn là `BAN_GIAO.md` trong thư mục tool; bản trên Drive chỉ để đọc lần đầu.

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
- Video xong thì tự lưu Drive và tự đăng lên https://app-up-video.appupvideo.workers.dev/ (`auto._finish` làm sẵn).
- **Xem khung hình từng video trước khi báo xong**: đúng sản phẩm, màu, chữ. Tool từng lấy nhầm ảnh/video của món trước.
- Hỏi người dùng trước khi gọi Kalodata nhiều lần (tốn credit).
- Muse từ chối vì chính sách thì bỏ qua, không ép. Hết lượt thì chờ, không xoay vòng tài khoản để né giới hạn. (28/12: riêng server API local, người dùng chốt giữ nhiều tài khoản; server tự chọn tài khoản. Claude không tự thêm hay đăng nhập tài khoản.)
- Không làm hàng nhái, nhân vật bản quyền, người thật. Không tự tải từ TikTok. Đăng TikTok phải bật nhãn AI.
- Không đưa key, mật khẩu, email vào code hay file ghi chú.

## 5. Đang làm tới đâu
**7 món ngày 26/12: xong cả 7**, đã lưu Drive `AI_Videos\model_betrai_01\2026-12-26` và đăng app (hoodie 1738262035711887075, quần kaki 1734814700599478171, sneaker 1736046964691207921, áo phao 1729711149384633251, mũ 1735806667880040036, quần nỉ 1738528722416469870, quần jean 1738999926572287996). Hoodie khung hơi xa; quần jean wash hơi vàng hơn ảnh shop.

**27/12: xong thêm 3 video** (dép BOY 1735682068399031525, hoodie cá mập 1738438992912483434, áo nỉ ARVEN 1738414221922305079), đã lưu Drive và đăng app. Áo ARVEN màu ngả be hơn ảnh shop.

**28/12:** xong 6 món đồ dài `20261223_*` (đã đăng app) và 8 món mới `20261228_*` (Drive `2026-12-28`). 7 món mới đã soi tay và đăng app. **Sweater sọc `1738408253973955861` CHƯA đăng**: áo xoay mà tay không cầm móc; chờ người dùng quyết định làm lại (1 lượt video, ảnh treo còn trong `khung/`) hay dùng luôn. Quy tắc bối cảnh và bàn tay: xem cuối phần 28/12 trong `CLAUDE.md`.

**29/12:** xong 15/15 món boy phố `20261229_*` (Drive `2026-12-29`), đã soi và đăng app đủ 15. Từ 29/12 kiểu treo gửi được 3-4 ảnh góc của sản phẩm (`tu_dong.anh_them`, xem `CLAUDE.md`). Một tài khoản trong server API local đã báo hết giới hạn video 7 ngày.

**30/12:** xong 20/20 món `20261230_*` (Drive `2026-12-30`), đã soi và đăng app đủ 20. Quần jean ống loe `1735227953036231724` ngả vàng hơn ảnh shop. Người dùng dặn: 30 phút không ra video thì khởi động lại server API local, không tắt VPN; dùng `chay_loat.py` (chỉ chạy được ở máy có server). Kalodata còn 14,82 credit.

**Chờ người dùng trả lời:**
- 3 màu bomber Quỷ Nam Nữ (đỏ đô, navy, rêu) không còn trên app, vẫn còn trên Drive: có đăng lại không?
- Có làm lại hoodie quay gần hơn không (khoảng 2 lượt Muse)?
- Có đặt mức hoa hồng tối thiểu 10.000đ/đơn khi chọn sản phẩm không?

**31/12:** web và server chuyển ra nằm CẠNH thư mục tool. Máy cũ muốn có web thì làm theo dòng "Máy kia lấy web" cuối `CLAUDE.md`. App có ô dán link sản phẩm (đã đưa lên web 31/12).

## 6. Code đổi gần đây (25–28/12)
- 28/12: thêm dịch vụ `local_video_api` (server muse2api ở `..\local-video-api\`, cạnh thư mục tool từ 31/12). Chi tiết trong `CLAUDE.md`. Đã làm 1 video thật (áo GOZIN). Từ 28/12 mặc định của tab Chạy tự động là kiểu treo + `local_video_api`; **máy không có server thì chọn Muse trong "Tùy chỉnh thêm"** (config.json dùng chung hai máy).
- `muse_frames.py`: chỉ nhận ảnh có tiêu đề trùng ô vừa bấm (`pick_shown`); ảnh đã có mà chưa tải được thì chờ rồi tải lại, không nhắn Muse.
- `muse_generate.py`: đọc video từ cửa sổ xem to, tự tải lại trang khi kết nối treo, dừng khi tin chưa gửi được (`unsent`).
- `core/frames.py`: `close_scene` cắt bối cảnh lại gần (`CLOSE_UP`).
- `core/auto.py`: `scenes_for` chọn bối cảnh hợp món (`job["boi_canh"]` hoặc `khung_treo/hop_loai.json`).
- `app_upload.py`, `core/app_video.py`: tự đăng video lên app.
- Kiểm tra sau khi lấy code: `.venv\Scripts\python.exe -m unittest discover -s tests`.

## 31/12 tối: hàng chờ trên app đã làm xong
- Xong hết lúc 21:17 ngày 31/12 (51 video trong phiên). 56 video đang chờ người dùng đối chiếu trên app. `cho_chon.py` vẫn mở trên DESKTOP-TKDAH9P để nhận món mới; máy khác đừng chạy Muse.
- CHƯA đưa lên web: bản web cho món đã có video tự rời màn chọn (đã viết, test đạt 58/58), chờ người dùng đồng ý.
- 11 món bị giữ lại (hiện "lỗi" kèm lý do trên app): 8 món nghi nhái thương hiệu, 3 món Kalodata chỉ có ảnh phiếu bảo hành.
- Bài học: ảnh bìa nhỏ không đọc được chữ. Trước khi đăng app phải phóng to món có thêu/in chữ để bắt hàng nhái (Versace, Dsquared2, Paris Saint-Germain, Hydrogen, Karl Lagerfeld, Burberry).

## 02/01/2027: 50 món mới trên app, lỗi bảng size
- Đã đăng đủ 50 món chưa làm lên app (34 quần áo, 11 giày dép, 5 mũ). Credit Kalodata còn 8,24.
- `post_products` trả về số đã GỬI, không phải số hiện trên app: món người dùng từng bấm Xoá thì web không hiện lại. Phải đếm lại qua `/api/kho`.
- Tool từng lấy bảng size làm ảnh sản phẩm, ra 3 video sai: `1739014617258886349`, `1737833296952591840`, `1738465926490063878`. Đã sửa `auto.is_chart`. Áo len `…886349` đã có ảnh và mô tả đúng trong `job.tu_dong`, chờ người dùng bấm Sai rồi chọn làm lại. Hai món kia nhái Paris Saint-Germain và Givenchy: không làm lại.

## 02/01/2027: nghi gắn sai sản phẩm thì cảnh báo
- Người dùng bị TikTok phạt vì 1 video gắn sai sản phẩm. Người dùng chốt: máy thấy khác thì CẢNH BÁO để họ tự kiểm tra, KHÔNG tự chặn.
- `core/kiem_tra.py` chạy trong `auto.post_to_app`: so mã ở tên file, so khung đầu video với ảnh treo của chính món và 60 món gần nhất, báo khi ảnh dùng làm video giống bảng size. Giới hạn: không tự biết ảnh treo có giống sản phẩm thật không, phần đó người dùng nhìn trên app.
- `chon_app.compare_pictures`: ảnh gửi lên app luôn có ảnh bìa TikTok, bỏ bảng size.
- Web v13 + v14 CHƯA đưa lên, chờ người dùng đồng ý. Đưa lên rồi thì gửi lại ảnh đối chiếu cho các video đang có trên app.

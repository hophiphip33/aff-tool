# Thiết kế (bản đang chạy, 2026-12-25)
Hình vẽ lúc duyệt: `man-hinh.html`.

## Các phần
1. **Chương trình Windows** (`windows/gui-video.ps1`, cài ở `C:\Users\Pc\AppVideoAI`, Scheduled Task `AppVideoAI` chạy ẩn khi đăng nhập): thấy file mới đã chép xong thì đưa bản sao lên. Không đụng file gốc. Nhớ file đã gửi theo nội dung (băm). Lần đầu bật bỏ qua file có sẵn.
2. **Máy chủ** (`may-chu/`, Cloudflare Pages `app-video-ai`, chạy dạng `_worker.js`): liệt kê, đánh dấu, sửa, xoá, trả video theo đoạn cho iPhone.
3. **Kho video** (Workers KV `app-video-ai-kho`, tên gắn `KHO`): giờ chỉ giữ ảnh sản phẩm và video đưa lên trước 31/12/2026. Trần kho video app tự đặt 4,5 GB, mỗi file tối đa 100 MB.
4. **Sổ** (D1 `app-video-ai-so`, tên gắn `SO`): mỗi video một dòng, cộng cài đặt.
5. **Trang web** (`web/`): giao diện, không chứa bí mật.

Từ 31/12/2026 video nằm ở Durable Objects (tên gắn `VIDEO`, mã ở `may-chu/kho-video.js`): miễn phí 5 GB, không cần thẻ, mỗi video một ngăn, xoá trên app là trả chỗ ngay, hết hạn thì ngăn tự xoá. Mã video mới bắt đầu bằng `o`; mã cũ vẫn đọc từ KV tới khi hết hạn. Quay lại bản web trước đó thì video mới không xem được.

Không dùng R2: đòi thẻ dù trong mức miễn phí.
Cùng tài khoản Cloudflare có đồ của kênh tiếng Đức (`thu-luu-video`, `dang-bai-lp2`, D1 `dang-bai`): KHÔNG đụng vào.

## Đưa bản mới lên
1. `node --test` phải đạt hết. 2. `node dong-goi.mjs` ra `dist.zip`. 3. Dashboard Cloudflare → Pages → app-video-ai → Create deployment → Production → ô "file" → chọn zip → Save and deploy.
Lỗi thì vào Deployments, chọn bản trước → Rollback (chưa bấm thử). Đổi mã không mất video hay cài đặt vì chúng nằm ở KV và D1.

## Lưu nhiều video
Mặc định chọn video chưa tải, tối đa 10 video và 150 MB mỗi lượt. Tải sẵn xong mới bật nút, vì iPhone chỉ cho mở bảng Chia sẻ ngay lúc bấm.

## Cất video trên máy
Video tải xong được cất vào Cache của trình duyệt (`video-cat`), lần sau mở đọc từ máy. Dọn mỗi khi app làm mới danh sách: video đã xóa, hết hạn, đã đăng thì bỏ bản cất; quá 500 MB thì bỏ bản cũ nhất. App không mở thì không dọn. iPhone tự xóa hoặc không cho cất thì app tải từ mạng như thường.

## Bảo mật
Không mã (Hưng quyết, đã biết): ai có link cũng xem, sửa, xoá được bản sao. Nút Thêm video trong app không cần khoá, nên ai có link cũng đưa video lên được; chặn bớt: chỉ nhận từ chính trang app, không nhận thêm từ app khi 24 giờ qua đã có 100 video, mỗi file 100 MB, kho 4,5 GB. Đường gửi của máy Windows và nhịp báo vẫn cần khoá; khoá chỉ nằm trên máy Windows, mã hoá theo tài khoản Windows, máy chủ chỉ giữ bản băm. Chặn máy tìm kiếm lập chỉ mục. Link không phải là bảo mật.
Mất khoá (cài lại Windows): tạo khoá mới, thay `BAM_KHOA` trong `may-chu/cau-hinh.js`, đưa bản mới lên.

## Sao lưu
File gốc ở Windows. Bấm xoá là ẩn khỏi app ngay, bản sao trong kho tự mất khi hết hạn. App nhớ băm video cũ 30 ngày nên video đã xoá không tự lên lại; tự tay thêm bằng nút thì lên lại được. Code: Git + gói trên Drive.

## Rủi ro
- Phần tự động của app Video AI Kid cũ dời file trong cùng thư mục → không bật lại nó.
- iPhone không cho web biết người dùng bấm "Lưu video" hay chia sẻ chỗ khác → dấu "đã tải" có thể sai.
- KV có thể chậm khoảng 1 phút mới thấy dữ liệu mới ở vùng khác.
- Vượt mức miễn phí thì Cloudflare báo lỗi, không trừ tiền (chưa gắn thẻ).

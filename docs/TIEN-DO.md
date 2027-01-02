# Tiến độ
**App đang chạy: https://app-video-ai.pages.dev** (bản v7, 2026-12-25). Cách đưa bản mới lên: xem `THIET-KE.md`.

- B0 đạt: iPhone thật lưu được 10 video một lượt (trên trang thử `thu-app-video-ai`, video nén độn về dung lượng gốc).
- B1 đến B5 xong. Chương trình Windows đã cài ở `C:\Users\Pc\AppVideoAI` và đang chạy.
- v3: nút Mở TikTok, Chép caption ngay ở danh sách; ảnh không chớp khi vẽ lại; dấu đã tải, đã đăng hiện ngay; video đã tải thì phát từ máy.
- v4: nút Thêm video ở màn chính (`web/js/them-video.js`, máy chủ `/api/them/*`).
- v5: nút Xóa nhiều video cạnh nút Lưu, có hỏi lại.
- v6: cất video đã tải trên máy (`web/js/cat-may.js`), tự dọn khi xóa, đăng, hết hạn hoặc quá 500 MB.
- v7: Cài đặt hiện bản cất trong máy (tên, dung lượng) và nút Xóa hết bản cất.
- v8 (30/12, đã đưa lên web mới https://app-up-video.appupvideo.workers.dev, dạng Workers, tài khoản khác): màn Chọn sản phẩm (`may-chu/san-pham.js`, `web/js/man-chon.js`), đối chiếu video với ảnh sản phẩm (`may-chu/doi-chieu.js`), đường `/api/tool/*` cho tool. Bảng D1 mới tự tạo.
- v9 (31/12, đã đưa lên web): món đã có video ẩn khỏi màn Chọn sản phẩm; ô dán link sản phẩm TikTok (`may-chu/doc-link.js`, `POST /api/san-pham-link`), tool gửi bù tên và ảnh qua `POST /api/tool/thong-tin/<mã>`.
- v10 (31/12, đã đưa lên web): nút Xoá ở màn Chọn sản phẩm (`DELETE /api/san-pham/<mã>`, trạng thái `an`). Món đã xoá không hiện lại khi tìm lần sau, dán link thì làm được. Món đang làm thì không xoá được.
- v11 (31/12, đã đưa lên web): kho video chuyển từ KV (900 MB) sang Durable Objects (4,5 GB, miễn phí, không cần thẻ), xoá video là trả chỗ ngay. 58 test đạt, đã thử bằng `wrangler dev`.
- v13 (CHƯA đưa lên web): món đã có video tự rời màn Chọn sản phẩm.
- v14 (02/01/2027, CHƯA đưa lên web): màn Kiểm tra `#/kiem` (`web/js/man-kiem.js`): ảnh sản phẩm thật cạnh video, nút Sai / Để sau / Đúng. Video có mã sản phẩm phải bấm "Đúng" mới lưu được. Tool gửi kèm `canhBao` khi máy nghi sai, video đó đứng đầu hàng. 59 test đạt, đã bấm thử trên `wrangler dev` với video thật.
- Đã bỏ: Google, R2 (đòi thẻ), mã chung.

## Nghiệm thu
Mức thử: THẬT = link thật hoặc máy thật; GIẢ LẬP = trên máy tính, máy chủ hoặc bảng Chia sẻ giả.

| Mã | Kết quả | Mức thử | Còn thiếu |
|---|---|---|---|
| YC-01 | Đạt | THẬT: gửi video thử lên link thật; bản cài đang chạy | Chưa có video Muse mới nào đi qua bản cài |
| YC-02 | Đạt | GIẢ LẬP: 20 file lên đủ 20, khớp từng byte | THẬT mới thử 3 file |
| YC-03 | Đạt | THẬT trên trình duyệt máy tính | Safari iPhone |
| YC-04 | Đạt | GIẢ LẬP | Mở TikTok trên iPhone |
| YC-05 | Đạt | THẬT: đã đăng. GIẢ LẬP: đã tải | |
| YC-06 | Đạt | THẬT: xoá xong máy chủ trả 404, gửi lại file cũng không lên | Máy nào đã xem video đó có thể còn bản trong bộ nhớ đệm trình duyệt, tối đa 2 ngày |
| YC-07 | Đạt | THẬT: Hưng lưu được trên iPhone, bản v3 mượt. Hưng chốt giữ nguyên, không sửa thêm phần mượt | |
| YC-08 | Đạt | THẬT | |
| YC-09 | Chờ Hưng thử | Manifest, icon đúng trên link thật | Thêm màn hình chính trên iPhone |
| YC-11 | Đạt | Test tự động, GIẢ LẬP | Chờ đủ 2 ngày thật |
| YC-12 | Đạt | THẬT | |
| YC-13 | Đạt | Test tự động, GIẢ LẬP | Từ lạ ngoài từ điển phải sửa tay |
| YC-14 | Đạt | GIẢ LẬP | Dán vào TikTok trên iPhone |
| YC-15 | Đạt | GIẢ LẬP: 2 video khớp từng byte, báo file sai loại và file trùng | Chọn video trên iPhone thật |
| YC-16 | Đạt | GIẢ LẬP: Giữ lại không mất video, Xóa mất đúng 2 video đã chọn | Bấm trên iPhone thật |
| YC-17 | Đạt | GIẢ LẬP: mở lại 0 lần tải qua mạng, bản cất khớp từng byte, đăng/xóa thì mất đúng bản đó; mức 500 MB kiểm bằng test | Đóng mở lại trên iPhone thật |
| YC-18 | Đạt | GIẢ LẬP: đăng thì tên biến khỏi danh sách, xóa hết còn 0, video trên app còn nguyên | Xem trên iPhone thật |

Kiểm thêm: test tự động 47/47; mất mạng, kho trống, 60 video, tải lỗi (GIẢ LẬP); lưu cài đặt, chặn gửi không khoá, tua video (THẬT).
Chưa thử: khởi động lại Windows xem chương trình tự chạy; nút Rollback trên Cloudflare.

v12 (31/12): giới hạn 200 món chờ, 200 món chọn/ngày, 200 video/ngày. Đã đưa lên web.
v13 (31/12): nhận ảnh đối chiếu của video nào thì món đó tự rời màn chọn (`daCoVideo`), khỏi bị bấm làm lần nữa. Test 58/58. CHƯA đưa lên web.

## Việc còn treo
- Hỏi Hưng: gỡ trang thử `thu-app-video-ai`, xoá 10 bản sao ở Drive `App Video AI - thu nghiem`.
- Hashtag đồ trẻ em `#thoitrangtreem` là phần thêm ngoài yêu cầu, sửa được trong Cài đặt.

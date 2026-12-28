# Hướng dẫn sử dụng Tool video AI affiliate

Tool giúp bạn đi từ **tìm sản phẩm bán chạy** đến **1 video 15 giây** để đăng TikTok:
không lời, không nhạc, không phụ đề, khổ dọc 1080x1920.

---

## 1. Mở tool

1. Bấm đúp file **`chay_tool.bat`** trong thư mục `C:\aff_tool`.
   - Lần đầu tool tự cài thư viện, mất vài phút.
2. Trình duyệt tự mở trang **http://127.0.0.1:7860**.
   - Nếu trang không tự mở, hãy dán địa chỉ này vào trình duyệt.
3. Để tắt tool, đóng cửa sổ màu đen (cửa sổ lệnh).

> Tool chỉ chạy trên máy của bạn, người khác không vào được.

---

## 2. Chuẩn bị một lần

### Key (mật khẩu API)
Key nằm trong file **`.env`** ở thư mục tool. Mở file bằng Notepad để sửa:

```
KALODATA_API_KEY=...      # bắt buộc, để tìm sản phẩm thật
ANTHROPIC_API_KEY=...     # không bắt buộc, để tự mô tả video mẫu
```

- Không gửi file `.env` cho ai.
- Tab **⚙️ Cài đặt** chỉ cho biết đã có key hay chưa, không hiện nội dung key.

### Thư mục model trên Google Drive
Model nằm ở `G:\My Drive\AI_Models\<tên model>\`:

| Thư mục | Chứa gì |
|---|---|
| `photos/` | Ảnh model, đặt tên theo góc: `chinh_dien`, `nghieng`, `sau_lung`, `can_mat` |
| `motion_refs/` | Video mẫu để học tư thế, cùng các khung hình đã tách |
| `backgrounds/` | Ảnh nền (không bắt buộc) |
| `templates/` | Mẫu prompt: prompt hình ảnh và prompt hành động |
| `model.json` | Hồ sơ model: tuổi, giới tính, danh mục, khoảng giá... |

Model đang dùng là **`model_betrai_01`**. Model `be_trai_7t` là model mẫu với ảnh giả, chỉ dùng để thử.

---

## 3. Quy trình làm 1 video

### Cách nhanh: tab ⚡ Chạy tự động
1. Chọn **1. Model**, rồi **2. Quần áo** (các sản phẩm đã tải ảnh ở tab 🔎 Tìm sản phẩm).
2. Chọn **3. Bối cảnh**:
   - Ô **Kiểu video**: mặc định là **🧥 Treo sản phẩm** (không người mẫu, tool tự chọn bối cảnh và động tác tay). Chọn **🧒 Người mẫu mặc sản phẩm** thì mới hiện hai cách dưới đây.
   - **🖼️ Ảnh gốc cố định** (khuyên dùng): mọi video bắt đầu từ cùng 1 ảnh gốc nên **tóc, nền, ánh sáng, góc máy giống nhau**. Muse đổi trang phục sang sản phẩm trên ảnh gốc rồi cho ảnh cử động (2 lượt Muse).
   - **🎲 Nền ngẫu nhiên**: Muse vẽ cả cảnh từ đầu với 1 ảnh nền ngẫu nhiên (1 lượt Muse, mỗi lần mỗi khác).
3. Tool tự chọn ảnh sản phẩm, mô tả và màu. Sản phẩm có chữ in thì mở **Tùy chỉnh thêm** và ghi rõ chữ đó vào *Mô tả sản phẩm*.
4. Xem dòng **Chi phí**, rồi bấm **▶️ Chạy tự động**. Chờ 5-40 phút, **không bấm vào cửa sổ Chrome** của tool.
5. Video được lưu vào `G:\My Drive\AI_Videos\<năm-tháng-ngày>\` (đổi chỗ lưu ở tab ⚙️ Cài đặt).
6. Video **chưa được duyệt**: tự xem kỹ trước khi đăng. Muốn đánh dấu đã duyệt thì vào tab 🎬 Tạo video, Bước 5.

**Động tác** (ô 4): tool tự chọn động tác hợp với loại sản phẩm (áo khoác → đút tay túi, áo dài → chúc Tết, loại khác → mặc định). Đổi được ở ô này. Thư viện động tác nằm ở `<model>\templates\khung_goc\dong_tac\`, mỗi động tác 1 file `.txt`. Dòng `# phu_hop:` ghi loại sản phẩm hợp, dòng `# video:` ghi video mẫu.

**Thêm động tác mới từ video TikTok:** lưu video từ app TikTok (nút "Lưu video"), vào tab 🎞️ Học từ video, tải video lên, bấm 1️⃣ → (2️⃣ nếu có key Claude, không thì tự điền cột Hành động) → 3️⃣. Ở mục **💃 Lưu vào THƯ VIỆN ĐỘNG TÁC**, sửa động tác nếu cần, tick các loại sản phẩm hợp, đặt tên rồi bấm Lưu. Từ lần chạy sau, tool tự dùng động tác này cho sản phẩm hợp loại.

**Chạy hàng loạt** (mục 🔁 cuối tab, tối đa 20 sản phẩm cho model đang chọn ở ô 1): chọn nguồn (tìm mới trên Kalodata, hoặc sản phẩm đã có job chưa có video), số sản phẩm, ảnh gốc (để trống = ngẫu nhiên). Bấm 1️⃣ Ước tính để xem credit và lượt Muse, rồi bấm 2️⃣ Chạy. Tool làm lần lượt từng sản phẩm; sản phẩm lỗi thì bỏ qua làm tiếp; Muse hết lượt thì dừng cả loạt. Nút ⏹️ Dừng sẽ dừng sau khi xong sản phẩm đang làm. Cuối cùng có bảng tổng kết.

**Tạo ảnh gốc mới** (1 lần cho mỗi bối cảnh): mục *🖼️ Tạo ảnh gốc mới* cuối tab. Chọn ảnh nền (trong `backgrounds/` của model), bấm **Tạo ảnh gốc** (1 lượt Muse), xem kỹ tóc, mặt, ánh sáng. Ưng thì đặt tên và bấm **Lưu làm ảnh gốc**; chưa ưng thì tạo lại. Ảnh gốc nằm ở `<model>\khung_goc\`. Mẫu prompt của cách này ở `<model>\templates\khung_goc\` (sửa được bằng Notepad).

Muốn làm từng bước bằng tay thì theo các bước A-F dưới đây.

### Bước A: tab 👦 Model
- Bấm vào thẻ model để xem hồ sơ và kết quả kiểm tra.
- **Thêm ảnh**: chọn loại ảnh (chính diện, nghiêng...) rồi tải lên.
- **Sửa hồ sơ**: tuổi, giới tính, danh mục, khoảng giá, hoa hồng tối thiểu.
- Model trẻ em dùng ảnh **trẻ thật** phải có **đồng ý của phụ huynh**, nếu không model sẽ bị khóa.

### Bước B: tab 🔎 Tìm sản phẩm
1. Chọn model. Bộ lọc tự điền theo hồ sơ model.
2. Chọn nguồn dữ liệu:
   - **Dữ liệu giả**: miễn phí, dùng để tập.
   - **Kalodata thật**: tốn credit.
3. Bấm **1️⃣ Ước tính chi phí**, đọc số credit, rồi bấm **2️⃣ Xác nhận và tìm**.
4. Xem kết quả. **Điểm tổng** gồm 60% độ "win" và 40% độ hợp với model.
5. Tick các sản phẩm muốn làm, bấm **3️⃣ Ước tính chi phí tải ảnh**, rồi **4️⃣ Tải ảnh và tạo job**.

> Mỗi job ứng với 1 sản phẩm và 1 model, lưu trong thư mục `jobs/`.
> Tìm lại cùng bộ lọc trong cùng ngày thì tool dùng kết quả đã lưu, không tốn thêm credit.

### Bước C: tab 🎞️ Học từ video (khi muốn bắt chước tư thế một video TikTok)
1. **Tự lưu video** từ app TikTok về máy. Tool không tự tải video TikTok.
2. Chọn model, chọn **Tải video lên**, rồi bấm **1️⃣ Tách cảnh**. Tool cắt khung hình theo từng đoạn.
3. Bấm **2️⃣ Ước tính** để Claude mô tả, tốn khoảng 40đ mỗi video. Nếu chưa có key, tự điền cột **Hành động** trong bảng.
4. Bấm **3️⃣ Viết prompt hành động**, sửa nếu cần, đặt tên rồi bấm **💾 Lưu**. Mẫu được lưu vào `templates/`.

> Tool chỉ học **cách quay và chuyển động**. Không chép mặt, logo, chữ hay nhạc của video gốc.

### Bước D: tab 🎬 Tạo video
Chọn job, chọn **dịch vụ** và **ảnh áo**, chỉ chọn 1 ảnh có đúng 1 màu. Sau đó làm lần lượt 5 bước:

| Bước | Làm gì |
|---|---|
| 1. Try-on | Mặc áo lên ảnh model |
| 2. Lọc ảnh | Tool so màu áo với ảnh gốc và chấm độ nét, bạn chọn ảnh tốt |
| 3. Tạo clip | Tạo 4-5 clip từ ảnh và mẫu hành động |
| 4. Ghép video | Muse tạo 1 video (~10 giây) thì giữ nguyên; nhiều clip ngắn thì chọn cảnh đẹp và ghép 15 giây. Luôn bỏ tiếng |
| 5. Duyệt | Tick đủ 6 mục kiểm tra rồi xuất file `..._DA_DUYET.mp4` |

**Các dịch vụ:**
- **Chạy thử (giả)**: miễn phí. Ảnh và clip có chữ "GIẢ", chỉ để làm quen.
- **Muse**: tự mặc thử và tạo video, nên bước 1-2 được **bỏ qua**.
  - Mỗi lần chạy tốn 1 lượt Muse, mất 5-30 phút.
  - Trong lúc chạy, **không bấm vào cửa sổ Chrome** mà tool mở ra.
  - Phải đăng nhập Muse trước, một lần duy nhất.
- **API video local (muse2api)**: gọi server ở `local-video-api\` (nằm trong thư mục tool) thay cho cửa sổ Chrome của tool. `chay_tool.bat` tự bật server.
  - Vẫn tốn lượt của tài khoản Muse trong server. Gửi được nhiều ảnh, nhưng **không gửi được video mẫu**.
  - Chọn dịch vụ mặc định, đổi URL và API key ở tab ⚙️ Cài đặt.
- **ComfyUI** và **API trả phí**: chưa dùng được. Card đồ họa 4GB không đủ, và chưa chọn dịch vụ trả phí.

Trước mọi bước tốn tiền, tool đều **hiện ước tính** và chờ bạn bấm xác nhận.

Ở bước 3, ghi **Mô tả sản phẩm** thật cụ thể (ví dụ "quần jean ống suông", "mũ lưỡi trai", "balo đi học") và **Màu** đúng như ảnh. Mẫu prompt dùng chung cho mọi loại quần áo và phụ kiện, nên hai ô này cho Muse biết đang làm sản phẩm gì.

### Bước E: tab 🗂️ Lịch sử
- Xem mọi job, lọc theo **Đang làm dở** hoặc **Đã duyệt**, tìm theo tên sản phẩm.
- Chọn 1 job để xem trạng thái 5 bước, ảnh, clip, video ghép và video cuối.
- **▶️ Làm tiếp**: mở job ở tab Tạo video để làm tiếp bước còn dở.
- **📂 Mở thư mục job**: mở thư mục chứa file trên máy.

Tắt tool rồi mở lại vẫn làm tiếp được, vì trạng thái được lưu tự động.

### Bước F: đăng TikTok (bạn tự làm)
- File để đăng nằm ở `jobs/<job>/ket_qua/..._DA_DUYET.mp4`.
- **Luôn bật nhãn "Nội dung do AI tạo"** khi đăng.
- Không dựng review giả, không nói sai về sản phẩm.

---

## 4. Quy tắc khi model là trẻ em (luôn bật, không tắt được)

- Tự loại sản phẩm đồ bơi, đồ lót, nội y, đồ ngủ hai dây, đồ xuyên thấu...
- Chỉ dùng động tác hồn nhiên hằng ngày: đi, xoay người, cười, chỉ vào áo. Câu nào trái quy tắc trong prompt sẽ bị **tự bỏ** và tool báo lại cho bạn.
- Cận cảnh chỉ quay vải, cổ áo hoặc hình in.
- Trước khi đăng phải kiểm tra chính sách của TikTok về nội dung có trẻ vị thành niên.

---

## 5. Gặp lỗi thì sao?

| Hiện tượng | Cách xử lý |
|---|---|
| Trang không mở | Kiểm tra cửa sổ đen còn chạy không, rồi mở lại `chay_tool.bat` |
| Báo "Chưa có key" | Thêm key vào `.env`, rồi tắt và mở lại tool |
| Ô chọn không có job hoặc model mới | Bấm nút 🔄 cạnh ô chọn |
| Muse báo quá tải (502/503) | Muse hay quá tải buổi tối, hãy thử lại sau |
| Muse không chạy | Đóng mọi cửa sổ Chrome của Muse rồi chạy lại. Mỗi lúc chỉ mở được 1 cửa sổ |
| Màu áo bị lệch (xanh rêu...) | Ở bước 3, ghi màu thật thật rõ, ví dụ "nâu chocolate đậm" |
| Lỗi khác | Tool hiện thông báo dễ hiểu. Chi tiết kỹ thuật nằm trong `logs/app.log`, gửi file này khi cần hỗ trợ |

---

## 6. Thư mục quan trọng

| Thư mục / file | Là gì | Có xóa được không |
|---|---|---|
| `.env` | Key API | **Không**, và không chia sẻ |
| `.muse_profile/` | Phiên đăng nhập Muse | Không chia sẻ. Xóa thì phải đăng nhập lại |
| `jobs/` | Toàn bộ job và video | Xóa job cũ được nếu không cần nữa |
| `cache/` | Kết quả Kalodata đã lưu theo ngày | Xóa được |
| `logs/` | Nhật ký lỗi | Xóa được |
| `config.json` | Đường dẫn và giới hạn credit (sửa ở tab Cài đặt) | Không |

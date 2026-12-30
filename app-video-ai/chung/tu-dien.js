// Từ điển thêm dấu cho tên sản phẩm. Thêm từ mới: ghi một dòng có dấu là đủ.
export const CUM = `
áo sơ mi|áo khoác|áo khoác gió|áo khoác dù|áo thun|áo phông|áo polo|áo len|áo nỉ|áo hoodie|áo ba lỗ|áo giữ nhiệt|áo chống nắng|áo dài|áo cộc|áo cộc tay|áo gile|áo phao|áo vest|áo lót|áo mưa
quần jean|quần jogger|quần short|quần sọt|quần sort|quần kaki|quần túi hộp|quần âu|quần tây|quần đùi|quần dài|quần nỉ|quần lót|quần legging|quần thể thao|quần áo|quần gió|quần dù|quần đũi|quần baggy|quần cộc
bộ đồ|đồ bộ|bộ quần áo|bộ thể thao|bộ cách tân|cách tân|chân váy|váy bé gái|đầm|đồ ngủ|bộ ngủ
bé trai|bé gái|trẻ em|cho bé|em bé|người lớn|học sinh|sơ sinh|con trai|con gái
ống suông|ống rộng|ống đứng|ống côn|ống loe|ống bo|dáng suông|dáng rộng|dáng ôm|dáng đứng|form rộng|form suông|phom rộng|phom suông|phom dáng|cạp cao|cạp chun|lưng thun|lưng cao|lưng chun|bo gấu|bo chun|dây rút|khóa kéo|cổ tròn|cổ bẻ|cổ trụ|cổ tim|cổ tàu|cổ đức|có mũ|có cổ|có túi|không tay|sát nách|tay dài|tay ngắn|tay lỡ|cộc tay|dài tay|ngắn tay|túi hộp|xẻ tà
kẻ sọc|kẻ caro|sọc caro|kẻ ngang|họa tiết|hoa văn|in hình|in chữ|in chuyển nhiệt|thêu hình|thêu logo|phối màu|phối viền|trơn màu|tổ ong|hoạt hình|siêu nhân|khủng long|con gấu|hình thú|ngôi sao|trái tim
co giãn|dày dặn|chất vải|chất liệu|cao cấp|thoáng mát|thấm hút|thấm mồ hôi|mềm mại|mềm mịn|mát lạnh|chống nhăn|chống nắng|chống nước|chống xù|không nhăn|không xù|giữ nhiệt|giữ ấm|siêu nhẹ|siêu mềm|vải gió|vải dù|vải đũi|vải linen|vải cotton|vải kaki|vải nỉ|vải thun|lót nỉ|lót lông|lót bông|2 lớp|3 lớp|1 lớp|hai lớp
phong cách|hàn quốc|nhật bản|việt nam|thời trang|thiết kế|mùa hè|mùa đông|mùa thu|mùa xuân|thu đông|xuân hè|đi chơi|đi học|đi làm|đi biển|mặc nhà|công sở|thể thao|hàng ngày|hằng ngày|cơ bản|trẻ trung|năng động|lịch sự|cá tính|đường phố|basic
xanh nâu|xanh than|xanh lá|xanh đen|xanh dương|xanh rêu|xanh navy|xanh nhạt|xanh đậm|màu đen|màu trắng|màu be|màu nâu|màu xám|màu ghi|màu đỏ|màu hồng|màu vàng|màu tím|màu xanh|đen trắng|trắng đen
mở bán|giảm giá|chính hãng|hàng mới|mẫu mới|bán chạy|giá rẻ|miễn phí|gân tổ ong|hoa cúc|gà con|mèo con|cún con|xe tăng|ô tô|máy bay|cá sấu|cá voi
`;

export const TU = `
áo quần bộ váy đầm đồ nam nữ bé trai gái vải túi hộp ống suông rộng dài ngắn dày mỏng mềm mịn mát nhẹ ấm đẹp xịn
kẻ sọc trơn thêu hoa phối màu viền gân cổ tay vai lưng cạp gấu bo mũ khóa cúc dây chun thun lót lớp nỉ len lụa gấm đũi nhung dạ lông bông gió dù phao
xanh đỏ tím vàng nâu đen trắng xám hồng cam ghi rêu than đậm nhạt hàn nhật việt quốc phong hè đông thu xuân mùa
chất hình chữ cún mèo gấu thỏ gà vịt hổ cá sao tim dáng phom kiểu mẫu loại hàng giá sỉ lẻ chính cao siêu có không cho và với đi mặc
`;

// Từ nước ngoài hay từ giữ nguyên, không viết hoa như tên hãng.
export const GIU = `jean jeans jogger bomber polo short shorts sort kaki cotton linen denim oversize boxy baggy regular slim form fit set combo size deal hoodie sweater cardigan
blazer vest gile basic unisex local brand logo caro cargo parachute legging croptop tanktop raglan freesize umi poly kate nylon spandex premium sale hot new
trend vintage retro style in be navy ulzzang`;

// Đứng cuối một tên bị cắt cụt thì vô nghĩa, bỏ đi.
export const LO_LUNG = 'cao chat mem da qua in cuc cung phoi thiet cho va voi size form quan ao bo sieu chong khong co hoa hoac hang mau kieu mu vai set nam_ gia den tui co_ di mac tay to be_';

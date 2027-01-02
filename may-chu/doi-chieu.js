// Đối chiếu: ảnh sản phẩm thật mà tool đã dùng, đặt cạnh video để người dùng xem có đúng sản phẩm không.
// Gắn theo tên file video, vì một sản phẩm có thể có nhiều video khác màu.
export const BANG_DC = `CREATE TABLE IF NOT EXISTS doi_chieu (
  ten_file TEXT PRIMARY KEY, ma_anh TEXT NOT NULL, so_anh INTEGER NOT NULL, ket_qua TEXT, luc_len INTEGER NOT NULL)`;

export const khoaAnhDC = (maAnh, i) => `dc/${maAnh}/${i}`;
export const tim = (db, tenFile) => db.prepare('SELECT * FROM doi_chieu WHERE ten_file=?').bind(tenFile).first();
export const tatCa = async (db, gio) =>
  new Map((await db.prepare('SELECT * FROM doi_chieu WHERE luc_len>?').bind(gio - 10 * 86400e3).all()).results.map(x => [x.ten_file, x]));
// Bảng đã có từ trước nên thêm cột riêng; có rồi thì lỗi "duplicate column", bỏ qua.
export const themCot = db => db.prepare('ALTER TABLE doi_chieu ADD COLUMN canh_bao TEXT').run().catch(() => {});
export const them = (db, tenFile, maAnh, soAnh, gio, canhBao = '') => db.batch([
  db.prepare('DELETE FROM doi_chieu WHERE luc_len<?').bind(gio - 30 * 86400e3),
  db.prepare(`INSERT INTO doi_chieu (ten_file,ma_anh,so_anh,luc_len,canh_bao) VALUES (?,?,?,?,?)
    ON CONFLICT(ten_file) DO UPDATE SET ma_anh=excluded.ma_anh, so_anh=excluded.so_anh, luc_len=excluded.luc_len, canh_bao=excluded.canh_bao`).bind(tenFile, maAnh, soAnh, gio, canhBao),
]);
// Video chưa có ảnh sản phẩm vẫn kiểm tra được (so với trang sản phẩm), nên chưa có dòng thì tạo.
export const ghiKetQua = (db, tenFile, kq, gio) => db.prepare(`INSERT INTO doi_chieu (ten_file,ma_anh,so_anh,ket_qua,luc_len) VALUES (?,'',0,?,?)
  ON CONFLICT(ten_file) DO UPDATE SET ket_qua=excluded.ket_qua`).bind(tenFile, kq, gio).run();

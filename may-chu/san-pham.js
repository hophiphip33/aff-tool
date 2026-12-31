// Sản phẩm chờ chọn: tool trên máy tính đăng lên, người dùng chọn trên điện thoại, tool nhận về làm video.
// Hoặc người dùng dán link, app cho vào hàng chờ luôn.
// Trạng thái: moi -> chon -> dang_lam -> xong | loi. Tool gửi 'chon' để trả lại hàng chờ.
// an: người dùng bấm Xoá. Giữ dòng lại để lần tìm sau không hiện nữa; dán link thì làm lại được.
import { CHON_NGAY, CHON_TOI_DA, GIU_SP } from './cau-hinh.js';

export const BANG_SP = `CREATE TABLE IF NOT EXISTS san_pham (
  ma TEXT PRIMARY KEY, model TEXT NOT NULL, ten TEXT NOT NULL, du_lieu TEXT NOT NULL,
  co_anh INTEGER NOT NULL DEFAULT 0, trang_thai TEXT NOT NULL DEFAULT 'moi', ghi_chu TEXT NOT NULL DEFAULT '',
  may TEXT, luc_len INTEGER NOT NULL, luc_chon INTEGER, luc_sua INTEGER NOT NULL)`;

export const khoaAnhSP = ma => `sp/${ma}`;
export const laMa = s => /^\d{12,25}$/.test(s || '');

const CON = "(trang_thai IN ('chon','dang_lam') OR (trang_thai<>'an' AND luc_sua>?))";
export const tim = (db, ma, gio) => db.prepare(`SELECT * FROM san_pham WHERE ma=? AND ${CON}`).bind(ma, gio - GIU_SP).first();
export const danhSach = async (db, gio) =>
  (await db.prepare(`SELECT * FROM san_pham WHERE ${CON} ORDER BY luc_len DESC, rowid LIMIT 600`).bind(gio - GIU_SP).all()).results;

const so = x => (Number.isFinite(Number(x)) ? Number(x) : null);
export const raNgoai = s => {
  const d = JSON.parse(s.du_lieu);
  return {
    ma: s.ma, ten: s.ten, gia: so(d.unit_price), hoaHong: so(d.commission_rate), daBan: so(d.sales_volumn), diem: so(d.tong_diem),
    coAnh: !!s.co_anh, trangThai: s.trang_thai, ghiChu: s.ghi_chu, lucLen: s.luc_len,
  };
};

// Đăng lại sản phẩm đang chờ, đang làm hoặc đã xong thì giữ nguyên trạng thái.
export const them = (db, ds, model, gio) => db.batch([
  db.prepare("DELETE FROM san_pham WHERE trang_thai NOT IN ('chon','dang_lam') AND luc_sua<?").bind(gio - 10 * GIU_SP),
  ...ds.map(s => db.prepare(
    `INSERT INTO san_pham (ma,model,ten,du_lieu,co_anh,luc_len,luc_sua) VALUES (?,?,?,?,?,?,?)
     ON CONFLICT(ma) DO UPDATE SET model=excluded.model, ten=excluded.ten, du_lieu=excluded.du_lieu,
       co_anh=excluded.co_anh, luc_len=excluded.luc_len, luc_sua=excluded.luc_sua, trang_thai='moi', ghi_chu=''
     WHERE trang_thai IN ('moi','loi')`)
    .bind(s.ma, model, s.ten, JSON.stringify(s.duLieu), s.coAnh ? 1 : 0, gio, gio)),
]);

// Trả '' nếu được, không thì trả lý do. Có giới hạn vì ai có link app cũng bấm được, mà mỗi lần làm tốn lượt Muse.
export async function chon(db, ma, bat, gio) {
  if (!bat) {
    const r = await db.prepare("UPDATE san_pham SET trang_thai='moi', ghi_chu='', luc_sua=? WHERE ma=? AND trang_thai='chon'").bind(gio, ma).run();
    return doi(r) ? '' : 'Máy tính đã bắt đầu làm sản phẩm này, không bỏ chọn được nữa';
  }
  const d = await db.prepare("SELECT COALESCE(SUM(trang_thai='chon'),0) AS cho, COALESCE(SUM(luc_chon>?),0) AS ngay FROM san_pham").bind(gio - 86400e3).first();
  if (d.cho >= CHON_TOI_DA) return `Đang có ${d.cho} sản phẩm chờ làm, đợi bớt rồi chọn tiếp`;
  if (d.ngay >= CHON_NGAY) return 'Hôm nay đã chọn quá nhiều sản phẩm, mai chọn tiếp';
  const r = await db.prepare("UPDATE san_pham SET trang_thai='chon', ghi_chu='', may=NULL, luc_chon=?, luc_sua=? WHERE ma=? AND trang_thai IN ('moi','loi','xong','an')").bind(gio, gio, ma).run();
  return doi(r) ? '' : 'Sản phẩm này đã được chọn rồi';
}

export const boDi = async (db, ma, gio) =>
  doi(await db.prepare("UPDATE san_pham SET trang_thai='an', ghi_chu='', luc_sua=? WHERE ma=? AND trang_thai<>'dang_lam'").bind(gio, ma).run()) > 0;

// Người dùng dán link: chưa có thì thêm dòng trống (tool tự hỏi tên, ảnh sau) rồi chọn luôn. model rỗng = model mặc định của tool.
export async function themLink(db, ma, gio) {
  const moi = doi(await db.prepare("INSERT INTO san_pham (ma,model,ten,du_lieu,luc_len,luc_sua) VALUES (?,'',?,'{}',?,?) ON CONFLICT(ma) DO NOTHING")
    .bind(ma, 'Sản phẩm từ link …' + ma.slice(-5), gio, gio).run());
  const loi = await chon(db, ma, true, gio);
  if (!loi) await db.prepare('UPDATE san_pham SET luc_len=? WHERE ma=?').bind(gio, ma).run();
  else if (moi) await db.prepare("DELETE FROM san_pham WHERE ma=? AND trang_thai='moi'").bind(ma).run();
  return loi;
}
export const ghiThongTin = async (db, ma, may, s) =>
  doi(await db.prepare("UPDATE san_pham SET ten=?, du_lieu=?, co_anh=MAX(co_anh,?) WHERE ma=? AND trang_thai='dang_lam' AND may=?")
    .bind(s.ten, JSON.stringify(s.duLieu), s.anh ? 1 : 0, ma, may).run()) > 0;
const doi = r => r?.meta?.changes ?? r?.changes ?? 0;

// Việc cho máy này: đang chờ, và cái chính máy này làm dở (tool bị tắt giữa chừng).
export const viecCho = async (db, may) => (await db.prepare(
  "SELECT * FROM san_pham WHERE trang_thai='chon' OR (trang_thai='dang_lam' AND may=?) ORDER BY luc_chon, rowid").bind(may).all())
  .results.map(s => ({ ma: s.ma, model: s.model, trangThai: s.trang_thai, duLieu: JSON.parse(s.du_lieu) }));

// Hai máy cùng xin một sản phẩm thì chỉ một máy nhận được.
export async function nhan(db, ma, may, gio) {
  return doi(await db.prepare(
    "UPDATE san_pham SET trang_thai='dang_lam', may=?, ghi_chu='', luc_sua=? WHERE ma=? AND (trang_thai='chon' OR (trang_thai='dang_lam' AND may=?))")
    .bind(may, gio, ma, may).run()) > 0;
}
// Video làm ngoài hàng chờ cũng tính: đã có video thì món rời khỏi màn chọn, khỏi bị bấm làm lần nữa.
export const daCoVideo = (db, ma, gio) =>
  db.prepare("UPDATE san_pham SET trang_thai='xong', ghi_chu='', luc_sua=? WHERE ma=? AND trang_thai IN ('moi','loi','chon')").bind(gio, ma).run();
export async function baoLai(db, ma, may, tt, ghiChu, gio) {
  return doi(await db.prepare("UPDATE san_pham SET trang_thai=?, ghi_chu=?, luc_sua=? WHERE ma=? AND trang_thai='dang_lam' AND may=?")
    .bind(tt, ghiChu, gio, ma, may).run()) > 0;
}

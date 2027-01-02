// Sổ dữ liệu (D1): mỗi video một dòng, cộng bảng cài đặt.
import { CAI_DAT_GOC, NHO_TRUNG } from './cau-hinh.js';
import { BANG_SP } from './san-pham.js';
import { BANG_DC, themCot } from './doi-chieu.js';

const BANG = [
  `CREATE TABLE IF NOT EXISTS video (
    id TEXT PRIMARY KEY, bam TEXT NOT NULL UNIQUE, ten_file TEXT NOT NULL, ma_sp TEXT,
    ten TEXT NOT NULL, caption TEXT NOT NULL, hashtag TEXT NOT NULL, dung_luong INTEGER NOT NULL,
    co_anh INTEGER NOT NULL DEFAULT 0, xong INTEGER NOT NULL DEFAULT 0,
    luc_len INTEGER NOT NULL, het_han INTEGER NOT NULL, luc_tai INTEGER, luc_dang INTEGER, luc_xoa INTEGER)`,
  'CREATE TABLE IF NOT EXISTS cai_dat (khoa TEXT PRIMARY KEY, gia_tri TEXT NOT NULL)',
  BANG_SP,
  BANG_DC,
];
let sanSang;
export function moSo(db) {
  sanSang ??= db.batch(BANG.map(s => db.prepare(s))).then(() => themCot(db)).catch(e => { sanSang = null; throw e; });
  return sanSang;
}
export const dongSo = () => { sanSang = null; }; // cho test

export const danhSach = async (db, gio) =>
  (await db.prepare('SELECT * FROM video WHERE xong=1 AND luc_xoa IS NULL AND het_han>? ORDER BY luc_len DESC, id').bind(gio).all()).results;
export const timVideo = (db, id, gio) =>
  db.prepare('SELECT * FROM video WHERE id=? AND xong=1 AND luc_xoa IS NULL AND het_han>?').bind(id, gio).first();
export const timDangGui = (db, id) => db.prepare('SELECT * FROM video WHERE id=? AND xong=0').bind(id).first();
export const timTheoBam = (db, bam) => db.prepare('SELECT * FROM video WHERE bam=?').bind(bam).first();

// Xoá video là trả chỗ ngay nên không tính bản đã xoá.
export const dungLuongKho = async (db, gio) =>
  (await db.prepare('SELECT COALESCE(SUM(dung_luong),0) AS tong FROM video WHERE het_han>? AND luc_xoa IS NULL').bind(gio).first()).tong;

export const demTuLuc = async (db, luc) =>
  (await db.prepare('SELECT COUNT(*) AS so FROM video WHERE luc_len>?').bind(luc).first()).so;
// Dòng của video đã xoá trên app hoặc hết hạn, để người dùng thêm lại được.
export const boDongDaMat = (db, id, gio) =>
  db.prepare('DELETE FROM video WHERE id=? AND (luc_xoa IS NOT NULL OR het_han<=?)').bind(id, gio).run();

export const themVideo = (db, v) => db.prepare(
  `INSERT INTO video (id,bam,ten_file,ma_sp,ten,caption,hashtag,dung_luong,luc_len,het_han) VALUES (?,?,?,?,?,?,?,?,?,?)
   ON CONFLICT(bam) DO UPDATE SET luc_len=excluded.luc_len, het_han=excluded.het_han WHERE xong=0`)
  .bind(v.id, v.bam, v.ten_file, v.ma_sp, v.ten, v.caption, v.hashtag, v.dung_luong, v.luc_len, v.het_han).run();

const COT = new Set(['ten', 'caption', 'hashtag', 'luc_tai', 'luc_dang', 'luc_xoa', 'xong', 'co_anh', 'luc_len']);
export function suaVideo(db, id, doi) {
  const cot = Object.keys(doi);
  if (!cot.length || cot.some(c => !COT.has(c))) throw new Error('Cột không hợp lệ');
  return db.prepare(`UPDATE video SET ${cot.map(c => c + '=?').join(',')} WHERE id=?`).bind(...cot.map(c => doi[c]), id).run();
}
export const donDongCu = (db, gio) => db.prepare('DELETE FROM video WHERE het_han<?').bind(gio - NHO_TRUNG).run();

async function doc(db, khoa) {
  const r = await db.prepare('SELECT gia_tri FROM cai_dat WHERE khoa=?').bind(khoa).first();
  return r ? JSON.parse(r.gia_tri) : null;
}
export const ghi = (db, khoa, o) => db.prepare(
  'INSERT INTO cai_dat (khoa,gia_tri) VALUES (?,?) ON CONFLICT(khoa) DO UPDATE SET gia_tri=excluded.gia_tri').bind(khoa, JSON.stringify(o)).run();
export const docCaiDat = async db => ({ ...CAI_DAT_GOC, ...(await doc(db, 'chung')) });
export const docNhip = db => doc(db, 'nhip');
export const docNhipTool = db => doc(db, 'nhip-tool');

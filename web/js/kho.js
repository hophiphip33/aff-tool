// Dữ liệu của app: gọi máy chủ, giữ bản mới nhất, nhớ bản cuối để mở được lúc mất mạng.
import { don } from './cat-may.js';

const NHO = 'app-video-ai:kho';
export const kho = { duLieu: null, matMang: false, loi: '', lechGio: 0 };
export const gioChuan = () => Date.now() + kho.lechGio;
export const tim = id => kho.duLieu?.videos.find(v => v.id === id);

export async function goi(duong, method = 'GET', o) {
  let r;
  try {
    r = await fetch('/api/' + duong, { method, body: o && JSON.stringify(o), headers: o && { 'content-type': 'application/json' }, cache: 'no-store', signal: AbortSignal.timeout(20000) });
  } catch { throw Object.assign(new Error('Mất mạng, chưa lưu được. Thử lại nhé'), { mang: true }); }
  const d = await r.json().catch(() => null);
  if (!r.ok || !d) throw Object.assign(new Error(d?.loi || 'Máy chủ gặp lỗi, thử lại sau'), { ma: r.status });
  return d;
}

let luot = 0;
export async function taiKho() {
  const nay = ++luot;
  try {
    const d = await goi('kho');
    if (nay !== luot) return;
    Object.assign(kho, { duLieu: d, matMang: false, loi: '', lechGio: d.gio - Date.now() });
    try { localStorage.setItem(NHO, JSON.stringify(d)); } catch { /* bộ nhớ đầy thì thôi */ }
  } catch (e) {
    if (nay !== luot) return;
    kho.matMang = !!e.mang; kho.loi = e.mang ? '' : e.message;
    if (!kho.duLieu) try { kho.duLieu = JSON.parse(localStorage.getItem(NHO)); } catch { /* chưa từng mở */ }
  }
  if (!kho.duLieu) return;
  kho.duLieu.videos = kho.duLieu.videos.filter(v => v.hetHan > gioChuan());
  don(kho.duLieu.videos);
}

export async function sua(id, doi) {
  luot++; // bỏ kết quả tải danh sách đang dở, kẻo đè dữ liệu cũ lên
  // Dấu đã tải, đã đăng hiện ngay; máy chủ không nhận thì trả lại như cũ.
  const cu = tim(id), truoc = cu && { lucTai: cu.lucTai, lucDang: cu.lucDang };
  if (cu && 'daTai' in doi) cu.lucTai = doi.daTai ? gioChuan() : null;
  if (cu && 'daDang' in doi) cu.lucDang = doi.daDang ? gioChuan() : null;
  try {
    const v = await goi('video/' + id, 'PATCH', doi);
    Object.assign(tim(id) || {}, v);
    if (doi.daDang) don(kho.duLieu.videos);
    return v;
  } catch (e) { Object.assign(tim(id) || {}, truoc); throw e; }
}
export async function xoa(id) {
  luot++;
  try { await goi('video/' + id, 'DELETE'); } catch (e) { if (e.ma !== 404) throw e; }
  kho.duLieu.videos = kho.duLieu.videos.filter(v => v.id !== id);
  don(kho.duLieu.videos);
}
export async function chonSP(ma, chon) {
  luot++;
  const s = await goi('san-pham/' + ma, 'PATCH', { chon });
  Object.assign(kho.duLieu.sanPham.find(x => x.ma === ma) || {}, s);
}
export async function xoaSP(ma) {
  luot++;
  try { await goi('san-pham/' + ma, 'DELETE'); } catch (e) { if (e.ma !== 404) throw e; }
  kho.duLieu.sanPham = kho.duLieu.sanPham.filter(x => x.ma !== ma);
}
// Trả { daCoVideo } khi món này đã có video và chưa đồng ý làm lại.
export async function guiLink(link, lamLai) {
  luot++;
  const s = await goi('san-pham-link', 'POST', { link, lamLai });
  if (!s.daCoVideo) kho.duLieu.sanPham = [s, ...(kho.duLieu.sanPham || []).filter(x => x.ma !== s.ma)];
  return s;
}
export async function luuCaiDat(o) { luot++; kho.duLieu.caiDat = await goi('cai-dat', 'PUT', o); }

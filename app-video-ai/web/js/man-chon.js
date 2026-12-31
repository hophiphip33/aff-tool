// Màn chọn sản phẩm: bấm "Làm video" thì tool trên máy tính nhận và làm.
import { bao, esc, ngayVN, tenNgay } from './tien-ich.js';
import { chonSP, gioChuan, kho } from './kho.js';

const tien = n => n.toLocaleString('vi-VN');
const TT = { chon: ['Đang chờ máy tính làm', ''], dang_lam: ['Đang làm video', 'g'], xong: ['Đã có video', 'g'], loi: ['Chưa làm được', 'w'] };
const dangGui = new Set();
// Đã có video trên app thì ẩn. Còn ghi chú là video chưa lên được app, vẫn hiện để người dùng biết.
export const conHien = s => s.trangThai !== 'xong' || !!s.ghiChu;

export function veChon(goc) {
  const d = kho.duLieu, dau = '<header class="top"><a class="chu" href="#/">‹ Kho video</a><h1 class="nho">Chọn sản phẩm</h1><span></span></header>';
  if (!d) { goc.innerHTML = dau + `<p class="cho">${esc(kho.matMang ? 'Không có mạng' : kho.loi || 'Đang tải sản phẩm…')}</p>`; return; }
  const gio = gioChuan(), ds = (d.sanPham || []).filter(conHien), nhom = new Map();
  for (const s of ds) { const n = ngayVN(s.lucLen); nhom.set(n, [...(nhom.get(n) || []), s]); }
  const nhac = kho.matMang ? 'Mất mạng. Đang hiện danh sách lần trước.'
    : kho.loi || (ds.some(s => s.trangThai === 'chon') && !(gio - (d.nhipTool?.luc || 0) < 5 * 60e3)
      ? 'Máy tính chưa mở tool. Sản phẩm đã chọn sẽ được làm khi tool mở lên.' : '');
  goc.innerHTML = dau + (nhac ? `<div class="nhac">${esc(nhac)}</div>` : '') + '<main class="ds">' +
    (ds.length ? [...nhom].map(([ma, ss]) => `<div class="day"><span>${tenNgay(ma, gio)} <small>${ss.length} sản phẩm</small></span></div>` + ss.map(hang).join('')).join('')
      : '<div class="trong"><b>Không còn sản phẩm nào để chọn</b>Tìm sản phẩm trong tool trên máy tính, kết quả sẽ tự hiện ở đây.</div>') + '</main>';
}

function hang(s) {
  const so = [s.gia != null && `${tien(Math.round(s.gia))}đ`, s.hoaHong != null && `hoa hồng ${tien(s.hoaHong)}%`, s.daBan != null && `đã bán ${tien(s.daBan)}`].filter(Boolean).join(' · ');
  const [chu, mau] = TT[s.trangThai] || [], khoa = dangGui.has(s.ma) ? 'disabled' : '';
  const nut = s.trangThai === 'moi' || s.trangThai === 'loi' ? `<button class="btn" data-lam="${s.ma}" ${khoa}>${s.trangThai === 'loi' ? 'Làm lại' : 'Làm video'}</button>`
    : s.trangThai === 'chon' ? `<button class="btn l" data-thoi="${s.ma}" ${khoa}>Bỏ chọn</button>` : '';
  return `<div class="sp"><div class="th">${s.coAnh ? `<img src="/anh-sp/${s.ma}?l=${s.lucLen}" alt="" loading="lazy" onerror="this.remove()">` : ''}</div>
    <div><b>${esc(s.ten)}</b><small>${so}</small>${chu ? `<small class="${mau}">${chu}${s.ghiChu ? ': ' + esc(s.ghiChu) : ''}</small>` : ''}
    <div class="nhanh"><a class="chu" href="https://shop.tiktok.com/view/product/${s.ma}?region=VN&locale=vi" target="_blank" rel="noopener noreferrer">Xem trên TikTok</a></div>${nut}</div></div>`;
}

export async function bamChon(e, veLai) {
  const b = e.target.closest('[data-lam],[data-thoi]');
  if (!b) return;
  const bat = !!b.dataset.lam, ma = b.dataset.lam || b.dataset.thoi;
  if (dangGui.has(ma)) return;
  dangGui.add(ma); b.disabled = true;
  try { await chonSP(ma, bat); bao(bat ? 'Đã chọn, máy tính sẽ làm video' : 'Đã bỏ chọn'); }
  catch (x) { bao(x.message || 'Chưa chọn được, thử lại'); }
  finally { dangGui.delete(ma); veLai(); }
}

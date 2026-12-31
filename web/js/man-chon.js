// Màn chọn sản phẩm: bấm "Làm video" thì tool trên máy tính nhận và làm.
import { $, bao, esc, hoi, ngayVN, tenNgay } from './tien-ich.js';
import { chonSP, gioChuan, guiLink, kho, xoaSP } from './kho.js';

const tien = n => n.toLocaleString('vi-VN');
const TT = { chon: ['Đang chờ máy tính làm', ''], dang_lam: ['Đang làm video', 'g'], xong: ['Đã có video', 'g'], loi: ['Chưa làm được', 'w'] };
const dangGui = new Set();
// Đã có video trên app thì ẩn. Còn ghi chú là video chưa lên được app, vẫn hiện để người dùng biết.
export const conHien = s => s.trangThai !== 'xong' || !!s.ghiChu;

// Phần dán link chỉ vẽ một lần, kẻo danh sách tự làm mới thì mất chữ đang dán.
const DAU = `<header class="top"><a class="chu" href="#/">‹ Kho video</a><h1 class="nho">Chọn sản phẩm</h1><span></span></header>
  <form class="dan-link"><label for="link-sp">Dán link sản phẩm TikTok để làm video</label>
  <div><input id="link-sp" type="text" inputmode="url" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="send" placeholder="https://vt.tiktok.com/…"><button class="btn">Làm video</button></div></form><div id="than-chon"></div>`;
export function veChon(goc) {
  if (!$('#than-chon', goc)) goc.innerHTML = DAU;
  $('#than-chon', goc).innerHTML = ruotChon();
}

export function ruotChon() {
  const d = kho.duLieu;
  if (!d) return `<p class="cho">${esc(kho.matMang ? 'Không có mạng' : kho.loi || 'Đang tải sản phẩm…')}</p>`;
  const gio = gioChuan(), ds = (d.sanPham || []).filter(conHien), nhom = new Map();
  for (const s of ds) { const n = ngayVN(s.lucLen); nhom.set(n, [...(nhom.get(n) || []), s]); }
  const nhac = kho.matMang ? 'Mất mạng. Đang hiện danh sách lần trước.'
    : kho.loi || (ds.some(s => s.trangThai === 'chon') && !toolMo(d, gio) ? 'Máy tính chưa mở tool. Sản phẩm đã chọn sẽ được làm khi tool mở lên.' : '');
  return (nhac ? `<div class="nhac">${esc(nhac)}</div>` : '') + '<main class="ds">' +
    (ds.length ? [...nhom].map(([ma, ss]) => `<div class="day"><span>${tenNgay(ma, gio)} <small>${ss.length} sản phẩm</small></span></div>` + ss.map(hang).join('')).join('')
      : '<div class="trong"><b>Không còn sản phẩm nào để chọn</b>Dán link ở trên, hoặc tìm sản phẩm trong tool trên máy tính.</div>') + '</main>';
}
// Tool không hỏi app trong lúc đang làm một video, nên có món đang làm cũng tính là tool đang mở.
const toolMo = (d, gio) => gio - (d.nhipTool?.luc || 0) < 5 * 60e3 || (d.sanPham || []).some(s => s.trangThai === 'dang_lam');

export async function guiForm(goc, veLai) {
  const o = $('#link-sp', goc), nut = $('.dan-link .btn', goc), link = o.value.trim();
  if (nut.disabled) return;
  if (!link) { bao('Dán link sản phẩm vào ô trước đã'); return o.focus(); }
  if (!kho.duLieu) return bao('App chưa tải xong, thử lại');
  nut.disabled = true; nut.textContent = 'Đang gửi…';
  try {
    if ((await guiLink(link)).daCoVideo) {
      if (!await hoi({ tieuDe: 'Sản phẩm này đã có video', chu: 'Làm thêm một video nữa sẽ tốn khoảng 2 lượt Muse.', dongY: 'Làm thêm', thoi: 'Thôi' })) return;
      await guiLink(link, true);
    }
    o.value = ''; o.blur();
    bao(toolMo(kho.duLieu, gioChuan()) ? 'Đã nhận link, máy tính sẽ làm video' : 'Đã nhận link, khi mở tool trên máy tính sẽ làm');
  } catch (x) { bao(x.message || 'Chưa gửi được, thử lại', 5000); }
  finally { nut.disabled = false; nut.textContent = 'Làm video'; veLai(); }
}

function hang(s) {
  const so = [s.gia != null && `${tien(Math.round(s.gia))}đ`, s.hoaHong != null && `hoa hồng ${tien(s.hoaHong)}%`, s.daBan != null && `đã bán ${tien(s.daBan)}`].filter(Boolean).join(' · ');
  const [chu, mau] = TT[s.trangThai] || [], khoa = dangGui.has(s.ma) ? 'disabled' : '';
  const nut = s.trangThai === 'moi' || s.trangThai === 'loi' ? `<button class="btn" data-lam="${s.ma}" ${khoa}>${s.trangThai === 'loi' ? 'Làm lại' : 'Làm video'}</button>`
    : s.trangThai === 'chon' ? `<button class="btn l" data-thoi="${s.ma}" ${khoa}>Bỏ chọn</button>` : '';
  return `<div class="sp"><div class="th">${s.coAnh ? `<img src="/anh-sp/${s.ma}?l=${s.lucLen}" alt="" loading="lazy" onerror="this.remove()">` : ''}</div>
    <div><b>${esc(s.ten)}</b><small>${so}</small>${chu ? `<small class="${mau}">${chu}${s.ghiChu ? ': ' + esc(s.ghiChu) : ''}</small>` : ''}
    <div class="nhanh"><a class="chu" href="https://shop.tiktok.com/view/product/${s.ma}?region=VN&locale=vi" target="_blank" rel="noopener noreferrer">Xem trên TikTok</a>${s.trangThai === 'dang_lam' ? '' : `<button class="chu xoa" data-xoa="${s.ma}" aria-label="Xoá ${esc(s.ten)}" ${khoa}>Xoá</button>`}</div>${nut}</div></div>`;
}

export async function bamChon(e, veLai) {
  const b = e.target.closest('[data-lam],[data-thoi],[data-xoa]');
  if (!b) return;
  const bat = !!b.dataset.lam, ma = b.dataset.lam || b.dataset.thoi || b.dataset.xoa;
  if (dangGui.has(ma)) return;
  dangGui.add(ma); b.disabled = true;
  try {
    if (b.dataset.xoa) { await xoaSP(ma); bao('Đã xoá sản phẩm khỏi danh sách'); }
    else { await chonSP(ma, bat); bao(bat ? 'Đã chọn, máy tính sẽ làm video' : 'Đã bỏ chọn'); }
  }
  catch (x) { bao(x.message || 'Chưa làm được, thử lại'); }
  finally { dangGui.delete(ma); veLai(); }
}

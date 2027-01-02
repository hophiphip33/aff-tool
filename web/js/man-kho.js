// Màn 1: kho video.
import { $, esc, bao, captionDay, chep, chiaLuot, gioVN, hoi, ngayVN, sapHet, tenNgay } from './tien-ich.js';
import { kho, gioChuan, sua, taiKho, xoa } from './kho.js';
import { biKhoa, canKiem } from './man-kiem.js';
import * as anh from './luu-anh.js';
import { boLoi, khungThem, moChon, veThem } from './them-video.js';

let tab = 'chua', luotXong = 0, dangLuu = false, dangXoa = false;
const chonTay = new Map(); // id -> true/false khi Hưng tự bấm; không có thì theo mặc định
const TAB = { chua: ['Chưa đăng', v => !v.lucDang], da: ['Đã đăng', v => v.lucDang], het: ['Tất cả', () => true] };

const hien = () => kho.duLieu.videos.filter(TAB[tab][1]);
const duocChon = v => chonTay.get(v.id) ?? (!v.lucTai && !v.lucDang && !biKhoa(v)); // chưa kiểm tra thì không chọn sẵn
const daChon = () => hien().filter(duocChon);
const daMo = () => daChon().filter(v => !biKhoa(v)); // chỉ video đã kiểm tra mới được lưu; xóa thì video nào cũng được

export function veKho(goc) {
  const { duLieu: d } = kho;
  if (!d) {
    goc.innerHTML = dau() + (kho.matMang || kho.loi
      ? `<div class="trong"><b>${kho.matMang ? 'Không có mạng' : 'Chưa mở được kho'}</b>${esc(kho.loi || 'Kiểm tra Wi-Fi hoặc 4G rồi thử lại.')}<button class="btn" data-viec="tai-lai">Thử lại</button></div>`
      : '<p class="cho">Đang mở kho video…</p>');
    return;
  }
  const gio = gioChuan(), ds = hien();
  const nhom = Map.groupBy ? Map.groupBy(ds, v => ngayVN(v.lucLen)) : ds.reduce((m, v) => m.set(ngayVN(v.lucLen), [...(m.get(ngayVN(v.lucLen)) || []), v]), new Map());
  goc.innerHTML = dau() + khungThem() +
    `<div class="tabs" role="tablist">${Object.entries(TAB).map(([k, [ten, loc]]) => `<button role="tab" data-tab="${k}" aria-selected="${k === tab}">${ten} ${d.videos.filter(loc).length}</button>`).join('')}</div>` +
    loiKiem(d) + loiSP(d) + nhac(d) + '<main class="ds">' +
    (ds.length ? [...nhom].map(([ma, vs]) => {
      const het = vs.every(duocChon);
      return `<div class="day"><span>${tenNgay(ma, gio)} <small>${vs.length} video</small></span><button class="chu" data-ngay="${ma}">${het ? 'Bỏ chọn' : 'Chọn hết'}</button></div>` + vs.map(v => hang(v, gio)).join('');
    }).join('') : trong(d)) + '</main><div class="bar" id="bar" hidden><div></div></div>';
  veThem();
  dungLaiAnh(goc);
  chuanBi();
}

const dau = () => '<header class="top"><h1>App Up Video</h1><a class="chu" href="#/cai-dat">Cài đặt</a></header>';

function loiKiem(d) {
  const ds = canKiem(d.videos), n = ds.length, nghi = ds.filter(v => v.canhBao).length;
  return n ? `<a class="loi-sp kiem-ngay" href="#/kiem"><b>Kiểm tra ${n} video trước khi đăng</b><span>${nghi ? `${nghi} video máy nghi ngờ` : 'Kiểm tra'} ›</span></a>` : '';
}

// Lối vào màn chọn sản phẩm; có sản phẩm mới hay đang làm thì ghi rõ.
function loiSP(d) {
  const ds = d.sanPham || [], dem = t => ds.filter(s => t.includes(s.trangThai)).length, moi = dem(['moi']), lam = dem(['chon', 'dang_lam']);
  const chu = [moi && `${moi} sản phẩm mới`, lam && `${lam} đang làm`].filter(Boolean).join(', ');
  return `<a class="loi-sp" href="#/chon"><b>Chọn sản phẩm làm video</b><span>${chu || 'Chưa có sản phẩm mới'} ›</span></a>`;
}

function nhac(d) {
  const n = [];
  if (kho.matMang) n.push('Mất mạng. Đang hiện danh sách lần trước.');
  if (kho.loi) n.push(kho.loi);
  if (d.kho.dung > d.kho.tran * 0.9) n.push('Kho sắp đầy, xoá bớt video đã đăng để có chỗ cho video mới.');
  if (d.nhip?.loi?.length) n.push(`Máy Windows chưa gửi được: ${d.nhip.loi.join('; ')}`);
  return n.map(x => `<div class="nhac">${esc(x)}</div>`).join('');
}

function trong(d) {
  if (!d.videos.length) return '<div class="trong"><b>Chưa có video nào</b>Bấm “+ Thêm video” ở trên, hoặc bỏ video Muse vào thư mục “video ai” trên máy Windows.</div>';
  return tab === 'chua' ? '<div class="trong"><b>Đã đăng hết</b>Video mới sẽ tự hiện ở đây.</div>' : '<div class="trong"><b>Chưa đăng video nào</b>Mở một video rồi bấm “Đã đăng”.</div>';
}

// Dùng lại ảnh đã tải, kẻo mỗi lần vẽ lại danh sách ảnh bị chớp.
const anhNho = new Map();
function dungLaiAnh(goc) {
  const con = new Set(kho.duLieu.videos.map(v => v.id));
  for (const id of anhNho.keys()) if (!con.has(id)) anhNho.delete(id);
  for (const moi of goc.querySelectorAll('img[data-anh]')) {
    const cu = anhNho.get(moi.dataset.anh);
    if (cu?.complete && cu.naturalWidth) moi.replaceWith(cu); else anhNho.set(moi.dataset.anh, moi);
  }
}

function hang(v, gio) {
  const het = sapHet(v, gio), chon = duocChon(v);
  const dong = [gioVN(v.lucLen), v.lucDang ? '<span class="g">Đã đăng</span>' : v.lucTai ? '<span class="g">Đã tải</span>' : 'chưa tải', v.maSP && (v.doiChieu === 'dung' ? '<span class="g">Đúng sản phẩm</span>' : `<span class="w">${v.doiChieu ? 'Sai sản phẩm' : v.canhBao ? 'Máy nghi sai sản phẩm' : 'Chưa kiểm tra'}</span>`), het && `<span class="w">${het}</span>`].filter(Boolean).join(' · ');
  return `<div class="it${v.soAnhSP ? ' cap2' : ''}">${v.soAnhSP ? `<button class="th sp-that" data-mo="${v.id}" tabindex="-1" aria-hidden="true"><img src="/anh-dc/${v.id}/0" alt="" loading="lazy" onerror="this.remove()"></button>` : ''}<button class="th" data-mo="${v.id}" tabindex="-1" aria-hidden="true">${v.coAnh ? `<img data-anh="${v.id}" src="/anh/${v.id}" alt="" loading="lazy" onerror="this.replaceWith('▶')">` : '▶'}</button><button class="mo" data-mo="${v.id}"><b>${esc(v.ten)}</b><small>${dong}</small></button>` +
    `<div class="nhanh">${v.link ? `<a class="chu" href="${esc(v.link)}" target="_blank" rel="noopener noreferrer">Mở TikTok</a>` : ''}<button class="chu" data-cap="${v.id}">Chép caption</button></div>` +
    `<button class="ck" role="checkbox" aria-checked="${chon}" aria-label="Chọn ${esc(v.ten)}" data-chon="${v.id}"><i>${chon ? '✓' : ''}</i></button></div>`;
}

/* ---------- lưu theo lượt ---------- */
let hen;
function chuanBi() {
  const luot = chiaLuot(daMo());
  clearTimeout(hen);
  // Chờ một nhịp để Hưng chọn xong rồi mới tải, đỡ tốn mạng.
  hen = setTimeout(() => anh.canCo(luot[0] || []), 500);
  veBar();
}
export const dungTaiKho = () => clearTimeout(hen);

export function veBar() {
  const bar = $('#bar');
  if (!bar) return;
  const chon = daChon(), luot = chiaLuot(chon.filter(v => !biKhoa(v))), nay = luot[0] || [], chan = chon.filter(biKhoa).length, khoa = [dangXoa, ...chon.map(v => v.id)].join();
  bar.hidden = !chon.length;
  if (!chon.length) return;
  const t = anh.trangThai(nay), n = nay.length, chay = $('.day-len', bar);
  // Đang tải thì chỉ nhích thanh, không dựng lại nút.
  if (chay && !t.xong && !t.hong && bar.dataset.n === khoa) {
    chay.style.width = (t.phan * 100).toFixed(1) + '%';
    $('.ruot', bar).textContent = `Đang chuẩn bị ${n} video, ${Math.floor(t.phan * 100)}%`;
    return;
  }
  bar.dataset.n = khoa;
  const nutXoa = `<button class="btn l do" data-viec="xoa" aria-label="Xóa ${chon.length} video đã chọn" ${dangLuu || dangXoa ? 'disabled' : ''}>${dangXoa ? 'Đang xóa' : `Xóa ${chon.length}`}</button>`;
  bar.firstElementChild.innerHTML = '<div class="doi">' + (!n ? '<a class="btn" href="#/kiem">Kiểm tra trước khi lưu</a>' : t.hong && !dangLuu
    ? '<button class="btn" data-viec="thu-lai">Tải bị lỗi, bấm để thử lại</button>'
    : t.xong ? `<button class="btn" data-viec="luu" ${dangLuu || dangXoa ? 'disabled' : ''}>Lưu ${n} video vào Ảnh</button>`
      : `<button class="btn" disabled><span class="day-len" style="width:${(t.phan * 100).toFixed(1)}%"></span><span class="ruot">Đang chuẩn bị ${n} video, ${Math.floor(t.phan * 100)}%</span></button>`) + nutXoa + '</div>' +
    (n && chan ? `<small>${chan} video chưa kiểm tra hoặc sai sẽ không được lưu</small>` : '') +
    (luot.length + luotXong > 1 ? `<small>Lượt ${luotXong + 1} trong ${luotXong + luot.length}</small>` : '');
}

async function luuLuot(veLai) {
  const nay = chiaLuot(daMo())[0];
  if (!nay || dangLuu) return;
  dangLuu = true;
  try {
    if (await anh.luu(nay) === 'thoi') return bao('Chưa lưu. Bấm lại rồi chọn “Lưu video”');
    let hong = 0;
    const ghi = Promise.all(nay.map(v => {
      chonTay.set(v.id, false);
      return sua(v.id, { daTai: true }).catch(() => { hong++; });
    }));
    luotXong = chiaLuot(daMo()).length ? luotXong + 1 : 0;
    bao(`Đã lưu ${nay.length} video`);
    dangLuu = false; veLai();
    await ghi;
    if (hong) bao(`Đã lưu, nhưng ${hong} video chưa đánh dấu được`);
  } catch (e) { bao(e.message || 'Chưa lưu được, thử lại'); }
  finally { dangLuu = false; veLai(); }
}

async function xoaChon(veLai) {
  const ds = daChon(), n = ds.length;
  if (!n || dangLuu || dangXoa) return;
  const ten = ds.slice(0, 3).map(v => v.ten).join(', ') + (n > 3 ? ` và ${n - 3} video khác` : '');
  if (!await hoi({ tieuDe: `Xóa ${n} video?`, chu: `${ten}. Video sẽ biến mất khỏi app, file gốc vẫn còn.`, dongY: `Xóa ${n} video`, thoi: 'Giữ lại' })) return;
  dangXoa = true; veBar();
  let hong = 0;
  try { await Promise.all(ds.map(v => xoa(v.id).then(() => chonTay.delete(v.id), () => { hong++; }))); }
  finally { dangXoa = false; luotXong = 0; veLai(); }
  bao(hong ? `Đã xóa ${n - hong} video, còn ${hong} video chưa xóa được. Thử lại nhé` : `Đã xóa ${n} video khỏi app`);
}

export async function bamKho(e, veLai) {
  const b = e.target.closest('button');
  if (!b) return;
  const { mo, chon, ngay, viec } = b.dataset;
  if (mo) location.hash = '#/xem/' + mo;
  else if (b.dataset.cap) { try { await chep(captionDay(kho.duLieu.videos.find(v => v.id === b.dataset.cap)), 'Đã chép caption'); } catch (x) { bao(x.message || 'Chưa chép được'); } }
  else if (b.dataset.tab) { tab = b.dataset.tab; luotXong = 0; veLai(); scrollTo(0, 0); }
  else if (chon) { const v = kho.duLieu.videos.find(x => x.id === chon); chonTay.set(chon, !duocChon(v)); veLai(); }
  else if (ngay) { const vs = hien().filter(v => ngayVN(v.lucLen) === ngay), het = vs.every(duocChon); vs.forEach(v => chonTay.set(v.id, !het)); veLai(); }
  else if (viec === 'luu') await luuLuot(veLai);
  else if (viec === 'xoa') await xoaChon(veLai);
  else if (viec === 'them') moChon();
  else if (viec === 'bo-loi') boLoi();
  else if (viec === 'thu-lai') anh.thuLai();
  else if (viec === 'tai-lai') { await taiKho(); veLai(); }
}

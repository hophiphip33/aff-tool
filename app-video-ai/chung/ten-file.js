// Đọc tên file Muse: <mã sản phẩm>_<giờphút>_<tên không dấu>_10s (1).mp4
import { CUM, TU, GIU, LO_LUNG } from './tu-dien.js';

export const boDau = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D');

const CUT = 38; // Muse cắt tên ở khoảng 40 ký tự
const cum = new Map(CUM.trim().split(/[|\n]/).map(s => s.trim()).filter(Boolean).map(s => [boDau(s), s]));
const tu = new Map(TU.trim().split(/\s+/).map(s => [boDau(s), s]).reverse()); // trùng thì lấy từ ghi trước
const giu = new Set(GIU.split(/\s+/));
const loLung = new Set(LO_LUNG.split(/\s+/));
const DAI_NHAT = 4;

export function themDau(ma) {
  const t = ma.toLowerCase().split(/[_\s]+/).filter(Boolean);
  let khuc = [];
  for (let i = 0; i < t.length;) {
    let n = Math.min(DAI_NHAT, t.length - i);
    while (n > 1 && !cum.has(t.slice(i, i + n).join(' '))) n--;
    const goc = t.slice(i, i + n).join(' ');
    khuc.push({ goc, chu: n > 1 || cum.has(goc) ? cum.get(goc) : motTu(goc), la: n === 1 && !tu.has(goc) && !giu.has(goc) && !cum.has(goc) });
    i += n;
  }
  if (ma.length >= CUT) {
    const cuoi = khuc.at(-1);
    if (khuc.length > 2 && cuoi.la && !/^\d+$/.test(cuoi.goc)) khuc.pop();
    while (khuc.length > 2 && loLung.has(khuc.at(-1).goc)) khuc.pop();
  }
  const s = khuc.map(k => k.chu).join(' ');
  return s ? s[0].toUpperCase() + s.slice(1) : '';
}

function motTu(w) {
  if (tu.has(w)) return vietHoaNuoc(tu.get(w));
  if (giu.has(w) || /^\d/.test(w)) return w;
  return w.length <= 3 ? w.toUpperCase() : w[0].toUpperCase() + w.slice(1); // tên hãng
}
const vietHoaNuoc = w => (w === 'hàn' || w === 'việt' ? w[0].toUpperCase() + w.slice(1) : w);
for (const [k, v] of cum) if (/^(hàn quốc|nhật bản|việt nam)$/.test(v)) cum.set(k, v.replace(/(^| )(\p{L})/gu, (_, a, b) => a + b.toUpperCase()));

export function docTenFile(file) {
  const goc = file.replace(/\.[^.]+$/, '').replace(/\s*\(\d+\)$/, '').trim();
  const m = /^(\d{15,})_/.exec(goc);
  const ma = goc.replace(/^\d{15,}_(\d+_)?/, '').replace(/_\d+s$/i, '').replace(/_catghep$/i, '').replace(/^_+|_+$/g, '');
  // Tên đã có dấu sẵn thì giữ nguyên.
  const ten = /[^\x00-\x7f]/.test(ma) ? ma.replace(/_+/g, ' ') : themDau(ma);
  return { maSP: m ? m[1] : null, ten: ten || goc, ma };
}

export const linkSP = maSP => (maSP ? `https://shop.tiktok.com/view/product/${maSP}?region=VN&locale=vi` : null);

const LOAI = ['ao_so_mi', 'ao_khoac', 'ao_thun', 'ao_phong', 'ao_polo', 'ao_len', 'ao_hoodie', 'quan_jean', 'quan_jogger', 'quan_short', 'quan_sot', 'quan_kaki', 'quan_tui_hop', 'quan_au', 'quan_dui', 'bo_quan_ao', 'bo_do', 'chan_vay'];
export const laDoBe = ma => /(^|_)(be_(trai|gai)|tre_em|cho_be|em_be)(_|$)/.test(boDau(ma).toLowerCase());

export function taoHashtag(ma, caiDat) {
  const s = '_' + boDau(ma).toLowerCase().replace(/[\s_]+/g, '_') + '_';
  const loai = LOAI.map(l => [s.indexOf(`_${l}_`), l]).filter(x => x[0] >= 0).sort((a, b) => a[0] - b[0])[0];
  const the = [loai && '#' + loai[1].replace(/_/g, ''), ...(laDoBe(ma) ? caiDat.hashtagBe : caiDat.hashtag).split(/\s+/)];
  return [...new Set(the.filter(Boolean))].join(' ');
}

export const taoCaption = (mau, ten) => mau.replaceAll('{tên sản phẩm}', () => ten);

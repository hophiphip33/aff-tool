// Khởi động, chuyển màn, tự làm mới.
import { $ } from './tien-ich.js';
import { kho, taiKho } from './kho.js';
import * as anh from './luu-anh.js';
import * as catMay from './cat-may.js';
import * as them from './them-video.js';
import { bamKho, dungTaiKho, veBar, veKho } from './man-kho.js';
import { bamXem, luuSua, veNutLuu, veSua, veXem } from './man-video.js';
import { bamKiem, veKiem } from './man-kiem.js';
import { bamChon, guiForm, veChon } from './man-chon.js';
import { bamCaiDat, guiCaiDat, veBanCat, veCaiDat } from './man-cai-dat.js';

const goc = $('#app');
let man = '', id = '', cuonKho = 0;
const docHash = () => { const [, m = '', i = ''] = location.hash.split('/'); return [['xem', 'sua', 'chon', 'kiem', 'cai-dat'].includes(m) ? m : '', i]; };

function ve() {
  if (man === 'xem' || man === 'sua') { if (!kho.duLieu) goc.innerHTML = '<p class="cho">Đang mở video…</p>'; else (man === 'xem' ? veXem : veSua)(goc, id); }
  else if (man === 'chon') veChon(goc);
  else if (man === 'kiem') veKiem(goc);
  else if (man === 'cai-dat') veCaiDat(goc);
  else veKho(goc);
}

function chuyen() {
  if (!man) cuonKho = scrollY;
  [man, id] = docHash();
  if (man) dungTaiKho();
  goc.replaceChildren();
  ve();
  scrollTo(0, man ? 0 : cuonKho);
}

// Đang gõ ở màn sửa hay cài đặt thì không vẽ lại, kẻo mất chữ.
let truoc = '';
async function lamMoi() {
  const chuaCo = !kho.duLieu;
  await taiKho();
  const nay = JSON.stringify([kho.duLieu && { ...kho.duLieu, gio: 0 }, kho.matMang, kho.loi, Math.floor(Date.now() / 60e3)]);
  if (nay === truoc) return;
  truoc = nay;
  if (chuaCo || man === '' || man === 'xem' || man === 'chon' || man === 'kiem') ve();
}

goc.addEventListener('click', e => { if (man === '') bamKho(e, ve); else if (man === 'xem') bamXem(e, id, ve); else if (man === 'chon') bamChon(e, ve); else if (man === 'kiem') bamKiem(e, ve); else if (man === 'cai-dat') bamCaiDat(e); });
goc.addEventListener('submit', e => { e.preventDefault(); if (man === 'sua') luuSua(goc, id); else if (man === 'chon') guiForm(goc, () => { if (man === 'chon') ve(); }); else guiCaiDat(goc); });
anh.khiDoi(() => (man === 'xem' ? veNutLuu(id) : man === '' && veBar()));
catMay.khiDoi(() => { if (man === 'cai-dat') veBanCat(); });
them.khiDoi(coMoi => { if (man === '') them.veThem(); if (coMoi) lamMoi(); });
addEventListener('hashchange', chuyen);
addEventListener('online', lamMoi);
addEventListener('offline', lamMoi);
document.addEventListener('visibilitychange', () => { if (!document.hidden) lamMoi(); });
setInterval(() => { if (!document.hidden) lamMoi(); }, 30000);

chuyen();
lamMoi();
if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});

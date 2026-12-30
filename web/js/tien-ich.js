// Hàm nhỏ dùng chung, không đụng tới máy chủ.
export const $ = (s, goc = document) => goc.querySelector(s);
export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);

const VN = 'Asia/Ho_Chi_Minh';
const fNgay = new Intl.DateTimeFormat('en-CA', { timeZone: VN, year: 'numeric', month: '2-digit', day: '2-digit' });
const fGio = new Intl.DateTimeFormat('vi-VN', { timeZone: VN, hour: '2-digit', minute: '2-digit', hour12: false });
export const ngayVN = t => fNgay.format(t);
export const gioVN = t => fGio.format(t);
export function tenNgay(ma, gio) {
  if (ma === ngayVN(gio)) return 'Hôm nay';
  if (ma === ngayVN(gio - 86400e3)) return 'Hôm qua';
  const [y, m, d] = ma.split('-');
  return `${d}/${m}/${y}`;
}
export const lucNao = (t, gio) => `${gioVN(t)} ${tenNgay(ngayVN(t), gio).toLowerCase()}`;

const GIO = 3600e3;
export function sapHet(v, gio) {
  const con = v.hetHan - gio;
  if (con > 12 * GIO) return null;
  return con < GIO ? `Tự xóa sau ${Math.max(1, Math.ceil(con / 60e3))} phút` : `Tự xóa sau ${Math.floor(con / GIO)} giờ`;
}

// Chia video đã chọn thành từng lượt, vì iPhone nhận tối đa một số video mỗi lần chia sẻ.
export const TOI_DA = 10, TOI_DA_BYTE = 150 * 1048576;
export function chiaLuot(ds) {
  const luot = [];
  let nay = [], nang = 0;
  for (const v of ds) {
    if (nay.length && (nay.length >= TOI_DA || nang + v.co > TOI_DA_BYTE)) { luot.push(nay); nay = []; nang = 0; }
    nay.push(v); nang += v.co;
  }
  if (nay.length) luot.push(nay);
  return luot;
}

export const captionDay = v => [v.caption, v.hashtag].filter(Boolean).join(' ');

let hen;
export function bao(chu, ms = 2600) {
  const el = $('#bao');
  el.textContent = chu; el.classList.add('hien');
  clearTimeout(hen); hen = setTimeout(() => el.classList.remove('hien'), ms);
}

export async function chep(chu, xong) {
  try { await navigator.clipboard.writeText(chu); }
  catch {
    const t = document.createElement('textarea');
    t.value = chu; t.style.cssText = 'position:fixed;top:0;opacity:0';
    document.body.append(t); t.select();
    const ok = document.execCommand('copy');
    t.remove();
    if (!ok) return bao('Không chép được, giữ vào chữ để chép tay');
  }
  bao(xong);
}

export function hoi({ tieuDe, chu, dongY, thoi }) {
  const d = $('#hoi');
  d.innerHTML = `<h2 id="hoi-tieu-de">${esc(tieuDe)}</h2><p>${esc(chu)}</p><button class="btn" value="co">${esc(dongY)}</button><button class="btn l" value="khong">${esc(thoi)}</button>`;
  return new Promise(tra => {
    d.returnValue = '';
    d.onclick = e => { const b = e.target.closest('button'); if (b) d.close(b.value); else if (e.target === d) d.close(''); };
    d.onclose = () => tra(d.returnValue === 'co');
    d.showModal();
  });
}

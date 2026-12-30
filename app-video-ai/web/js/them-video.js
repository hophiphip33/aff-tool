// Thêm video ngay trong app: chọn file rồi gửi từng video một.
import { $, esc } from './tien-ich.js';
import { goi } from './kho.js';

const TOI_DA_MB = 100;
let nghe = () => {}, cho = [], tong = 0, thu = 0, phan = 0, dang = false, loi = [];
export const khiDoi = f => { nghe = f; };
export const dangThem = () => dang;

// Ô chọn file nằm ngoài phần hay vẽ lại, kẻo đang chọn video thì mất.
const o = document.createElement('input');
Object.assign(o, { type: 'file', multiple: true, accept: 'video/mp4,video/quicktime,.mp4,.mov,.m4v', hidden: true, id: 'o-them' });
document.body.append(o);
o.addEventListener('change', () => { const ds = [...o.files]; o.value = ''; if (ds.length) them(ds); });
export const moChon = () => o.click();
export const boLoi = () => { loi = []; nghe(false); };

export const khungThem = () => '<div class="them" id="them"></div>';
export function veThem() {
  const g = $('#them');
  if (!g) return;
  const chu = `Đang thêm video ${thu} trong ${tong}, ${Math.floor(phan * 100)}%`, day = $('.day-len', g);
  if (dang && day) { day.style.width = (phan * 100).toFixed(1) + '%'; $('.ruot', g).textContent = chu; }
  else g.innerHTML = dang
    ? `<button class="btn" disabled><span class="day-len" style="width:${(phan * 100).toFixed(1)}%"></span><span class="ruot">${chu}</span></button><small>Giữ app mở tới khi xong</small>`
    : '<button class="btn l do" data-viec="them">+ Thêm video</button>' +
      (loi.length ? `<div class="nhac loi" role="alert">${loi.map(esc).join('<br>')}<button class="chu" data-viec="bo-loi">Đã hiểu</button></div>` : '');
}

async function them(ds) {
  cho.push(...ds); tong += ds.length;
  if (dang) return veThem();
  dang = true; loi = [];
  while (cho.length) {
    const f = cho.shift();
    thu++; phan = 0; nghe(false);
    try { await guiMot(f); } catch (e) { loi.push(`${f.name}: ${e.message || 'chưa gửi được'}`); }
    nghe(true);
  }
  dang = false; tong = thu = 0;
  nghe(true);
}

async function guiMot(f) {
  if (!/\.(mp4|mov|m4v)$/i.test(f.name)) throw new Error('không phải video MP4 hoặc MOV');
  if (f.size > TOI_DA_MB * 1048576) throw new Error(`lớn hơn ${TOI_DA_MB} MB`);
  let b;
  try { b = await f.arrayBuffer(); } catch { throw new Error('không đọc được file'); }
  const bam = [...new Uint8Array(await crypto.subtle.digest('SHA-256', b))].map(x => x.toString(16).padStart(2, '0')).join('');
  const { id, soDoan, coDoan, daCo } = await goi('them/bat-dau', 'POST', { bam, tenFile: f.name, dungLuong: f.size });
  if (daCo) throw new Error('đã có trong app');
  for (let i = 0; i < soDoan; i++) {
    const doan = b.slice(i * coDoan, (i + 1) * coDoan);
    await guiLai(() => dayLen(`them/doan/${id}/${i}`, doan, da => { phan = Math.min(0.99, (i * coDoan + da) / f.size); veThem(); }));
  }
  // Không lấy được ảnh nhỏ thì video vẫn lên bình thường.
  try { const a = await anhNho(f); if (a) await dayLen(`them/anh/${id}`, a); } catch { /* bỏ qua */ }
  await guiLai(() => goi(`them/xong/${id}`, 'POST', {}));
  phan = 1;
}

async function guiLai(viec) {
  for (let lan = 1; ; lan++) {
    try { return await viec(); }
    catch (e) { if (lan >= 3 || (e.ma >= 400 && e.ma < 500)) throw e; await new Promise(r => setTimeout(r, 1500 * lan)); }
  }
}

function dayLen(duong, than, tien) {
  return new Promise((xong, hong) => {
    const x = new XMLHttpRequest();
    x.open('PUT', '/api/' + duong); x.timeout = 180000;
    if (tien) x.upload.onprogress = e => tien(e.loaded);
    x.onload = () => {
      if (x.status === 200) return xong();
      let chu; try { chu = JSON.parse(x.responseText).loi; } catch { /* không phải JSON */ }
      hong(Object.assign(new Error(chu || 'máy chủ gặp lỗi'), { ma: x.status }));
    };
    x.onerror = x.ontimeout = () => hong(new Error('mất mạng, chọn lại video để gửi tiếp'));
    x.send(than);
  });
}

function anhNho(f) {
  return new Promise(xong => {
    const v = document.createElement('video'), u = URL.createObjectURL(f);
    const het = b => { clearTimeout(hen); URL.revokeObjectURL(u); v.removeAttribute('src'); xong(b); };
    const hen = setTimeout(() => het(null), 8000);
    v.muted = true; v.playsInline = true; v.preload = 'auto';
    v.onerror = () => het(null);
    v.onloadeddata = () => { v.currentTime = Math.min(0.5, (v.duration || 1) / 2); };
    v.onseeked = () => {
      try {
        const c = document.createElement('canvas'), tl = Math.min(1, 480 / Math.max(v.videoWidth, v.videoHeight));
        c.width = Math.round(v.videoWidth * tl); c.height = Math.round(v.videoHeight * tl);
        c.getContext('2d').drawImage(v, 0, 0, c.width, c.height);
        c.toBlob(het, 'image/jpeg', 0.8);
      } catch { het(null); }
    };
    v.src = u; v.load();
  });
}

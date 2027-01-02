// Màn 2 (xem và đăng), màn 3 (sửa), màn 4 (xác nhận xóa).
import { $, esc, bao, captionDay, chep, hoi, lucNao, sapHet } from './tien-ich.js';
import { chonSP, gioChuan, kho, sua, tim, xoa } from './kho.js';
import { biKhoa } from './man-kiem.js';
import * as anh from './luu-anh.js';

const KHONG_CON = '<header class="top"><a class="chu" href="#/">‹ Kho video</a></header><div class="trong"><b>Video này không còn</b>Có thể đã hết hạn hoặc vừa bị xóa.</div>';
let dangLuu = false;

// Ảnh sản phẩm thật, bấm để xem ảnh khác. Chưa có ảnh thì trả rỗng.
export const anhThat = v => (v.soAnhSP ? `<button class="that" data-viec="doi-anh" data-i="0" aria-label="Ảnh sản phẩm, bấm để xem ảnh khác"><img src="/anh-dc/${v.id}/0" alt="Ảnh sản phẩm thật"><small>Sản phẩm thật${v.soAnhSP > 1 ? ` 1/${v.soAnhSP}, bấm đổi ảnh` : ''}</small></button>` : '');
export function doiAnh(e, v) {
  const b = e.target.closest('.that'), i = (Number(b.dataset.i) + 1) % v.soAnhSP;
  b.dataset.i = i; $('img', b).src = `/anh-dc/${v.id}/${i}`;
  if (v.soAnhSP > 1) $('small', b).textContent = `Sản phẩm thật ${i + 1}/${v.soAnhSP}, bấm đổi ảnh`;
}

export function veXem(goc, id) {
  const v = tim(id);
  if (!v) { goc.innerHTML = KHONG_CON; return; }
  // Chỉ dựng trình phát một lần, kẻo đang xem bị giật về đầu.
  if (goc.querySelector('video')?.dataset.id !== id) {
    const nguon = anh.nguonPhat(id);
    goc.innerHTML = `<header class="top"><a class="chu" href="#/">‹ Kho video</a><a class="chu" href="#/sua/${id}">Sửa</a></header>
      <main class="xem"><div class="${v.soAnhSP ? 'canh' : ''}">${anhThat(v)}<video data-id="${id}" ${nguon && `src="${nguon}"`} ${v.coAnh ? `poster="/anh/${id}"` : ''} controls playsinline preload="metadata"></video></div><div id="duoi"></div></main>`;
    const phim = $('video', goc);
    phim.addEventListener('error', () => { if (phim.src.startsWith('blob:')) phim.src = '/video/' + id; });
  }
  const het = sapHet(v, gioChuan());
  $('#duoi').innerHTML = `${khungDoiChieu(v)}<h2>${esc(v.ten)}</h2>
    <div class="tt">${v.lucTai ? '<span class="g">Đã tải</span><button class="chu" data-viec="bo-tai">Bỏ dấu đã tải</button>' : '<span>Chưa tải</span>'}${v.lucDang ? `<span class="g">Đã đăng ${lucNao(v.lucDang, gioChuan())}</span>` : ''}${het ? `<span class="w">${het}</span>` : ''}</div>
    <div class="cap">${esc(captionDay(v)) || 'Chưa có caption'}</div>
    <div class="two"><button class="btn" id="luu" data-viec="luu"></button><button class="btn" data-viec="caption">Chép caption</button></div>
    ${v.link ? `<div class="two"><a class="btn l" href="${esc(v.link)}" target="_blank" rel="noopener noreferrer">Mở TikTok</a><button class="btn l" data-viec="link" ${biKhoa(v) ? 'disabled' : ''}>Chép link</button></div>` : ''}
    <div class="two"><button class="btn k" data-viec="dang">${v.lucDang ? 'Bỏ dấu đã đăng' : 'Đã đăng'}</button><button class="btn l do" data-viec="xoa">Xóa</button></div>`;
  anh.canXem(v);
  veNutLuu(id);
}

// Người dùng tự nhìn ảnh thật và video rồi quyết.
function khungDoiChieu(v) {
  if (!v.maSP && !v.soAnhSP) return '';
  if (v.doiChieu) return `<div class="tt"><span class="${v.doiChieu === 'dung' ? 'g' : 'w'}">${v.doiChieu === 'dung' ? 'Đã đối chiếu: đúng sản phẩm' : 'Đã đối chiếu: sai sản phẩm'}</span><button class="chu" data-viec="dc-lai">Đối chiếu lại</button></div>`;
  return `<section class="dc"><b>Video có đúng sản phẩm không?</b><p>${v.canhBao ? `<span class="w">Máy thấy nghi ngờ: ${esc(v.canhBao)}</span><br>` : ''}So kiểu dáng, màu, chữ và hình in, túi, khóa, cổ áo. Bấm “Đúng sản phẩm” thì mới lưu được.</p>
    <div class="two"><button class="btn" data-viec="dc-dung">Đúng sản phẩm</button><button class="btn l do" data-viec="dc-sai">Sai sản phẩm</button></div></section>`;
}

export async function baoSai(v, veLai) {
  const s = (kho.duLieu.sanPham || []).find(x => x.ma === v.maSP), lam = s && ['moi', 'loi', 'xong'].includes(s.trangThai);
  await sua(v.id, { doiChieu: 'sai' });
  veLai();
  if (!lam) return bao('Đã ghi là sai sản phẩm');
  if (!await hoi({ tieuDe: 'Làm lại video này?', chu: 'Máy tính sẽ làm lại từ đầu, tốn thêm khoảng 2 lượt Muse. Video sai vẫn còn, muốn bỏ thì bấm Xóa.', dongY: 'Làm lại', thoi: 'Không làm lại' })) return;
  await chonSP(s.ma, true);
  bao('Đã chọn làm lại');
}

export function veNutLuu(id) {
  const b = $('#luu'), v = tim(id);
  if (!b || !v) return;
  const phim = $('video');
  if (phim && !phim.getAttribute('src')) { const s = anh.nguonPhat(id); if (s) phim.src = s; }
  if (biKhoa(v)) { b.disabled = true; b.textContent = v.doiChieu === 'sai' ? 'Sai sản phẩm, không lưu' : 'Kiểm tra trước khi lưu'; return; }
  const t = anh.trangThai([v]);
  b.disabled = dangLuu || !(t.xong || t.hong);
  b.innerHTML = t.xong ? 'Lưu vào Ảnh' : t.hong ? 'Tải lỗi, thử lại' : `<span class="day-len" style="width:${(t.phan * 100).toFixed(1)}%"></span><span class="ruot">Đang tải ${Math.floor(t.phan * 100)}%</span>`;
}

export async function bamXem(e, id, veLai) {
  const viec = e.target.closest('[data-viec]')?.dataset.viec, v = tim(id);
  if (!viec || !v) return;
  try {
    if (viec === 'doi-anh') {
      return doiAnh(e, v);
    }
    if (viec === 'dc-dung') { await sua(id, { doiChieu: 'dung' }); bao('Đã ghi là đúng sản phẩm'); }
    else if (viec === 'dc-lai') await sua(id, { doiChieu: null });
    else if (viec === 'dc-sai') await baoSai(v, veLai);
    else if (viec === 'luu') {
      if (biKhoa(v)) return;
      if (anh.trangThai([v]).hong) return anh.thuLai();
      if (dangLuu) return;
      dangLuu = true;
      try {
        if (await anh.luu([v]) === 'thoi') return bao('Chưa lưu. Bấm lại rồi chọn “Lưu video”');
      } finally { dangLuu = false; veNutLuu(id); }
      const ghi = sua(id, { daTai: true });
      bao('Đã lưu video'); veLai();
      await ghi;
    } else if (viec === 'caption') return await chep(captionDay(v), 'Đã chép caption');
    else if (viec === 'link') return await chep(v.link, 'Đã chép link sản phẩm');
    else if (viec === 'bo-tai') { const ghi = sua(id, { daTai: false }); veLai(); await ghi; }
    else if (viec === 'dang') { const da = !v.lucDang; const ghi = sua(id, { daDang: da }); veLai(); await ghi; bao(da ? 'Đã đánh dấu đã đăng' : 'Đã bỏ dấu'); }
    else if (viec === 'xoa') {
      if (!await hoi({ tieuDe: 'Xóa video này?', chu: 'Video sẽ biến mất khỏi app. File gốc trên máy Windows vẫn còn.', dongY: 'Xóa video', thoi: 'Giữ lại' })) return;
      await xoa(id);
      bao('Đã xóa khỏi app');
      location.replace('#/');
      return;
    }
    veLai();
  } catch (x) { bao(x.message || 'Chưa làm được, thử lại'); veLai(); }
}

/* ---------- sửa ---------- */
export function veSua(goc, id) {
  const v = tim(id);
  if (!v) { goc.innerHTML = KHONG_CON; return; }
  goc.innerHTML = `<form><header class="top"><a class="chu" href="#/xem/${id}">Hủy</a><h1 class="nho">Sửa video</h1><button class="chu" type="submit">Lưu</button></header>
    <main class="mau">
    <div class="f"><label for="ten">Tên sản phẩm</label><input id="ten" maxlength="200" value="${esc(v.ten)}" autocomplete="off"></div>
    <div class="f"><label for="caption">Caption</label><textarea id="caption" maxlength="2000">${esc(v.caption)}</textarea></div>
    <div class="f"><label for="hashtag">Hashtag</label><input id="hashtag" maxlength="500" value="${esc(v.hashtag)}" autocapitalize="off" autocorrect="off" autocomplete="off"></div>
    <p class="ghi">Tên file gốc: ${esc(v.tenFile)}</p><p class="sai" role="alert" hidden></p></main></form>`;
  // Sửa tên thì tên nằm trong caption đổi theo, trừ khi caption đã khác.
  let cu = v.ten;
  $('#ten').oninput = e => {
    const c = $('#caption'), moi = e.target.value;
    if (cu.trim() && moi.trim() && c.value.includes(cu)) { c.value = c.value.replace(cu, () => moi); cu = moi; }
  };
}

export async function luuSua(goc, id) {
  const nut = $('button[type=submit]', goc), sai = $('.sai', goc);
  nut.disabled = true; sai.hidden = true;
  try {
    await sua(id, { ten: $('#ten').value, caption: $('#caption').value, hashtag: $('#hashtag').value });
    bao('Đã lưu');
    location.replace('#/xem/' + id);
  } catch (e) { sai.textContent = e.message; sai.hidden = false; nut.disabled = false; }
}

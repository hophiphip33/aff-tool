// Màn 5: cài đặt.
import { $, bao, esc, hoi, lucNao } from './tien-ich.js';
import { gioChuan, kho, luuCaiDat, tim } from './kho.js';
import { TRAN_MAY, xemCat, xoaHet } from './cat-may.js';
import { dungTai } from './luu-anh.js';

export function veCaiDat(goc) {
  const d = kho.duLieu;
  if (!d) { goc.innerHTML = '<header class="top"><a class="chu" href="#/">‹ Kho video</a></header><p class="cho">Đang tải cài đặt…</p>'; return; }
  const c = d.caiDat, gio = gioChuan(), cuoi = Math.max(0, ...d.videos.map(v => v.lucLen));
  const may = !d.nhip ? 'Chưa thấy máy Windows chạy lần nào'
    : gio - d.nhip.luc < 15 * 60e3 ? 'Đang chạy' : `Không thấy từ ${lucNao(d.nhip.luc, gio)}. Kiểm tra máy đã bật chưa`;
  const gb = n => (n / 1073741824).toLocaleString('vi-VN', { maximumFractionDigits: 1 });
  goc.innerHTML = `<form><header class="top"><a class="chu" href="#/">‹ Kho video</a><h1 class="nho">Cài đặt</h1><button class="chu" type="submit">Lưu</button></header>
    <main class="mau">
    <div class="f"><label for="mau">Mẫu caption</label><textarea id="mau" maxlength="1000">${esc(c.mau)}</textarea><p>Chỗ {tên sản phẩm} sẽ tự thay bằng tên từng video. Chỉ áp cho video mới.</p></div>
    <div class="f"><label for="hashtag">Hashtag luôn có</label><input id="hashtag" maxlength="500" value="${esc(c.hashtag)}" autocapitalize="off" autocorrect="off"></div>
    <div class="f"><label for="be">Hashtag cho đồ trẻ em (thay hashtag trên)</label><input id="be" maxlength="500" value="${esc(c.hashtagBe)}" autocapitalize="off" autocorrect="off"></div>
    <div class="f"><label for="ngay">Tự xóa sau</label><select id="ngay">${[1, 2, 3].map(n => `<option value="${n}" ${n === c.soNgay ? 'selected' : ''}>${n} ngày</option>`).join('')}</select></div>
    <div class="f"><span class="nhan">Máy Windows</span><p class="gia">${may}</p>${cuoi ? `<p>Video lên gần nhất: ${lucNao(cuoi, gio)}</p>` : ''}</div>
    <div class="f"><span class="nhan">Kho video</span><p class="gia">Đang dùng ${gb(d.kho.dung)} trong ${gb(d.kho.tran)} GB</p></div>
    <div class="f" id="ban-cat"></div>
    <p class="sai" role="alert" hidden></p></main></form>`;
  veBanCat();
}

// Đọc thẳng bộ nhớ của máy, để thấy đúng cái gì còn, cái gì đã xóa.
const mbMay = n => (n / 1e6).toLocaleString('vi-VN', { maximumFractionDigits: 1 }) + ' MB';
export async function veBanCat() {
  const ds = await xemCat(), o = $('#ban-cat');
  if (!o) return;
  o.innerHTML = '<span class="nhan">Bản cất trong máy này</span>' + (ds.length
    ? `<p class="gia">${ds.length} video, ${mbMay(ds.reduce((a, k) => a + k.co, 0))} (tối đa ${mbMay(TRAN_MAY)})</p>
      <ul class="cat">${ds.map(k => `<li><span>${esc(tim(k.id)?.ten || 'Video không còn trong app')}</span><span>${mbMay(k.co)}</span></li>`).join('')}</ul>
      <button class="btn l do" type="button" data-viec="xoa-cat">Xóa hết bản cất</button>`
    : '<p class="gia">Không cất video nào</p>') +
    '<p>Đăng hoặc xóa video thì bản cất tự mất. Video chưa tải sẽ được cất lại khi mở Kho video.</p>';
}

export async function bamCaiDat(e) {
  if (e.target.closest('[data-viec]')?.dataset.viec !== 'xoa-cat') return;
  if (!await hoi({ tieuDe: 'Xóa hết bản cất?', chu: 'Chỉ xóa bản nằm trong máy này. Video trong app và trong Ảnh vẫn còn, cần thì app tải lại.', dongY: 'Xóa hết bản cất', thoi: 'Giữ lại' })) return;
  dungTai();
  await xoaHet();
  const con = (await xemCat()).length;
  bao(con ? `Còn ${con} bản chưa xóa được, thử lại nhé` : 'Đã xóa hết bản cất');
}

export async function guiCaiDat(goc) {
  const nut = $('button[type=submit]', goc), sai = $('.sai', goc);
  nut.disabled = true; sai.hidden = true;
  try {
    await luuCaiDat({ mau: $('#mau').value, hashtag: $('#hashtag').value, hashtagBe: $('#be').value, soNgay: Number($('#ngay').value) });
    bao('Đã lưu cài đặt');
    location.replace('#/');
  } catch (e) { sai.textContent = e.message; sai.hidden = false; nut.disabled = false; }
}

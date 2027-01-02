// Màn kiểm tra: từng video một, ảnh sản phẩm thật nằm cạnh video, bấm Đúng hoặc Sai rồi tự sang video sau.
import { $, bao, esc } from './tien-ich.js';
import { kho, sua, tim } from './kho.js';
import { anhThat, baoSai, doiAnh } from './man-video.js';

const deSau = new Set(), daXem = []; // daXem: để bấm "Video trước" khi lỡ tay
let nay = '', dangGhi = false;

// Video có mã sản phẩm thì phải được bấm "Đúng" mới cho lưu và chép link. Video tự thêm không có mã thì không khóa.
export const biKhoa = v => !!v.maSP && v.doiChieu !== 'dung';
// Video máy nghi ngờ đứng đầu hàng để xem trước.
export const canKiem = ds => ds.filter(v => v.maSP && !v.doiChieu && !v.lucDang).sort((a, b) => !!b.canhBao - !!a.canhBao);
const hangCho = () => canKiem(kho.duLieu.videos).filter(v => !deSau.has(v.id));

export function veKiem(goc) {
  if (!kho.duLieu) { goc.innerHTML = '<p class="cho">Đang mở video…</p>'; return; }
  const cho = hangCho(), v = tim(nay) || cho[0], con = canKiem(kho.duLieu.videos).length;
  if (!v) {
    nay = '';
    goc.innerHTML = '<header class="top"><a class="chu" href="#/">‹ Kho video</a></header>' + (con
      ? `<div class="trong"><b>Còn ${con} video để sau</b>Những video này chưa lưu được cho tới khi kiểm tra.<button class="btn" data-viec="xem-lai">Kiểm tra tiếp</button></div>`
      : '<div class="trong"><b>Đã kiểm tra hết</b>Các video đúng sản phẩm đã sẵn sàng để lưu và đăng.<a class="btn" href="#/">Về kho video</a></div>');
    return;
  }
  nay = v.id;
  const dem = `<h1 class="nho">Còn ${con} video</h1>`;
  // Danh sách tự làm mới thì chỉ đổi số đếm, kẻo video đang xem bị giật về đầu.
  if ($('video', goc)?.dataset.id === v.id) { $('.top h1', goc).outerHTML = dem; return; }
  const s = (kho.duLieu.sanPham || []).find(x => x.ma === v.maSP), gia = s?.gia != null ? `${Math.round(s.gia).toLocaleString('vi-VN')}đ · ` : '';
  goc.innerHTML = `<header class="top"><a class="chu" href="#/">‹ Kho video</a>${dem}<button class="chu" data-viec="truoc" ${daXem.length ? '' : 'disabled'}>Video trước</button></header>
    <main class="xem kiem">${v.canhBao ? `<div class="nhac canh-bao" role="alert"><b>Máy thấy nghi ngờ:</b> ${esc(v.canhBao)}</div>` : ''}
    <div class="canh">${anhThat(v) || '<div class="that khong"><p>Chưa có ảnh sản phẩm. Bấm “Mở trang sản phẩm” để so.</p></div>'}
    <video data-id="${v.id}" src="/video/${v.id}" ${v.coAnh ? `poster="/anh/${v.id}"` : ''} muted loop autoplay controls playsinline></video></div>
    <h2>${esc(v.ten)}</h2><div class="tt"><span>${gia}Mã …${esc(v.maSP.slice(-6))}</span><a class="chu" href="${esc(v.link)}" target="_blank" rel="noopener noreferrer">Mở trang sản phẩm</a></div>
    <ul class="so"><li>Đúng loại và kiểu dáng</li><li>Đúng màu</li><li>Đúng chữ, hình in</li><li>Đúng cổ, khóa, túi</li></ul></main>
    <div class="bar"><div><div class="ba"><button class="btn l do" data-viec="sai">Sai</button><button class="btn l" data-viec="de-sau">Để sau</button><button class="btn k" data-viec="dung">Đúng</button></div></div></div>`;
  const phim = $('video', goc);
  phim.muted = true; // iPhone chỉ tự phát khi đã tắt tiếng
  phim.play?.()?.catch(() => {});
}

export async function bamKiem(e, veLai) {
  const viec = e.target.closest('[data-viec]')?.dataset.viec;
  if (!viec || dangGhi) return;
  const sau = id => { daXem.push(id); nay = ''; veLai(); scrollTo(0, 0); };
  if (viec === 'doi-anh') return doiAnh(e, tim(nay));
  if (viec === 'xem-lai') { deSau.clear(); return veLai(); }
  if (viec === 'truoc') { const id = daXem.pop(); deSau.delete(id); nay = id || ''; return veLai(); }
  const v = tim(nay);
  if (!v) return;
  if (viec === 'de-sau') { deSau.add(v.id); return sau(v.id); }
  dangGhi = true;
  for (const b of document.querySelectorAll('.ba button')) b.disabled = true;
  try {
    if (viec === 'dung') { await sua(v.id, { doiChieu: 'dung' }); bao('Đúng sản phẩm, đã mở khóa'); }
    else await baoSai(v, () => {});
    dangGhi = false;
    sau(v.id);
  } catch (x) {
    bao(x.message || 'Chưa ghi được, thử lại');
    for (const b of document.querySelectorAll('.ba button')) b.disabled = false;
  } finally { dangGhi = false; }
}

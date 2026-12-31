// Đọc mã sản phẩm từ link TikTok người dùng dán. Link rút gọn thì chỉ hỏi nơi chuyển tới, không đọc nội dung trang.
const laTikTok = u => u.protocol === 'https:' && !u.port && /(^|\.)tiktok\.com$/.test(u.hostname);
const maTrong = u => /\/(?:product|pdp)\/(?:[^/]+\/)*?(\d{12,25})(?:\/|$)/.exec(u.pathname)?.[1] || null;

const SAI = 'Không thấy link TikTok trong phần vừa dán';
const KHONG_PHAI = 'Link này không phải link sản phẩm. Mở trang sản phẩm trên TikTok, bấm Chia sẻ rồi Sao chép liên kết';

// Trả { ma } hoặc { loi }. Nhận cả đoạn chữ chia sẻ có lẫn link.
export async function docLink(chu, goi = fetch) {
  const so = chu.trim();
  if (/^\d{15,25}$/.test(so)) return { ma: so };
  const m = /(?<![a-z0-9.-])(?:https?:\/\/)?(?:[a-z0-9-]+\.)*tiktok\.com\/[^\s"'<>]*/i.exec(chu);
  if (!m) return { loi: SAI };
  let u;
  try { u = new URL(/^https?:/i.test(m[0]) ? m[0].replace(/^http:/i, 'https:') : 'https://' + m[0]); } catch { return { loi: SAI }; }
  for (let i = 0; i < 5; i++) {
    if (!laTikTok(u)) return { loi: KHONG_PHAI };
    const ma = maTrong(u);
    if (ma) return { ma };
    let r;
    try { r = await goi(u.href, { redirect: 'manual', signal: AbortSignal.timeout(6000) }); }
    catch { return { loi: 'TikTok chưa trả lời, thử lại sau ít phút' }; }
    const toi = r.status >= 300 && r.status < 400 && r.headers.get('location');
    r.body?.cancel().catch(() => {});
    if (!toi) return { loi: KHONG_PHAI };
    try { u = new URL(toi, u); } catch { return { loi: KHONG_PHAI }; }
  }
  return { loi: KHONG_PHAI };
}

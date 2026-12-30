// Cất video đã tải vào bộ nhớ của app trên máy, lần sau mở khỏi tải lại.
// Mọi lỗi ở đây đều bỏ qua: không cất được thì app tải từ mạng như thường.
const HOM = 'video-cat';
export const TRAN_MAY = 500e6;
export const daCat = new Set(); // id đang có trên máy

const taoKhoa = (v, luc) => `/cat/${v.id}?co=${v.co}&luc=${luc}`;
const docKhoa = r => { const u = new URL(r.url); return { r, id: u.pathname.split('/')[2], co: +u.searchParams.get('co'), luc: +u.searchParams.get('luc') }; };
const lietKe = async c => (await c.keys()).map(docKhoa);
const bo = async (c, x) => { await c.delete(x.r); daCat.delete(x.id); };

// Ghi và dọn chạy lần lượt, kẻo vừa dọn vừa ghi thì sót.
let hang = Promise.resolve(), nghe = () => {};
export const khiDoi = f => { nghe = f; };
const xepHang = viec => (hang = hang.then(async () => { if (globalThis.caches) await viec(await caches.open(HOM)); }).catch(() => {}).then(() => nghe()));

export async function lay(v) {
  try {
    const c = await caches.open(HOM), x = (await lietKe(c)).find(k => k.id === v.id);
    const b = x && await (await c.match(x.r))?.arrayBuffer();
    if (b?.byteLength === v.co) { daCat.add(v.id); return b; }
    if (x) await bo(c, x);
  } catch { /* máy không cho cất */ }
  daCat.delete(v.id);
  return null;
}

// `conCan` hỏi lại ngay lúc ghi: video vừa xóa hay vừa đăng thì thôi.
export const cat = (v, tep, conCan) => xepHang(async c => {
  if (v.co > TRAN_MAY || !conCan()) return;
  const ds = (await lietKe(c)).sort((a, b) => a.luc - b.luc);
  if (ds.some(k => k.id === v.id && k.co === v.co)) return;
  let tong = ds.reduce((a, k) => a + k.co, 0);
  while (tong + v.co > TRAN_MAY) { const cu = ds.shift(); await bo(c, cu); tong -= cu.co; }
  await c.put(taoKhoa(v, Date.now()), new Response(tep));
  daCat.add(v.id);
});

// Danh sách đang có thật trên máy, mới cất đứng trước.
export async function xemCat() {
  try { return (await lietKe(await caches.open(HOM))).sort((a, b) => b.luc - a.luc); } catch { return []; }
}
export const xoaHet = () => xepHang(async c => { for (const k of await lietKe(c)) await bo(c, k); });

// Bỏ bản của video đã xóa, hết hạn hoặc đã đăng.
export const don = videos => {
  const giu = new Set(videos.filter(v => !v.lucDang).map(v => v.id));
  return xepHang(async c => {
    for (const k of await lietKe(c)) {
      if (giu.has(k.id)) daCat.add(k.id); else await bo(c, k);
    }
  });
};

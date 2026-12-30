// Máy chủ App Video AI. Cần: KHO (KV, chứa video), SO (D1, chứa dữ liệu), ASSETS (trang web).
import { BAM_KHOA, CO_DOAN, TRAN_FILE, TRAN_KHO, TRAN_NGAY } from './cau-hinh.js';
import { traVideo, khoaDoan, khoaAnh, soDoan, coDoan } from './doan-video.js';
import * as so from './so.js';
import { docTenFile, linkSP, taoCaption, taoHashtag } from '../chung/ten-file.js';

const NGAY = 86400e3;
class Loi extends Error { constructor(ma, chu) { super(chu); this.ma = ma; } }

export default {
  async fetch(req, env, ctx) {
    try {
      return khongLapChiMuc(await dinhTuyen(req, env, ctx));
    } catch (e) {
      if (e instanceof Loi) return khongLapChiMuc(json({ loi: e.message }, e.ma));
      console.error(e);
      return khongLapChiMuc(json({ loi: 'Máy chủ gặp lỗi, thử lại sau' }, 500));
    }
  },
};

async function dinhTuyen(req, env, ctx) {
  const url = new URL(req.url), p = url.pathname.split('/').slice(1), m = req.method;
  if (!['api', 'video', 'anh'].includes(p[0])) return env.ASSETS.fetch(req);
  const nguon = req.headers.get('origin');
  if (nguon && nguon !== url.origin) throw new Loi(403, 'Không cho phép');

  const db = env.SO, gio = Date.now();
  await so.moSo(db);

  if (p[0] !== 'api') {
    if (m !== 'GET' && m !== 'HEAD') throw new Loi(405, 'Không cho phép');
    const v = p.length === 2 && await so.timVideo(db, p[1], gio);
    if (!v) throw new Loi(404, 'Video này không còn trong kho');
    const r = p[0] === 'video' ? await traVideo(req, env.KHO, v, ctx) : await traAnh(env.KHO, v);
    if (!r) throw new Loi(503, 'Kho chưa kịp có video này, thử lại sau một phút');
    return r;
  }

  const duong = `${m} ${p.slice(1).map((x, i) => (i ? '*' : x)).join('/')}`;
  if (p[1] === 'gui') return gui(req, env, p, gio);
  if (p[1] === 'them') {
    // Thêm từ app, không cần khoá: chỉ nhận từ chính trang này.
    if (nguon !== url.origin) throw new Loi(403, 'Không cho phép');
    return nhanVideo(req, env, p, gio, true);
  }
  switch (duong) {
    case 'GET kho': return json(await xemKho(db, gio));
    case 'PATCH video/*': return json(await suaMot(req, db, p[2], gio));
    case 'DELETE video/*':
      await phaiCo(db, p[2], gio);
      await so.suaVideo(db, p[2], { luc_xoa: gio });
      return json({ xong: true });
    case 'PUT cai-dat': return json(await luuCaiDat(req, db));
  }
  throw new Loi(404, 'Không có trang này');
}

/* ---------- phần dùng trên điện thoại ---------- */
const raNgoai = v => ({
  id: v.id, tenFile: v.ten_file, ten: v.ten, caption: v.caption, hashtag: v.hashtag, link: linkSP(v.ma_sp),
  co: v.dung_luong, coAnh: !!v.co_anh, lucLen: v.luc_len, hetHan: v.het_han, lucTai: v.luc_tai, lucDang: v.luc_dang,
});

async function xemKho(db, gio) {
  const [ds, caiDat, nhip, dung] = await Promise.all([so.danhSach(db, gio), so.docCaiDat(db), so.docNhip(db), so.dungLuongKho(db, gio)]);
  return { gio, videos: ds.map(raNgoai), caiDat, nhip, kho: { dung, tran: TRAN_KHO } };
}

async function phaiCo(db, id, gio) {
  const v = await so.timVideo(db, id, gio);
  if (!v) throw new Loi(404, 'Video này không còn trong kho');
  return v;
}

async function suaMot(req, db, id, gio) {
  const o = await than(req);
  await phaiCo(db, id, gio);
  const doi = {};
  if ('ten' in o) { doi.ten = chu(o.ten, 200); if (!doi.ten) throw new Loi(400, 'Tên không được để trống'); }
  if ('caption' in o) doi.caption = chu(o.caption, 2000);
  if ('hashtag' in o) doi.hashtag = chuanHashtag(o.hashtag);
  if ('daTai' in o) doi.luc_tai = o.daTai ? gio : null;
  if ('daDang' in o) doi.luc_dang = o.daDang ? gio : null;
  if (!Object.keys(doi).length) throw new Loi(400, 'Không có gì để sửa');
  await so.suaVideo(db, id, doi);
  return raNgoai(await phaiCo(db, id, gio));
}

async function luuCaiDat(req, db) {
  const o = await than(req);
  const soNgay = Number(o.soNgay);
  if (![1, 2, 3].includes(soNgay)) throw new Loi(400, 'Số ngày giữ phải từ 1 đến 3');
  const moi = { mau: chu(o.mau, 1000), hashtag: chuanHashtag(o.hashtag), hashtagBe: chuanHashtag(o.hashtagBe), soNgay };
  if (!moi.mau) throw new Loi(400, 'Mẫu caption không được để trống');
  await so.ghi(db, 'chung', moi);
  return moi;
}

async function traAnh(kv, v) {
  if (!v.co_anh) throw new Loi(404, 'Không có ảnh');
  const b = await kv.get(khoaAnh(v.id), { type: 'arrayBuffer', cacheTtl: 3600 });
  return b && new Response(b, { headers: { 'content-type': 'image/jpeg', 'cache-control': 'private, max-age=172800, immutable' } });
}

/* ---------- nhận video: từ máy Windows (có khoá) hoặc từ nút Thêm trong app ---------- */
async function gui(req, env, p, gio) {
  const khoa = req.headers.get('x-khoa-gui') || '';
  if (await bam(khoa) !== (env.BAM_KHOA_THU || BAM_KHOA)) throw new Loi(401, 'Sai khoá gửi');
  if (req.method === 'POST' && p[2] === 'nhip') {
    const o = await than(req);
    await so.ghi(env.SO, 'nhip', { luc: gio, loi: (Array.isArray(o.loi) ? o.loi : []).slice(0, 10).map(x => chu(x, 300)) });
    return json({ xong: true });
  }
  return nhanVideo(req, env, p, gio, false);
}

async function nhanVideo(req, env, p, gio, tuApp) {
  const db = env.SO, viec = `${req.method} ${p[2]}`;
  if (viec === 'POST bat-dau') return batDau(await than(req), db, gio, tuApp);

  const v = await so.timDangGui(db, p[3]);
  if (!v) throw new Loi(404, 'Lượt gửi này không còn');
  const ttl = { expirationTtl: Math.max(60, Math.ceil((v.het_han - gio) / 1000)) };

  if (viec === 'PUT doan') {
    const i = Number(p[4]);
    if (!Number.isInteger(i) || i < 0 || i >= soDoan(v.dung_luong)) throw new Loi(400, 'Sai số đoạn');
    const b = await req.arrayBuffer();
    if (b.byteLength !== coDoan(v.dung_luong, i)) throw new Loi(400, 'Đoạn bị thiếu');
    await catKho(env.KHO, khoaDoan(v.id, i), b, { ...ttl, metadata: { co: b.byteLength } });
    return json({ xong: true });
  }
  if (viec === 'PUT anh') {
    const b = await req.arrayBuffer();
    if (!b.byteLength || b.byteLength > 300e3) throw new Loi(400, 'Ảnh không hợp lệ');
    await catKho(env.KHO, khoaAnh(v.id), b, ttl);
    await so.suaVideo(db, v.id, { co_anh: 1 });
    return json({ xong: true });
  }
  if (viec === 'POST xong') {
    // Chương trình gửi chỉ gọi khi mọi đoạn đều đã được nhận.
    await so.suaVideo(db, v.id, { xong: 1, luc_len: gio });
    return json({ xong: true });
  }
  throw new Loi(404, 'Không có trang này');
}

async function batDau(o, db, gio, tuApp) {
  const file = chu(o.tenFile, 300), co = Number(o.dungLuong);
  if (!/^[0-9a-f]{64}$/.test(o.bam || '') || !/\.(mp4|mov|m4v)$/i.test(file)) throw new Loi(400, 'Thông tin file không hợp lệ');
  if (!Number.isInteger(co) || co < 1) throw new Loi(400, 'File rỗng');
  if (co > TRAN_FILE) throw new Loi(413, 'Video lớn hơn 100 MB');
  await so.donDongCu(db, gio);

  if (tuApp && await so.demTuLuc(db, gio - NGAY) >= TRAN_NGAY) throw new Loi(429, 'Hôm nay đã thêm quá nhiều video, mai thử lại');
  let cu = await so.timTheoBam(db, o.bam);
  // Máy Windows gửi lại thì không cho video đã xoá sống lại; tự tay thêm thì cho.
  if (tuApp && cu && (cu.luc_xoa || cu.het_han <= gio)) { await so.boDongDaMat(db, cu.id, gio); cu = null; }
  if (cu?.xong) return json({ daCo: true });
  const dangGiu = await so.dungLuongKho(db, gio) - (cu && cu.het_han > gio ? cu.dung_luong : 0);
  if (dangGiu + co > TRAN_KHO) throw new Loi(507, 'Kho đã đầy, chờ video cũ hết hạn');

  const cd = await so.docCaiDat(db), t = docTenFile(file);
  const id = cu?.id || crypto.randomUUID().replaceAll('-', '').slice(0, 16);
  await so.themVideo(db, {
    id, bam: o.bam, ten_file: file, ma_sp: t.maSP, ten: t.ten, caption: taoCaption(cd.mau, t.ten),
    hashtag: taoHashtag(t.ma, cd), dung_luong: co, luc_len: gio, het_han: gio + cd.soNgay * NGAY,
  });
  return json({ id, soDoan: soDoan(co), coDoan: CO_DOAN });
}

async function catKho(kv, khoa, b, tuyChon) {
  try { await kv.put(khoa, b, tuyChon); }
  catch (e) { console.error(e); throw new Loi(503, 'Kho Cloudflare chưa nhận, sẽ thử lại'); }
}

/* ---------- đồ dùng chung ---------- */
async function than(req) {
  let o;
  try { o = await req.json(); } catch { /* báo lỗi bên dưới */ }
  if (!o || typeof o !== 'object' || Array.isArray(o)) throw new Loi(400, 'Dữ liệu gửi lên không đúng');
  return o;
}
function chu(x, dai) {
  if (typeof x !== 'string') throw new Loi(400, 'Dữ liệu gửi lên không đúng');
  if (x.length > dai) throw new Loi(400, `Chữ quá dài, tối đa ${dai} ký tự`);
  return x.trim();
}
const chuanHashtag = x => [...new Set(chu(x, 500).split(/[\s,]+/).filter(Boolean).map(t => '#' + t.replace(/^#+/, '')).filter(t => t.length > 1))].join(' ');
async function bam(s) {
  const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s));
  return [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('');
}
const json = (o, status = 200) => Response.json(o, { status, headers: { 'cache-control': 'no-store' } });
function khongLapChiMuc(r) {
  const x = new Response(r.body, r);
  x.headers.set('x-robots-tag', 'noindex, nofollow');
  x.headers.set('referrer-policy', 'no-referrer');
  x.headers.set('x-content-type-options', 'nosniff');
  return x;
}

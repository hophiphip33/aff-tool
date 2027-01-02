// Máy chủ App Video AI. Cần: VIDEO (Durable Objects, chứa video), KHO (KV, chứa ảnh), SO (D1, chứa dữ liệu), ASSETS (trang web).
import { BAM_KHOA, BAM_KHOA_TOOL, CO_DOAN, GIU_SP, TRAN_FILE, TRAN_KHO, TRAN_NGAY } from './cau-hinh.js';
import { traVideo, khoaAnh, soDoan, coDoan } from './doan-video.js';
import { catDoan, oNgan, xoaNgan } from './kho-video.js';
import * as so from './so.js';
import * as sp from './san-pham.js';
import { docLink } from './doc-link.js';
import * as dc from './doi-chieu.js';
import { docTenFile, linkSP, taoCaption, taoHashtag } from '../chung/ten-file.js';

export { KhoVideo } from './kho-video.js';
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
  if (!['api', 'video', 'anh', 'anh-sp', 'anh-dc'].includes(p[0])) return env.ASSETS.fetch(req);
  const nguon = req.headers.get('origin');
  if (nguon && nguon !== url.origin) throw new Loi(403, 'Không cho phép');

  const db = env.SO, gio = Date.now();
  await so.moSo(db);

  if (p[0] !== 'api') {
    if (m !== 'GET' && m !== 'HEAD') throw new Loi(405, 'Không cho phép');
    if (p[0] === 'anh-sp') return traAnhSP(env, p[1], gio);
    if (p[0] === 'anh-dc') return traAnhDC(env, p[1], Number(p[2]), gio);
    const v = p.length === 2 && await so.timVideo(db, p[1], gio);
    if (!v) throw new Loi(404, 'Video này không còn trong kho');
    const r = p[0] === 'video' ? await traVideo(req, env, v, ctx) : await traAnh(env.KHO, v);
    if (!r) throw new Loi(503, 'Kho chưa kịp có video này, thử lại sau một phút');
    return r;
  }

  const duong = `${m} ${p.slice(1).map((x, i) => (i ? '*' : x)).join('/')}`;
  if (p[1] === 'gui') return gui(req, env, p, gio);
  if (p[1] === 'tool') return tool(req, env, p, url, gio);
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
      if (oNgan(p[2])) await xoaNgan(env, p[2]).catch(e => console.error(e)); // lỡ hụt thì hết hạn cũng tự xoá
      return json({ xong: true });
    case 'PATCH san-pham/*': {
      if (nguon !== url.origin) throw new Loi(403, 'Không cho phép');
      return json(await chonSanPham(req, db, p[2], gio));
    }
    case 'DELETE san-pham/*': {
      if (nguon !== url.origin) throw new Loi(403, 'Không cho phép');
      if (!sp.laMa(p[2]) || !await sp.tim(db, p[2], gio)) throw new Loi(404, 'Sản phẩm này không còn trong danh sách');
      if (!await sp.boDi(db, p[2], gio)) throw new Loi(409, 'Máy tính đang làm sản phẩm này, chờ xong rồi xoá');
      return json({ xong: true });
    }
    case 'POST san-pham-link': {
      if (nguon !== url.origin) throw new Loi(403, 'Không cho phép');
      return json(await themTuLink(req, db, gio));
    }
    case 'PUT cai-dat': return json(await luuCaiDat(req, db));
  }
  throw new Loi(404, 'Không có trang này');
}

/* ---------- phần dùng trên điện thoại ---------- */
const raNgoai = (v, x) => ({
  id: v.id, tenFile: v.ten_file, ten: v.ten, caption: v.caption, hashtag: v.hashtag, link: linkSP(v.ma_sp),
  co: v.dung_luong, coAnh: !!v.co_anh, lucLen: v.luc_len, hetHan: v.het_han, lucTai: v.luc_tai, lucDang: v.luc_dang,
  maSP: v.ma_sp, soAnhSP: x?.so_anh || 0, doiChieu: x?.ket_qua || null, canhBao: x?.canh_bao || '',
});

async function xemKho(db, gio) {
  const [ds, caiDat, nhip, dung, sanPham, nhipTool, doiChieu] = await Promise.all([so.danhSach(db, gio), so.docCaiDat(db), so.docNhip(db), so.dungLuongKho(db, gio), sp.danhSach(db, gio), so.docNhipTool(db), dc.tatCa(db, gio)]);
  return { gio, videos: ds.map(v => raNgoai(v, doiChieu.get(v.ten_file))), caiDat, nhip, kho: { dung, tran: TRAN_KHO }, sanPham: sanPham.map(sp.raNgoai), nhipTool };
}

async function phaiCo(db, id, gio) {
  const v = await so.timVideo(db, id, gio);
  if (!v) throw new Loi(404, 'Video này không còn trong kho');
  return v;
}

async function suaMot(req, db, id, gio) {
  const o = await than(req);
  const v = await phaiCo(db, id, gio);
  if ('doiChieu' in o) {
    if (!['dung', 'sai', null].includes(o.doiChieu)) throw new Loi(400, 'Dữ liệu gửi lên không đúng');
    if (!v.ma_sp && !await dc.tim(db, v.ten_file)) throw new Loi(404, 'Video này không gắn với sản phẩm nào');
    await dc.ghiKetQua(db, v.ten_file, o.doiChieu, gio);
    return raNgoai(v, await dc.tim(db, v.ten_file));
  }
  const doi = {};
  if ('ten' in o) { doi.ten = chu(o.ten, 200); if (!doi.ten) throw new Loi(400, 'Tên không được để trống'); }
  if ('caption' in o) doi.caption = chu(o.caption, 2000);
  if ('hashtag' in o) doi.hashtag = chuanHashtag(o.hashtag);
  if ('daTai' in o) doi.luc_tai = o.daTai ? gio : null;
  if ('daDang' in o) doi.luc_dang = o.daDang ? gio : null;
  if (!Object.keys(doi).length) throw new Loi(400, 'Không có gì để sửa');
  await so.suaVideo(db, id, doi);
  return raNgoai(await phaiCo(db, id, gio), await dc.tim(db, v.ten_file));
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

/* ---------- sản phẩm chờ chọn ---------- */
async function chonSanPham(req, db, ma, gio) {
  const o = await than(req);
  if (typeof o.chon !== 'boolean') throw new Loi(400, 'Dữ liệu gửi lên không đúng');
  if (!sp.laMa(ma) || !await sp.tim(db, ma, gio)) throw new Loi(404, 'Sản phẩm này không còn trong danh sách');
  const loi = await sp.chon(db, ma, o.chon, gio);
  if (loi) throw new Loi(409, loi);
  return sp.raNgoai(await sp.tim(db, ma, gio));
}

async function themTuLink(req, db, gio) {
  const o = await than(req), { ma, loi } = await docLink(chu(o.link, 2000));
  if (loi) throw new Loi(400, loi);
  const cu = await sp.tim(db, ma, gio);
  if (cu?.trang_thai === 'xong' && o.lamLai !== true) return { ma, daCoVideo: true };
  const hong = await sp.themLink(db, ma, gio);
  if (hong) throw new Loi(409, hong);
  return sp.raNgoai(await sp.tim(db, ma, gio));
}

async function traAnhSP(env, ma, gio) {
  const s = sp.laMa(ma) && await sp.tim(env.SO, ma, gio);
  const b = s && s.co_anh && await env.KHO.get(sp.khoaAnhSP(ma), { type: 'arrayBuffer', cacheTtl: 3600 });
  if (!b) throw new Loi(404, 'Không có ảnh');
  return new Response(b, { headers: { 'content-type': 'image/jpeg', 'cache-control': 'private, max-age=172800' } });
}

async function traAnhDC(env, id, i, gio) {
  const v = await so.timVideo(env.SO, id || '', gio), x = v && await dc.tim(env.SO, v.ten_file);
  const b = x && i >= 0 && i < x.so_anh && await env.KHO.get(dc.khoaAnhDC(x.ma_anh, i), { type: 'arrayBuffer', cacheTtl: 3600 });
  if (!b) throw new Loi(404, 'Không có ảnh');
  return new Response(b, { headers: { 'content-type': 'image/jpeg', 'cache-control': 'private, max-age=3600' } });
}

// Đường riêng của tool làm video, khoá khác với khoá gửi của máy Windows.
async function tool(req, env, p, url, gio) {
  if (await bam(req.headers.get('x-khoa-tool') || '') !== (env.BAM_KHOA_TOOL_THU || BAM_KHOA_TOOL)) throw new Loi(401, 'Sai khoá tool');
  const db = env.SO, viec = `${req.method} ${p[2]}`;
  if (viec === 'GET cho') {
    const nhip = await so.docNhipTool(db);
    if (!(gio - nhip?.luc < 90e3)) await so.ghi(db, 'nhip-tool', { luc: gio });
    return json({ viec: await sp.viecCho(db, chu(url.searchParams.get('may') || '', 100)) });
  }
  const o = await than(req);
  if (viec === 'POST dang') {
    // Mỗi lần tối đa 10 món, vì Cloudflare miễn phí giới hạn số lần gọi kho trong một yêu cầu.
    if (!Array.isArray(o.sanPham) || !o.sanPham.length || o.sanPham.length > 10) throw new Loi(400, 'Mỗi lần gửi 1 đến 10 sản phẩm');
    const ds = o.sanPham.map(docSP);
    await Promise.all(ds.map(s => catAnhSP(env, s)));
    await sp.them(db, ds.map(s => ({ ...s, coAnh: !!s.anh })), chu(o.model, 100), gio);
    return json({ xong: true });
  }
  if (viec === 'POST doi-chieu') {
    const file = chu(o.tenFile, 300);
    if (!file || !Array.isArray(o.anh) || !o.anh.length || o.anh.length > 4) throw new Loi(400, 'Cần tên file và 1 đến 4 ảnh');
    const anh = o.anh.map(docAnh), maAnh = crypto.randomUUID();
    if (anh.some(a => !a)) throw new Loi(400, 'Ảnh không hợp lệ');
    await Promise.all(anh.map((a, i) => catKho(env.KHO, dc.khoaAnhDC(maAnh, i), a, { expirationTtl: 5 * 86400 })));
    await dc.them(db, file, maAnh, anh.length, gio, chu(o.canhBao || '', 300));
    await sp.daCoVideo(db, file.split('_')[0], gio);
    return json({ xong: true });
  }
  if (!sp.laMa(p[3])) throw new Loi(404, 'Không có trang này');
  const may = chu(o.may, 100);
  if (viec === 'POST thong-tin') {
    const s = docSP({ ...o.sanPham, ma: p[3] });
    await catAnhSP(env, s);
    return json({ xong: await sp.ghiThongTin(db, p[3], may, s) });
  }
  if (viec === 'POST nhan') return json({ nhan: await sp.nhan(db, p[3], may, gio) });
  if (viec === 'POST bao-lai') {
    if (!['chon', 'xong', 'loi'].includes(o.trangThai)) throw new Loi(400, 'Sai trạng thái');
    return json({ xong: await sp.baoLai(db, p[3], may, o.trangThai, chu(o.ghiChu || '', 300), gio) });
  }
  throw new Loi(404, 'Không có trang này');
}

function docSP(x) {
  if (!x || !sp.laMa(x.ma) || !x.duLieu || typeof x.duLieu !== 'object' || JSON.stringify(x.duLieu).length > 8000) throw new Loi(400, 'Sản phẩm không hợp lệ');
  return { ma: x.ma, ten: chu(x.ten, 300), duLieu: x.duLieu, anh: docAnh(x.anh) };
}
const catAnhSP = (env, s) => s.anh && catKho(env.KHO, sp.khoaAnhSP(s.ma), s.anh, { expirationTtl: 3 * GIU_SP / 1000 });

function docAnh(s) {
  if (!s) return null;
  if (typeof s !== 'string' || s.length > 200e3) throw new Loi(400, 'Ảnh không hợp lệ');
  let b;
  try { b = Uint8Array.from(atob(s), c => c.charCodeAt(0)); } catch { throw new Loi(400, 'Ảnh không hợp lệ'); }
  if (b[0] !== 0xff || b[1] !== 0xd8) throw new Loi(400, 'Ảnh không hợp lệ');
  return b;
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

  const v = p[3] && await so.timDangGui(db, p[3]);
  if (!v) throw new Loi(404, 'Lượt gửi này không còn');
  const ttl = { expirationTtl: Math.max(60, Math.ceil((v.het_han - gio) / 1000)) };

  if (viec === 'PUT doan') {
    const i = Number(p[4]);
    if (!Number.isInteger(i) || i < 0 || i >= soDoan(v.dung_luong)) throw new Loi(400, 'Sai số đoạn');
    const b = await req.arrayBuffer();
    if (b.byteLength !== coDoan(v.dung_luong, i)) throw new Loi(400, 'Đoạn bị thiếu');
    try { await catDoan(env, v.id, i * CO_DOAN, b, v.het_han); }
    catch (e) { console.error(e); throw new Loi(503, 'Kho Cloudflare chưa nhận, sẽ thử lại'); }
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
  if (dangGiu + co > TRAN_KHO) throw new Loi(507, 'Kho đã đầy, xoá bớt video cũ rồi thêm lại');

  const cd = await so.docCaiDat(db), t = docTenFile(file);
  const id = cu?.id || 'o' + crypto.randomUUID().replaceAll('-', '').slice(0, 15);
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

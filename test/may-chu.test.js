import test, { beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { createHash, randomBytes } from 'node:crypto';
import mayChu from '../may-chu/index.js';
import { docKhoang } from '../may-chu/doan-video.js';
import { dongSo } from '../may-chu/so.js';
import { KhoVideo } from '../may-chu/kho-video.js';
import { CO_DOAN, TRAN_KHO, TRAN_NGAY } from '../may-chu/cau-hinh.js';

const bam = b => createHash('sha256').update(b).digest('hex');
const KHOA = 'khoa-chi-de-test';
let env, sql;

// D1 giả chạy trên SQLite thật, KV giả là một Map.
function soGia() {
  sql = new DatabaseSync(':memory:');
  const cau = (s, a = []) => ({
    bind: (...x) => cau(s, x),
    run: async () => sql.prepare(s).run(...a),
    first: async () => sql.prepare(s).get(...a) ?? null,
    all: async () => ({ results: sql.prepare(s).all(...a) }),
  });
  return { prepare: s => cau(s), batch: async ds => { for (const c of ds) await c.run(); } };
}
function khoGia() {
  const m = new Map();
  return {
    m,
    put: async (k, b, o) => { m.set(k, { b: new Uint8Array(b), o }); },
    get: async (k, { type }) => {
      const x = m.get(k)?.b;
      if (!x) return null;
      return type === 'stream' ? new Blob([x]).stream() : x.slice().buffer;
    },
  };
}
// Ngăn giả: chạy đúng lớp KhoVideo thật, mỗi video một SQLite riêng.
function nganGia() {
  const m = new Map();
  const mo = id => {
    if (!m.has(id)) {
      const x = { db: new DatabaseSync(':memory:'), hen: null };
      x.o = new KhoVideo({ storage: {
        sql: { exec: (s, ...a) => { const r = x.db.prepare(s).all(...a.map(y => y instanceof ArrayBuffer ? new Uint8Array(y) : y)); return { toArray: () => r }; } },
        setAlarm: async t => { x.hen = t; }, deleteAlarm: async () => { x.hen = null; },
        deleteAll: async () => { x.db = new DatabaseSync(':memory:'); },
      } });
      x.so = () => { try { return x.db.prepare('SELECT COUNT(*) n FROM manh').get().n; } catch { return 0; } };
      m.set(id, x);
    }
    return m.get(id);
  };
  return { mo, idFromName: n => n, get: n => ({ fetch: (u, i) => mo(n).o.fetch(new Request(u, i)) }) };
}
beforeEach(() => {
  dongSo();
  env = { SO: soGia(), KHO: khoGia(), VIDEO: nganGia(), ASSETS: { fetch: async () => new Response('trang') }, BAM_KHOA_THU: bam(KHOA) };
});

const goi = (p, init = {}) => mayChu.fetch(new Request('https://x.test' + p, init), env, { waitUntil() {} });
const may = (p, method, body) => goi('/api/gui/' + p, { method, body: body instanceof Uint8Array ? body : JSON.stringify(body), headers: { 'x-khoa-gui': KHOA } });
const app = (p, method, o) => goi(p, { method, body: o && JSON.stringify(o) });
const kho = async () => (await goi('/api/kho')).json();
const TEN = '1738851452023047589_1412_quan_short_tui_hop_nam_10s.mp4';

async function guiHet(data, ten = TEN) {
  const r = await (await may('bat-dau', 'POST', { bam: bam(data), tenFile: ten, dungLuong: data.length })).json();
  if (r.daCo) return r;
  for (let i = 0; i < r.soDoan; i++) assert.equal((await may(`doan/${r.id}/${i}`, 'PUT', data.subarray(i * CO_DOAN, (i + 1) * CO_DOAN))).status, 200);
  assert.equal((await may(`xong/${r.id}`, 'POST', {})).status, 200);
  return r;
}

test('gửi video nhiều đoạn, lấy lại đúng từng byte', async () => {
  const data = randomBytes(CO_DOAN * 2 + 777);
  const { id, soDoan } = await guiHet(data);
  assert.equal(soDoan, 3);
  const het = await goi('/video/' + id);
  assert.equal(het.status, 200);
  assert.equal(bam(Buffer.from(await het.arrayBuffer())), bam(data));
  for (const [a, b] of [[0, 1], [CO_DOAN - 3, CO_DOAN + 3], [10, CO_DOAN * 2 + 5], [CO_DOAN, CO_DOAN * 2 - 1], [0, data.length - 1]]) {
    const r = await goi('/video/' + id, { headers: { range: `bytes=${a}-${b}` } });
    assert.equal(r.status, 206);
    assert.equal(r.headers.get('content-range'), `bytes ${a}-${b}/${data.length}`);
    assert.equal(r.headers.get('content-length'), String(b - a + 1));
    assert.ok(Buffer.from(await r.arrayBuffer()).equals(data.subarray(a, b + 1)));
  }
  assert.equal((await goi('/video/' + id, { headers: { range: `bytes=${data.length}-` } })).status, 416);
});

test('video cũ còn trong KV vẫn xem được', async () => {
  const d = randomBytes(CO_DOAN + 99), { id } = await guiHet(d), cu = 'a'.repeat(16);
  sql.prepare('UPDATE video SET id=? WHERE id=?').run(cu, id);
  await env.KHO.put(`v/${cu}/0`, d.subarray(0, CO_DOAN)); await env.KHO.put(`v/${cu}/1`, d.subarray(CO_DOAN));
  assert.ok(Buffer.from(await (await goi('/video/' + cu)).arrayBuffer()).equals(d));
  const r = await goi('/video/' + cu, { headers: { range: `bytes=${CO_DOAN - 5}-${CO_DOAN + 5}` } });
  assert.ok(Buffer.from(await r.arrayBuffer()).equals(d.subarray(CO_DOAN - 5, CO_DOAN + 6)));
  assert.equal((await app('/api/video/' + cu, 'DELETE')).status, 200);
});

test('khoảng đặc biệt', () => {
  assert.deepEqual(docKhoang('bytes=-3', 10), { tu: 7, dai: 3 });
  assert.deepEqual(docKhoang('bytes=5-999', 10), { tu: 5, dai: 5 });
  assert.equal(docKhoang('bytes=10-', 10), 'sai');
  assert.equal(docKhoang(null, 10), null);
});

test('chưa gửi xong thì chưa hiện', async () => {
  const d = randomBytes(100);
  const r = await (await may('bat-dau', 'POST', { bam: bam(d), tenFile: TEN, dungLuong: 100 })).json();
  assert.equal((await kho()).videos.length, 0);
  assert.equal((await goi('/video/' + r.id)).status, 404);
  assert.equal((await may(`doan/${r.id}/0`, 'PUT', d.subarray(1))).status, 400);
  const lai = await guiHet(d); // đứt mạng rồi gửi lại
  assert.equal(lai.id, r.id);
  assert.equal((await kho()).videos.length, 1);
});

test('20 video lên đủ 20, gửi lại không trùng', async () => {
  const ds = Array.from({ length: 20 }, () => randomBytes(500));
  for (const d of ds) await guiHet(d);
  for (const d of ds) assert.equal((await guiHet(d, 'ten khac.mp4')).daCo, true);
  assert.equal((await kho()).videos.length, 20);
});

test('tên, link, caption tự sinh; sửa tay được giữ', async () => {
  const { id } = await guiHet(randomBytes(50));
  let v = (await kho()).videos[0];
  assert.equal(v.ten, 'Quần short túi hộp nam');
  assert.equal(v.caption, 'Quần short túi hộp nam, xem ở giỏ hàng nhé!');
  assert.equal(v.hashtag, '#quanshort #thoitrangnam');
  assert.match(v.link, /1738851452023047589/);
  assert.equal((await app('/api/video/' + id, 'PATCH', { ten: 'Tên tao sửa', hashtag: 'a, #b  #b' })).status, 200);
  v = (await kho()).videos[0];
  assert.equal(v.ten, 'Tên tao sửa');
  assert.equal(v.hashtag, '#a #b');
  assert.equal((await app('/api/video/' + id, 'PATCH', { ten: ' ' })).status, 400);
  assert.equal((await app('/api/video/' + id, 'PATCH', { xong: 0 })).status, 400);
  assert.equal((await app('/api/video/' + id, 'PATCH', { ten: 5 })).status, 400);
});

test('đánh dấu đã tải, đã đăng và bỏ dấu', async () => {
  const { id } = await guiHet(randomBytes(50));
  await app('/api/video/' + id, 'PATCH', { daTai: true });
  await app('/api/video/' + id, 'PATCH', { daDang: true });
  let v = (await kho()).videos[0];
  assert.ok(v.lucTai && v.lucDang);
  await app('/api/video/' + id, 'PATCH', { daDang: false });
  v = (await kho()).videos[0];
  assert.ok(v.lucTai && !v.lucDang);
});

test('xoá: mất khỏi app, trả chỗ ngay, gửi lại không lên', async () => {
  const d = randomBytes(50), { id } = await guiHet(d);
  assert.equal(env.VIDEO.mo(id).so(), 1);
  assert.equal((await app('/api/video/' + id, 'DELETE')).status, 200);
  assert.equal((await kho()).videos.length, 0);
  assert.equal((await kho()).kho.dung, 0);
  assert.equal((await goi('/video/' + id)).status, 404);
  assert.equal((await app('/api/video/' + id, 'DELETE')).status, 404);
  assert.equal(env.VIDEO.mo(id).so(), 0);
  assert.equal(env.VIDEO.mo(id).hen, null);
  assert.equal((await guiHet(d)).daCo, true);
  assert.equal((await kho()).videos.length, 0);
});

test('hết hạn 2 ngày: biến mất, kho tự xoá', async () => {
  const { id } = await guiHet(randomBytes(50));
  const v = (await kho()).videos[0];
  assert.ok(Math.abs(v.hetHan - v.lucLen - 2 * 86400e3) < 5000);
  const n = env.VIDEO.mo(id);
  assert.equal(n.hen, v.hetHan);
  await n.o.alarm();
  assert.equal(n.so(), 0);
  sql.prepare('UPDATE video SET het_han=?').run(Date.now() - 1);
  assert.equal((await kho()).videos.length, 0);
  assert.equal((await goi('/video/' + id)).status, 404);
  assert.equal((await kho()).kho.dung, 0);
});

test('kho đầy thì từ chối, file quá lớn thì từ chối', async () => {
  await guiHet(randomBytes(50));
  sql.prepare('UPDATE video SET dung_luong=?').run(TRAN_KHO - 10);
  const o = { bam: bam('x'), tenFile: 'a.mp4', dungLuong: 11 };
  assert.equal((await may('bat-dau', 'POST', o)).status, 507);
  assert.equal((await may('bat-dau', 'POST', { ...o, dungLuong: 200 * 1048576 })).status, 413);
  assert.equal((await may('bat-dau', 'POST', { ...o, tenFile: 'a.exe' })).status, 400);
});

test('không có khoá thì không gửi được; trang web khác không gọi được', async () => {
  for (const h of [{}, { 'x-khoa-gui': 'sai' }]) assert.equal((await goi('/api/gui/nhip', { method: 'POST', body: '{}', headers: h })).status, 401);
  assert.equal((await goi('/api/video/a', { method: 'DELETE', headers: { origin: 'https://la.test' } })).status, 403);
  assert.equal((await goi('/video/a', { method: 'POST' })).status, 405);
});

test('cài đặt chỉ áp cho video mới; nhịp máy Windows', async () => {
  await guiHet(randomBytes(50));
  const moi = { mau: 'Mua {tên sản phẩm}', hashtag: '#x', hashtagBe: '#y', soNgay: 1 };
  assert.equal((await app('/api/cai-dat', 'PUT', moi)).status, 200);
  assert.equal((await app('/api/cai-dat', 'PUT', { ...moi, soNgay: 9 })).status, 400);
  await guiHet(randomBytes(50));
  const k = await kho();
  assert.deepEqual(k.videos.map(v => v.caption).sort(), ['Mua Quần short túi hộp nam', 'Quần short túi hộp nam, xem ở giỏ hàng nhé!'].sort());
  await may('nhip', 'POST', { loi: ['a.mp4: hỏng'] });
  assert.deepEqual((await kho()).nhip.loi, ['a.mp4: hỏng']);
});

test('chặn lập chỉ mục cả trang lẫn dữ liệu', async () => {
  assert.match((await goi('/')).headers.get('x-robots-tag'), /noindex/);
  assert.match((await goi('/api/kho')).headers.get('x-robots-tag'), /noindex/);
});

const web = (p, method, body, origin = 'https://x.test') => goi('/api/them/' + p, { method, body: body instanceof Uint8Array ? body : JSON.stringify(body), headers: origin ? { origin } : {} });
async function themHet(data, ten = 'IMG_1.MOV') {
  const r = await (await web('bat-dau', 'POST', { bam: bam(data), tenFile: ten, dungLuong: data.length })).json();
  if (r.daCo) return r;
  for (let i = 0; i < r.soDoan; i++) assert.equal((await web(`doan/${r.id}/${i}`, 'PUT', data.subarray(i * r.coDoan, (i + 1) * r.coDoan))).status, 200);
  assert.equal((await web('xong/' + r.id, 'POST', {})).status, 200);
  return r;
}
test('thêm từ app: đúng từng byte, trùng thì báo, xoá rồi thêm lại được', async () => {
  const d = randomBytes(CO_DOAN + 9), a = await themHet(d);
  assert.equal(bam(Buffer.from(await (await goi('/video/' + a.id)).arrayBuffer())), bam(d));
  assert.equal((await themHet(d)).daCo, true);
  await app('/api/video/' + a.id, 'DELETE');
  assert.equal((await guiHet(d)).daCo, true);
  assert.equal((await kho()).videos.length, 0);
  const b = await themHet(d);
  assert.notEqual(b.id, a.id);
  assert.equal((await kho()).videos.length, 1);
  sql.prepare('UPDATE video SET het_han=?').run(Date.now() - 1);
  assert.ok((await themHet(d)).id);
  assert.equal((await kho()).videos.length, 1);
});
test('thêm từ app: chặn trang khác, chặn quá nhiều, không gửi nhịp được', async () => {
  const o = { bam: bam('z'), tenFile: 'a.mp4', dungLuong: 5 };
  assert.equal((await web('bat-dau', 'POST', o, null)).status, 403);
  assert.equal((await web('bat-dau', 'POST', o, 'https://la.test')).status, 403);
  assert.equal((await web('nhip', 'POST', {})).status, 404);
  assert.equal((await web('bat-dau', 'POST', { ...o, dungLuong: 200 * 1048576 })).status, 413);
  for (let i = 0; i < TRAN_NGAY; i++) await themHet(randomBytes(20));
  assert.equal((await web('bat-dau', 'POST', o)).status, 429);
  assert.ok((await guiHet(randomBytes(20))).id); // máy Windows không bị chặn theo
});

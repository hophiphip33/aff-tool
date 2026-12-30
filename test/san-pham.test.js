import test, { beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { createHash } from 'node:crypto';
import mayChu from '../may-chu/index.js';
import { dongSo } from '../may-chu/so.js';
import { CHON_NGAY, CHON_TOI_DA, GIU_SP } from '../may-chu/cau-hinh.js';

const KHOA = 'khoa-chi-de-test';
let env, sql;
beforeEach(() => {
  dongSo();
  sql = new DatabaseSync(':memory:');
  const cau = (s, a = []) => ({
    bind: (...x) => cau(s, x), first: async () => sql.prepare(s).get(...a) ?? null, all: async () => ({ results: sql.prepare(s).all(...a) }),
    run: async () => ({ meta: { changes: Number(sql.prepare(s).run(...a).changes) } }),
  });
  const m = new Map();
  env = {
    SO: { prepare: s => cau(s), batch: async ds => { for (const c of ds) await c.run(); } },
    KHO: { put: async (k, b) => { m.set(k, new Uint8Array(b)); }, get: async k => m.get(k)?.slice().buffer ?? null },
    BAM_KHOA_TOOL_THU: createHash('sha256').update(KHOA).digest('hex'),
  };
});
const goi = (p, method, o, headers) => mayChu.fetch(new Request('https://x.test' + p, { method, body: o && JSON.stringify(o), headers }), env, {});
const tool = (p, method, o, khoa = KHOA) => goi('/api/tool/' + p, method, o, { 'x-khoa-tool': khoa });
const chon = (ma, bat = true, origin = 'https://x.test') => goi('/api/san-pham/' + ma, 'PATCH', { chon: bat }, origin ? { origin } : {});
const kho = async () => (await goi('/api/kho', 'GET')).json();
const ma = i => String(1738000000000000000n + BigInt(i));
const JPG = Buffer.from([0xff, 0xd8, 1, 2]).toString('base64');
const sp = i => ({ ma: ma(i), ten: 'Áo ' + i, anh: JPG, duLieu: { product_id: ma(i), unit_price: 150000, commission_rate: '10', sales_volumn: 88 } });
const dang = (...is) => tool('dang', 'POST', { model: 'm1', sanPham: is.map(sp) });
const viec = async (may = 'A') => (await (await tool('cho?may=' + may, 'GET')).json()).viec;
const nhan = async (i, may = 'A') => (await (await tool('nhan/' + ma(i), 'POST', { may })).json()).nhan;

test('đi hết một vòng: đăng, chọn, nhận, xong', async () => {
  assert.equal((await dang(1, 2)).status, 200);
  const k = await kho();
  assert.deepEqual(k.sanPham.map(s => [s.ma, s.gia, s.hoaHong, s.daBan, s.trangThai]), [[ma(1), 150000, 10, 88, 'moi'], [ma(2), 150000, 10, 88, 'moi']]);
  assert.equal((await goi('/anh-sp/' + ma(1), 'GET')).headers.get('content-type'), 'image/jpeg');
  assert.deepEqual(await viec(), []);
  assert.equal((await chon(ma(2))).status, 200);
  const [v] = await viec();
  assert.deepEqual([v.ma, v.model, v.duLieu.unit_price], [ma(2), 'm1', 150000]);
  assert.equal(await nhan(2, 'A'), true);
  assert.equal(await nhan(2, 'B'), false); // máy kia không giành được
  assert.deepEqual(await viec('B'), []);
  assert.equal((await viec('A'))[0].trangThai, 'dang_lam'); // tool tắt giữa chừng, mở lại làm tiếp
  assert.equal((await chon(ma(2), false)).status, 409);
  assert.equal((await tool('bao-lai/' + ma(2), 'POST', { may: 'A', trangThai: 'xong' })).status, 200);
  await dang(2);
  assert.equal((await kho()).sanPham.find(s => s.ma === ma(2)).trangThai, 'xong'); // đăng lại không làm lại
  assert.ok((await kho()).nhipTool.luc);
});
test('bỏ chọn, lỗi thì chọn lại được', async () => {
  await dang(1);
  await chon(ma(1));
  assert.equal((await chon(ma(1))).status, 409);
  assert.equal((await chon(ma(1), false)).status, 200);
  assert.deepEqual(await viec(), []);
  await chon(ma(1)); await nhan(1);
  await tool('bao-lai/' + ma(1), 'POST', { may: 'A', trangThai: 'loi', ghiChu: 'Hết lượt' });
  assert.equal((await kho()).sanPham[0].ghiChu, 'Hết lượt');
  assert.equal((await chon(ma(1))).status, 200);
});
test('chặn sai khoá, trang khác, dữ liệu sai', async () => {
  for (const [p, m] of [['dang', 'POST'], ['cho', 'GET'], ['nhan/' + ma(1), 'POST']]) assert.equal((await tool(p, m, m === 'POST' ? {} : undefined, 'sai')).status, 401);
  await dang(1);
  assert.equal((await chon(ma(1), true, null)).status, 403);
  assert.equal((await chon(ma(1), true, 'https://la.test')).status, 403);
  assert.equal((await chon(ma(9))).status, 404);
  assert.equal((await dang(...Array(11).keys())).status, 400);
  assert.equal((await tool('dang', 'POST', { model: 'm', sanPham: [{ ...sp(1), anh: btoa('<svg>') }] })).status, 400);
  assert.equal((await tool('dang', 'POST', { model: 'm', sanPham: [{ ...sp(1), ma: 'x' }] })).status, 400);
});
test('giới hạn số sản phẩm chọn, sản phẩm cũ tự ẩn', async () => {
  for (let i = 0; i < 110; i += 10) await dang(...Array.from({ length: 10 }, (_, k) => i + k));
  for (let i = 0; i < CHON_TOI_DA; i++) assert.equal((await chon(ma(i))).status, 200);
  assert.match((await (await chon(ma(55))).json()).loi, /chờ làm/);
  sql.exec("UPDATE san_pham SET trang_thai='xong' WHERE trang_thai='chon'");
  sql.prepare('UPDATE san_pham SET luc_chon=? WHERE ma<?').run(Date.now(), ma(CHON_NGAY));
  assert.match((await (await chon(ma(105))).json()).loi, /Hôm nay/);
  sql.prepare('UPDATE san_pham SET luc_sua=?').run(Date.now() - GIU_SP - 1);
  assert.equal((await kho()).sanPham.length, 0);
});
test('đối chiếu ảnh sản phẩm với video', async () => {
  await dang(1);
  const file = ma(1) + '_1412_ao_10s.mp4', app = { origin: 'https://x.test' };
  const { id } = await (await goi('/api/them/bat-dau', 'POST', { bam: 'a'.repeat(64), tenFile: file, dungLuong: 3 }, app)).json();
  await mayChu.fetch(new Request(`https://x.test/api/them/doan/${id}/0`, { method: 'PUT', body: new Uint8Array(3), headers: app }), env, {});
  await goi('/api/them/xong/' + id, 'POST', {}, app);
  const v = async () => (await kho()).videos[0];
  assert.equal((await v()).soAnhSP, 0);
  assert.equal((await goi('/api/video/' + id, 'PATCH', { doiChieu: 'dung' })).status, 404);
  assert.equal((await tool('doi-chieu', 'POST', { tenFile: file, anh: [JPG, JPG] })).status, 200);
  assert.deepEqual([(await v()).soAnhSP, (await v()).doiChieu], [2, null]);
  assert.equal((await goi(`/anh-dc/${id}/1`, 'GET')).status, 200);
  assert.equal((await goi(`/anh-dc/${id}/2`, 'GET')).status, 404);
  assert.equal((await goi('/api/video/' + id, 'PATCH', { doiChieu: 'bay' })).status, 400);
  assert.equal((await (await goi('/api/video/' + id, 'PATCH', { doiChieu: 'sai' })).json()).doiChieu, 'sai');
  assert.equal((await (await goi('/api/video/' + id, 'PATCH', { daTai: true })).json()).doiChieu, 'sai');
  // sai thì chọn làm lại được dù sản phẩm đã xong
  await chon(ma(1)); await nhan(1); await tool('bao-lai/' + ma(1), 'POST', { may: 'A', trangThai: 'xong' });
  assert.equal((await chon(ma(1))).status, 200);
});

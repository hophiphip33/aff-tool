import test, { beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { cat, daCat, don, lay, TRAN_MAY, xemCat, xoaHet } from '../web/js/cat-may.js';

// Bộ nhớ giả, giống Cache của trình duyệt.
let hop;
const mayGia = { open: async () => ({
  keys: async () => [...hop.keys()].map(url => ({ url })),
  match: async r => hop.get(r.url)?.clone(),
  put: async (u, r) => { hop.set('https://x' + u, r); },
  delete: async r => hop.delete(r.url),
}) };
const datMay = m => Object.defineProperty(globalThis, 'caches', { value: m, configurable: true, writable: true });
const co = () => true, ids = () => [...hop.keys()].map(k => k.split('/')[4].split('?')[0]);
const dat = (id, dai) => hop.set(`https://x/cat/${id}?co=${dai}&luc=${hop.size}`, new Response('x'));
beforeEach(() => { hop = new Map(); daCat.clear(); datMay(mayGia); });

test('cất rồi lấy lại đúng từng byte', async () => {
  const v = { id: 'a', co: 3 };
  assert.equal(await lay(v), null);
  await cat(v, new Blob([new Uint8Array([1, 2, 3])]), co);
  assert.deepEqual([...new Uint8Array(await lay(v))], [1, 2, 3]);
  assert.ok(daCat.has('a'));
});
test('bản cất bị thiếu thì bỏ, để tải lại', async () => {
  dat('a', 9);
  assert.equal(await lay({ id: 'a', co: 9 }), null);
  assert.equal(hop.size, 0);
});
test('đã đăng, đã xóa thì tự dọn; còn lại giữ', async () => {
  dat('a', 1); dat('b', 1); dat('c', 1);
  await don([{ id: 'a' }, { id: 'b', lucDang: 5 }]);
  assert.deepEqual(ids(), ['a']);
});
test('không cất video vừa xóa hoặc vừa đăng', async () => {
  await cat({ id: 'a', co: 1 }, 'x', () => false);
  assert.equal(hop.size, 0);
});
test('quá 500 MB thì bỏ bản cũ nhất trước', async () => {
  for (const id of ['a', 'b', 'c', 'd', 'e']) dat(id, TRAN_MAY / 5);
  await cat({ id: 'f', co: 10 }, 'x', co);
  assert.deepEqual(ids(), ['b', 'c', 'd', 'e', 'f']);
});
test('xem đúng danh sách rồi xóa hết', async () => {
  dat('a', 5); dat('b', 7);
  assert.deepEqual((await xemCat()).map(k => [k.id, k.co]), [['b', 7], ['a', 5]]);
  await xoaHet();
  assert.deepEqual(await xemCat(), []);
});
test('máy không cho ghi thì không báo lỗi', async () => {
  datMay({ open: async () => { throw new Error('đầy'); } });
  await cat({ id: 'a', co: 1 }, 'x', co);
  assert.equal(await lay({ id: 'a', co: 1 }), null);
  await don([]);
});

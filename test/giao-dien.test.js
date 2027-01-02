import test from 'node:test';
import assert from 'node:assert/strict';
import { captionDay, chiaLuot, esc, ngayVN, sapHet, tenNgay } from '../web/js/tien-ich.js';
import { kho } from '../web/js/kho.js';
import { ruotChon } from '../web/js/man-chon.js';
import { biKhoa, canKiem } from '../web/js/man-kiem.js';

const MB = 1048576;
test('chia lượt: tối đa 10 video và 150 MB, không sót', () => {
  const ds = (n, co) => Array.from({ length: n }, (_, id) => ({ id, co }));
  assert.deepEqual(chiaLuot([]), []);
  assert.deepEqual(chiaLuot(ds(23, 12 * MB)).map(l => l.length), [10, 10, 3]);
  assert.deepEqual(chiaLuot(ds(5, 60 * MB)).map(l => l.length), [2, 2, 1]);
  assert.deepEqual(chiaLuot(ds(1, 200 * MB)).map(l => l.length), [1]);
});
test('ngày theo giờ Việt Nam', () => {
  const t = Date.parse('2026-12-24T17:30:00Z'); // 00:30 ngày 25 ở Việt Nam
  assert.equal(ngayVN(t), '2026-12-25');
  assert.equal(tenNgay('2026-12-25', t), 'Hôm nay');
  assert.equal(tenNgay('2026-12-24', t), 'Hôm qua');
  assert.equal(tenNgay('2026-12-20', t), '20/12/2026');
});
test('báo trước 12 giờ', () => {
  const g = 3600e3;
  assert.equal(sapHet({ hetHan: 13 * g }, 0), null);
  assert.equal(sapHet({ hetHan: 5.5 * g }, 0), 'Tự xóa sau 5 giờ');
  assert.equal(sapHet({ hetHan: 0.5 * g }, 0), 'Tự xóa sau 30 phút');
});
test('caption và chống chèn mã', () => {
  assert.equal(captionDay({ caption: 'A', hashtag: '#b' }), 'A #b');
  assert.equal(captionDay({ caption: 'A', hashtag: '' }), 'A');
  assert.ok(!/[<>"]/.test(esc('<img src="x">')));
});
test('màn chọn sản phẩm: có video rồi thì ẩn, chọn làm lại thì hiện', () => {
  const sp = (ma, trangThai, ghiChu = '') => ({ ma, ten: 'SP' + ma, trangThai, ghiChu, lucLen: 0 });
  const ve = (...ds) => { kho.duLieu = { sanPham: ds }; return [...ruotChon().matchAll(/<b>SP(\d)/g)].map(m => m[1]); };
  assert.deepEqual(ve(sp('1', 'moi'), sp('2', 'chon'), sp('3', 'dang_lam'), sp('4', 'loi'), sp('5', 'xong')), ['1', '2', '3', '4']);
  assert.deepEqual(ve(sp('5', 'chon')), ['5']);
  assert.deepEqual(ve(sp('5', 'xong', 'Video ở trên Drive, chưa đăng được lên app')), ['5']);
  assert.deepEqual(ve(sp('5', 'xong')), []);
  assert.match(ruotChon(), /Không còn sản phẩm nào/);
});
test('khóa video chưa kiểm tra hoặc sai sản phẩm', () => {
  const v = (maSP, doiChieu, lucDang = null) => ({ maSP, doiChieu, lucDang });
  assert.deepEqual([v('1', null), v('1', 'sai'), v('1', 'dung'), v(null, null)].map(biKhoa), [true, true, false, false]);
  assert.equal(canKiem([v('1', null), v('1', 'sai'), v('1', 'dung'), v('1', null, 5), v(null, null)]).length, 1);
  assert.equal(canKiem([v('1', null), { ...v('2', null), canhBao: 'x' }])[0].maSP, '2'); // máy nghi ngờ thì xem trước
});

// Tải sẵn video rồi đưa cho bảng Chia sẻ của iPhone ("Lưu video" -> app Ảnh).
// iPhone chỉ cho mở bảng này ngay lúc bấm, nên phải tải xong trước mới bật nút.
import { cat, daCat, lay } from './cat-may.js';
import { tim } from './kho.js';

const sanSang = new Map(), dangTai = new Map();
let nghe = () => {};
export const khiDoi = f => { nghe = f; };

export const trangThai = ds => {
  const tong = ds.reduce((a, v) => a + v.co, 0) || 1;
  const da = ds.reduce((a, v) => a + (sanSang.has(v.id) ? v.co : dangTai.get(v.id)?.da || 0), 0);
  return { xong: ds.every(v => sanSang.has(v.id)), phan: Math.min(1, da / tong), soXong: ds.filter(v => sanSang.has(v.id)).length, hong: ds.some(v => dangTai.get(v.id)?.hong) };
};

// Video đã tải sẵn thì phát thẳng từ máy, khỏi tải lại qua mạng.
let dangPhat = '';
export function nguonPhat(id) {
  if (dangPhat) URL.revokeObjectURL(dangPhat);
  const f = sanSang.get(id);
  dangPhat = f ? URL.createObjectURL(f) : '';
  // Có sẵn trên máy mà chưa đọc xong: trả rỗng để chờ, đừng tải qua mạng.
  if (!f && daCat.has(id)) return '';
  return dangPhat || '/video/' + id;
}

let nen = [], can = [], chay = 0;
export function canCo(ds) { nen = ds; giuLai(ds); }
// Xem một video thì vẫn giữ lượt đã tải ở kho, quay lại khỏi tải lần nữa.
export function canXem(v) { giuLai([v, ...nen.filter(x => x.id !== v.id)]); }
function giuLai(ds) {
  can = ds;
  const giu = new Set(ds.map(v => v.id));
  for (const id of sanSang.keys()) if (!giu.has(id)) sanSang.delete(id);
  for (const [id, x] of dangTai) if (!giu.has(id)) { x.dung.abort(); dangTai.delete(id); }
  bom();
}
// Dừng các video đang tải dở; video đã tải xong thì giữ.
export function dungTai() { giuLai(can.filter(v => sanSang.has(v.id))); }
export function thuLai() {
  for (const [id, x] of dangTai) if (x.hong) dangTai.delete(id);
  bom(); nghe();
}
function bom() {
  for (const v of can) {
    if (chay >= 3) return;
    if (!sanSang.has(v.id) && !dangTai.has(v.id)) tai(v);
  }
}

async function tai(v) {
  const x = { da: 0, dung: new AbortController() };
  dangTai.set(v.id, x); chay++;
  try {
    for (let lan = 1; ; lan++) {
      try { const f = await motLan(v, x); if (x.dung.signal.aborted) return; sanSang.set(v.id, f); break; }
      catch (e) {
        if (x.dung.signal.aborted) return;
        if (lan >= 3) throw e;
        await new Promise(r => setTimeout(r, 1000 * lan));
      }
    }
    dangTai.delete(v.id);
  } catch { x.hong = true; x.da = 0; }
  finally {
    chay--;
    bom(); nghe();
  }
}

const dongTep = (khuc, v) => new File(khuc, v.tenFile, { type: /\.mov$/i.test(v.tenFile) ? 'video/quicktime' : 'video/mp4' });

async function motLan(v, x) {
  const san = await lay(v);
  if (san) return dongTep([san], v);
  nghe();
  const r = await fetch('/video/' + v.id, { signal: x.dung.signal });
  if (!r.ok) throw new Error('Mã ' + r.status);
  const khuc = [], doc = r.body.getReader();
  let da = 0, veLuc = 0;
  for (;;) {
    const { done, value } = await doc.read();
    if (done) break;
    khuc.push(value); da += value.length; x.da = da;
    if (Date.now() - veLuc > 250) { veLuc = Date.now(); nghe(); }
  }
  if (da !== v.co) throw new Error('Video tải về bị thiếu');
  const tep = dongTep(khuc, v);
  cat(v, tep, () => { const n = tim(v.id); return n && !n.lucDang; });
  return tep;
}

// Trả 'xong', 'thoi' (người dùng đóng bảng) hoặc ném lỗi.
export async function luu(ds) {
  const files = ds.map(v => sanSang.get(v.id));
  if (files.some(f => !f)) throw new Error('Video chưa tải xong');
  if (navigator.canShare?.({ files })) {
    try { await navigator.share({ files }); return 'xong'; }
    catch (e) { if (e.name === 'AbortError') return 'thoi'; throw e; }
  }
  // Máy tính không có bảng Chia sẻ: tải thẳng về thư mục Tải xuống.
  for (const f of files) {
    const a = document.createElement('a'), u = URL.createObjectURL(f);
    a.href = u; a.download = f.name; a.click();
    setTimeout(() => URL.revokeObjectURL(u), 60000);
    await new Promise(r => setTimeout(r, 300));
  }
  return 'xong';
}

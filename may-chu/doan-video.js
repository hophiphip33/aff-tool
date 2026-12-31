// Trả video, tua tới đâu chỉ lấy khoảng đó. Phần đọc KV chỉ còn cho video đưa lên trước 31/12/2026, vài ngày sau bỏ được.
import { CO_DOAN } from './cau-hinh.js';
import { layKhoang, oNgan } from './kho-video.js';

export const khoaDoan = (id, i) => `v/${id}/${i}`;
export const khoaAnh = id => `a/${id}`;
export const soDoan = co => Math.ceil(co / CO_DOAN);
export const coDoan = (co, i) => Math.min(CO_DOAN, co - i * CO_DOAN);

// iPhone xem video bằng cách xin từng khoảng, nên phải trả đúng khoảng được xin.
export function docKhoang(s, co) {
  const m = /^bytes=(\d*)-(\d*)$/.exec(s || '');
  if (!m || (!m[1] && !m[2])) return null;
  let tu, den;
  if (!m[1]) {
    const cuoi = Number(m[2]);
    if (!cuoi) return 'sai';
    tu = Math.max(0, co - cuoi); den = co - 1;
  } else {
    tu = Number(m[1]);
    den = m[2] ? Math.min(Number(m[2]), co - 1) : co - 1;
  }
  return tu >= co || den < tu ? 'sai' : { tu, dai: den - tu + 1 };
}

export async function traVideo(req, env, v, ctx) {
  const co = v.dung_luong;
  const h = new Headers({
    'content-type': /\.mov$/i.test(v.ten_file) ? 'video/quicktime' : 'video/mp4',
    'accept-ranges': 'bytes',
    'cache-control': 'private, max-age=172800, immutable',
    etag: `"${v.id}"`,
  });
  const k = docKhoang(req.headers.get('range'), co);
  if (k === 'sai') {
    h.set('content-range', `bytes */${co}`);
    return new Response(null, { status: 416, headers: h });
  }
  const { tu, dai } = k || { tu: 0, dai: co };
  h.set('content-length', String(dai));
  if (k) h.set('content-range', `bytes ${tu}-${tu + dai - 1}/${co}`);
  const status = k ? 206 : 200;
  if (req.method === 'HEAD') return new Response(null, { status, headers: h });

  if (oNgan(v.id)) {
    const ra = await layKhoang(env, v.id, tu, dai);
    if (!ra) return null;
    if (!globalThis.FixedLengthStream) return new Response(ra, { status, headers: h });
    const { readable, writable } = new FixedLengthStream(dai);
    ctx?.waitUntil?.(ra.pipeTo(writable).catch(() => {})); // người xem tắt giữa chừng
    return new Response(readable, { status, headers: h });
  }

  const kv = env.KHO, dau = Math.floor(tu / CO_DOAN), cuoi = Math.floor((tu + dai - 1) / CO_DOAN);
  const lay = i => {
    const a = i === dau ? tu - i * CO_DOAN : 0;
    const b = i === cuoi ? tu + dai - i * CO_DOAN : coDoan(co, i);
    const caDoan = a === 0 && b === coDoan(co, i);
    return { a, b, caDoan, du: kv.get(khoaDoan(v.id, i), { type: caDoan ? 'stream' : 'arrayBuffer', cacheTtl: 3600 }) };
  };

  const truoc = lay(dau);
  const duDau = await truoc.du;
  if (!duDau) return null; // kho chưa kịp có đoạn này
  if (dau === cuoi) return new Response(truoc.caDoan ? duDau : new Uint8Array(duDau, truoc.a, truoc.b - truoc.a), { status, headers: h });

  const { readable, writable } = globalThis.FixedLengthStream ? new FixedLengthStream(dai) : new TransformStream();
  const bom = (async () => {
    try {
      for (let i = dau; i <= cuoi; i++) {
        const d = i === dau ? truoc : lay(i);
        const x = i === dau ? duDau : await d.du;
        if (!x) throw new Error(`Thiếu đoạn ${i}`);
        if (d.caDoan) await x.pipeTo(writable, { preventClose: true });
        else {
          const w = writable.getWriter();
          await w.write(new Uint8Array(x, d.a, d.b - d.a));
          w.releaseLock();
        }
      }
      await writable.close();
    } catch (e) {
      await writable.abort(e).catch(() => {}); // người xem tắt giữa chừng cũng rơi vào đây
    }
  })();
  ctx?.waitUntil?.(bom);
  return new Response(readable, { status, headers: h });
}

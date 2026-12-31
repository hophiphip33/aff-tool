// Mỗi video một ngăn Durable Object (SQLite). Miễn phí 5 GB cả tài khoản, không cần thẻ; KV chỉ có 1 GB.
// Mã video bắt đầu bằng 'o' là nằm ở đây. Mã cũ (toàn 0-9a-f) vẫn đọc từ KV tới khi hết hạn.
const MANH = 1048576; // một dòng 1 MB; CO_DOAN phải chia hết cho số này

export const oNgan = id => id[0] === 'o';
const ngan = (env, id) => env.VIDEO.get(env.VIDEO.idFromName(id), { locationHint: 'apac' });
const goi = (env, id, q, init) => ngan(env, id).fetch('https://kho/?' + new URLSearchParams(q), init);

export async function catDoan(env, id, tu, b, hetHan) {
  const r = await goi(env, id, { tu, het: hetHan }, { method: 'PUT', body: b });
  if (!r.ok) throw new Error('Ngăn video trả ' + r.status);
}
export async function layKhoang(env, id, tu, dai) {
  const r = await goi(env, id, { tu, dai });
  if (r.ok) return r.body;
  await r.body?.cancel();
  return null;
}
export const xoaNgan = (env, id) => goi(env, id, {}, { method: 'DELETE' });

export class KhoVideo {
  constructor(ctx) { this.kho = ctx.storage; }

  async fetch(req) {
    const q = new URL(req.url).searchParams, tu = Number(q.get('tu'));
    if (req.method === 'PUT') {
      const b = await req.arrayBuffer();
      this.kho.sql.exec('CREATE TABLE IF NOT EXISTS manh (n INTEGER PRIMARY KEY, b BLOB NOT NULL)');
      for (let i = 0; i < b.byteLength; i += MANH) this.kho.sql.exec('INSERT OR REPLACE INTO manh (n,b) VALUES (?,?)', (tu + i) / MANH, b.slice(i, i + MANH));
      await this.kho.setAlarm(Number(q.get('het')));
      return new Response('ok');
    }
    if (req.method === 'DELETE') { await this.don(); return new Response('ok'); }
    return this.doc(tu, Number(q.get('dai')));
  }

  doc(tu, dai) {
    const lay = n => {
      try { return this.kho.sql.exec('SELECT b FROM manh WHERE n=?', n).toArray()[0]?.b; } catch { return null; } // ngăn rỗng thì chưa có bảng
    };
    const het = tu + dai;
    let o = tu, san = lay(Math.floor(tu / MANH));
    if (!san) return new Response(null, { status: 404 });
    return new Response(new ReadableStream({
      pull(c) {
        const n = Math.floor(o / MANH), b = san || lay(n);
        san = null;
        if (!b) return c.error(new Error('Thiếu mảnh ' + n));
        const a = o - n * MANH, z = Math.min(b.byteLength, het - n * MANH);
        c.enqueue(new Uint8Array(b).subarray(a, z));
        o = n * MANH + z;
        if (o >= het) c.close();
        else if (z < MANH) c.error(new Error('Thiếu mảnh ' + (n + 1)));
      },
    }, { highWaterMark: 1 }));
  }

  async don() { await this.kho.deleteAlarm(); await this.kho.deleteAll(); }
  alarm() { return this.don(); } // hết hạn thì tự xoá
}

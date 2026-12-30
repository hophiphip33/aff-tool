// Gộp mã thành thư mục dist/ và dist.zip để đưa lên Cloudflare Pages.
import { build } from 'esbuild';
import { execFileSync } from 'node:child_process';
import { cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';

rmSync('dist', { recursive: true, force: true });
rmSync('dist.zip', { force: true });
mkdirSync('dist');
await build({ entryPoints: ['web/js/app.js'], bundle: true, minify: true, charset: 'utf8', target: 'safari16', format: 'iife', outfile: 'dist/app.js' });
await build({ entryPoints: ['may-chu/index.js'], bundle: true, charset: 'utf8', format: 'esm', outfile: 'dist/_worker.js' });
cpSync('web/css/app.css', 'dist/app.css');
for (const f of ['index.html', 'manifest.webmanifest', 'icon-180.png', 'icon-192.png', 'icon-512.png']) cpSync('web/' + f, 'dist/' + f);
writeFileSync('dist/sw.js', readFileSync('web/sw.js', 'utf8').replace('__BAN__', Date.now().toString(36)));
execFileSync('C:/Windows/System32/tar.exe', ['-a', '-c', '-f', '../dist.zip', '*'].flatMap(x => x === '*' ? ['_worker.js', 'app.css', 'app.js', 'icon-180.png', 'icon-192.png', 'icon-512.png', 'index.html', 'manifest.webmanifest', 'sw.js'] : [x]), { cwd: 'dist' });
writeFileSync('dist/.assetsignore', '_worker.js\n'); // ma may chu khong duoc phoi ra nhu file tinh
console.log('Đã đóng gói dist/ và dist.zip');

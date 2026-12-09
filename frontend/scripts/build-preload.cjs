// 将 electron/preload.ts 打包为 CommonJS preload.cjs
// 原因: package.json 声明 "type": "module"，tsc 用 NodeNext 会输出 ESM preload.js，
// 但 Electron sandbox 环境要求 preload 必须是 CJS。
const path = require('node:path');
const fs = require('node:fs');

const root = path.resolve(__dirname, '..');
// esbuild 装在 monorepo 根 node_modules，向上逐级查找并直接 require 其 JS API
let esbuild = null;
for (let d = root; d.length > 3; d = path.dirname(d)) {
  const pkg = path.join(d, 'node_modules', 'esbuild');
  if (fs.existsSync(path.join(pkg, 'package.json'))) { esbuild = require(pkg); break; }
}
if (!esbuild) throw new Error('esbuild not found in any node_modules');
const entry = path.join(root, 'electron', 'preload.ts');
const out = path.join(root, 'dist-electron', 'preload.cjs');

esbuild.buildSync({
  entryPoints: [entry],
  bundle: true,
  platform: 'node',
  format: 'cjs',
  external: ['electron'],
  outfile: out,
});

console.log(`[build-preload] OK -> ${path.relative(root, out)}`);

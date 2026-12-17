// 用法:node docs/design-ref/app-icon-guan/chaos-clarity/render.js
// 产出本目录 icon-1024.png(1024×1024,不透明)。依赖:环境预装的 Playwright(无新依赖)。
// 定稿图同时拷入 ios/.../AppIcon.appiconset/AppIcon-1024.png(见 ../README.md)。
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1024, height: 1024 }, deviceScaleFactor: 1 });
  await p.goto('file://' + path.join(__dirname, 'icon.html'));
  await p.waitForFunction(() => document.title === 'done');
  await p.screenshot({ path: path.join(__dirname, 'icon-1024.png'), omitBackground: false });
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });

// rehype-gray-links 插件行为锚定(S07;TASK-22 起 isReachable 移至
// src/data/reachability.mjs 单一数据层,插件与组件共用)。
// 运行:node --test site/tests/test-gray-links.mjs(与 launch.test.mjs 同模式,零依赖)。
// 注意「目标不可达」用例依赖仓库当前状态(zodiac / compatibility / five-elements /
// stars 等分区在 launch.json 未开;dayMaster / tenGods 已随 TASK-22 打开):
// 某分区上线后,指向该分区的用例须翻转为「保留为链接」——届时改断言,别删用例。
import test from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { join } from 'node:path';
import { rehypeGrayLinks } from '../src/plugins/rehype-gray-links.mjs';
import { isReachable } from '../src/data/reachability.mjs';

function a(href, extra = {}) {
  return { type: 'element', tagName: 'a', properties: { href, ...extra }, children: [{ type: 'text', value: 'x' }] };
}
function run(children) {
  const tree = { type: 'root', children };
  rehypeGrayLinks()(tree);
  return children;
}

test('可达静态路由(launched)保留为 <a>,future 标记被剥离', () => {
  assert.equal(isReachable('/en/privacy'), true);
  const [node] = run([a('/en/privacy', { title: 'future' })]);
  assert.equal(node.tagName, 'a');
  assert.equal(node.properties.title, undefined);
});

test('不存在的目标降级为 span.not-launched(zodiac 二批才上线)', () => {
  assert.equal(isReachable('/en/zodiac/yin'), false);
  const [node] = run([a('/en/zodiac/yin')]);
  assert.equal(node.tagName, 'span');
  assert.deepEqual(node.properties.className, ['not-launched']);
  assert.equal(node.properties.href, undefined);
  assert.equal(node.children[0].value, 'x'); // 链接文字保留
});

test('内容页已发布且分区已上线 → 保留为链接(dayMaster 已随 TASK-22 打开)', () => {
  // 不可达有两个独立前提:页面是草稿(published:false)或分区关
  // (launch.json dayMaster.enabled=false)。S07 批次一发布后页面 published:true,
  // TASK-22(2026-11-30)打开分区后此例按文件头注释翻转为「保留为链接」。
  // 再关分区须先把已发布页改回草稿(否则孤页检查拦截)。
  assert.equal(isReachable('/en/day-master/jia-wood'), true);
  const [node] = run([a('/en/day-master/jia-wood')]);
  assert.equal(node.tagName, 'a');
});

test('根路径 / 可达(_redirects 302 → /en,不对应 pages 文件)', () => {
  assert.equal(isReachable('/'), true);
  const [node] = run([a('/')]);
  assert.equal(node.tagName, 'a');
});

test('降级保留 data-*(术语释义卡数据源),断导航属性', () => {
  const [node] = run([
    a('/en/zodiac/yin', { 'data-def': 'The Tiger branch…', 'data-zh': '寅', title: 'future' }),
  ]);
  assert.equal(node.tagName, 'span');
  assert.deepEqual(node.properties.className, ['not-launched']);
  assert.equal(node.properties['data-def'], 'The Tiger branch…');
  assert.equal(node.properties['data-zh'], '寅');
  assert.equal(node.properties.href, undefined);
  assert.equal(node.properties.title, undefined);
});

test('降级合并已有 className(term 链接灰显仍是术语形态)', () => {
  const [node] = run([a('/en/zodiac/yin', { className: ['term'] })]);
  assert.deepEqual(node.properties.className, ['term', 'not-launched']);
});

test('外链 / mailto / 纯锚点不碰', () => {
  const [ext, mail, anchor] = run([
    a('https://example.com/x'),
    a('mailto:hello@knowfate.app'),
    a('/#toc'),
  ]);
  for (const n of [ext, mail, anchor]) assert.equal(n.tagName, 'a');
});

test('href 带锚点/尾斜杠按净化后路径判定', () => {
  const [node] = run([a('/en/zodiac/yin/')]);
  assert.equal(node.tagName, 'span');
  const [ok] = run([a('/en/about#team')]);
  assert.equal(ok.tagName, 'a');
});

// raw 内联 HTML(.rel 名单)是字符串直通节点,不解析成 element——
// 单独覆盖字符串层降级(S07 批次一实测补:compatibility 名单在 dist 裸奔)。
function raw(value) {
  return { type: 'raw', value };
}

test('raw 锚点(markdown 手写 HTML)不可达降级为 span,保留 data-*/class', () => {
  const [node] = run([
    raw('<ul><li><a href="/en/compatibility/bing-fire-and-jia-wood" data-x="1" class="rel-link"><span class="zh">甲</span><span>Jia Wood</span></a></li></ul>'),
  ]);
  assert.doesNotMatch(node.value, /<a /);
  assert.match(node.value, /<span data-x="1" class="rel-link not-launched">/);
  // 内层结构原样保留
  assert.match(node.value, /<span class="zh">甲<\/span>/);
});

test('raw 锚点可达则原样不动', () => {
  const v = '<li><a href="/en/about">About</a></li>';
  const [node] = run([raw(v)]);
  assert.equal(node.value, v);
});

test('raw 属性形态认不全(单引号 href)保守不动,交 dist 死链扫描兜底', () => {
  const v = "<li><a href='/en/zodiac/yin'>寅</a></li>";
  const [node] = run([raw(v)]);
  assert.equal(node.value, v);
});

test('raw 属性值含空格(aria-label 多词)是合法双引号形态,照常降级', () => {
  // 回归锚:残料校验曾只剥 attrsBody 一侧空白,多词值被误判「认不出」跳过
  const [node] = run([
    raw('<li><a href="/en/zodiac/yin" aria-label="Tiger branch page">寅</a></li>'),
  ]);
  assert.doesNotMatch(node.value, /<a /);
  assert.match(node.value, /<span aria-label="Tiger branch page" class="not-launched">/);
});

test('raw 属性 = 两侧带空格同样认得,照常降级', () => {
  const [node] = run([raw('<li><a href = "/en/zodiac/yin">寅</a></li>')]);
  assert.doesNotMatch(node.value, /<a /);
  assert.match(node.value, /<span class="not-launched">/);
});

test('raw 锚点可达且带 title="future" 声明,剥 future 其余原样(与 element 分支同语义)', () => {
  const [node] = run([raw('<li><a title="future" href="/en/about" data-x="1">About</a></li>')]);
  assert.equal(node.value, '<li><a href="/en/about" data-x="1">About</a></li>');
});

test('裸属性(disabled)认不全保守不动', () => {
  const v = '<li><a href="/en/zodiac/yin" disabled>寅</a></li>';
  const [node] = run([raw(v)]);
  assert.equal(node.value, v);
});

// overview 集合(分区总览页)路由须按 /{lang}/{slug} 登记(S07 批次五修):
// publishedRoutes 曾把 overview 登记成 /{lang}/overview/{slug} 集合段路由 ——
// 真实页面 /{lang}/ten-gods 永不可达(rail 总览行永久灰链),同时集合段
// 幽灵路由被误判可达。PREVIEW_DRAFTS 在模块加载期定格,须子进程注入环境
// 变量探真实行为(overview 草稿只在预览模式下登记进可达集)。
test('overview 集合按 /{lang}/{slug} 登记路由(无 /overview 幽灵路由)', () => {
  const siteRoot = fileURLToPath(new URL('..', import.meta.url));
  const mod = pathToFileURL(join(siteRoot, 'src/plugins/rehype-gray-links.mjs')).href;
  const out = execFileSync(process.execPath, ['-e',
    `import(${JSON.stringify(mod)}).then((m) => {` +
    `  console.log(m.isReachable('/en/overview/ten-gods') ? 'phantom' : 'clean');` +
    `  console.log(m.isReachable('/en/ten-gods') ? 'live' : 'gray');` +
    `})`,
  ], { cwd: siteRoot, env: { ...process.env, SITE_PREVIEW_DRAFTS: '1' } });
  const [phantom, overview] = out.toString().trim().split('\n');
  // 幽灵集合段路由必须不存在(存在 = contentRoute 特例回归)
  assert.equal(phantom, 'clean');
  // tenGods 分区已随 TASK-22(2026-11-30)打开:预览模式与常态下总览路由
  // 都可达。再关分区须先把已发布页改回草稿(否则孤页检查拦截),届时改回 'gray'。
  assert.equal(overview, 'live');
});

// rehype-gray-links 插件行为锚定(S07)。
// 运行:node --test site/tests/test-gray-links.mjs(与 launch.test.mjs 同模式,零依赖)。
// 注意「内容页目标不可达」用例依赖仓库当前状态(jia-wood 是草稿且 dayMaster
// 分区未开):发布该页并开分区后,该用例须翻转为「保留为链接」——届时改断言,别删用例。
import test from 'node:test';
import assert from 'node:assert/strict';
import { rehypeGrayLinks, isReachable } from '../src/plugins/rehype-gray-links.mjs';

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

test('内容页目标不可达降级为灰(jia-wood 目前是草稿且 dayMaster 分区未开)', () => {
  // 不可达有两个独立前提:页面是草稿(published:false)或分区关
  // (launch.json dayMaster.enabled=false)。S08 开分区但页面仍草稿时断言
  // 不变;页面发布且分区也开时才须翻转为「保留为链接」——届时改断言,别删用例。
  assert.equal(isReachable('/en/day-master/jia-wood'), false);
  const [node] = run([a('/en/day-master/jia-wood')]);
  assert.equal(node.tagName, 'span');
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

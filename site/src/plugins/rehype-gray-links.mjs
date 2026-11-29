// 内容正文灰链降级(S07 发布规则,S04 灰链语义在 markdown 内容侧的渲染层实现)。
//
// 规则(slice S07 L34「目标页未发布时按 S04 的规则显示为灰色」):
//   markdown 源里的站内链接永远保留;构建期判定目标可达性,
//   不可达 → 降级为 <span class="not-launched">(不可点、半透明),
//   目标将来发布 / 分区上线后自动恢复为 <a>——不需要回改 markdown。
//
// 可达性口径(与 tools/check_site_content.py 的死链判定同构):
//   可达 = (静态路由(按 pages/ 实际存在推导;根 / 由 public/_redirects
//          302 → /en 承担,不对应 pages 文件,一并视为可达)
//          或 已发布内容页(published: true;SITE_PREVIEW_DRAFTS=1 预览构建
//          放宽到全部内容页,与 [slug].astro getStaticPaths 同口径))
//          ∧ launch.json 分区已上线(matchSection,site/src/data/launch.mjs 单一事实源)。
//   注意静态路由这里按「构建面」(pages/ 下真实文件)推导,而非 checker 的
//   KNOWN_STATIC_ROUTES(那是规划面,含尚未编写的 /en/guides)——链接可达必须
//   对应 dist 里真实生成的页面。
//
// 降级只断导航:保留 data-* 等非导航属性。remark-term-links 的术语链接靠
// data-zh/data-title/data-def 驱动 hover 释义卡(enhance.ts 查 .term[data-def]),
// 目标页上线前释义卡照常工作,灰显的只是跳转。
//
// 与 checker 的分工:checker(Python)对 markdown 链接做源级死链检查,
// 指向未发布/未上线目标的链接须在源里标 `"future"`(title)豁免;本插件在
// 渲染层按可达性统一降级(不依赖 future 标记,future 只是给 checker 的声明)。
// 双向兜底:漏标 future → checker FAIL;绕过 npm build → dist 无降级时
// checker 的产物死链扫描兜底。
//
// 可达集在构建进程内只算一次(单次构建中文件系统不变)。astro dev 下改
// launch.json / 内容发布态需重启 dev server 才反映——本插件是构建面工具,
// 产物以 `npm run build` 为准。

import { readFileSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { matchSection } from '../data/launch.mjs';

const SITE_ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const PREVIEW_DRAFTS = process.env.SITE_PREVIEW_DRAFTS === '1';

/** launch.json 在模块加载期读取,读取/结构异常显式失败并包一层可定位的
 *  错误信息(与 checker 的 load_launch_sections 同一态度)。 */
function loadSections() {
  const path = join(SITE_ROOT, 'src/data/launch.json');
  let data;
  try {
    data = JSON.parse(readFileSync(path, 'utf8'));
  } catch (e) {
    throw new Error(`rehype-gray-links: launch.json 读取/解析失败(${path}): ${e.message}`);
  }
  if (!data || typeof data !== 'object' || !data.sections || typeof data.sections !== 'object') {
    throw new Error(`rehype-gray-links: launch.json 结构不符:须为 {"sections": {…}}(${path})`);
  }
  return data.sections;
}
const SECTIONS = loadSections();

/** 目录下全部文件(非递归)。目录不存在(ENOENT)= 没有页面,语义上就是空;
 *  其余错误(权限/IO)显式抛出——吞掉会把整站静默灰显。 */
function listDir(dir) {
  try {
    return readdirSync(dir, { withFileTypes: true });
  } catch (e) {
    if (e?.code === 'ENOENT') return [];
    throw e;
  }
}

/** 递归收集 .astro 文件相对路径(pages 面小,递归成本可忽略)。 */
function walkAstro(dir, rel = []) {
  const out = [];
  for (const ent of listDir(dir)) {
    if (ent.name.startsWith('_') || ent.name.startsWith('.')) continue;
    const r = [...rel, ent.name];
    if (ent.isDirectory()) {
      out.push(...walkAstro(join(dir, ent.name), r));
    } else if (ent.name.endsWith('.astro')) {
      out.push(r.join('/'));
    }
  }
  return out;
}

/** 静态路由 = pages/ 真实 .astro 文件 + 根 /(public/_redirects 302 → /en,
 *  不对应 pages 文件;checker 的 KNOWN_STATIC_ROUTES 同样含 /,两侧口径一致);
 *  动态路由(路径段含 [ )跳过——那是内容页。 */
function staticRoutes() {
  const routes = new Set(['/']);
  for (const rel of walkAstro(join(SITE_ROOT, 'src/pages'))) {
    if (rel.split('/').some((seg) => seg.includes('['))) continue;
    const noExt = rel.replace(/\.astro$/, '');
    const segs = noExt.split('/');
    const route = segs[segs.length - 1] === 'index' ? '/' + segs.slice(0, -1).join('/') : '/' + noExt;
    routes.add(route === '//' ? '/' : route);
  }
  return routes;
}

/** 内容页路由:content/{collection}/{lang}/{slug}.md。默认只算 published: true;
 *  SITE_PREVIEW_DRAFTS=1 预览构建放宽到全部(与 [slug].astro getStaticPaths 的
 *  preview || published 同口径——预览 dist 里草稿页真实存在,链接不该被误灰显)。 */
function publishedRoutes() {
  const routes = new Set();
  const contentDir = join(SITE_ROOT, 'src/content');
  for (const col of listDir(contentDir)) {
    if (!col.isDirectory()) continue;
    for (const lang of listDir(join(contentDir, col.name))) {
      if (!lang.isDirectory() || !['en', 'zh-hant'].includes(lang.name)) continue;
      for (const f of listDir(join(contentDir, col.name, lang.name))) {
        if (!f.name.endsWith('.md')) continue;
        const text = readFileSync(join(contentDir, col.name, lang.name, f.name), 'utf8');
        const fm = text.split('---', 2)[1] ?? '';
        if (PREVIEW_DRAFTS || /^\s*published:\s*true\s*$/m.test(fm)) {
          routes.add(`/${lang.name}/${col.name}/${f.name.replace(/\.md$/, '')}`);
        }
      }
    }
  }
  return routes;
}

let reachableCache = null;

/** 可达路由全集(构建面 + launch 过滤),进程内缓存一次。 */
function reachableSet() {
  if (!reachableCache) {
    const all = new Set([...staticRoutes(), ...publishedRoutes()]);
    reachableCache = new Set(
      [...all].filter((route) => {
        // rest = 去掉语言段的完整剩余路径(勿用 split 限参推导——JS 的 limit
        // 截断数组丢弃尾段,与 Python split("/", 2) 的 maxsplit 语义相反,
        // 多段前缀时会静默漂移)
        const segs = route.split('/');
        if (segs.length < 2 || !['en', 'zh-hant'].includes(segs[1])) return true;
        const rest = '/' + segs.slice(2).join('/');
        return matchSection(SECTIONS, rest);
      })
    );
  }
  return reachableCache;
}

/** 供测试与诊断:给定站点路径是否可达。 */
export function isReachable(pathname) {
  const clean = pathname.split('#')[0].split('?')[0].replace(/\/+$/, '') || '/';
  return reachableSet().has(clean);
}

/** 降级断导航的属性(href/title/target/rel),其余(data-* 等)原样保留——
 *  术语链接的 data-zh/data-title/data-def 是 hover 释义卡的数据源
 *  (enhance.ts 查 .term[data-def]),灰显不杀释义卡;title 丢弃是让
 *  future 声明不残留成灰 span 上的难看 tooltip。
 *  取舍:降级 span 不加 tabindex,键盘用户暂时失去该术语的释义卡——
 *  目标页上线恢复 <a> 即回,灰显期不做假交互。 */
const NAV_PROPS = new Set(['href', 'title', 'target', 'rel']);

function demote(node) {
  node.tagName = 'span';
  const next = {};
  for (const [k, v] of Object.entries(node.properties ?? {})) {
    if (!NAV_PROPS.has(k)) next[k] = v;
  }
  const cls = node.properties?.className;
  next.className = Array.isArray(cls) ? [...cls, 'not-launched'] : ['not-launched'];
  node.properties = next;
}

function walk(node) {
  if (!node.children) return;
  for (const child of node.children) {
    if (child.type === 'element' && child.tagName === 'a') {
      const href = child.properties?.href;
      if (typeof href === 'string' && href.startsWith('/') && !href.startsWith('/#')) {
        if (isReachable(href)) {
          // 可达:future 只是给 checker 的源级声明,别让它变成难看的 tooltip
          if (child.properties.title === 'future') delete child.properties.title;
        } else {
          demote(child);
        }
      }
    }
    walk(child);
  }
}

export function rehypeGrayLinks() {
  reachableSet(); // 构建期尽早初始化,数据缺失在第一页就暴露
  return (tree) => walk(tree);
}

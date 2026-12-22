// 站内链接「页面级可达」判定(TASK-22,2026-11-30 外评:全站出链统一口径)。
//
// 单一事实源:插件(rehype-gray-links)与组件(Header / Footer /
// DayMasterGrid / Library / DayMasterPage / TenGodsPage / TenGodsRail /
// NeighborsNav)都从这里导入 isReachable——组件不再从「插件文件」里取业务
// 判断,也不再各自只看分区开关(isLaunched)。同一件事此前有三种判断
// (插件=页面级可达 ✓ / 页头页脚=只看开关 ✗ / 首页矩阵与 Library=写死灰显 ✗),
// 已发布页在页头页脚灰显、未写页在分区打开后变成死链,全是这三种判断打架的
// 结果;现在收敛成这一个模块。
//
// 可达口径(与 tools/check_site_content.py 的源级死链判定同构):
//   可达 = (静态路由(按 pages/ 实际存在推导;根 / 由 public/_redirects
//          302 → /en 承担,不对应 pages 文件,一并视为可达)
//          或 已发布内容页(published: true;SITE_PREVIEW_DRAFTS=1 预览构建
//          放宽到全部内容页,与 [slug].astro getStaticPaths 同口径))
//          ∧ launch.json 分区已上线(matchSection,launch.mjs 单一事实源)。
//
// launch.json 分区开关的含义随 TASK-22 改为「该分区允许出链」:开关开着、
// 目标页存在才出链,没写的照旧灰显——以后每发布一批内容页即可开放对应分区,
// 不需要等整个分区写完;反过来,关掉某个分区前必须先把该分区已发布的页改回
// published: false,否则 check_site_seo 的孤页检查会拦下(无入链的已发布页)。
//
// 注意静态路由这里按「构建面」(pages/ 下真实文件)推导,而非 checker 的
// KNOWN_STATIC_ROUTES(那是规划面,含尚未编写的 /en/guides)——链接可达必须
// 对应 dist 里真实生成的页面;checker 的 future 合理性校验则按「规划路由
// 全集」判断(含 terms.json 各组 path × 双语),两侧口径不同是设计而非分叉:
// 渲染层判定「现在能不能点」,checker 判定「将来会不会存在」。
//
// 可达集在构建进程内只算一次(单次构建中文件系统不变)。astro dev 下改
// launch.json / 内容发布态需重启 dev server 才反映——本模块是构建面工具,
// 产物以 `npm run build` 为准。

import { readFileSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { matchSection } from './launch.mjs';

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
    throw new Error(`reachability: launch.json 读取/解析失败(${path}): ${e.message}`);
  }
  if (!data || typeof data !== 'object' || !data.sections || typeof data.sections !== 'object') {
    throw new Error(`reachability: launch.json 结构不符:须为 {"sections": {…}}(${path})`);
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

/** 站点根下 src/pages/ 的全部 .astro 文件(相对 src/pages 的路径,含动态路由;
 *  跳过 `_` / `.` 开头的文件与目录)。staticRoutes() 与渲染缓存指纹
 *  (scripts/invalidate-render-cache.mjs)共用这一份——「pages/ 下有哪些页面」
 *  是可达集的输入之一,两处不得分叉(TASK-38.2)。 */
export function listAstroFiles(siteRoot) {
  return walkAstro(join(siteRoot, 'src/pages'));
}

/** 静态路由 = pages/ 真实 .astro 文件 + 根 /(public/_redirects 302 → /en,
 *  不对应 pages 文件;checker 的 KNOWN_STATIC_ROUTES 同样含 /,两侧口径一致);
 *  动态路由(路径段含 [ )跳过——那是内容页。 */
function staticRoutes() {
  const routes = new Set(['/']);
  for (const rel of listAstroFiles(SITE_ROOT)) {
    if (rel.split('/').some((seg) => seg.includes('['))) continue;
    const noExt = rel.replace(/\.astro$/, '');
    const segs = noExt.split('/');
    const route = segs[segs.length - 1] === 'index' ? '/' + segs.slice(0, -1).join('/') : '/' + noExt;
    routes.add(route === '//' ? '/' : route);
  }
  return routes;
}

// URL 不走默认 /{lang}/{collection}/{slug} 的集合 → 路由函数:TASK-46.3 的年份页(与生肖页同一个
// 动态路由)、TASK-47 的生肖配对页与配对总览(都挂在 /zodiac 前缀下,归 zodiac 分区管)。
// 新增特例只在这里登记一行(2026-12-22 两条分支合并时把年份页的特例也收进这张表)
const CONTENT_ROUTE_RULES = {
  // 年份页(TASK-46.3):/{lang}/zodiac/year-of-…,与生肖页同一个动态路由
  // pages/[lang]/zodiac/[slug].astro(产物 zodiac/{slug}.html)
  'zodiac-year': (langName, slug) => `/${langName}/zodiac/${slug}`,
  // 78 对配对页:/{lang}/zodiac/compatibility/{a}-and-{b}
  'zodiac-compatibility': (langName, slug) => `/${langName}/zodiac/compatibility/${slug}`,
  // 配对总览:/{lang}/zodiac/compatibility(URL 无 slug 段,页面在 pages/[lang]/zodiac/compatibility.astro)
  'zodiac-compatibility-overview': (langName) => `/${langName}/zodiac/compatibility`,
};

/** 内容文件 → 站点路由。普通集合 /{lang}/{collection}/{slug};overview 集合是
 *  分区总览页,slug 即路由段(/{lang}/{slug},URL 无集合段,页面在
 *  pages/[lang]/{section}.astro);其余特例(年份页 / 生肖配对页与配对总览)见
 *  CONTENT_ROUTE_RULES——与
 *  tools/check_site_content.py 的 content_route() 同口径,两处不得分叉
 *  (漏特例 = 总览页永久灰链,S07 批次五 review 修)。 */
function contentRoute(colName, langName, fileName) {
  const slug = fileName.replace(/\.md$/, '');
  if (colName === 'overview') return `/${langName}/${slug}`;
  const rule = Object.hasOwn(CONTENT_ROUTE_RULES, colName) ? CONTENT_ROUTE_RULES[colName] : undefined;
  return rule ? rule(langName, slug) : `/${langName}/${colName}/${slug}`;
}

/** 单个内容文件的「已发布」判定——全站唯一一份(published: true 的正则只许
 *  写在这里)。previewDrafts = SITE_PREVIEW_DRAFTS === '1' 时放宽到全部内容页
 *  (与 [slug].astro getStaticPaths 的 preview || published 同口径——预览 dist 里
 *  草稿页真实存在,链接不该被误灰显)。
 *  渲染缓存指纹(scripts/invalidate-render-cache.mjs)直接 import 本函数,
 *  不得另抄一份正则(TASK-38.2):两边判定不一致 = 缓存按一个口径算指纹、
 *  渲染按另一个口径出链,改发布状态后静默复用旧 HTML。
 *  frontmatter 的切分与 Astro content layer 用同一条正则(FRONTMATTER_RE):判定必须
 *  落在 Astro 真正解析出的那一段上。此前用 `text.split('---', 2)[1]`——值里夹着行内
 *  `---`(如 `title: 甲---乙`)会在那里提前截断,Astro 认为已发布、这里认为是草稿:
 *  指向它的链接误灰显,之后翻 published 指纹也不变(少清缓存,正是会出事的那个方向)。
 *  与 site/tests/render-cache.test.mjs 用 Astro 自己的 parseFrontmatter 锁 parity。 */
export function isPublishedContent(text, previewDrafts) {
  if (previewDrafts) return true;
  const fm = FRONTMATTER_RE.exec(text)?.[1] ?? '';
  return /^\s*published:\s*true\s*$/m.test(fm);
}

/** 内容文件 frontmatter 的切分——逐字照抄 Astro 的 `frontmatterRE`
 *  (`@astrojs/markdown-remark/dist/frontmatter.js`,astro 5.18):起始围栏在文件头
 *  (允许 BOM / 前导空白行),到第一个「换行后的 ---」为止(懒匹配,**不**要求结束围栏
 *  独占一行)。不直接 import astro 的包:它是 astro 的间接依赖,site/package.json 没有声明
 *  (只测试里拿它锁 parity)。astro 升级动到这条正则时,parity 测试会红,届时同步这里。 */
const FRONTMATTER_RE = /(?:^\uFEFF?|^\s*\n)(?:---|\+\+\+)([\s\S]*?\n)(?:---|\+\+\+)/;

/** 站点根下全部内容文件及其发布态:content/{collection}/{lang}/{slug}.md →
 *  [相对 src/content 的路径, 是否已发布],按路径排序。publishedRoutes() 与
 *  渲染缓存指纹共用(同一个枚举 + 同一个判定)。 */
export function listContentPublished(siteRoot, previewDrafts) {
  const out = [];
  const contentDir = join(siteRoot, 'src/content');
  for (const col of listDir(contentDir)) {
    if (!col.isDirectory()) continue;
    for (const lang of listDir(join(contentDir, col.name))) {
      if (!lang.isDirectory() || !['en', 'zh-hant'].includes(lang.name)) continue;
      for (const f of listDir(join(contentDir, col.name, lang.name))) {
        if (!f.name.endsWith('.md')) continue;
        const text = readFileSync(join(contentDir, col.name, lang.name, f.name), 'utf8');
        out.push([`${col.name}/${lang.name}/${f.name}`, isPublishedContent(text, previewDrafts)]);
      }
    }
  }
  return out.sort((a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0));
}

/** 内容页路由:content/{collection}/{lang}/{slug}.md,默认只算 published: true
 *  (预览构建放宽到全部,见 isPublishedContent)。 */
function publishedRoutes() {
  const routes = new Set();
  for (const [rel, published] of listContentPublished(SITE_ROOT, PREVIEW_DRAFTS)) {
    if (!published) continue;
    const [colName, langName, fileName] = rel.split('/');
    routes.add(contentRoute(colName, langName, fileName));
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

/** 供诊断:可达路由全集快照(进程内缓存,勿改写)。 */
export function knownReachableRoutes() {
  return reachableSet();
}

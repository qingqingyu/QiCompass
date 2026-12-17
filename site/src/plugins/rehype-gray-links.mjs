// 内容正文灰链降级(S07 发布规则,S04 灰链语义在 markdown 内容侧的渲染层实现)。
//
// 规则(slice S07 L34「目标页未发布时按 S04 的规则显示为灰色」):
//   markdown 源里的站内链接永远保留;构建期判定目标可达性,
//   不可达 → 降级为 <span class="not-launched">(不可点、半透明),
//   目标将来发布 / 分区上线后自动恢复为 <a>——不需要回改 markdown。
//
// 可达性口径(isReachable 单一事实源)在 src/data/reachability.mjs(TASK-22
// 起插件与组件共用同一数据层,本文件只保留「降级怎么渲染」的管线逻辑):
//   可达 = (静态路由 ∨ 已发布内容页)∧ launch.json 分区已上线。
//
// 降级只断导航:保留 data-* 等非导航属性。remark-term-links 的术语链接靠
// data-zh/data-title/data-def 驱动 hover 释义卡(enhance.ts 查 .term[data-def]),
// 目标页上线前释义卡照常工作,灰显的只是跳转。
//
// 与 checker 的分工:checker(Python)对 markdown 与正文手写 HTML(<a href>)
// 两种链接语法做同一条源级校验——死链 / future 豁免 / 规划路由 / 合盘正序
// (TASK-27,2026-11-30:此前只认 markdown 语法,200 条手写 HTML 合盘链接的
// 反序+拼错完全不受校验);指向未发布/未上线目标的链接须在源里标
// `"future"`(title 位)豁免。本插件在渲染层按可达性统一降级(不依赖
// future 标记,future 只是给 checker 的声明)。双向兜底:漏标 future →
// checker FAIL;绕过 npm build → dist 无降级时 checker 的产物死链扫描兜底。
// 剩余盲区收窄到「模板/组件(.astro)里的手写锚点」:checker 只扫 content
// 正文,组件出链靠 dist 死链扫描兜底。
//
// 模板侧约定(S07 批次一实测教训):任何 a 绑定的布局选择器(如 .rel a、
// td a、.rail-list a)都必须并列同款 span.not-launched 选择器——降级 span
// 不匹配 a 选择器,漏配 = 灰显区布局整片塌陷(.rel 曾 9 行×5 页塌成内联流)。
// 全局 .not-launched 只管 opacity/cursor,不管上下文布局。

import { isReachable, knownReachableRoutes } from '../data/reachability.mjs';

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
    } else if (child.type === 'raw' && typeof child.value === 'string' && child.value.includes('<a ')) {
      // 守卫只认 '<a '(空格分隔):<a\t / <a\n 形态不进降级——保守跳过,
      // 交 dist 死链扫描兜底,别把守卫放宽成递归解析
      child.value = demoteRawValue(child.value);
    }
    walk(child);
  }
}

// raw 内联 HTML 降级(S07 批次一实测补):markdown 里手写的 HTML(.rel 名单等)
// 在本管线里以 {type:'raw'} 字符串直通序列化,不解析成元素——element 分支
// 看不见,dist 里 <a> 原样漏出(2026-11-29 实测:compatibility 名单全裸奔)。
// 在字符串层做同语义变换:配对 <a …>…</a>,不可达 → <span class="not-launched">;
// 可达但带 title="future" → 剥掉 future 声明(与 element 分支同语义)。
// 属性只认「名="双引号值"」形态(值内空格、= 两侧空格都算认得);出现真认不出的
// 形态(单引号/无引号/裸属性)保守不动这个锚——宁可漏降级被 dist 死链扫描
// 兜底 FAIL,不猜着改写。
const RAW_ANCHOR_RE = /<a\b([^>]*)>([\s\S]*?)<\/a>/g;
const RAW_ATTR_RE = /([^\s=]+)\s*=\s*"([^"]*)"/g;

function demoteRawValue(value) {
  return value.replace(RAW_ANCHOR_RE, (whole, attrsBody, inner) => {
    const attrs = [...attrsBody.matchAll(RAW_ATTR_RE)];
    const attr = (name) => attrs.find(([, n]) => n === name)?.[2];
    const href = attr('href');
    if (typeof href !== 'string' || !href.startsWith('/') || href.startsWith('/#')) {
      return whole;
    }
    // 残料校验:两侧同剥空白后比对(只剥 attrsBody 一侧会把「值内含空格」
    // 「= 两侧含空格」的合法双引号形态误判成认不出——2026-11-29 review 修)。
    // 剥空比对相等 ⇔ 属性段的每个非空白字符都被已识别属性覆盖,空白间插无害。
    const consumed = attrs.map(([match]) => match).join('').replace(/\s+/g, '');
    if (consumed !== attrsBody.replace(/\s+/g, '')) return whole;
    if (isReachable(href)) {
      // 可达:常态字节不动;仅当带 future 声明时重建(剥 title,其余属性原样)
      if (!attrs.some(([, name, val]) => name === 'title' && val === 'future')) return whole;
      const keptAttrs = attrs.filter(([, name, val]) => !(name === 'title' && val === 'future'));
      return `<a ${keptAttrs.map(([match]) => match).join(' ')}>${inner}</a>`;
    }
    const kept = [];
    let classVal = null;
    for (const [, name, val] of attrs) {
      if (NAV_PROPS.has(name)) continue;
      if (name === 'class') { classVal = val; continue; }
      kept.push(`${name}="${val}"`);
    }
    kept.push(`class="${classVal ? `${classVal} not-launched` : 'not-launched'}"`);
    return `<span ${kept.join(' ')}>${inner}</span>`;
  });
}

export function rehypeGrayLinks() {
  knownReachableRoutes(); // 构建期尽早初始化,数据缺失在第一页就暴露(可达集进程内缓存一次)
  return (tree) => walk(tree);
}

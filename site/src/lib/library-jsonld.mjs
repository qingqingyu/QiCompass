// Library 页的结构化数据与 meta description 生成(TASK-39.5)。
//
// 两件事,en / zh-hant 两个 library.astro 共用(domain 由页面传入——页面本就 import
// src/data/site.ts 的 SITE;本模块保持纯函数,不做文件读取,Vite SSR chunk 里
// import.meta.url 不可靠):
//   1. DefinedTermSet 节点:hasDefinedTerm 列出页面上**可点击**(isReachable)的每个词条,
//      带 name(本页语言)/ alternateName(另一种写法)/ url / inDefinedTermSet;灰显(未发布)
//      的词条不列——目标页发布后重建,自动出现在结构化数据里,与页面出链同一判定。
//   2. 站点描述一句:JSON-LD 的 description 与 meta description 用同一句,按**实际已上线**
//      的内容分区生成(分区名表 src/lib/sections.mjs,与 gen-llms.mjs 共用一份),不再写
//      未发布的神煞与六十日柱。长度按 SEO 分带(en 140–160 字符 / zh-hant 60–90 字,
//      tools/check_site_seo.py 规则 2 同口径)断言:分区增减导致句子出带 = 构建期显式
//      失败并点名,不静默出一份伤搜索摘要的描述。
//
// 词条与可达判断复用页面渲染已在用的数据:页面把各自数组整理成统一的
// { name, alternateName, href } 传入(display 名即页面显示名),本模块只做 isReachable
// 过滤 + 节点组装,不另起一份词条表或路径表。

import { SECTIONS, sectionIsLive, sectionName } from "./sections.mjs";
import { isReachable, knownReachableRoutes } from "../data/reachability.mjs";

/** SEO 分带(规则 2 同口径)。 */
const DESC_BAND = { en: [140, 160], "zh-hant": [60, 90] };

/** 英文并列:A and B / A, B and C;单个原样。 */
function joinEn(items) {
  return items.length <= 1 ? items[0] : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;
}

/** 中文并列:A、B,以及 C;单个原样。「以及」与末项之间只在末项以 ASCII 字母 / 数字开头时
 *  留一个空格(站内中英混排口径:「以及 55 組日主合盤配對」),汉字开头不留——此前恒留,
 *  两个分区时生成「十日主,以及 十神」(2026-12-17 总 review 实测)。 */
function joinZh(items) {
  if (items.length <= 1) return items[0];
  const last = items[items.length - 1];
  return `${items.slice(0, -1).join("、")},以及${/^[A-Za-z0-9]/.test(last) ? " " : ""}${last}`;
}

// 句子模板:每语言「富」「简」两版。富版给多分区态;分区减少后富版会短于分带下限,
// 退到简版(尾部更长,把句子撑回带内)。两个模板都出带 = 抛错点名长度与分带。
const TEMPLATES = {
  en: {
    rich: (ms) => `Every term in a BaZi chart, explained plainly: ${joinEn(ms)}, each with a one-line definition.`,
    lean: (ms) => `Plain-English BaZi reference: ${joinEn(ms)} — one-line definitions with classical sources, from a deterministic engine, no predictions.`,
  },
  "zh-hant": {
    rich: (ms) => `命盤裡的每一個字、每一個術語,用平實的話解釋:${joinZh(ms)}——每頁開頭一句簡答,附出處,持續增補。`,
    lean: (ms) => `八字知識庫,用平實的話解釋:${joinZh(ms)}——每頁開頭一句簡答,附《三命通會》等古典出處,由確定性引擎核對,不作預測,持續增補。`,
  },
};

/**
 * 句子选择(纯函数):mentions = 已上线分区的名词短语(按展示顺序)。优先富版,出带退简版
 * (分区减少后富版短于分带下限,简版尾部更长把句子撑回带内);都出带 / mentions 为空 /
 * 语言未登记 → 抛错点名。
 */
export function pickDescription(lang, mentions) {
  // 语言段只认自有键:TEMPLATES[lang] 对 "constructor" 这类撞原型链的值不报错,带着
  // Object 函数往下走到 "t.rich is not a function"(gen-llms 的语言段同一教训)
  if (!Object.hasOwn(TEMPLATES, lang)) {
    throw new Error(
      `library-jsonld(${lang}): 语言未登记(只有 ${Object.keys(TEMPLATES).join(" / ")} 有句子模板)`);
  }
  if (mentions.length === 0) {
    // 分区全下线时 joinEn/joinZh 会把 undefined 拼进模板串,长度检查未必拦得住
    // (可能恰好落带内)——与下方「都出带抛错」同一态度:显式失败,不静默出垃圾句。
    throw new Error(`library-jsonld(${lang}): 已上线内容分区为 0,描述句无从生成(请复核 launch.json 分区开关与内容发布态)`);
  }
  const t = TEMPLATES[lang];
  const candidates = [t.rich(mentions), t.lean(mentions)];
  // 测量用 trim 后长度:tools/check_site_seo.py 规则 2 按 len(html.unescape(desc).strip())
  // 计(去首尾空白),这里同口径,模板出现首尾空白时两侧不会一个过一个挂。
  const [min, max] = DESC_BAND[lang];
  const sentence = candidates.find((s) => s.trim().length >= min && s.trim().length <= max);
  if (!sentence) {
    throw new Error(
      `library-jsonld(${lang}): 生成的描述长度超出 ${min}–${max}` +
      `(候选 ${candidates.map((s) => `${s.trim().length} 字`).join(" / ")};分区增减后请调整本模块的句子模板)`);
  }
  return sentence;
}

/**
 * 按已上线分区生成 Library 描述(构建期;可达集 = knownReachableRoutes 进程内缓存)。
 * 句子选择见 pickDescription。
 */
export function libraryDescription(lang) {
  const mentions = SECTIONS.filter((s) => sectionIsLive(s, knownReachableRoutes()))
    .map((s) => sectionName(s, lang, "mention"));
  return pickDescription(lang, mentions);
}

/**
 * DefinedTermSet 节点。entries = 页面词条整理后的统一形态({ name, alternateName, href },
 * display 名即页面显示名);只有 isReachable 的词条列出(灰显不列),与页面出链同一判定。
 * domain = SITE.domain,setUrl = Library 页规范网址(节点的 url 与词条的 inDefinedTermSet),
 * name = 集合名(与页面 CollectionPage 同一个标题,页面传入)。
 * 组装参数缺失 / 可达词条为 0 都抛错(不静默出残缺或空集合节点)。
 */
export function definedTermSetNode(lang, { domain, setUrl, name }, entries) {
  if (!domain || !setUrl || !name) {
    throw new Error(`library-jsonld(${lang}): domain / setUrl / name 缺失,DefinedTermSet 节点无从组装(缺了会静默出残缺节点)`);
  }
  const live = entries.filter((e) => isReachable(e.href));
  if (live.length === 0) {
    throw new Error(`library-jsonld(${lang}): 可达词条为 0,DefinedTermSet 无从列出(目标页全部灰显时不应渲染空集合)`);
  }
  return {
    "@type": "DefinedTermSet",
    name,
    url: setUrl,
    hasDefinedTerm: live.map((e) => ({
      "@type": "DefinedTerm",
      name: e.name,
      alternateName: e.alternateName,
      url: domain + e.href,
      inDefinedTermSet: setUrl,
    })),
  };
}

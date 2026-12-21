// Library 页的结构化数据与 meta description 生成(TASK-39.5)。
//
// 两件事,en / zh-hant 两个 library.astro 共用(domain 由页面传入——页面本就 import
// src/data/site.ts 的 SITE;本模块保持纯函数,不做文件读取,Vite SSR chunk 里
// import.meta.url 不可靠):
//   1. DefinedTermSet 节点:hasDefinedTerm 列出页面上**可点击**(isReachable)的每个词条,
//      带 name(本页语言)/ alternateName(另一种写法)/ url / inDefinedTermSet;灰显(未发布)
//      的词条不列——目标页发布后重建,自动出现在结构化数据里,与页面出链同一判定。
//   2. 站点描述一句:JSON-LD 的 description 与 meta description 用同一句,按**实际已上线**
//      的内容分区生成,不再写未发布的神煞与六十日柱。长度按 SEO 分带(en 140–160 字符 /
//      zh-hant 60–90 字,tools/check_site_seo.py 规则 2 同口径)断言:分区增减导致句子出带 =
//      构建期显式失败并点名,不静默出一份伤搜索摘要的描述。
//
// 「已上线分区」名单、长度分带、并列名词的拼法、按长度选句都只有一份,TASK-42.1 起与
// Library 页标题 / 首页描述(site-copy.mjs)共用:名单 = sections.mjs 的 liveSections(可达路由
// 全集),分带与选句 = site-copy.mjs 的 bandFor / pickByLength,拼法 = sections.mjs 的
// joinEn / joinZh(此前这里与 gen-llms.mjs 各写一份 joinEn)。
//
// 词条与可达判断复用页面渲染已在用的数据:页面把各自数组整理成统一的
// { name, alternateName, href } 传入(display 名即页面显示名),本模块只做 isReachable
// 过滤 + 节点组装,不另起一份词条表或路径表。

import { joinEn, joinZh, liveSections, sectionName } from "./sections.mjs";
import { isReachable, knownReachableRoutes } from "../data/reachability.mjs";
import { bandFor, pickByLength } from "./site-copy.mjs";

// 句子模板:富 / 简两版每语言都有;宽版只有 en 有(TASK-46.3)。富版给多分区态;分区减少后
// 富版会短于分带下限,退到简版(尾部更长,把句子撑回带内);分区多到富版 / 简版都超出上限
// (四个分区都上线的 en:187 / 228 字符)退到宽版——富版句多带一段尾巴,分区名换短名
// (sections.mjs 的 title 字段);最后一个候选是简版换短名(不新增句子)。都出带 = 抛错点名。
// zh-hant 不设宽版:四个分区的富版 67 字在 60–90 带内,宽版用不上——此前这里放过一份与
// 简版逐字相同的 wide,候选 3 恒等于候选 4(死候选),已删;不为用不上的形态写永远不显示的句子。
const TEMPLATES = {
  en: {
    rich: (ms) => `Every term in a BaZi chart, explained plainly: ${joinEn(ms)}, each with a one-line definition.`,
    lean: (ms) => `Plain-English BaZi reference: ${joinEn(ms)} — one-line definitions with classical sources, from a deterministic engine, no predictions.`,
    wide: (ms) => `Every term in a BaZi chart, explained plainly: ${joinEn(ms)}, each with a one-line definition and a note on its classical source.`,
  },
  "zh-hant": {
    rich: (ms) => `命盤裡的每一個字、每一個術語,用平實的話解釋:${joinZh(ms)}——每頁開頭一句簡答,附出處,持續增補。`,
    lean: (ms) => `八字知識庫,用平實的話解釋:${joinZh(ms)}——每頁開頭一句簡答,附《三命通會》等古典出處,由確定性引擎核對,不作預測,持續增補。`,
  },
};

/**
 * 句子选择(纯函数):mentions = 已上线分区的名词短语(按展示顺序),shortNames = 同序的
 * 短名(sections.mjs 的 title;缺省同 mentions)。优先富版,出带退简版(分区减少后富版短于
 * 分带下限,简版尾部更长把句子撑回带内),再退宽版(有宽版的语言;分区增多后前两个都超上限)
 * 与「简版换短名」;都出带 / mentions 为空 / 语言未登记 / 两份名单条数不等 → 抛错点名。长度带的取法与按长度选句在
 * site-copy.mjs(pickByLength),与 Library 页标题 / 首页描述同一份实现。
 */
export function pickDescription(lang, mentions, shortNames = mentions) {
  const where = `library-jsonld(${lang})`;
  // 语言段只认自有键:TEMPLATES[lang] 对 "constructor" 这类撞原型链的值不报错,带着
  // Object 函数往下走到 "t.rich is not a function"(gen-llms 的语言段同一教训)
  if (!Object.hasOwn(TEMPLATES, lang)) {
    throw new Error(`${where}: 语言未登记(只有 ${Object.keys(TEMPLATES).join(" / ")} 有句子模板)`);
  }
  if (mentions.length === 0) {
    // 分区全下线时无从列项(sections.mjs 的 joinEn/joinZh 对空列表直接抛错,不许把空串
    // 拼进模板)——与下方「都出带抛错」同一态度:显式失败,不静默出垃圾句。
    throw new Error(`${where}: 已上线内容分区为 0,描述句无从生成(请复核 launch.json 分区开关与内容发布态)`);
  }
  if (shortNames.length !== mentions.length) {
    throw new Error(`${where}: 名词短语 ${mentions.length} 条与短名 ${shortNames.length} 条对不上(两份名单须同序同长)`);
  }
  const t = TEMPLATES[lang];
  const candidates = [t.rich(mentions), t.lean(mentions)];
  if (t.wide) candidates.push(t.wide(shortNames)); // 宽版只有登记了的语言才有(en;见 TEMPLATES 注)
  candidates.push(t.lean(shortNames));
  return candidates[pickByLength(where, candidates, bandFor(lang, where), "描述")];
}

/**
 * 按已上线分区生成 Library 描述(构建期;可达集 = knownReachableRoutes 进程内缓存,
 * 与 Library 页标题 / 首页描述同一份名单)。句子选择见 pickDescription。
 */
export function libraryDescription(lang) {
  const live = liveSections(knownReachableRoutes());
  return pickDescription(lang, live.map((s) => sectionName(s, lang, "mention")), live.map((s) => sectionName(s, lang, "title")));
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

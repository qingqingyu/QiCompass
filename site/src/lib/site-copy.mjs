// 按已上线内容分区生成的站点文案(TASK-42.1):Library 页 <title> 与首页 meta description。
// 此前这四处(en / zh-hant 各一处标题、一处描述)手写死,还写着没上线的五行 / 神煞,与 39.5 起
// 按分区生成的 Library 描述是两套口径;现在四处 + Library 描述同一份输入(sections.mjs 的
// liveSections:分区名表 + sectionIsLive 对可达路由全集的判定)、同一套长度规则。
//
// 结构与 39.5 的 pickDescription 相同:纯函数 pick(lang, 分区名单, …) 选句,构建期包装
// (libraryTitle / homeDescription)只负责取已上线分区;每处按顺序试几个模板,取第一个长度合规的,
// 都不合规 = 抛错点名每个候选的长度,不静默截断:
//   标题    ① heading 版 + 品牌后缀 → ② 短名(title 字段)版 + 后缀 → ③ heading 版裸标题 →
//           ④ 短名版裸标题。③④ 是 TASK-46.3 加的:四个分区都上线时 en 连短名版加后缀也放不进
//           60,按规格 §6「超长时去掉品牌后缀」退让——BaseHead 对「主词 + 空格 + 后缀 > 60」的
//           标题正是剥后缀裸出主词,这里显式选它并仍要求主词自身 ≤ 60(不是 42.1 那种没人发现
//           的裸出);①② 命中时行为与 TASK-42.1 完全相同
//   首页描述 ① 富版(heading 名)→ ② 尾部更长(分区减少、原句短于分带下限时撑回带内)→ ③④ 同两个
//           模板换短名(title;TASK-46.3:四个分区都上线时 en 富版 169 / 尾长版 196 都超上限,短名版
//           富版 147 在带内;「日主 + 十神 + 生肖」这类组合则落到短名版尾长版);四个都出带 = 构建
//           失败,由人改文案(文案是用户过目项,不该机器截)
// 零个分区:Library 标题无从生成,与 39.5 的 Library 描述一样抛错;首页描述换成不提知识库的
// 一句(首页本身照常有内容),同样要落在分带内。
//
// 长度规则与 tools/check_site_seo.py 规则 1 / 2 同口径(这里的常量是那份规则的镜像):
//   title        整体 ≤ TITLE_MAX(60),含 BaseHead 按需加的品牌后缀——按「主词 + 空格 + 后缀」
//                算,保证 BaseHead 不会因超长把后缀剥掉(改前的 en 标题 55 + 空格 + 后缀 11 = 67,一直裸出)
//   description  DESC_BAND:en 140–160 字符 / zh-hant 60–90 字,按 trim 后长度计
// 长度规则(DESC_BAND / pickByLength / bandFor)不只本模块用:library-jsonld.mjs 的 Library 描述
// (TASK-39.5)从这里 import——改这里等于同时改它(site/tests/library-jsonld.test.mjs 锁它的分带)。
// 本模块保持纯函数、不读文件、不 import site.ts(Vite SSR chunk 里 import.meta.url 不可靠;
// 裸 Node 的 node --test 也 import 不了 TS):品牌后缀由页面传入(SITE.brand[lang].titleSuffix),
// 可达路由经 reachability.mjs 的进程内缓存取(与 library-jsonld.mjs 同一条路)。

import { joinEn, joinZh, liveSections, sectionName } from "./sections.mjs";
import { knownReachableRoutes } from "../data/reachability.mjs";

/** <title> 整体上限(含品牌后缀),tools/check_site_seo.py 规则 1 的 TITLE_MAX。 */
export const TITLE_MAX = 60;

/** description 语言分带(规则 2 同口径):en 140–160 字符 / zh-hant 60–90 字
 *  (CJK SERP 摘要截断更早,拉长反而伤展示)。 */
export const DESC_BAND = { en: [140, 160], "zh-hant": [60, 90] };

/**
 * 候选句里第一个长度合规的下标;都不合规 → 抛错点名每个候选的长度与规则。
 * where = 报错前缀(模块(语言)),what = 「标题」/「描述」,[min, max] = 长度带,min 为 0
 * 表示只有上限(标题)。测量用 trim 后长度:check_site_seo.py 规则 1 / 2 按
 * len(html.unescape(…).strip()) 计,这里同口径,模板出现首尾空白时两侧不会一个过一个挂。
 */
export function pickByLength(where, candidates, [min, max], what) {
  const lengths = candidates.map((s) => s.trim().length);
  const hit = lengths.findIndex((n) => n >= min && n <= max);
  if (hit === -1) {
    const band = min > 0 ? `超出 ${min}–${max}` : `超过 ${max}`;
    throw new Error(
      `${where}: 生成的${what}长度${band}(候选 ${lengths.map((n) => `${n} 字`).join(" / ")};` +
      `分区增减后请调整句子模板)`);
  }
  return hit;
}

/** 该语言的长度分带。只认自有键:普通对象下标对 "constructor" 这类撞原型链的值不报错,
 *  解构出 undefined 往下走(pickDescription 的语言段同一教训)。 */
export function bandFor(lang, where) {
  if (!Object.hasOwn(DESC_BAND, lang)) {
    throw new Error(`${where}: 语言未登记(只有 ${Object.keys(DESC_BAND).join(" / ")} 有长度分带)`);
  }
  return DESC_BAND[lang];
}

// Library 页标题:主词 + 各分区名,逗号并列(沿用改前手写标题的形态「The BaZi Library — Day Masters,
// Ten Gods, Five Elements」)。rich 取 heading,lean 取短名 title;返回的是主词(不含品牌后缀,
// BaseHead 自己拼),长度按「主词 + 空格 + 后缀」校验。
const LIBRARY_TITLE = {
  en: (names) => `The BaZi Library — ${names.join(", ")}`,
  "zh-hant": (names) => `八字知識庫——${names.join("、")}`,
};

// 首页描述:保留改前句子的其余部分,只把「library of …」那段换成已上线分区名。
// rich = 改前的句子;lean = 尾部加一段(分区减少时撑回带内);none = 零分区时的句子(不提知识库)。
// 两个模板各用 heading 名与短名(title)各算一遍,四个候选按序取第一个落带的(TASK-46.3:
// 四个分区都上线时 en 的 heading 版都超上限,落到短名版富版)。名单的拼法随语言:en 用 joinEn,
// zh-hant 用「與」连接(后面直接接「的」,「以及」读着别扭);zh-hant 四个分区的短名与 heading
// 同字,后两个候选形同前两个,列在这里只为两种语言候选数一致。
const HOME_DESCRIPTION = {
  en: {
    join: joinEn,
    rich: (list) => `Deterministic BaZi charts with True Solar Time, plus a plain-English library of ${list}. No predictions, no labels.`,
    lean: (list) => `Deterministic BaZi charts with True Solar Time, plus a plain-English library of ${list}, with one-line definitions. No predictions, no labels.`,
    none: "Deterministic BaZi charts with True Solar Time, a 23:00 day boundary and month pillars set by solar terms. Free, no sign-up. No predictions, no labels.",
  },
  "zh-hant": {
    join: (items) => joinZh(items, "與"),
    rich: (list) => `確定性八字排盤(真太陽時修正、23:00 換日),附${list}的繁體中文知識庫;AI 只潤色不判斷,不作預測,不貼標籤。`,
    lean: (list) => `確定性八字排盤(真太陽時修正、23:00 換日),附${list}的繁體中文知識庫,每個條目開頭一句簡答;AI 只潤色不判斷,不作預測,不貼標籤。`,
    none: "確定性八字排盤(真太陽時修正、23:00 換日、月柱以節氣換月),同樣的出生資料永遠排出同一張盤;AI 只潤色不判斷,不作預測,不貼標籤。",
  },
};

/** 只认自有键:`HOME_DESCRIPTION[lang]` 对 "constructor" 这类撞原型链的值不报错,
 *  带着函数源码往下走(pickDescription 同一教训)。 */
function templatesFor(table, lang, where) {
  if (!Object.hasOwn(table, lang)) {
    throw new Error(`${where}: 语言未登记(只有 ${Object.keys(table).join(" / ")} 有句子模板)`);
  }
  return table[lang];
}

function pickLibraryCandidate(lang, sections, titleSuffix) {
  const where = `site-copy(${lang})`;
  const tpl = templatesFor(LIBRARY_TITLE, lang, where);
  if (typeof titleSuffix !== "string" || titleSuffix.trim() === "") {
    // 没有后缀就只量主词,BaseHead 拼上后缀后可能超 60——宁可在这里报缺,不要漏量
    throw new Error(`${where}: titleSuffix 缺失,标题长度无从按「主词 + 品牌后缀」校验(传 SITE.brand[${lang}].titleSuffix)`);
  }
  if (sections.length === 0) {
    throw new Error(`${where}: 已上线内容分区为 0,Library 标题无从生成(请复核 launch.json 分区开关与内容发布态)`);
  }
  const suffix = ` ${titleSuffix}`;
  const bare = [
    tpl(sections.map((s) => sectionName(s, lang, "heading"))),
    tpl(sections.map((s) => sectionName(s, lang, "title"))),
  ];
  const measured = [...bare.map((t) => t + suffix), ...bare];
  const hit = pickByLength(where, measured, [0, TITLE_MAX], "标题");
  return { text: bare[hit % bare.length], hasSuffix: hit < bare.length };
}

/**
 * Library 页标题(纯函数):sections = 已上线分区(展示顺序),titleSuffix = 该语言的
 * <title> 品牌后缀(site.ts 的 SITE.brand[lang].titleSuffix,BaseHead 拼接用的那一个)。
 * 返回主词。候选按序 = [heading 版 + 后缀, 短名版 + 后缀, heading 版裸标题, 短名版裸标题],
 * 取第一个 ≤ TITLE_MAX 的;裸标题两个候选是「分区多到连后缀都放不下」时的退让(规格 §6
 * 超长去后缀,BaseHead 对这种主词会剥后缀裸出——与这里的判定同口径,主词自身仍 ≤ 60)。
 * 语言未登记 / 后缀缺失 / 分区为 0 / 四个候选都超 → 抛错点名。
 */
export function pickLibraryTitle(lang, sections, titleSuffix) {
  return pickLibraryCandidate(lang, sections, titleSuffix).text;
}

/** pickLibraryTitle 选中的候选是否带品牌后缀(false = 裸标题退让,BaseHead 会剥后缀;
 *  两个候选主词相同、只差这一位时,测试靠它区分)。 */
export function libraryTitleHasSuffix(lang, sections, titleSuffix) {
  return pickLibraryCandidate(lang, sections, titleSuffix).hasSuffix;
}

/**
 * 首页描述(纯函数):sections = 已上线分区(展示顺序)。零分区取 none 句;否则候选 =
 * [rich(heading 名), lean(heading 名), rich(短名), lean(短名)],落带即取。
 * 语言未登记 / 都出带(含 none 句出带)→ 抛错点名。
 */
export function pickHomeDescription(lang, sections) {
  const where = `site-copy(${lang})`;
  const band = bandFor(lang, where);
  const t = templatesFor(HOME_DESCRIPTION, lang, where);
  if (sections.length === 0) {
    const none = [t.none];
    return none[pickByLength(where, none, band, "描述")];
  }
  const headings = t.join(sections.map((s) => sectionName(s, lang, "heading")));
  const titles = t.join(sections.map((s) => sectionName(s, lang, "title")));
  const candidates = [t.rich(headings), t.lean(headings), t.rich(titles), t.lean(titles)];
  return candidates[pickByLength(where, candidates, band, "描述")];
}

/** 构建期:Library 页标题(可达集 = knownReachableRoutes 进程内缓存,与 Library 描述同一份)。 */
export function libraryTitle(lang, titleSuffix) {
  return pickLibraryTitle(lang, liveSections(knownReachableRoutes()), titleSuffix);
}

/** 构建期:首页描述。 */
export function homeDescription(lang) {
  return pickHomeDescription(lang, liveSections(knownReachableRoutes()));
}

// 按已上线内容分区生成的站点文案(TASK-42.1):Library 页 <title> 与首页 meta description。
// 此前这四处(en / zh-hant 各一处标题、一处描述)手写死,还写着没上线的五行 / 神煞,与 39.5 起
// 按分区生成的 Library 描述是两套口径;现在四处 + Library 描述同一份输入(sections.mjs 的
// liveSections:分区名表 + sectionIsLive 对可达路由全集的判定)、同一套长度规则。
//
// 结构与 39.5 的 pickDescription 相同:纯函数 pick(lang, 分区名单, …) 选句,构建期包装
// (libraryTitle / homeDescription)只负责取已上线分区;每处两个模板,先取较完整的,长度不合规
// 再退到另一个,两个都不合规 = 抛错点名每个候选的长度,不静默截断:
//   标题    第二个模板用各分区的短名(title 字段)——分区多到超过 60 字符时退让
//   首页描述 第二个模板尾部更长——分区减少、原句短于分带下限时把句子撑回带内;分区多到超过
//           上限时两个模板都超,构建失败,由人改文案(文案是用户过目项,不该机器截)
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

// 首页描述:保留改前句子的其余部分,只把「library of …」那段换成已上线分区名(heading)。
// rich = 改前的句子;lean = 尾部加一段(分区减少时撑回带内);none = 零分区时的句子(不提知识库)。
// 名单的拼法随语言:en 用 joinEn,zh-hant 用「與」连接(后面直接接「的」,「以及」读着别扭)。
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

/**
 * Library 页标题(纯函数):sections = 已上线分区(展示顺序),titleSuffix = 该语言的
 * <title> 品牌后缀(site.ts 的 SITE.brand[lang].titleSuffix,BaseHead 拼接用的那一个)。
 * 返回主词。候选 = [heading 版, 短名版],各加上「空格 + 后缀」后校验 ≤ TITLE_MAX;
 * 语言未登记 / 后缀缺失 / 分区为 0 / 两个候选都超 → 抛错点名。
 */
export function pickLibraryTitle(lang, sections, titleSuffix) {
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
  return bare[pickByLength(where, bare.map((t) => t + suffix), [0, TITLE_MAX], "标题")];
}

/**
 * 首页描述(纯函数):sections = 已上线分区(展示顺序)。零分区取 none 句;否则候选 =
 * [rich, lean],落带即取。语言未登记 / 都出带(含 none 句出带)→ 抛错点名。
 */
export function pickHomeDescription(lang, sections) {
  const where = `site-copy(${lang})`;
  const band = bandFor(lang, where);
  const t = templatesFor(HOME_DESCRIPTION, lang, where);
  if (sections.length === 0) {
    const none = [t.none];
    return none[pickByLength(where, none, band, "描述")];
  }
  const list = t.join(sections.map((s) => sectionName(s, lang, "heading")));
  const candidates = [t.rich(list), t.lean(list)];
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

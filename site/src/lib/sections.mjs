// 内容分区名表(TASK-39):`gen-llms.mjs`(llms.txt 的分区标题、「站上有哪些内容」那句)与
// Library 页的结构化数据 / meta description(按已上线分区生成的那句话,TASK-39.5)共用
// 这一份数据与同一条「分区已上线」判定——新增分区时在这里登记,两处自动跟随;
// gen-llms.mjs 遇到没登记的分区直接抛错(不静默漏列)。
//
// key = URL 里语言段之后的首段(/{lang}/{key}/… 详情页,/{lang}/{key} 总览页)。
// heading = 分区标题;mention = 句子里用的名词短语(带数量,数量是领域事实:十天干、
// 十神、55 对、5 行、20 颗、60 柱)。

export const LANGS = ["en", "zh-hant"];

/** 内容分区(按展示顺序)。 */
export const SECTIONS = [
  {
    key: "day-master",
    en: { heading: "Day Masters", mention: "the ten Day Masters" },
    "zh-hant": { heading: "日主", mention: "十日主" },
  },
  {
    key: "ten-gods",
    en: { heading: "Ten Gods", mention: "the Ten Gods" },
    "zh-hant": { heading: "十神", mention: "十神" },
  },
  {
    key: "compatibility",
    en: { heading: "Compatibility pairs", mention: "the 55 Day Master compatibility pairs" },
    "zh-hant": { heading: "合盤配對", mention: "55 組日主合盤配對" },
  },
  // TASK-46.1 先登记、分区开关仍关(launch.json zodiac=false):没有已发布页时不算上线,
  // llms.txt 与 Library 描述不会带上;46.6 发布时页面与开关同一次改动打开。
  {
    key: "zodiac",
    en: { heading: "Chinese Zodiac", mention: "the 12 Chinese zodiac animals" },
    "zh-hant": { heading: "生肖", mention: "十二生肖" },
  },
];

/** 分区总览页(/{lang}/{key})与站务页两组的标题(不是内容分区,不进「站上有哪些内容」那句)。 */
export const PAGE_GROUPS = {
  overview: { en: { heading: "Overviews" }, "zh-hant": { heading: "總覽" } },
  pages: { en: { heading: "Site pages" }, "zh-hant": { heading: "站務頁" } },
};

/** key 是否是已登记的内容分区。 */
export function isSection(key) {
  return SECTIONS.some((s) => s.key === key);
}

/**
 * 分区是否已上线 = 站点里至少有一个它的页面(总览页或任一详情页)。routes 是带语言前缀的
 * 站点路径集合(gen-llms 传 dist 可收录页的路径,Library 页传可达路由全集),同一分区
 * 任一语言腿有页就算。
 *
 * 两份输入在默认构建下对每个分区判定相同(可收录内容页 = 已发布 ∧ 分区开关已开,即
 * isReachable;已发布但分区关着的页没有站内入链,由 check_site_seo 规则 13 的孤页检查拦下)
 * ——site/tests/library-jsonld.test.mjs 按真实 dist 锁两侧判定一致。预览构建
 * (SITE_PREVIEW_DRAFTS=1)是已知的唯一分叉:草稿页可达但 noindex,只有草稿的分区 Library 页
 * 会算作已上线(页面上它确实可点)、llms.txt 不列;预览产物不部署,默认构建不受影响。
 */
export function sectionIsLive(section, routes) {
  for (const lang of LANGS) {
    const prefix = `/${lang}/${section.key}`;
    for (const r of routes) {
      if (r === prefix || r.startsWith(prefix + "/")) return true;
    }
  }
  return false;
}

/** 分区名按语言取。 */
export function sectionName(section, lang, field = "heading") {
  const names = section[lang] ?? section.en;
  return names[field];
}

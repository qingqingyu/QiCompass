// 工具页(排盘器 / 日主查询,TASK-45.3 / 45.4)的结构化数据骨架:WebApplication + BreadcrumbList + FAQPage。
// 两页同一套结构,只有应用名 / 面包屑第二项 / 问答不同——此前两页各内联一份、只差这三个字段,收在这里;
// 输出与内联版逐字段相同(问答复用 faq-anchor.mjs 的锚点,Question.url = 规范网址 + 锚点,TASK-39.2;
// check_site_seo 的问答锚点规则照常核产物)。不加 HowTo(Google 2023 年起不再展示 HowTo 富结果,任务书 45.3)。
//
// 纯函数,不读文件、不 import site.ts(Vite SSR chunk 里 import.meta.url 不可靠,裸 Node 的 node --test 也
// import 不了 TS——library-jsonld.mjs 同一约定):域名 / 规范网址 / 首页网址由页面传入。

import { faqAnchor } from "./faq-anchor.mjs";

/** 面包屑第一项(与两页模板里 <ol class="crumbs"> 的第一项同一写法)。 */
const HOME_CRUMB = { en: "Home", "zh-hant": "首頁" };

/**
 * toolPageJsonld({ lang, domain, canonical, home, name, crumb, faq }):
 *   lang      "en" | "zh-hant"(面包屑第一项文案与 inLanguage 按它取;未登记 → 抛错)
 *   domain    站点域名(SITE.domain,不带尾斜杠;publisher 的 @id 用)
 *   canonical 本页规范网址(SITE.domain + path)
 *   home      首页网址(SITE.domain + langPath(lang, "/"))
 *   name      WebApplication.name(该语言的工具名)
 *   crumb     面包屑第二项(该语言)
 *   faq       [{ q, a, id }] 页面问答(id 经 faqAnchor 变页内锚点;格式 / 同页唯一的校验在页面的
 *             assertFaqItems,这里只组装)。空数组 → 抛错(两页都以问答为独立内容,空数组多半是模板改坏)
 */
export function toolPageJsonld({ lang, domain, canonical, home, name, crumb, faq }) {
  const where = `tool-jsonld(${lang})`;
  if (!Object.hasOwn(HOME_CRUMB, lang)) {
    throw new Error(`${where}: 语言未登记(只有 ${Object.keys(HOME_CRUMB).join(" / ")})`);
  }
  if (!Array.isArray(faq) || faq.length === 0) {
    throw new Error(`${where}: faq 为空(工具页的问答是独立内容,空数组多半是模板改坏)`);
  }
  return {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "WebApplication",
        name,
        url: canonical,
        applicationCategory: "LifestyleApplication",
        operatingSystem: "Any",
        browserRequirements: "Requires JavaScript",
        isAccessibleForFree: true,
        offers: { "@type": "Offer", price: "0", priceCurrency: "USD" },
        inLanguage: lang === "en" ? "en" : "zh-Hant",
        publisher: { "@id": `${domain}/#org` },
      },
      {
        "@type": "BreadcrumbList",
        itemListElement: [
          { "@type": "ListItem", position: 1, name: HOME_CRUMB[lang], item: home },
          { "@type": "ListItem", position: 2, name: crumb, item: canonical },
        ],
      },
      {
        "@type": "FAQPage",
        mainEntity: faq.map((f) => ({
          "@type": "Question",
          name: f.q,
          url: `${canonical}#${faqAnchor(f.id)}`,
          acceptedAnswer: { "@type": "Answer", text: f.a },
        })),
      },
    ],
  };
}

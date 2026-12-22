// TASK-45.3 / 45.4:工具页(排盘器 / 日主查询)结构化数据骨架(site/src/lib/tool-jsonld.mjs)的回归。
// 锁的是:WebApplication 的免费声明与语言、面包屑两项、FAQPage 的 Question.url = 规范网址 + 问答锚点
// (faq-anchor.mjs 同一实现,TASK-39.2)、空问答 / 未登记语言显式抛错。
// 运行:node --test site/tests/tool-jsonld.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { toolPageJsonld } from "../src/lib/tool-jsonld.mjs";

const faq = [
  { q: "Is it free?", a: "Yes.", id: "calculator-free" },
  { q: "Hour differs?", a: "Maybe.", id: "hour-pillar-differs-another-site" },
];
const base = {
  domain: "https://knowfate.app", canonical: "https://knowfate.app/en/bazi-calculator",
  home: "https://knowfate.app/en", name: "BaZi Calculator", crumb: "BaZi Calculator", faq,
};

test("骨架:WebApplication(免费 + 语言 + 发布者)+ BreadcrumbList + FAQPage(锚点网址)", () => {
  const g = toolPageJsonld({ lang: "en", ...base })["@graph"];
  assert.deepEqual(g[0], {
    "@type": "WebApplication", name: "BaZi Calculator", url: "https://knowfate.app/en/bazi-calculator",
    applicationCategory: "LifestyleApplication", operatingSystem: "Any", browserRequirements: "Requires JavaScript",
    isAccessibleForFree: true, offers: { "@type": "Offer", price: "0", priceCurrency: "USD" },
    inLanguage: "en", publisher: { "@id": "https://knowfate.app/#org" },
  });
  assert.deepEqual(g[1], {
    "@type": "BreadcrumbList",
    itemListElement: [
      { "@type": "ListItem", position: 1, name: "Home", item: "https://knowfate.app/en" },
      { "@type": "ListItem", position: 2, name: "BaZi Calculator", item: "https://knowfate.app/en/bazi-calculator" },
    ],
  });
  assert.deepEqual(g[2], {
    "@type": "FAQPage",
    mainEntity: [
      { "@type": "Question", name: "Is it free?", url: "https://knowfate.app/en/bazi-calculator#faq-calculator-free",
        acceptedAnswer: { "@type": "Answer", text: "Yes." } },
      { "@type": "Question", name: "Hour differs?", url: "https://knowfate.app/en/bazi-calculator#faq-hour-pillar-differs-another-site",
        acceptedAnswer: { "@type": "Answer", text: "Maybe." } },
    ],
  });
  // 三个节点之外没有别的东西(不加 HowTo,任务书 45.3)
  assert.equal(g.length, 3);
});

test("繁中腿:面包屑第一项「首頁」、inLanguage zh-Hant;问答原样带过去", () => {
  const g = toolPageJsonld({
    lang: "zh-hant", domain: "https://knowfate.app", canonical: "https://knowfate.app/zh-hant/bazi-calculator",
    home: "https://knowfate.app/zh-hant", name: "八字排盤", crumb: "八字排盤",
    faq: [{ q: "排盤器是免費的嗎?", a: "是。", id: "calculator-free" }],
  })["@graph"];
  assert.equal(g[0].inLanguage, "zh-Hant");
  assert.equal(g[0].name, "八字排盤");
  assert.deepEqual(g[1].itemListElement.map((i) => i.name), ["首頁", "八字排盤"]);
  assert.equal(g[2].mainEntity[0].url, "https://knowfate.app/zh-hant/bazi-calculator#faq-calculator-free");
});

test("空问答 / 未登记语言 / 坏问答 id 显式抛错(不静默出一份残缺的结构化数据)", () => {
  assert.throws(() => toolPageJsonld({ lang: "en", ...base, faq: [] }), /faq 为空/);
  assert.throws(() => toolPageJsonld({ lang: "en", ...base, faq: undefined }), /faq 为空/);
  assert.throws(() => toolPageJsonld({ lang: "ja", ...base }), /语言未登记/);
  assert.throws(() => toolPageJsonld({ lang: "constructor", ...base }), /语言未登记/); // 撞原型链的键不认
  assert.throws(() => toolPageJsonld({ lang: "en", ...base, faq: [{ q: "q", a: "a", id: "Bad Id" }] }), /不合法/);
});

// FAQ 锚点工具(src/lib/faq-anchor.mjs,TASK-39.2)的行为用例:锚点前缀、页面代码里
// 问答条目的构建期校验(格式 / 上限 / 同页唯一 / 缺 q、a / 不是数组)、faqAnchor 对
// 不合法 id 抛错、保留锚点判定(ArticleLayout 章节锚点检查的三个分支——真实构建用例
// 只验 in-short 一条,见 test_s02.py,其余分支在这里锁)。
// 产物口径(每个 <details> 带 faq- 锚点、Question.url 指向存在的锚点、in-short 恰好一个)
// 由 tools/check_site_seo.py 规则 14 / 15 在构建链末尾守,负向夹具在 test_s06.py;
// 这里不重复第二份产物解析。
// 运行:node --test site/tests/faq-anchor.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  FAQ_ANCHOR_PREFIX, FAQ_ID_MAX, FAQ_SECTION_ID, IN_SHORT_ID,
  faqAnchor, isReservedAnchor, assertFaqItems,
} from "../src/lib/faq-anchor.mjs";
import { h2Id, sectionTocFromBody } from "../src/lib/headings.mjs";

const good = [
  { id: "bazi-calculator-free", q: "Is this BaZi calculator free?", a: "Yes." },
  { id: "need-exact-birth-time", q: "Do I need my exact birth time?", a: "No." },
];

test("faqAnchor:锚点 = faq- 前缀 + id;答案框 in-short、FAQ 区 faq 与前缀互不包含", () => {
  assert.equal(faqAnchor("find-seven-killings"), "faq-find-seven-killings");
  assert.equal(FAQ_ANCHOR_PREFIX, "faq-");
  assert.equal(IN_SHORT_ID, "in-short");
  assert.equal(FAQ_SECTION_ID, "faq");
  assert.ok(!IN_SHORT_ID.startsWith(FAQ_ANCHOR_PREFIX));
  assert.ok(!FAQ_SECTION_ID.startsWith(FAQ_ANCHOR_PREFIX));
  assert.notEqual(FAQ_SECTION_ID, IN_SHORT_ID);
});

test("faqAnchor:id 不合法 → 抛错(不拼接出 faq-undefined / faq-null)", () => {
  for (const id of [undefined, null, 7, {}, "", "Read-More", "read_more", "a".repeat(FAQ_ID_MAX + 1)]) {
    assert.throws(() => faqAnchor(id), /faqAnchor: 问答 id .* 不合法/, `id=${String(id)}`);
  }
  // 恰好 48 字符合法
  assert.equal(faqAnchor("a".repeat(FAQ_ID_MAX)), "faq-" + "a".repeat(FAQ_ID_MAX));
});

test("isReservedAnchor:faq / in-short / faq-… 三个分支命中,其余章节锚点放行", () => {
  for (const id of ["faq", "in-short", "faq-find-seven-killings", "faq-2"]) {
    assert.equal(isReservedAnchor(id), true, `应保留:${id}`);
  }
  for (const id of ["faqs", "in-short-2", "in-shortcut", "sec-1", "what-seven-killings-is", "method", ""]) {
    assert.equal(isReservedAnchor(id), false, `不该保留:${id}`);
  }
});

test("isReservedAnchor:按真实标题 slug 推导(lib/headings.mjs)——FAQ / In short / FAQ xx 撞,中文标题与普通英文标题不撞", () => {
  const ids = sectionTocFromBody(
    ["## 壹|What it describes", "## 贰|人生主線", "## 叁|In short", "## 肆|FAQ", "## 伍|FAQ entries"].join("\n")
  ).map((s) => s.id);
  assert.deepEqual(ids, ["what-it-describes", "sec-2", "in-short", "faq", "faq-entries"]);
  assert.deepEqual(ids.map(isReservedAnchor), [false, false, true, true, true]);
  assert.equal(isReservedAnchor(h2Id("Method", 1)), false);
});

test("assertFaqItems:合法条目原样返回(同一引用,便于内联)", () => {
  assert.equal(assertFaqItems(good, "x"), good);
  assert.deepEqual(assertFaqItems([], "x"), []);
  // 恰好 48 字符合法
  const edge = "a".repeat(48);
  assert.deepEqual(assertFaqItems([{ id: edge, q: "q", a: "a" }], "x").map((f) => f.id), [edge]);
});

test("assertFaqItems:id 格式不合法 → 抛错并点名条序(大小写 / 下划线 / 首尾连字符 / 空 / 49 字符 / 非字符串)", () => {
  for (const id of ["Read-More", "read_more", "-read-more", "read-more-", "read--more", "", "a".repeat(49), 7, null, undefined]) {
    const items = [{ ...good[0] }, { ...good[1], id }];
    assert.throws(() => assertFaqItems(items, "首页 FAQ"), /首页 FAQ: 第 2 条问答 id .* 不合法/, `id=${String(id)}`);
  }
});

test("assertFaqItems:同页重复 → 抛错并点名 id", () => {
  const items = [good[0], { ...good[1], id: good[0].id }];
  assert.throws(() => assertFaqItems(items, "FaqBlock"), /FaqBlock: 问答 id "bazi-calculator-free" 同页重复/);
});

test("assertFaqItems:缺 q 或 a / 条目不是对象 → 抛错", () => {
  assert.throws(() => assertFaqItems([{ ...good[0], q: "" }], "x"), /第 1 条问答缺 q 或 a/);
  assert.throws(() => assertFaqItems([{ ...good[0], a: undefined }], "x"), /第 1 条问答缺 q 或 a/);
  assert.throws(() => assertFaqItems([null], "x"), /第 1 条问答 id undefined 不合法/);
});

test("assertFaqItems:不是数组 → 抛错(不用空数组兜底)", () => {
  assert.throws(() => assertFaqItems(undefined, "x"), /x: 问答条目不是数组\(得到 undefined\)/);
  assert.throws(() => assertFaqItems(null, "x"), /x: 问答条目不是数组\(得到 null\)/);
  assert.throws(() => assertFaqItems({ length: 0 }, "x"), /x: 问答条目不是数组\(得到 object\)/);
});

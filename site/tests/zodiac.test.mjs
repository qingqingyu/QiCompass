// 生肖取数与区块渲染(src/lib/zodiac.mjs,TASK-46.3)的单元用例:createZodiac 的两份数据一致性校验、
// 年份表 / 关系表 / 三年对照表的渲染、占位注入的「恰好一次」、年份页网址形态、配对页网址段 pairSlug
// (TASK-47.5 第 4 步,生肖页事实格的链接;与 zodiac-pairs.json 的 78 个 slug 锁相等)。
// 运行:node --test site/tests/zodiac.test.mjs(读真实 zodiac.json / terms.json / zodiac-pairs.json,不另写夹具数据)
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  createZodiac, relationText, injectBlock, renderYearsTable, renderRelationsTable, renderLichunTable,
  YEAR_SLUG_RE, PLACEHOLDERS, EL_CLASS, pairSlug,
} from "../src/lib/zodiac.mjs";

const zodiacJson = JSON.parse(readFileSync(new URL("../src/data/zodiac.json", import.meta.url), "utf-8"));
const groups = JSON.parse(readFileSync(new URL("../src/data/terms.json", import.meta.url), "utf-8")).groups;
const link = (href, inner) => `<a href="/en${href}">${inner}</a>`;
const clone = (x) => JSON.parse(JSON.stringify(x));

test("createZodiac:真实两份数据通过一致性校验;查表认不出 → 抛错点名", () => {
  const Z = createZodiac(zodiacJson, groups);
  assert.equal(Z.ANIMALS.length, 12);
  assert.deepEqual(Z.ANIMALS.map((a) => a.slug), ["rat", "ox", "tiger", "rabbit", "dragon", "snake", "horse", "goat", "monkey", "rooster", "dog", "pig"]);
  assert.equal(Z.animalBySlug("horse").branch, "午");
  assert.equal(Z.animalByBranch("亥").slug, "pig");
  assert.equal(Z.animalNeighbor("pig", 1).slug, "rat", "亥 → 子 回绕");
  assert.equal(Z.animalNeighbor("rat", -1).slug, "pig");
  assert.equal(Z.yearsOfAnimal("horse").length, 10);
  assert.equal(Z.yearRow(2026).lichun, "2026-02-04T04:02");
  assert.throws(() => Z.animalBySlug("wu"), /没有生肖网址段 wu/);
  assert.throws(() => Z.animalByBranch("X"), /没有地支 X/);
  assert.throws(() => Z.yearPageBySlug("year-of-the-rat-2026"), /yearPages 里没有/);
  assert.throws(() => Z.yearRow(1900), /没有 1900 年/);
  assert.equal(Z.branchTerm("午").path, "/zodiac/horse");
  assert.equal(Z.nayinTerm("天河水").en, "Heavenly River Water");
});

test("createZodiac:animals 不是 12 条 / 不是子→亥 / terms.json 地支 path 与生肖网址段对不上 → 抛错点名", () => {
  const bad1 = clone(zodiacJson); bad1.animals.pop();
  assert.throws(() => createZodiac(bad1, groups), /animals 应为 12 条\(实得 11\)/);
  const bad2 = clone(zodiacJson); [bad2.animals[0], bad2.animals[1]] = [bad2.animals[1], bad2.animals[0]];
  assert.throws(() => createZodiac(bad2, groups), /不是子→亥 12 支各一条/);
  const g = clone(groups); g.earthlyBranches["午"].path = "/zodiac/wu";
  assert.throws(() => createZodiac(zodiacJson, g), /earthlyBranches\.午\.path=\/zodiac\/wu 与 zodiac\.json 网址段 horse 对不上/);
  const bad3 = clone(zodiacJson); bad3.yearPages[0].relations.pop();
  assert.throws(() => createZodiac(bad3, groups), /relations 应为子→亥 12 条各一/);
  // 年份页网址段里的生肖 / 年份与字段对不上 → 抛错(网址段前缀 the- 不参与比对)
  const bad4 = clone(zodiacJson); bad4.yearPages[0].year = 2025;
  assert.throws(() => createZodiac(bad4, groups), /slug=year-of-the-horse-2026 与 animal=horse \/ year=2025 对不上/);
  // years[] 年支与生肖不一致 / 立春格式坏 → 点名
  const bad5 = clone(zodiacJson); bad5.years[0].lichun = "1924-02-05";
  assert.throws(() => createZodiac(bad5, groups), /years\[0\]\(year=1924\)\.lichun 应为YYYY-MM-DDTHH:mm/);
  const bad6 = clone(zodiacJson); bad6.animals[0].polarity = "yang ";
  assert.throws(() => createZodiac(bad6, groups), /animals\[子\]\.polarity 应为 yang \/ yin/);
});

test("relationText / YEAR_SLUG_RE / PLACEHOLDERS", () => {
  assert.equal(relationText(["六冲"], "en"), "Needs patience (Six Clash)");
  assert.equal(relationText(["六冲", "相刑"], "zh-hant"), "需磨合(六沖);需要多點耐性(相刑)");
  assert.equal(relationText([], "en"), "No special relation");
  assert.equal(relationText([], "zh-hant"), "無特殊關係");
  assert.throws(() => relationText(["三会"], "en"), /关系标签 三会 未登记/);
  assert.deepEqual("year-of-the-horse-2026".match(YEAR_SLUG_RE).slice(1), ["horse", "2026"]);
  assert.equal(YEAR_SLUG_RE.test("horse"), false);
  assert.equal(YEAR_SLUG_RE.test("compatibility"), false);
  for (const [k, v] of Object.entries(PLACEHOLDERS)) assert.match(v, /^<!-- zodiac-[a-z]+ -->$/, k);
  assert.deepEqual(Object.keys(EL_CLASS).sort(), ["土", "木", "水", "火", "金"].sort());
});

test("pairSlug:入参顺序无关、拼出地支序的正序配对网址段;12 × 12 恰好 78 个且与 zodiac-pairs.json 的 pairs[].slug 逐一相等;地支认不出 → 抛错点名", () => {
  const Z = createZodiac(zodiacJson, groups);
  const rank = new Map(Z.ANIMALS.map((a, i) => [a.slug, i]));
  const got = new Set();
  for (const a of Z.ANIMALS) {
    for (const b of Z.ANIMALS) {
      const s = pairSlug(a, b);
      assert.equal(pairSlug(b, a), s, `${a.slug} / ${b.slug}:网址段应与入参顺序无关`);
      const [x, y] = s.split("-and-");
      assert.ok(rank.get(x) <= rank.get(y), `${s} 应按地支序(前一个不晚于后一个)——反序网址只有 301 没有页面`);
      got.add(s);
    }
  }
  assert.equal(got.size, 78, "66 个不同生肖组合 + 12 个自配对");
  const pairsJson = JSON.parse(readFileSync(new URL("../src/data/zodiac-pairs.json", import.meta.url), "utf-8"));
  assert.deepEqual([...got].sort(), pairsJson.pairs.map((p) => p.slug).sort(), "与 zodiac-pairs.json(配对页内容集合 slug 的来源)逐一相等");
  // 生肖页事实格(TASK-47.5 第 4 步):狗的好朋友 兔 / 虎 / 马与需磨合 龙;自配对合法
  const dog = Z.animalBySlug("dog");
  assert.deepEqual([...dog.friends, dog.clash].map((br) => pairSlug(dog, Z.animalByBranch(br))),
    ["rabbit-and-dog", "tiger-and-dog", "horse-and-dog", "dragon-and-dog"]);
  assert.equal(pairSlug(dog, dog), "dog-and-dog");
  // 认不出的地支不静默排前(indexOf 的 −1):抛错点名
  assert.throws(() => pairSlug(dog, { branch: "X", slug: "x" }), /配对页网址段无从拼:地支 \["戌","X"\] 不在子→亥 12 支里/);
  assert.throws(() => pairSlug(null, dog), /zodiac\.mjs: 配对页网址段无从拼/);
});

test("renderYearsTable:10 行、2026 行的年份链到年份页、纳音取 en 译名、占位不被当成数据", () => {
  const Z = createZodiac(zodiacJson, groups);
  const html = renderYearsTable(Z.yearsOfAnimal("horse"), "en", Z, link);
  assert.equal((html.match(/<tr>/g) ?? []).length, 11, "表头 + 10 行");
  assert.match(html, /<th>Year<\/th><th>Year pillar<\/th><th>Na Yin<\/th>/);
  assert.match(html, /<a href="\/en\/zodiac\/year-of-the-horse-2026">2026<\/a>/);
  assert.doesNotMatch(html, /href="\/en\/zodiac\/year-of-the-horse-2014"/, "没有年份页的行不成链");
  assert.match(html, /Roadside Earth/);
  assert.match(html, /1930-02-04 20:51/);
  const zh = renderYearsTable(Z.yearsOfAnimal("horse"), "zh-hant", Z, link);
  assert.match(zh, /<th>年<\/th><th>年柱<\/th><th>納音<\/th>/);
  assert.match(zh, /路旁土/);
});

test("renderRelationsTable:12 行子→亥,标签用 App 口径;renderLichunTable:三年对照的任务书金标准", () => {
  const Z = createZodiac(zodiacJson, groups);
  const rel = renderRelationsTable(Z.yearPageBySlug("year-of-the-horse-2026"), "en", Z, link);
  assert.equal((rel.match(/<tr>/g) ?? []).length, 13);
  const order = [...rel.matchAll(/<span class="zh el-[a-z]+">([子丑寅卯辰巳午未申酉戌亥])<\/span>/g)].map((m) => m[1]).join("");
  assert.equal(order, "子丑寅卯辰巳午未申酉戌亥");
  assert.match(rel, /Needs patience \(Six Clash\)/);
  assert.match(rel, /Natural friend \(Six Harmony\)/);
  assert.match(rel, /Same animal: its own benming year/);
  const lichun = renderLichunTable([2026, 2027, 2028], "en", Z, link);
  assert.match(lichun, /Born 2026-02-04 \(after 04:02\) to 2026-02-16: Horse by Lichun, Snake by Spring Festival/);
  assert.match(lichun, /Born 2027-02-04 \(after 09:46\) to 2027-02-05: Goat by Lichun, Horse by Spring Festival/);
  assert.match(lichun, /Born 2028-01-26 to 2028-02-04 \(before 15:31\): Monkey by Spring Festival, Goat by Lichun/);
  assert.match(lichun, /2028-01-26<\/td>/, "春节早于立春的年份也照实列出");
  const zh = renderLichunTable([2026], "zh-hant", Z, link);
  assert.match(zh, /2026-02-04 04:02 之後到 2026-02-16 出生:按立春屬馬,按春節屬蛇/);
});

test("injectBlock:占位恰好一次才替换;缺了 / 多了 → 抛错点名", () => {
  const html = `<p>a</p>\n${PLACEHOLDERS.years}\n<p>b</p>`;
  assert.equal(injectBlock(html, PLACEHOLDERS.years, "<table></table>", "X"), `<p>a</p>\n<table></table>\n<p>b</p>`);
  assert.throws(() => injectBlock("<p>a</p>", PLACEHOLDERS.years, "", "X(1)"), /X\(1\): 正文占位 <!-- zodiac-years --> 应恰好出现一次\(实际 0 次\)/);
  assert.throws(() => injectBlock(`${PLACEHOLDERS.years}${PLACEHOLDERS.years}`, PLACEHOLDERS.years, "", "X(2)"), /实际 2 次/);
});

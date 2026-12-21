// llms.txt / llms-full.txt 条目顺序(src/lib/section-order.mjs,TASK-42.2)的单元用例:
// 三个术语分区的名次规则(甲→癸 / 十神表 / 配对天干)、别名只算一个、认不出的 slug 抛错、
// 重排只动分区段内部、与真实 terms.json 对得上;生肖配对的名次(TASK-47:animalSlugRanks /
// zodiacPairRanker,子→亥,自配对合法,认不出 → null)。
// 运行:node --test site/tests/section-order.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { animalSlugRanks, buildSectionOrder, orderPages, pathRanks, zodiacPairRanker } from "../src/lib/section-order.mjs";
import { STEM_ORDER, stemSlugRanks } from "../src/lib/daymaster.mjs";

// 夹具:三天干、三个十神(含别名 偏官 = 七杀)
const GROUPS = {
  heavenlyStems: {
    甲: { en: "Jia", path: "/day-master/jia-wood" },
    乙: { en: "Yi", path: "/day-master/yi-wood" },
    丙: { en: "Bing", path: "/day-master/bing-fire" },
  },
  tenGods: {
    比肩: { en: "Companion", path: "/ten-gods/companion" },
    七杀: { en: "Seven Killings", path: "/ten-gods/seven-killings" },
    正官: { en: "Direct Officer", path: "/ten-gods/direct-officer" },
    偏官: { en: "Seven Killings", path: "/ten-gods/seven-killings" },
  },
};

test("名次规则:日主按 STEM_ORDER、十神按 terms.json 条目顺序(别名只算一个、不占名次)、配对先比第一个天干再比第二个", () => {
  const rankerOf = buildSectionOrder(GROUPS);
  const dm = rankerOf("day-master");
  assert.equal(dm("jia-wood")[0], 0);
  assert.equal(dm("bing-fire")[0], 2);
  assert.equal(dm("zz-fake"), null, "认不出的 slug → null(调用方抛错),不是 undefined 混进数组");
  const god = rankerOf("ten-gods");
  assert.equal(god("companion")[0], 0);
  assert.equal(god("seven-killings")[0], 1, "别名 偏官 排在七杀之后、同一路径,名次取首次出现");
  assert.equal(god("direct-officer")[0], 2, "别名不占名次");
  assert.equal(god("seven-killings-alias"), null);
  const pair = rankerOf("compatibility");
  assert.deepEqual(pair("jia-wood-and-yi-wood"), [0, 1]);
  assert.deepEqual(pair("yi-wood-and-jia-wood"), [1, 0]);
  assert.deepEqual(pair("jia-wood-and-jia-wood"), [0, 0]);
  assert.equal(pair("jia-wood-and-zz-fake"), null);
  assert.equal(pair("jia-wood"), null, "不是 a-and-b 形态 → 认不出");
});

test("没有名次规则的分区保持网址顺序:未登记的 key / 撞原型链的 key 都返回 undefined", () => {
  const rankerOf = buildSectionOrder(GROUPS);
  assert.equal(rankerOf("guides"), undefined);
  assert.equal(rankerOf("constructor"), undefined, "普通对象下标会把 Object 函数当 ranker");
  assert.equal(rankerOf("toString"), undefined);
});

test("pathRanks / stemSlugRanks:同路径不同译名 = 两个术语抢一个页面,抛错;缺 path 抛错;组缺失抛错;同路径同译名 = 别名", () => {
  assert.throws(() => pathRanks({ 甲: { en: "A", path: "/x/a" }, 乙: { en: "B", path: "/x/a" } }, "g"),
    /terms\.json g 组 甲\(en=A\)\/ 乙\(en=B\)同路径 \/x\/a 而译名不同/);
  assert.throws(() => pathRanks({ 甲: { en: "A" } }, "g"), /terms\.json g 组 甲 缺 path/);
  const alias = pathRanks({ a: { en: "A", path: "/x/a" }, a2: { en: "A", path: "/x/a" }, b: { en: "B", path: "/x/b" } }, "g");
  assert.deepEqual([...alias], [["a", 0], ["b", 1]]);
  assert.throws(() => stemSlugRanks({ 虸: { path: "/day-master/fake" } }), /天干 虸 不在 STEM_ORDER/);
  assert.throws(() => stemSlugRanks({ 甲: { path: "/a" }, 乙: { path: "/a" } }), /heavenlyStems path 末段重复:a/);
  assert.throws(() => stemSlugRanks({ 甲: {} }), /heavenlyStems 甲 缺 path/);
  // path 只有斜杠 / 纯空白:filter(Boolean).pop() 得到 undefined / 空白,不许注册成 slug 键
  assert.throws(() => stemSlugRanks({ 甲: { path: "/" } }), /heavenlyStems 甲 的 path「\/」没有末段/);
  assert.throws(() => pathRanks({ a: { en: "A", path: "///" } }, "g"), /g 组 a 的 path「\/\/\/」没有末段/);
  assert.throws(() => pathRanks({ a: { en: "A", path: "  " } }, "g"), /g 组 a 的 path「  」没有末段/);
  // 组本身缺失:不许 `?? {}` 吞成空表(空表要到「有配对页才报解析不出天干」,根因被盖住)
  for (const [missing, what] of [[undefined, "undefined"], [null, "null"], ["x", "字符串"], [5, "数字"], [[], "数组"]]) {
    assert.throws(() => stemSlugRanks(missing), /terms\.json 缺 heavenlyStems 组/, `heavenlyStems=${what}`);
    assert.throws(() => pathRanks(missing, "tenGods"), /terms\.json 缺 tenGods 组/, `tenGods=${what}`);
  }
  // buildSectionOrder 在建名次规则时就抛(不留到某页「认不出」)
  assert.throws(() => buildSectionOrder({ tenGods: GROUPS.tenGods }), /缺 heavenlyStems 组/);
  assert.throws(() => buildSectionOrder({ heavenlyStems: GROUPS.heavenlyStems }), /缺 tenGods 组/);
});

/** 造一个 gen-llms parsePage 形态的页(只带排序用到的字段)。 */
const page = (url, group, section) => {
  const path = url.replace("https://knowfate.app", "");
  const rel = (path.replace(/^\//, "") || "x") + ".html";
  return { url, path, rel, lang: path.split("/")[1], group, section };
};

test("orderPages:只重排同一语言、同一分区的详情页段,它们在整体列表里的位置不变;其余页原样;重排幂等", () => {
  const rankerOf = buildSectionOrder(GROUPS);
  const input = [
    page("https://knowfate.app/en", "pages"),
    page("https://knowfate.app/en/about", "pages"),
    page("https://knowfate.app/en/compatibility/yi-wood-and-jia-wood", "section", "compatibility"),
    page("https://knowfate.app/en/compatibility/jia-wood-and-yi-wood", "section", "compatibility"),
    page("https://knowfate.app/en/compatibility/jia-wood-and-jia-wood", "section", "compatibility"),
    page("https://knowfate.app/en/day-master/yi-wood", "section", "day-master"),
    page("https://knowfate.app/en/day-master/jia-wood", "section", "day-master"),
    page("https://knowfate.app/en/day-master", "overview"),
    page("https://knowfate.app/en/guides/b", "section", "guides"),
    page("https://knowfate.app/en/guides/a", "section", "guides"),
    page("https://knowfate.app/en/ten-gods/seven-killings", "section", "ten-gods"),
    page("https://knowfate.app/en/ten-gods/companion", "section", "ten-gods"),
    page("https://knowfate.app/zh-hant/day-master/bing-fire", "section", "day-master"),
    page("https://knowfate.app/zh-hant/day-master/jia-wood", "section", "day-master"),
  ];
  const out = orderPages(input, rankerOf);
  assert.deepEqual(out.map((p) => p.url), [
    "https://knowfate.app/en",
    "https://knowfate.app/en/about",
    "https://knowfate.app/en/compatibility/jia-wood-and-jia-wood",
    "https://knowfate.app/en/compatibility/jia-wood-and-yi-wood",
    "https://knowfate.app/en/compatibility/yi-wood-and-jia-wood",
    "https://knowfate.app/en/day-master/jia-wood",
    "https://knowfate.app/en/day-master/yi-wood",
    "https://knowfate.app/en/day-master",
    "https://knowfate.app/en/guides/b", // 没有名次规则的分区:原样
    "https://knowfate.app/en/guides/a",
    "https://knowfate.app/en/ten-gods/companion",
    "https://knowfate.app/en/ten-gods/seven-killings",
    "https://knowfate.app/zh-hant/day-master/jia-wood",
    "https://knowfate.app/zh-hant/day-master/bing-fire",
  ]);
  // 不改输入;重排幂等
  assert.deepEqual(input.map((p) => p.url).slice(2, 5), [
    "https://knowfate.app/en/compatibility/yi-wood-and-jia-wood",
    "https://knowfate.app/en/compatibility/jia-wood-and-yi-wood",
    "https://knowfate.app/en/compatibility/jia-wood-and-jia-wood",
  ]);
  assert.deepEqual(orderPages(out, rankerOf), out);
});

test("orderPages:有名次规则的分区里出现认不出的 slug → 抛错点名页面,不静默排到末尾", () => {
  const rankerOf = buildSectionOrder(GROUPS);
  for (const bad of [
    page("https://knowfate.app/en/day-master/zz-fake", "section", "day-master"),
    page("https://knowfate.app/en/ten-gods/zz-fake", "section", "ten-gods"),
    page("https://knowfate.app/en/compatibility/jia-wood-and-zz-fake", "section", "compatibility"),
  ]) {
    assert.throws(
      () => orderPages([page("https://knowfate.app/en", "pages"), bad], rankerOf),
      new RegExp(`${bad.rel}: 分区 ${bad.section} 的 slug「[^」]+」认不出`),
    );
  }
});

test("真实 terms.json:日主名次 = STEM_ORDER 经 slug;十神名次 = 条目顺序去重后的路径;偏官与七杀同一个名次", () => {
  const groups = JSON.parse(readFileSync(new URL("../src/data/terms.json", import.meta.url), "utf-8")).groups;
  const rankerOf = buildSectionOrder(groups);
  const dm = rankerOf("day-master");
  STEM_ORDER.forEach((stem, i) => {
    const slug = groups.heavenlyStems[stem].path.split("/").pop();
    assert.deepEqual(dm(slug), [i], `${stem} / ${slug}`);
  });
  const god = rankerOf("ten-gods");
  const expected = [];
  for (const t of Object.values(groups.tenGods)) {
    const slug = t.path.split("/").pop();
    if (!expected.includes(slug)) expected.push(slug);
  }
  assert.deepEqual(expected.map((slug) => god(slug)[0]), expected.map((_, i) => i));
  assert.equal(new Set(expected.map((slug) => god(slug)[0])).size, expected.length, "名次互不相同");
  assert.equal(god("seven-killings")[0], expected.indexOf("seven-killings"));
});

// ---------- 生肖配对页的名次(TASK-47)----------
const ZODIAC = JSON.parse(readFileSync(new URL("../src/data/zodiac-pairs.json", import.meta.url), "utf-8"));
const ANIMALS = ZODIAC.animals;

test("animalSlugRanks:子→亥 = 0…11,取 zodiac-pairs.json animals 的数组序;缺 slug / 重复 / 不是 12 条 / 不是数组都抛错", () => {
  const rank = animalSlugRanks(ANIMALS);
  assert.deepEqual([...rank], [
    ["rat", 0], ["ox", 1], ["tiger", 2], ["rabbit", 3], ["dragon", 4], ["snake", 5],
    ["horse", 6], ["goat", 7], ["monkey", 8], ["rooster", 9], ["dog", 10], ["pig", 11],
  ]);
  assert.throws(() => animalSlugRanks({}), /animals 不是数组/);
  assert.throws(() => animalSlugRanks([{ slug: "rat" }, { slug: "rat" }, { slug: "ox" }]), /slug 重复:rat/);
  assert.throws(() => animalSlugRanks([{ slug: "rat" }, { en: "Ox" }, { slug: "x" }]), /缺 slug/);
  assert.throws(() => animalSlugRanks([{ slug: "rat" }, { slug: "" }, { slug: "x" }]), /缺 slug/);
  assert.throws(() => animalSlugRanks([{ slug: "rat" }]), /应是 12 生肖\(实得 1\)/);
});

test("zodiacPairRanker:先比第一个生肖再比第二个;自配对合法;认不出 → null(与 gen-pair-redirects 的生肖归一同一张表)", () => {
  const ranker = zodiacPairRanker(ANIMALS);
  assert.deepEqual(ranker("rat-and-horse"), [0, 6]);
  assert.deepEqual(ranker("horse-and-rat"), [6, 0]);
  assert.deepEqual(ranker("pig-and-pig"), [11, 11]);
  assert.equal(ranker("rat-and-zz-fake"), null);
  assert.equal(ranker("rat"), null, "不是 a-and-b 形态 → 认不出");
  // 与真实数据对得上:78 对按名次排 = zodiac-pairs.json pairs 的原序(导出时已按子→亥 a ≤ b)
  const byRank = ZODIAC.pairs.map((p) => ({ slug: p.slug, ranks: ranker(p.slug) }))
    .sort((a, b) => (a.ranks[0] - b.ranks[0]) || (a.ranks[1] - b.ranks[1]));
  assert.deepEqual(byRank.map((p) => p.slug), ZODIAC.pairs.map((p) => p.slug));
});

test("orderPages 配生肖配对 ranker:同一语言的配对页段按子→亥排,整体位置不变,其余页原样", () => {
  const ranker = zodiacPairRanker(ANIMALS);
  const rankerOf = (section) => (section === "zodiac" ? ranker : undefined);
  const input = [
    page("https://knowfate.app/en", "pages"),
    page("https://knowfate.app/en/zodiac/compatibility/pig-and-pig", "section", "zodiac"),
    page("https://knowfate.app/en/zodiac/compatibility/rat-and-horse", "section", "zodiac"),
    page("https://knowfate.app/en/zodiac/compatibility/rat-and-ox", "section", "zodiac"),
    page("https://knowfate.app/en/zodiac/compatibility/horse-and-rat", "section", "zodiac"),
    page("https://knowfate.app/en/about", "pages"),
    page("https://knowfate.app/zh-hant/zodiac/compatibility/monkey-and-dog", "section", "zodiac"),
    page("https://knowfate.app/zh-hant/zodiac/compatibility/dog-and-pig", "section", "zodiac"),
  ];
  const out = orderPages(input, rankerOf);
  assert.deepEqual(out.map((p) => p.url), [
    "https://knowfate.app/en",
    "https://knowfate.app/en/zodiac/compatibility/rat-and-ox",
    "https://knowfate.app/en/zodiac/compatibility/rat-and-horse",
    "https://knowfate.app/en/zodiac/compatibility/horse-and-rat",
    "https://knowfate.app/en/zodiac/compatibility/pig-and-pig",
    "https://knowfate.app/en/about",
    "https://knowfate.app/zh-hant/zodiac/compatibility/monkey-and-dog",
    "https://knowfate.app/zh-hant/zodiac/compatibility/dog-and-pig",
  ]);
  // 认不出的 slug → 抛错点名页面(反序网址只有 301、没有页面;真出现在 dist 里就是数据或路由坏了)
  assert.throws(
    () => orderPages([page("https://knowfate.app/en/zodiac/compatibility/rat-and-zz-fake", "section", "zodiac")], rankerOf),
    /en\/zodiac\/compatibility\/rat-and-zz-fake\.html: 分区 zodiac 的 slug「rat-and-zz-fake」认不出/,
  );
  // buildSectionOrder 现状:zodiac 分区还没有名次规则(与 46 的生肖排序一并在分区首开时接上)
  assert.equal(buildSectionOrder(JSON.parse(readFileSync(new URL("../src/data/terms.json", import.meta.url), "utf-8")).groups)("zodiac"), undefined);
});

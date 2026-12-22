// llms.txt / llms-full.txt 条目顺序(src/lib/section-order.mjs,TASK-42.2)的单元用例:
// 名次规则:三个术语分区(甲→癸 / 十神表 / 配对天干)、生肖分区(子→亥 + 年份页在后,TASK-46.3)、
// 生肖配对(TASK-47:animalSlugRanks / zodiacPairRanker,子→亥,自配对合法,认不出 → null);
// 别名只算一个、认不出的 slug 抛错、重排只动分区段内部、与真实 terms.json 对得上。
// 运行:node --test site/tests/section-order.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { animalSlugRanks, buildSectionOrder, orderPages, pathRanks, zodiacPairRanker } from "../src/lib/section-order.mjs";
import { STEM_ORDER, stemSlugRanks } from "../src/lib/daymaster.mjs";

// zodiac-pairs.json 的 animals:buildSectionOrder 的第二个参数(生肖配对页名次,TASK-47)
const ZODIAC = JSON.parse(readFileSync(new URL("../src/data/zodiac-pairs.json", import.meta.url), "utf-8"));
const ANIMALS = ZODIAC.animals;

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
  // earthlyBranches 的 path 自 TASK-46.2 起挂动物名(生肖页网址段)
  earthlyBranches: {
    子: { en: "Zi", path: "/zodiac/rat" },
    丑: { en: "Chou", path: "/zodiac/ox" },
    寅: { en: "Yin", path: "/zodiac/tiger" },
  },
};

test("名次规则:日主按 STEM_ORDER、十神按 terms.json 条目顺序(别名只算一个、不占名次)、配对先比第一个天干再比第二个", () => {
  const rankerOf = buildSectionOrder(GROUPS, ANIMALS);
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
  // 生肖(TASK-46.3):生肖页按 terms.json earthlyBranches 条目序(子→亥),年份页 [1, 年份] 排在后面
  const zodiac = rankerOf("zodiac");
  assert.deepEqual(zodiac("rat"), [0, 0]);
  assert.deepEqual(zodiac("ox"), [0, 1]);
  assert.deepEqual(zodiac("tiger"), [0, 2]);
  assert.deepEqual(zodiac("year-of-the-tiger-2026"), [1, 2026], "年份页:第二个名次是年份");
  assert.deepEqual(zodiac("year-of-ox-2027"), [1, 2027]);
  assert.equal(zodiac("dragon"), null, "不在表里的生肖 → 认不出");
  assert.equal(zodiac("year-of-dragon-2026"), null, "年份页网址里的生肖认不出 → 认不出");
  assert.equal(zodiac("compatibility"), null, "分区内总览页 /zodiac/compatibility 不是分区详情页(gen-llms 的 classify 归 overview 组),不进 ranker → 认不出");
  assert.deepEqual(zodiac("rat-and-ox"), [2, 0, 1], "生肖配对页(TASK-47,2026-12-22 接入):[2, 第一生肖, 第二生肖],三类页里排最后");
});

test("没有名次规则的分区保持网址顺序:未登记的 key / 撞原型链的 key 都返回 undefined", () => {
  const rankerOf = buildSectionOrder(GROUPS, ANIMALS);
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
  assert.throws(() => buildSectionOrder({ heavenlyStems: GROUPS.heavenlyStems, tenGods: GROUPS.tenGods }), /缺 earthlyBranches 组/);
});

/** 造一个 gen-llms parsePage 形态的页(只带排序用到的字段)。 */
const page = (url, group, section) => {
  const path = url.replace("https://knowfate.app", "");
  const rel = (path.replace(/^\//, "") || "x") + ".html";
  return { url, path, rel, lang: path.split("/")[1], group, section };
};

test("orderPages:只重排同一语言、同一分区的详情页段,它们在整体列表里的位置不变;其余页原样;重排幂等", () => {
  const rankerOf = buildSectionOrder(GROUPS, ANIMALS);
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

test("orderPages:生肖分区按子→亥排,年份页排在全部生肖页之后、按年升序;两语言各自成段", () => {
  const rankerOf = buildSectionOrder(GROUPS, ANIMALS);
  const input = [
    page("https://knowfate.app/en", "pages"),
    page("https://knowfate.app/en/zodiac/year-of-the-tiger-2026", "section", "zodiac"),
    page("https://knowfate.app/en/zodiac/tiger", "section", "zodiac"),
    page("https://knowfate.app/en/zodiac/year-of-ox-2027", "section", "zodiac"),
    page("https://knowfate.app/en/zodiac/rat", "section", "zodiac"),
    page("https://knowfate.app/en/zodiac/ox", "section", "zodiac"),
    page("https://knowfate.app/en/zodiac", "overview"),
    page("https://knowfate.app/zh-hant/zodiac/tiger", "section", "zodiac"),
    page("https://knowfate.app/zh-hant/zodiac/ox", "section", "zodiac"),
  ];
  const out = orderPages(input, rankerOf);
  assert.deepEqual(out.map((p) => p.url), [
    "https://knowfate.app/en",
    "https://knowfate.app/en/zodiac/rat",
    "https://knowfate.app/en/zodiac/ox",
    "https://knowfate.app/en/zodiac/tiger",
    "https://knowfate.app/en/zodiac/year-of-the-tiger-2026",
    "https://knowfate.app/en/zodiac/year-of-ox-2027",
    "https://knowfate.app/en/zodiac",
    "https://knowfate.app/zh-hant/zodiac/ox",
    "https://knowfate.app/zh-hant/zodiac/tiger",
  ]);
  assert.deepEqual(orderPages(out, rankerOf), out, "重排幂等");
});

test("orderPages:有名次规则的分区里出现认不出的 slug → 抛错点名页面,不静默排到末尾", () => {
  const rankerOf = buildSectionOrder(GROUPS, ANIMALS);
  for (const bad of [
    page("https://knowfate.app/en/day-master/zz-fake", "section", "day-master"),
    page("https://knowfate.app/en/ten-gods/zz-fake", "section", "ten-gods"),
    page("https://knowfate.app/en/compatibility/jia-wood-and-zz-fake", "section", "compatibility"),
    page("https://knowfate.app/en/zodiac/zz-fake", "section", "zodiac"),
    page("https://knowfate.app/en/zodiac/year-of-dragon-2026", "section", "zodiac"),
  ]) {
    assert.throws(
      () => orderPages([page("https://knowfate.app/en", "pages"), bad], rankerOf),
      new RegExp(`${bad.rel}: 分区 ${bad.section} 的 slug「[^」]+」认不出`),
    );
  }
});

test("真实 terms.json:生肖名次 = 地支条目序(子→亥)经动物名网址段;年份页名次 = [1, 年份]", () => {
  const groups = JSON.parse(readFileSync(new URL("../src/data/terms.json", import.meta.url), "utf-8")).groups;
  const zodiac = buildSectionOrder(groups, ANIMALS)("zodiac");
  const animals = ["rat", "ox", "tiger", "rabbit", "dragon", "snake", "horse", "goat", "monkey", "rooster", "dog", "pig"];
  assert.deepEqual(animals.map((slug) => zodiac(slug)), animals.map((_, i) => [0, i]));
  assert.deepEqual(zodiac("year-of-the-horse-2026"), [1, 2026]);
  assert.deepEqual(zodiac("year-of-the-goat-2027"), [1, 2027]);
  assert.equal(zodiac("yin"), null, "拼音网址段已退役(TASK-46.2)");
});

test("真实 terms.json:日主名次 = STEM_ORDER 经 slug;十神名次 = 条目顺序去重后的路径;偏官与七杀同一个名次", () => {
  const groups = JSON.parse(readFileSync(new URL("../src/data/terms.json", import.meta.url), "utf-8")).groups;
  const rankerOf = buildSectionOrder(groups, ANIMALS);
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
});

test("buildSectionOrder 的 zodiac 分区(TASK-46 × TASK-47 集成):三类页名次 = 生肖页 [0, 地支序] → 年份页 [1, 年份] → 配对页 [2, 第一生肖, 第二生肖];animals 不给 → 抛错", () => {
  const groups = JSON.parse(readFileSync(new URL("../src/data/terms.json", import.meta.url), "utf-8")).groups;
  const zodiac = buildSectionOrder(groups, ANIMALS)("zodiac");
  assert.deepEqual(zodiac("rat-and-ox"), [2, 0, 1]);
  assert.deepEqual(zodiac("pig-and-pig"), [2, 11, 11]);
  assert.deepEqual(zodiac("horse"), [0, 6]);
  assert.deepEqual(zodiac("year-of-the-horse-2026"), [1, 2026]);
  assert.equal(zodiac("compatibility"), null, "分区内总览页不是分区详情页,不进 ranker");
  assert.equal(zodiac("rat-and-zz-fake"), null);
  assert.equal(zodiac("year-of-the-rat-and-ox"), null, "不是年份页形态、也不是已知生肖页 → 认不出");
  // animals 是必填:不给(或不是数组)在建名次规则时就抛,不留到某页「认不出」
  assert.throws(() => buildSectionOrder(groups), /animals 不是数组/);
  assert.throws(() => buildSectionOrder(groups, [{ slug: "rat" }]), /应是 12 生肖\(实得 1\)/);
});

test("orderPages:生肖分区三类页混排——12 生肖 → 年份页 → 配对页(子→亥);名次数组长度不同不错排;整体位置不变、两语言各自成段、幂等", () => {
  // 输入按网址排(配对页在最前):名次数组长度不同(生肖页 / 年份页 2 个、配对页 3 个)不会让两类页排错——
  // compareRanks 先比第一个元素,0 / 1 / 2 已把三类分开;同类内长度相同,按元素逐个比
  const groups = JSON.parse(readFileSync(new URL("../src/data/terms.json", import.meta.url), "utf-8")).groups;
  const rankerOf = buildSectionOrder(groups, ANIMALS);
  const input = [
    page("https://knowfate.app/en", "pages"),
    page("https://knowfate.app/en/zodiac/compatibility/ox-and-ox", "section", "zodiac"),
    page("https://knowfate.app/en/zodiac/compatibility/rat-and-rat", "section", "zodiac"),
    page("https://knowfate.app/en/zodiac/compatibility/rat-and-ox", "section", "zodiac"),
    page("https://knowfate.app/en/zodiac/pig", "section", "zodiac"),
    page("https://knowfate.app/en/zodiac/rat", "section", "zodiac"),
    page("https://knowfate.app/en/zodiac/year-of-the-goat-2027", "section", "zodiac"),
    page("https://knowfate.app/en/zodiac/year-of-the-horse-2026", "section", "zodiac"),
    page("https://knowfate.app/en/zodiac/compatibility", "overview"),
    page("https://knowfate.app/zh-hant/zodiac/compatibility/pig-and-pig", "section", "zodiac"),
    page("https://knowfate.app/zh-hant/zodiac/pig", "section", "zodiac"),
    page("https://knowfate.app/zh-hant/zodiac/year-of-the-horse-2026", "section", "zodiac"),
    page("https://knowfate.app/zh-hant/zodiac/rat", "section", "zodiac"),
  ];
  const mixed = orderPages(input, rankerOf);
  assert.deepEqual(mixed.map((p) => p.url), [
    "https://knowfate.app/en",
    "https://knowfate.app/en/zodiac/rat",
    "https://knowfate.app/en/zodiac/pig",
    "https://knowfate.app/en/zodiac/year-of-the-horse-2026",
    "https://knowfate.app/en/zodiac/year-of-the-goat-2027",
    "https://knowfate.app/en/zodiac/compatibility/rat-and-rat",
    "https://knowfate.app/en/zodiac/compatibility/rat-and-ox",
    "https://knowfate.app/en/zodiac/compatibility/ox-and-ox",
    "https://knowfate.app/en/zodiac/compatibility",
    "https://knowfate.app/zh-hant/zodiac/rat",
    "https://knowfate.app/zh-hant/zodiac/pig",
    "https://knowfate.app/zh-hant/zodiac/year-of-the-horse-2026",
    "https://knowfate.app/zh-hant/zodiac/compatibility/pig-and-pig",
  ]);
  assert.deepEqual(orderPages(mixed, rankerOf), mixed, "重排幂等");
  // 认不出的配对页 → orderPages 抛错点名页面(生肖不在 zodiac-pairs.json 里 = 数据或路由坏了;反序网址
  // ox-and-rat 本身认得出、按 [1, 0] 排——它只有 301、没有页面,真出现在 dist 里由 gen-pair-redirects 报)
  assert.throws(
    () => orderPages([page("https://knowfate.app/en/zodiac/compatibility/ox-and-zz-fake", "section", "zodiac")], rankerOf),
    /en\/zodiac\/compatibility\/ox-and-zz-fake\.html: 分区 zodiac 的 slug「ox-and-zz-fake」认不出/,
  );
});

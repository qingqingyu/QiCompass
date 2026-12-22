// Library 页标题 / 首页描述按已上线分区生成(TASK-42.1,src/lib/site-copy.mjs)的单元用例 + 产物锁。
// 单元用例用分区夹具模拟「三个分区都上线」「四个分区都上线(TASK-46.3 的生肖分区登记后)」
// 「只有日主上线」「零个分区」等状态,断言内容与长度规则;产物口径:默认构建的 dist 里 Library 页
// <title> / og:title、首页 meta description / og:description 与锁定句一致(文案经用户过目,改句须
// 同步这里;品牌后缀是 site.ts 的锁,后缀改了这里与产物锁一起改)。另锁长度常量与
// tools/check_site_seo.py 规则 1 / 2 同口径。
// 运行:node --test site/tests/site-copy.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import { SECTIONS, liveSections } from "../src/lib/sections.mjs";
// 真实站点状态(可达路由全集,与 Library 页 / 首页生成文案同一份判定):生肖分区上线后锁定句换成 LOCKED_FOUR
import { knownReachableRoutes } from "../src/data/reachability.mjs";
import {
  TITLE_MAX, DESC_BAND, pickByLength, bandFor,
  pickLibraryTitle, libraryTitleHasSuffix, pickHomeDescription, libraryTitle, homeDescription,
} from "../src/lib/site-copy.mjs";

// site.ts 的 SITE.brand[lang].titleSuffix(BaseHead 拼 <title> 用的那一个)
const SUFFIX = { en: "| KnowFate", "zh-hant": "| 觀命 KnowFate" };
const withSuffix = (lang, title) => `${title} ${SUFFIX[lang]}`;

const by = (...keys) => SECTIONS.filter((s) => keys.includes(s.key));
const THREE = by("day-master", "ten-gods", "compatibility");
const DM = by("day-master");
/** 十五种非空组合(四个分区 2^4 − 1;每个组合内部保持展示顺序:日主、十神、合盘配对、生肖)。 */
const SUBSETS = [];
for (let mask = 1; mask < 1 << SECTIONS.length; mask += 1) {
  SUBSETS.push(SECTIONS.filter((_, i) => mask & (1 << (SECTIONS.length - 1 - i))));
}

const distDir = new URL("../dist/", import.meta.url);
const hasDist = existsSync(distDir);

// 锁定句(2026-12-21 用户过目):三个分区(日主 / 十神 / 合盘配对)上线、生肖分区未上线时的句子;
// 生肖分区 2026-12-22 发布后当前站点状态是下面的 LOCKED_FOUR——这一组只在生肖分区关着时被产物锁选中
const LOCKED = {
  "en": {
    title: "The BaZi Library — Day Masters, Ten Gods, Pairs",
    titleHasSuffix: true,
    home: "Deterministic BaZi charts with True Solar Time, plus a plain-English library of Day Masters, Ten Gods and Compatibility Pairs. No predictions, no labels.",
  },
  "zh-hant": {
    title: "八字知識庫——日主、十神、合盤配對",
    titleHasSuffix: true,
    home: "確定性八字排盤(真太陽時修正、23:00 換日),附日主、十神與合盤配對的繁體中文知識庫;AI 只潤色不判斷,不作預測,不貼標籤。",
  },
};
// 只有日主上线:首页描述落到尾部更长的那个模板(原句 119 / 57 字,短于分带下限)
const LOCKED_DM_ONLY_HOME = {
  en: "Deterministic BaZi charts with True Solar Time, plus a plain-English library of Day Masters, with one-line definitions. No predictions, no labels.",
  "zh-hant": "確定性八字排盤(真太陽時修正、23:00 換日),附日主的繁體中文知識庫,每個條目開頭一句簡答;AI 只潤色不判斷,不作預測,不貼標籤。",
};
// 零分区:首页描述换成不提知识库的一句(现实中到不了——Library 页的标题与描述会先让构建失败)
const LOCKED_NONE_HOME = {
  en: "Deterministic BaZi charts with True Solar Time, a 23:00 day boundary and month pillars set by solar terms. Free, no sign-up. No predictions, no labels.",
  "zh-hant": "確定性八字排盤(真太陽時修正、23:00 換日、月柱以節氣換月),同樣的出生資料永遠排出同一張盤;AI 只潤色不判斷,不作預測,不貼標籤。",
};

// 四个分区都上线(TASK-46.3 草拟,用户 2026-12-22 过目通过;生肖分区 2026-12-22 发布后即当前状态):
//   en 标题退到「短名版裸标题」(短名版 + 后缀 66 放不进 60,规格 §6 超长去后缀,BaseHead 同口径);
//   en 首页描述退到短名版(富版 169 / 尾长版 196 出带);zh-hant 两处都仍是富版
const LOCKED_FOUR = {
  en: {
    title: "The BaZi Library — Day Masters, Ten Gods, Pairs, Zodiac",
    titleHasSuffix: false,
    home: "Deterministic BaZi charts with True Solar Time, plus a plain-English library of Day Masters, Ten Gods, Pairs and Zodiac. No predictions, no labels.",
  },
  "zh-hant": {
    title: "八字知識庫——日主、十神、合盤配對、生肖",
    titleHasSuffix: true,
    home: "確定性八字排盤(真太陽時修正、23:00 換日),附日主、十神、合盤配對與生肖的繁體中文知識庫;AI 只潤色不判斷,不作預測,不貼標籤。",
  },
};

// 未上线分区的字样:只有日主上线时,四句里都不得出现
const NOT_LIVE_WORDS = {
  en: /Ten Gods|Compatib|Pairs|Zodiac|Five Elements|Elements|Stars|Pillars|Glossary/i,
  "zh-hant": /十神|合盤|配對|生肖|五行|神煞|六十甲子|辭典/,
};

test("pickLibraryTitle:三个分区都上线 → 锁定句(en 退到短名 Pairs:heading 版 61 + 后缀 73 超 60)", () => {
  for (const lang of ["en", "zh-hant"]) {
    const title = pickLibraryTitle(lang, THREE, SUFFIX[lang]);
    assert.equal(title, LOCKED[lang].title);
    assert.equal(libraryTitleHasSuffix(lang, THREE, SUFFIX[lang]), true, `${lang} 三个分区仍带品牌后缀`);
    assert.ok(withSuffix(lang, title).length <= TITLE_MAX, `${lang} 标题含后缀 ${withSuffix(lang, title).length} > ${TITLE_MAX}`);
  }
  // en 的 heading 版确实放不下(锁住「为什么要短名」这个前提;哪天 heading 缩短了,这里提醒可以把短名撤掉)
  assert.ok(withSuffix("en", "The BaZi Library — Day Masters, Ten Gods, Compatibility Pairs").length > TITLE_MAX);
});

test("pickLibraryTitle:四个分区都上线 → en 退到短名版裸标题(后缀被有意去掉,主词自身 ≤ 60),zh-hant 仍带后缀", () => {
  for (const lang of ["en", "zh-hant"]) {
    const title = pickLibraryTitle(lang, SECTIONS, SUFFIX[lang]);
    assert.equal(title, LOCKED_FOUR[lang].title);
    assert.equal(libraryTitleHasSuffix(lang, SECTIONS, SUFFIX[lang]), LOCKED_FOUR[lang].titleHasSuffix);
    assert.ok(title.length <= TITLE_MAX, `${lang} 主词 ${title.length} > ${TITLE_MAX}`);
  }
  // 前提:en 连短名版 + 后缀都放不下(66),所以只能走裸标题;哪天短名变短了,这里提醒可以恢复后缀
  assert.ok(withSuffix("en", "The BaZi Library — Day Masters, Ten Gods, Pairs, Zodiac").length > TITLE_MAX);
  // BaseHead 的拼接规则同口径:主词 + 空格 + 后缀 > 60 → 裸出主词(site-copy 选的就是这个形态)
  const bare = pickLibraryTitle("en", SECTIONS, SUFFIX.en);
  assert.equal(libraryTitleHasSuffix("en", SECTIONS, SUFFIX.en), false);
  assert.ok(!bare.includes(SUFFIX.en));
});

test("pickLibraryTitle:只有日主上线 → 只列日主,不得出现未上线分区的字样", () => {
  for (const lang of ["en", "zh-hant"]) {
    const title = pickLibraryTitle(lang, DM, SUFFIX[lang]);
    assert.equal(title, lang === "en" ? "The BaZi Library — Day Masters" : "八字知識庫——日主");
    assert.doesNotMatch(title, NOT_LIVE_WORDS[lang], `${lang} 标题出现未上线分区的字样:${title}`);
    assert.ok(withSuffix(lang, title).length <= TITLE_MAX);
  }
});

test("pickLibraryTitle:十五种分区组合都给出合规标题(带后缀 ≤ 60,或裸标题 ≤ 60),且只列已上线的分区", () => {
  assert.equal(SUBSETS.length, 15, "四个分区的非空组合数");
  for (const lang of ["en", "zh-hant"]) {
    for (const sections of SUBSETS) {
      const title = pickLibraryTitle(lang, sections, SUFFIX[lang]);
      const hasSuffix = libraryTitleHasSuffix(lang, sections, SUFFIX[lang]);
      assert.ok(
        hasSuffix ? withSuffix(lang, title).length <= TITLE_MAX : title.length <= TITLE_MAX,
        `${lang} ${sections.map((s) => s.key)} 标题超 60:${title}(带后缀=${hasSuffix})`,
      );
      const live = new Set(sections.map((s) => s.key));
      for (const s of SECTIONS) {
        const names = lang === "en" ? [s.en.heading, s.en.title] : [s["zh-hant"].heading, s["zh-hant"].title];
        const mentioned = names.some((n) => title.includes(n));
        assert.equal(mentioned, live.has(s.key), `${lang} ${sections.map((x) => x.key)}:分区 ${s.key} ${live.has(s.key) ? "该列却没列" : "没上线却列了"}:${title}`);
      }
    }
  }
});

test("分区登记不全(缺 title / heading)→ 抛错点名,不静默拼出「, , Pairs」「library of undefined」(2026-12-21 双 review 轮 1 实测)", () => {
  const noTitle = { key: "day-master", en: { heading: "Day Masters" }, "zh-hant": { heading: "日主" } };
  // 两个候选都先算,富版放得下也会先走到短名——缺 title 在那里就抛
  assert.throws(() => pickLibraryTitle("en", [noTitle], SUFFIX.en), /分区 day-master 的 en\.title 缺失/);
  assert.throws(() => pickLibraryTitle("zh-hant", [noTitle], SUFFIX["zh-hant"]), /分区 day-master 的 zh-hant\.title 缺失/);
  const noHeading = { key: "h", en: { mention: "the ten Day Masters" }, "zh-hant": { mention: "十日主" } };
  assert.throws(() => pickHomeDescription("en", [noHeading]), /分区 h 的 en\.heading 缺失/);
});

test("pickLibraryTitle:四个候选都超过 60 / 零分区 / 后缀缺失 / 语言未登记(含撞原型链)→ 抛错点名", () => {
  // 短名 40 字时裸标题 "The BaZi Library — BBB…" 恰好 59 放得下,要让四个候选都超须 ≥ 42 字
  const fat = { key: "fat", en: { heading: "A".repeat(50), title: "B".repeat(50) }, "zh-hant": { heading: "丙".repeat(40), title: "丁".repeat(40) } };
  assert.throws(() => pickLibraryTitle("en", [fat], "| KnowFate"), /site-copy\(en\): 生成的标题长度超过 60\(候选 \d+ 字 \/ \d+ 字 \/ \d+ 字 \/ \d+ 字/);
  assert.throws(() => pickLibraryTitle("en", [], "| KnowFate"), /已上线内容分区为 0,Library 标题无从生成/);
  assert.throws(() => pickLibraryTitle("zh-hant", [], "| 觀命 KnowFate"), /已上线内容分区为 0/);
  assert.throws(() => pickLibraryTitle("en", SECTIONS, undefined), /titleSuffix 缺失/, "后缀缺失时只量主词会漏量,须报错");
  assert.throws(() => pickLibraryTitle("en", SECTIONS, "  "), /titleSuffix 缺失/);
  assert.throws(() => pickLibraryTitle("ja", SECTIONS, "| x"), /site-copy\(ja\): 语言未登记/);
  assert.throws(() => pickLibraryTitle("constructor", SECTIONS, "| x"), /语言未登记/, "撞原型链的语言段须按未登记报错,而不是 TypeError");
});

test("pickHomeDescription:三个分区都上线 → 锁定句;只有日主上线 → 退到尾部更长的模板,不带未上线分区的字样", () => {
  for (const lang of ["en", "zh-hant"]) {
    const [min, max] = DESC_BAND[lang];
    const all = pickHomeDescription(lang, THREE);
    assert.equal(all, LOCKED[lang].home);
    assert.ok(all.length >= min && all.length <= max, `${lang} ${all.length} 出带 ${min}–${max}`);
    const one = pickHomeDescription(lang, DM);
    assert.equal(one, LOCKED_DM_ONLY_HOME[lang]);
    assert.doesNotMatch(one, NOT_LIVE_WORDS[lang], `${lang} 描述出现未上线分区的字样:${one}`);
  }
});

test("pickHomeDescription:四个分区都上线 → en 退到短名版富版(用户 2026-12-22 过目),zh-hant 仍是富版;都在分带内", () => {
  for (const lang of ["en", "zh-hant"]) {
    const [min, max] = DESC_BAND[lang];
    const all = pickHomeDescription(lang, SECTIONS);
    assert.equal(all, LOCKED_FOUR[lang].home);
    assert.ok(all.length >= min && all.length <= max, `${lang} ${all.length} 出带 ${min}–${max}`);
  }
  // 前提:四个分区的 en 富版 / 尾长版都出带(锁住「为什么需要短名版」)
  assert.ok(pickHomeDescription("en", THREE).length <= DESC_BAND.en[1]);
});

test("pickHomeDescription:十五种分区组合都落在语言分带内", () => {
  for (const lang of ["en", "zh-hant"]) {
    const [min, max] = DESC_BAND[lang];
    for (const sections of SUBSETS) {
      const d = pickHomeDescription(lang, sections);
      assert.ok(d.length >= min && d.length <= max, `${lang} ${sections.map((s) => s.key)} 描述 ${d.length} 出带 ${min}–${max}:${d}`);
    }
  }
});

test("pickHomeDescription:零分区 → 不提知识库的那一句(不报错),同样在分带内;三个模板都出带 → 抛错点名", () => {
  for (const lang of ["en", "zh-hant"]) {
    const [min, max] = DESC_BAND[lang];
    const none = pickHomeDescription(lang, []);
    assert.equal(none, LOCKED_NONE_HOME[lang]);
    assert.ok(none.length >= min && none.length <= max, `${lang} 零分区句 ${none.length} 出带`);
    assert.doesNotMatch(none, lang === "en" ? /librar|Day Masters|Ten Gods|Compatib/i : /知識庫|日主|十神|合盤/);
  }
  // heading 与短名都超长:三个模板(富 / 尾长 / 短名)都出带
  const fat = { key: "fat", en: { heading: "A".repeat(120), title: "B".repeat(120) }, "zh-hant": { heading: "丙".repeat(60), title: "丁".repeat(60) } };
  assert.throws(() => pickHomeDescription("en", [fat]), /site-copy\(en\): 生成的描述长度超出 140–160\(候选 \d+ 字 \/ \d+ 字 \/ \d+ 字/);
  assert.throws(() => pickHomeDescription("zh-hant", [fat]), /生成的描述长度超出 60–90\(候选/);
  assert.throws(() => pickHomeDescription("ja", SECTIONS), /site-copy\(ja\): 语言未登记/);
  assert.throws(() => pickHomeDescription("constructor", SECTIONS), /语言未登记/);
  assert.throws(() => pickHomeDescription("constructor", []), /语言未登记/, "零分区分支同样先验语言");
});

test("pickByLength:取第一个落带的候选(不是最接近带中心的);都不落带点名每个候选;min=0 只有上限", () => {
  assert.equal(pickByLength("x", ["short", "just-right-a", "just-right-b"], [8, 12], "描述"), 1);
  assert.equal(pickByLength("x", ["  padded  ", "y"], [5, 6], "描述"), 0, "按 trim 后长度量");
  assert.throws(() => pickByLength("x( en )", ["a", "bb"], [3, 5], "描述"),
    /x\( en \): 生成的描述长度超出 3–5\(候选 1 字 \/ 2 字;分区增减后请调整句子模板\)/);
  assert.throws(() => pickByLength("x", ["a".repeat(61)], [0, 60], "标题"), /生成的标题长度超过 60\(候选 61 字/);
  assert.throws(() => bandFor("toString", "x"), /x: 语言未登记\(只有 en \/ zh-hant 有长度分带\)/);
});

test("长度常量与 tools/check_site_seo.py 规则 1 / 2 同口径(镜像锁)", () => {
  const py = readFileSync(new URL("../../tools/check_site_seo.py", import.meta.url), "utf-8");
  const t = py.match(/^TITLE_MAX = (\d+)$/m);
  assert.ok(t, "check_site_seo.py 的 TITLE_MAX 写法变了,同步本用例的正则");
  assert.equal(TITLE_MAX, Number(t[1]));
  const m = py.match(/^DESC_BAND = \{"en": \((\d+), (\d+)\), "zh-hant": \((\d+), (\d+)\)\}$/m);
  assert.ok(m, "check_site_seo.py 的 DESC_BAND 写法变了,同步本用例的正则");
  assert.deepEqual(DESC_BAND, { en: [Number(m[1]), Number(m[2])], "zh-hant": [Number(m[3]), Number(m[4])] });
});

for (const lang of ["en", "zh-hant"]) {
  test(`[${lang}] dist:Library 页 <title> / og:title、首页 meta description / og:description 与锁定句一致`, () => {
    if (!hasDist) return; // 未构建时跳过(与 library-jsonld.test.mjs 同口径;构建链始终盯着真实产物)
    const attr = (html, re) => {
      const m = html.match(re);
      assert.ok(m, `dist/${lang} 页面缺 ${re}`);
      return m[1];
    };
    // 锁定句按真实站点状态选:生肖分区上线(2026-12-22 发布)后是 LOCKED_FOUR(用户 2026-12-22 过目:
    // en 标题退到短名版裸标题、首页描述退到短名版;zh-hant 两处仍是富版),此前是 LOCKED
    const zodiacLive = liveSections(knownReachableRoutes()).some((s) => s.key === "zodiac");
    const exp = zodiacLive ? LOCKED_FOUR[lang] : LOCKED[lang];
    const library = readFileSync(new URL(`../dist/${lang}/library.html`, import.meta.url), "utf-8");
    const full = exp.titleHasSuffix === false ? exp.title : withSuffix(lang, exp.title);
    assert.equal(attr(library, /<title>([^<]*)<\/title>/), full, "Library <title>(主词 + 品牌后缀;裸标题时无后缀)");
    assert.equal(attr(library, /<meta property="og:title" content="([^"]*)"/), full, "Library og:title");
    assert.equal(libraryTitle(lang, SUFFIX[lang]), exp.title, "生成函数在真实站点状态下的输出");
    assert.equal(libraryTitleHasSuffix(lang, THREE, SUFFIX[lang]), true, "三个分区:带后缀");
    const home = readFileSync(new URL(`../dist/${lang}.html`, import.meta.url), "utf-8");
    assert.equal(attr(home, /<meta name="description" content="([^"]*)"/), exp.home, "首页 meta description");
    assert.equal(attr(home, /<meta property="og:description" content="([^"]*)"/), exp.home, "首页 og:description");
    assert.equal(homeDescription(lang), exp.home, "生成函数在真实站点状态下的输出");
  });
}

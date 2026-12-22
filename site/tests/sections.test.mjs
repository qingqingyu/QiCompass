// 内容分区名表(src/lib/sections.mjs,TASK-39.4)的行为用例:已上线判定与路径口径、
// 已上线分区名单、并列名词的拼法 joinEn / joinZh(TASK-42.1 收成一份,并锁全站没有第二份)、
// 分区内小节 subsections 与 hasSubsection / subsectionName(TASK-46 × TASK-47 集成,2026-12-22)。
// 运行:node --test site/tests/sections.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import {
  LANGS, SECTIONS, hasSubsection, isSection, sectionIsLive, liveSections, sectionName, subsectionName, joinEn, joinZh,
} from "../src/lib/sections.mjs";

const byKey = Object.fromEntries(SECTIONS.map((s) => [s.key, s]));

test("每个分区都有 en / zh-hant 两腿的 heading / mention / title,key 互不重复且是合法 URL 段", () => {
  const keys = SECTIONS.map((s) => s.key);
  assert.equal(new Set(keys).size, keys.length);
  for (const s of SECTIONS) {
    assert.match(s.key, /^[a-z0-9]+(?:-[a-z0-9]+)*$/);
    for (const lang of LANGS) {
      for (const field of ["heading", "mention", "title"]) {
        assert.ok(s[lang][field] && s[lang][field].trim() === s[lang][field], `${s.key}.${lang}.${field}`);
      }
      // title 是 <title> 里的短名:不长于 heading(长了就失去「短」的意义)
      assert.ok(s[lang].title.length <= s[lang].heading.length, `${s.key}.${lang}.title 比 heading 还长`);
    }
    // 分区内小节(TASK-47 生肖配对):key 是合法网址段(它是分区之后的网址段,可以与别的分区同名——
    // /zodiac/compatibility 的 compatibility 与合盘配对分区 /compatibility 互不相干,classify 先看分区段);
    // 两腿的 heading 都给、非空、不带首尾空白——缺了要到 gen-llms 写小节标题时才抛(subsectionName),
    // 这里在测试期就拦
    if (s.subsections !== undefined) {
      assert.ok(s.subsections !== null && typeof s.subsections === "object" && !Array.isArray(s.subsections),
        `${s.key}.subsections 须是 { key: { en, zh-hant } } 形态的对象`);
      for (const [subKey, names] of Object.entries(s.subsections)) {
        assert.match(subKey, /^[a-z0-9]+(?:-[a-z0-9]+)*$/, `${s.key}.subsections 的 key ${subKey} 不是合法网址段`);
        for (const lang of LANGS) {
          const heading = names?.[lang]?.heading;
          assert.ok(typeof heading === "string" && heading.trim() === heading && heading !== "",
            `${s.key}.subsections.${subKey}.${lang}.heading 缺失 / 为空 / 带首尾空白`);
        }
      }
    }
  }
});

test("subsections / hasSubsection / subsectionName:小节按 key 认(只认自有键);标题按语言取、缺该语言回落 en;没登记 / 缺标题 → 抛错点名", () => {
  const zodiac = byKey.zodiac;
  assert.deepEqual(Object.keys(zodiac.subsections), ["compatibility"], "生肖分区目前只登记生肖配对一个小节");
  assert.equal(hasSubsection(zodiac, "compatibility"), true);
  assert.equal(hasSubsection(zodiac, "rat"), false, "生肖页网址段不是小节");
  assert.equal(hasSubsection(byKey["day-master"], "compatibility"), false, "没登记小节的分区恒 false");
  // key 撞原型链:Object.hasOwn 不走原型链,不会把 Object.prototype 的成员当成小节
  assert.equal(hasSubsection(zodiac, "constructor"), false);
  assert.equal(hasSubsection(zodiac, "toString"), false);
  // 标题:按语言取;缺该语言回落 en(与 sectionName 同口径);用户过目的两句文案改了同步这里
  assert.equal(subsectionName(zodiac, "en", "compatibility"), "Chinese Zodiac Compatibility");
  assert.equal(subsectionName(zodiac, "zh-hant", "compatibility"), "生肖配對");
  assert.equal(subsectionName({ key: "x", subsections: { sub: { en: { heading: "Only English" } } } }, "zh-hant", "sub"), "Only English");
  // 没登记的小节 / 语言段撞原型链 / 缺标题 / 标题为空白 → 抛错点名(不静默拼出「### undefined」)
  assert.throws(() => subsectionName(zodiac, "en", "nope"), /sections\.mjs: 分区 zodiac 没登记小节 nope/);
  assert.throws(() => subsectionName(zodiac, "constructor", "compatibility"), /分区 zodiac 的小节 compatibility 缺 constructor\.heading/);
  assert.throws(() => subsectionName({ key: "x", subsections: { sub: { en: {} } } }, "en", "sub"), /分区 x 的小节 sub 缺 en\.heading/);
  assert.throws(() => subsectionName({ key: "x", subsections: { sub: { en: { heading: " " } } } }, "zh-hant", "sub"), /分区 x 的小节 sub 缺 zh-hant\.heading/);
  // 小节条目不是对象(写成 null / 字符串)→ 同样点名,不带 TypeError 往下走
  assert.throws(() => subsectionName({ key: "x", subsections: { sub: null } }, "en", "sub"), /分区 x 的小节 sub 须是 \{ en: \{ heading \}/);
  assert.throws(() => subsectionName({ key: "x", subsections: { sub: "Compatibility" } }, "en", "sub"), /小节 sub 须是/);
});

test("isSection:只认表内的 key", () => {
  assert.equal(isSection("day-master"), true);
  assert.equal(isSection("compatibility"), true);
  assert.equal(isSection("zodiac"), true); // TASK-46.3 登记生肖分区
  assert.equal(isSection("guides"), false); // 规划中,尚未登记(有页时须登记,gen-llms 才认得)
  assert.equal(isSection("Day-Master"), false);
});

test("sectionIsLive:总览页或任一详情页、任一语言腿有页即算上线;只认整段匹配", () => {
  const routes = new Set(["/en", "/en/library", "/en/day-master/jia-wood", "/zh-hant/ten-gods"]);
  assert.equal(sectionIsLive(byKey["day-master"], routes), true); // en 详情页
  assert.equal(sectionIsLive(byKey["ten-gods"], routes), true);   // zh-hant 总览页
  assert.equal(sectionIsLive(byKey.compatibility, routes), false);
  assert.equal(sectionIsLive(byKey["day-master"], new Set(["/en/day-master-calculator/x"])), false); // 前缀相同不算
  assert.equal(sectionIsLive(byKey["ten-gods"], new Set(["/en/ten-gods-overview"])), false);
});

test("sectionName:按语言取名,缺该语言时回落 en", () => {
  assert.equal(sectionName(byKey.zodiac, "en"), "Chinese Zodiac");
  assert.equal(sectionName(byKey.zodiac, "zh-hant", "mention"), "十二生肖");
  assert.equal(sectionName(byKey.zodiac, "en", "title"), "Zodiac");
  assert.equal(sectionName(byKey["day-master"], "en"), "Day Masters");
  assert.equal(sectionName(byKey["day-master"], "zh-hant", "mention"), "十日主");
  assert.equal(sectionName({ en: { heading: "Only English" } }, "zh-hant"), "Only English");
  assert.equal(sectionName(byKey["compatibility"], "en", "title"), "Pairs");
});

test("sectionName:字段缺失 / 为空 / 撞原型链的语言段 → 抛错点名(不返回 undefined 让模板拼出「, , Pairs」)", () => {
  const noTitle = { key: "day-master", en: { heading: "Day Masters" }, "zh-hant": { heading: "日主" } };
  assert.throws(() => sectionName(noTitle, "en", "title"), /sections\.mjs: 分区 day-master 的 en\.title 缺失/);
  assert.throws(() => sectionName({ key: "x", en: { heading: " " } }, "en"), /分区 x 的 en\.heading 缺失/);
  // 回落到 en 之后缺字段同样抛(报的是请求的语言段)
  assert.throws(() => sectionName({ key: "y", en: { heading: "Only" } }, "zh-hant", "title"), /分区 y 的 zh-hant\.title 缺失/);
  // 语言段撞原型链:section["constructor"] 取到 Object 函数,字段查不到 → 须按缺失报错而不是静默 undefined
  assert.throws(() => sectionName(byKey["day-master"], "constructor"), /分区 day-master 的 constructor\.heading 缺失/);
});

test("liveSections:按展示顺序给出有页的分区;同一个判定传给 sectionIsLive", () => {
  const routes = new Set(["/en", "/en/compatibility/jia-wood-and-yi-wood", "/zh-hant/day-master"]);
  assert.deepEqual(liveSections(routes).map((s) => s.key), ["day-master", "compatibility"]);
  assert.deepEqual(liveSections(new Set(["/en"])), []);
});

test("joinEn / joinZh:并列的拼法、单个原样、空列表抛错、繁中连接段可换且 ASCII 开头的末项前留空格", () => {
  assert.equal(joinEn(["a"]), "a");
  assert.equal(joinEn(["a", "b"]), "a and b");
  assert.equal(joinEn(["a", "b", "c"]), "a, b and c");
  assert.throws(() => joinEn([]), /joinEn: 空列表/);
  assert.equal(joinZh(["甲"]), "甲");
  assert.equal(joinZh(["甲", "乙"]), "甲,以及乙");
  assert.equal(joinZh(["十日主", "十神", "55 組日主合盤配對"]), "十日主、十神,以及 55 組日主合盤配對");
  assert.equal(joinZh(["十日主", "十神"]), "十日主,以及十神", "汉字开头的末项前不留空格(此前恒留)");
  assert.equal(joinZh(["日主", "十神", "合盤配對"], "與"), "日主、十神與合盤配對");
  assert.equal(joinZh(["日主", "十神"], "與"), "日主與十神");
  assert.equal(joinZh(["日主", "55 組"], "與"), "日主與 55 組", "换成别的连接段,ASCII 开头的末项前照样留一个空格");
  assert.throws(() => joinZh([]), /joinZh: 空列表/);
});

test("joinEn / joinZh 只有一份实现:site/src、site/scripts、site/tests 里没有第二个定义(改了先合并,不要各写一份)", () => {
  const siteRoot = fileURLToPath(new URL("../", import.meta.url));
  const files = [];
  (function walk(dir) {
    for (const ent of readdirSync(dir, { withFileTypes: true })) {
      if (["node_modules", "dist", ".astro"].includes(ent.name)) continue;
      const p = join(dir, ent.name);
      if (ent.isDirectory()) walk(p);
      else if (/\.(mjs|js|ts|astro)$/.test(ent.name)) files.push(p);
    }
  })(siteRoot);
  const definers = files.filter((f) => {
    // 剥掉注释再找:注释里提到「joinEn = …」不算定义
    const code = readFileSync(f, "utf-8")
      .replace(/\/\*[\s\S]*?\*\//g, "")
      .replace(/^\s*\/\/.*$/gm, "");
    return /(function\s+(joinEn|joinZh)\b|\b(joinEn|joinZh)\s*=\s*(\(|function|async))/.test(code);
  });
  assert.deepEqual(definers.map((f) => f.slice(siteRoot.length)), ["src/lib/sections.mjs"]);
});

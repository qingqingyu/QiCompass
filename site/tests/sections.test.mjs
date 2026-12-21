// 内容分区名表(src/lib/sections.mjs,TASK-39.4)的行为用例:已上线判定与路径口径、
// 已上线分区名单、并列名词的拼法 joinEn / joinZh(TASK-42.1 收成一份,并锁全站没有第二份)。
// 运行:node --test site/tests/sections.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import {
  LANGS, SECTIONS, isSection, sectionIsLive, liveSections, sectionName, joinEn, joinZh,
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
  }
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

// 内容分区名表(src/lib/sections.mjs,TASK-39.4)的行为用例:已上线判定与路径口径。
// 运行:node --test site/tests/sections.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { LANGS, SECTIONS, isSection, sectionIsLive, sectionName } from "../src/lib/sections.mjs";

const byKey = Object.fromEntries(SECTIONS.map((s) => [s.key, s]));

test("每个分区都有 en / zh-hant 两腿的 heading 与 mention,key 互不重复且是合法 URL 段", () => {
  const keys = SECTIONS.map((s) => s.key);
  assert.equal(new Set(keys).size, keys.length);
  for (const s of SECTIONS) {
    assert.match(s.key, /^[a-z0-9]+(?:-[a-z0-9]+)*$/);
    for (const lang of LANGS) {
      for (const field of ["heading", "mention"]) {
        assert.ok(s[lang][field] && s[lang][field].trim() === s[lang][field], `${s.key}.${lang}.${field}`);
      }
    }
  }
});

test("isSection:只认表内的 key", () => {
  assert.equal(isSection("day-master"), true);
  assert.equal(isSection("compatibility"), true);
  assert.equal(isSection("zodiac"), true); // TASK-46.1 先登记;分区开关关着、无已发布页 → 不算上线(见下)
  assert.equal(isSection("guides"), false); // 规划中,尚未登记(有页时须登记,gen-llms 才认得)
  assert.equal(isSection("Day-Master"), false);
});

test("sectionIsLive:总览页或任一详情页、任一语言腿有页即算上线;只认整段匹配", () => {
  const routes = new Set(["/en", "/en/library", "/en/day-master/jia-wood", "/zh-hant/ten-gods"]);
  assert.equal(sectionIsLive(byKey["day-master"], routes), true); // en 详情页
  assert.equal(sectionIsLive(byKey["ten-gods"], routes), true);   // zh-hant 总览页
  assert.equal(sectionIsLive(byKey.compatibility, routes), false);
  assert.equal(sectionIsLive(byKey.zodiac, new Set(["/en/zodiac-calculator/x", "/en/zoo"])), false);
  assert.equal(sectionIsLive(byKey.zodiac, new Set(["/zh-hant/zodiac/rat"])), true);
  assert.equal(sectionIsLive(byKey["day-master"], new Set(["/en/day-master-calculator/x"])), false); // 前缀相同不算
  assert.equal(sectionIsLive(byKey["ten-gods"], new Set(["/en/ten-gods-overview"])), false);
});

test("sectionName:按语言取名,缺该语言时回落 en", () => {
  assert.equal(sectionName(byKey["day-master"], "en"), "Day Masters");
  assert.equal(sectionName(byKey["day-master"], "zh-hant", "mention"), "十日主");
  assert.equal(sectionName({ en: { heading: "Only English" } }, "zh-hant"), "Only English");
});

// 「今天」判定与窗口查找(src/lib/today-window.mjs,2026-12-20 官网今日条根治)的
// 行为用例:东八区日界、按首日偏移取条、构建期打包校验(逐日连续 / 构建日在窗口内)、
// 窗口余量护栏、内联转义、访客日期不在窗口内的降级;另有模板挂点与数据契约的源码级
// 断言(钩子被删或两头下标对不上,浏览器端刷新会静默错位,这里先拦)。
// 运行:node --test site/tests/today-window.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  CN_OFFSET_MS,
  assertWindowRunway,
  buildTodayWindow,
  dayIndex,
  pickToday,
  serializeForInlineJson,
  todayKeyUTC8,
} from "../src/lib/today-window.mjs";

const read = (rel) => readFileSync(new URL(rel, import.meta.url), "utf8");
const DAY = 24 * 60 * 60 * 1000;
const at = (key, hourUTC = 4) => Date.parse(`${key}T${String(hourUTC).padStart(2, "0")}:00:00Z`); // 12:00 +08:00

test("todayKeyUTC8:按东八区日历日取 key,日界在 UTC 16:00", () => {
  assert.equal(CN_OFFSET_MS, 8 * 60 * 60 * 1000);
  // 2026-12-19 23:59:59 +08:00 = 15:59:59Z → 仍是 19 日
  assert.equal(todayKeyUTC8(Date.UTC(2026, 11, 19, 15, 59, 59)), "2026-12-19");
  // 2026-12-20 00:00:00 +08:00 = 16:00:00Z → 次日
  assert.equal(todayKeyUTC8(Date.UTC(2026, 11, 19, 16, 0, 0)), "2026-12-20");
  // 元旦:2026-01-01 08:00 +08:00 = 00:00Z
  assert.equal(todayKeyUTC8(Date.UTC(2026, 0, 1, 0, 0, 0)), "2026-01-01");
  // 跨年:2025-12-31 16:30Z = 2026-01-01 00:30 +08:00
  assert.equal(todayKeyUTC8(Date.UTC(2025, 11, 31, 16, 30, 0)), "2026-01-01");
  // 缺省取当前时间,格式 YYYY-MM-DD
  assert.match(todayKeyUTC8(), /^\d{4}-\d{2}-\d{2}$/);
});

test("dayIndex:相对首日的天数差,可为负;跨月跨年正确;非法日期 → NaN", () => {
  assert.equal(dayIndex("2026-11-28", "2026-11-28"), 0);
  assert.equal(dayIndex("2026-11-28", "2026-11-30"), 2);
  assert.equal(dayIndex("2026-11-28", "2026-12-01"), 3);
  assert.equal(dayIndex("2026-12-31", "2027-01-01"), 1);
  assert.equal(dayIndex("2026-11-28", "2026-11-27"), -1);
  assert.equal(dayIndex("2026-11-28", "2028-01-01"), 399); // calendar.json 窗口 400 条的末条下标
  assert.ok(Number.isNaN(dayIndex("2026-11-28", "not-a-date")));
});

const dates = ["2026-11-28", "2026-11-29", "2026-11-30", "2026-12-01"];
const entries = [["六, 11月28日", "丙午"], ["日, 11月29日", "丁未"], ["一, 11月30日", "戊申"], ["二, 12月1日", "己酉"]];
const win = buildTodayWindow({ dates, entries, buildDay: "2026-11-28" });

test("buildTodayWindow:打包成 { s 首日, n 条数, b 构建日, d 载荷 };空 / 条数不符 / 非逐日连续 / 构建日不在窗口 → 构建期抛错", () => {
  assert.deepEqual(win, { s: "2026-11-28", n: 4, b: "2026-11-28", d: entries });
  assert.throws(() => buildTodayWindow({ dates: [], entries: [], buildDay: "2026-11-28" }), /窗口为空/);
  assert.throws(
    () => buildTodayWindow({ dates, entries: entries.slice(0, 3), buildDay: "2026-11-28" }),
    /日期数 4 ≠ 条目数 3/,
  );
  assert.throws(
    () => buildTodayWindow({ dates: ["2026-11-28", "2026-11-30", "2026-12-01"], entries: entries.slice(0, 3), buildDay: "2026-11-28" }),
    /逐日连续,第 1 条 2026-11-28 → 2026-11-30/,
  );
  assert.throws(
    () => buildTodayWindow({ dates: ["2026-11-29", "2026-11-28"], entries: entries.slice(0, 2), buildDay: "2026-11-29" }),
    /逐日连续,第 1 条 2026-11-29 → 2026-11-28/,
  );
  assert.throws(
    () => buildTodayWindow({ dates: ["bad", "2026-11-29"], entries: entries.slice(0, 2), buildDay: "bad" }),
    /首日非法 bad/,
  );
  assert.throws(
    () => buildTodayWindow({ dates, entries, buildDay: "2026-11-27" }),
    /构建日 2026-11-27 不在窗口内/,
  );
  assert.throws(
    () => buildTodayWindow({ dates, entries, buildDay: "2026-12-02" }),
    /构建日 2026-12-02 不在窗口内/,
  );
});

test("assertWindowRunway:窗口末日距今不足 minDays 天 → 抛错并指向重导命令;够则返回剩余天数", () => {
  // 窗口末日在构建日之后 N 天的"长"窗口
  const long = buildTodayWindow({
    dates: ["2026-12-20", "2026-12-21", "2026-12-22"],
    entries: [[1], [2], [3]],
    buildDay: "2026-12-20",
  });
  assert.equal(assertWindowRunway(long, at("2026-12-20"), 1), 2);
  assert.equal(assertWindowRunway(long, at("2026-12-21"), 1), 1);
  assert.throws(() => assertWindowRunway(long, at("2026-12-21"), 2), /窗口到 2026-12-22 只剩 1 天\(< 2 天\),先跑 python3 tools\/export_site_calendar.py/);
  // 窗口已过完
  assert.throws(() => assertWindowRunway(long, at("2027-01-01"), 30), /只剩 -10 天/);
});

test("serializeForInlineJson:「<」转义成 \\u003c,解析后原样还原", () => {
  const text = serializeForInlineJson({ b: "</script><script>alert(1)</script>", d: [["<"]] });
  assert.equal(text.includes("<"), false);
  assert.deepEqual(JSON.parse(text), { b: "</script><script>alert(1)</script>", d: [["<"]] });
});

test("pickToday:命中返回条目;构建日当天标 isBuildDay;不在窗口内 → null 并 warn;窗口缺失 / 形状不对 → null 不 warn", () => {
  const warnings = [];
  const deps = { warn: (m) => warnings.push(m) };
  // 2026-11-29 00:30 +08:00 = 11-28 16:30Z → 第二条
  const hit = pickToday(win, Date.UTC(2026, 10, 28, 16, 30, 0), deps);
  assert.deepEqual(hit, { key: "2026-11-29", entry: ["日, 11月29日", "丁未"], isBuildDay: false });
  // 构建日当天 23:59 +08:00 仍是 11-28(日界在 UTC 16:00)
  const same = pickToday(win, Date.UTC(2026, 10, 28, 15, 59, 59), deps);
  assert.equal(same.isBuildDay, true);
  assert.equal(same.entry, win.d[0]);
  // 末日
  assert.equal(pickToday(win, at("2026-12-01"), deps).entry, win.d[3]);
  assert.deepEqual(warnings, []);

  // 窗口外:前一天 / 后一天
  assert.equal(pickToday(win, at("2026-11-27"), deps), null);
  assert.equal(pickToday(win, at("2026-12-02"), deps), null);
  assert.deepEqual(warnings, [
    "[today] 访客日期 2026-11-27 不在窗口内(2026-11-28…2026-12-01),保留构建日 2026-11-28 的渲染",
    "[today] 访客日期 2026-12-02 不在窗口内(2026-11-28…2026-12-01),保留构建日 2026-11-28 的渲染",
  ]);

  // 窗口缺失 / 空 / 坏形状 → null,不 warn
  for (const bad of [null, undefined, {}, { b: "x", d: [] }, { s: 7, d: [[1]] }]) {
    assert.equal(pickToday(bad, at("2026-12-20"), deps), null);
  }
  assert.equal(warnings.length, 2);
});

test("真实数据:calendar.json 的 400 天经打包后,今天(东八区)落在窗口内且距末日 > 365 天", () => {
  const data = JSON.parse(read("../src/data/calendar.json"));
  const real = buildTodayWindow({ dates: data.days.map((d) => d.date), entries: data.days.map((d) => [d.d]), buildDay: data.buildDay });
  assert.equal(real.n, 400);
  // 4 天长的护栏 + 以真实"现在"校验:窗口到 2028 年初,今天至少还有一年余量
  assert.ok(assertWindowRunway(real, Date.now(), 365) > 365, "calendar.json 窗口余量不足一年,该重导了");
  const picked = pickToday(real, Date.now(), { warn: (m) => assert.fail(m) });
  assert.ok(picked, "今天应落在 calendar.json 窗口内");
  assert.equal(picked.entry[0], data.days.find((d) => d.date === picked.key).d);
});

/** 数数组字面量里的顶层元素个数(忽略括号内的逗号;条目元素是 x.a / f(x.a) 这类简单表达式)。 */
function countTopLevelElements(literal) {
  let depth = 0;
  let count = 0;
  let current = "";
  for (const ch of literal.slice(1, -1)) {
    if (ch === "(" || ch === "[" || ch === "{") depth += 1;
    if (ch === ")" || ch === "]" || ch === "}") depth -= 1;
    if (ch === "," && depth === 0) {
      if (current.trim()) count += 1;
      current = "";
      continue;
    }
    current += ch;
  }
  if (current.trim()) count += 1;
  return count;
}

test("模板挂点:首页两腿 / 甲子格 / 辞典页都带着刷新用的钩子与内联窗口", () => {
  const en = read("../src/pages/en/index.astro");
  const hant = read("../src/pages/zh-hant/index.astro");
  // 今日条:scope、内联窗口、刷新调用;英文腿 9 个字段、繁中腿 7 个(无英文节气名;
  // 两腿都不显示下一节气的英文名,与构建期文案一致)
  for (const [src, fields] of [
    [en, ["date", "y", "m", "d", "lunar", "jq", "jqEn", "nj", "nd"]],
    [hant, ["date", "y", "m", "d", "lunar", "jq", "nj", "nd"]],
  ]) {
    assert.match(src, /data-today-scope="strip"/);
    assert.match(src, /<script type="application\/json" data-today-window="strip" set:html=\{stripJson\}/);
    assert.match(src, /import \{ refreshTodayStrip \} from "..\/..\/scripts\/today-refresh";\s+refreshTodayStrip\(\);/);
    for (const f of fields) assert.match(src, new RegExp(`data-today="${f}"`), `缺 data-today="${f}"`);
  }
  // 繁中腿不挂英文节气名节点(窗口里这一位是空串);两腿都不挂 njEn
  assert.doesNotMatch(hant, /data-today="jqEn"/);
  assert.doesNotMatch(en, /data-today="njEn"/);

  // 六十甲子格:容器、每格干支、内联窗口、刷新调用
  const grid = read("../src/components/JiaziGrid.astro");
  assert.match(grid, /data-today-grid/);
  assert.match(grid, /data-gz=\{e\.gz\}/);
  assert.match(grid, /<script type="application\/json" data-today-window="grid" set:html=\{gridJson\}/);
  assert.match(grid, /import \{ refreshTodayGrid \} from "..\/scripts\/today-refresh";\s+refreshTodayGrid\(\);/);
  // 辞典页表头「今日日柱」跟着刷新
  for (const rel of ["../src/pages/en/library.astro", "../src/pages/zh-hant/library.astro"]) {
    assert.match(read(rel), /data-today="gz"/, `${rel} 缺 data-today="gz"`);
  }
});

test("数据契约两头对齐:calendar.ts 条目位数 = today-refresh.ts 字段数(改了一头没改另一头 = 浏览器端错位显示)", () => {
  const calendar = read("../src/data/calendar.ts");
  const refresh = read("../src/scripts/today-refresh.ts");
  const entryType = calendar.match(/export type TodayStripEntry = \[\s*((?:string,\s*)+)string,?\s*\]/);
  assert.ok(entryType, "calendar.ts 里找不到 TodayStripEntry 元组类型");
  const entryArity = entryType[1].split("string").length; // 逗号后的 string 数 + 末位
  const fieldsBlock = refresh.match(/const STRIP_FIELDS = \[([\s\S]*?)\] as const;/);
  assert.ok(fieldsBlock, "today-refresh.ts 里找不到 STRIP_FIELDS");
  const fields = [...fieldsBlock[1].matchAll(/^\s*"([a-zA-Z]+)",/gm)].map((m) => m[1]);
  assert.equal(entryArity, fields.length, `条目位数 ${entryArity} ≠ 字段数 ${fields.length}`);
  assert.deepEqual(fields, ["date", "y", "m", "d", "lunar", "jq", "jqEn", "nj", "nd"]);
  // 三个窗口构建函数都挂着构建期护栏(withRunway),条目字面量元素数 = 元组位数
  for (const fn of ["todayStripWindowEn", "todayStripWindowZhHant", "todayGridWindow"]) {
    const body = calendar.slice(calendar.indexOf(`export function ${fn}()`));
    const fnSrc = body.slice(0, body.indexOf("\n}\n"));
    assert.match(fnSrc, /return withRunway\(/, `${fn} 缺 withRunway 护栏`);
    assert.match(fnSrc, /dates: days\.map\(\(x\) => x\.date\)/, `${fn} 缺 dates`);
    if (fn !== "todayGridWindow") {
      const literal = fnSrc.slice(fnSrc.indexOf("=> ["), fnSrc.indexOf("],") + 1).slice(fnSrc.slice(fnSrc.indexOf("=> ["), fnSrc.indexOf("],") + 1).indexOf("["));
      assert.equal(countTopLevelElements(literal), entryArity, `${fn} 条目元素数不对:${literal}`);
    }
  }
});

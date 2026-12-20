// 「今天」判定与窗口查找(src/lib/today-window.mjs,2026-12-20 官网今日条根治)的
// 行为用例:东八区日界、按首日偏移取条、构建期打包校验(逐日连续 / 构建日在窗口内)、
// 窗口余量护栏、内联转义、窗口缺失 / 形状不对 / 日期不在窗口内的降级(一律留痕);
// 另有真实 calendar.json 的形状断言、模板钩子与字段名单一事实源的源码级断言,以及
// 构建产物上「构建期渲染 = 内联窗口里构建日那一条」的同源核对(dist 缺失时跳过)。
// 浏览器端 DOM 写入(src/scripts/today-refresh.mjs)注入查询替身,在这里一并覆盖。
// 运行:node --test site/tests/today-window.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import {
  STRIP_FIELDS,
  assertWindowRunway,
  buildTodayWindow,
  dayIndex,
  pickToday,
  serializeForInlineJson,
  todayKeyUTC8,
} from "../src/lib/today-window.mjs";
import { refreshTodayGrid, refreshTodayStrip } from "../src/scripts/today-refresh.mjs";

const read = (rel) => readFileSync(new URL(rel, import.meta.url), "utf8");
const DAY = 24 * 60 * 60 * 1000;
const at = (key, hourUTC = 4) => Date.parse(`${key}T${String(hourUTC).padStart(2, "0")}:00:00Z`); // 12:00 +08:00
/** 产物里的文本节点:Astro 会转义 & < > " ',这里还原后比对 */
const decodeText = (s) => s.replace(/&(amp|lt|gt|quot|#39);/g, (m, e) => ({ amp: "&", lt: "<", gt: ">", quot: '"', "#39": "'" })[e]);

test("todayKeyUTC8:按东八区日历日取 key,日界在 UTC 16:00", () => {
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
  assert.equal(dayIndex("2026-12-20", "2026-12-20"), 0);
  assert.equal(dayIndex("2026-12-20", "2026-12-22"), 2);
  assert.equal(dayIndex("2026-12-20", "2027-01-01"), 12);
  assert.equal(dayIndex("2026-12-31", "2027-01-01"), 1);
  assert.equal(dayIndex("2026-12-20", "2026-12-19"), -1);
  assert.equal(dayIndex("2026-12-20", "2028-01-23"), 399); // 400 天窗口:首日 → 末条
  assert.ok(Number.isNaN(dayIndex("2026-12-20", "not-a-date")));
});

const dates = ["2026-12-20", "2026-12-21", "2026-12-22", "2026-12-23"];
const entries = [["日, 12月20日", "戊辰"], ["一, 12月21日", "己巳"], ["二, 12月22日", "庚午"], ["三, 12月23日", "辛未"]];
const win = buildTodayWindow({ dates, entries, buildDay: "2026-12-20" });

test("buildTodayWindow:打包成 { s 首日, n 条数, b 构建日, d 载荷 };空 / 条数不符 / 非逐日连续 / 构建日不在窗口内或非法 → 构建期抛错", () => {
  assert.deepEqual(win, { s: "2026-12-20", n: 4, b: "2026-12-20", d: entries });
  assert.throws(() => buildTodayWindow({ dates: [], entries: [], buildDay: "2026-12-20" }), /窗口为空/);
  assert.throws(
    () => buildTodayWindow({ dates, entries: entries.slice(0, 3), buildDay: "2026-12-20" }),
    /日期数 4 ≠ 条目数 3/,
  );
  assert.throws(
    () => buildTodayWindow({ dates: undefined, entries, buildDay: "2026-12-20" }),
    /日期数 非数组\(undefined\) ≠ 条目数 4/,
  );
  assert.throws(
    () => buildTodayWindow({ dates: ["2026-12-20", "2026-12-22", "2026-12-23"], entries: entries.slice(0, 3), buildDay: "2026-12-20" }),
    /逐日连续,第 1 条 2026-12-20 → 2026-12-22/,
  );
  assert.throws(
    () => buildTodayWindow({ dates: ["2026-12-21", "2026-12-20"], entries: entries.slice(0, 2), buildDay: "2026-12-21" }),
    /逐日连续,第 1 条 2026-12-21 → 2026-12-20/,
  );
  assert.throws(
    () => buildTodayWindow({ dates: ["bad", "2026-12-21"], entries: entries.slice(0, 2), buildDay: "bad" }),
    /首日非法 bad/,
  );
  assert.throws(
    () => buildTodayWindow({ dates, entries, buildDay: "2026-12-19" }),
    /构建日 2026-12-19 不在窗口内\(2026-12-20…2026-12-23\)/,
  );
  assert.throws(() => buildTodayWindow({ dates, entries, buildDay: "2026-12-24" }), /构建日 2026-12-24 不在窗口内/);
  // 非法日期串:NaN 与任何数比较都是 false,护栏必须写成 !(a >= 0 && a < n) 才拦得住
  assert.throws(() => buildTodayWindow({ dates, entries, buildDay: "garbage" }), /构建日 garbage 不在窗口内/);
  assert.throws(() => buildTodayWindow({ dates, entries }), /构建日 undefined 不在窗口内/);
});

test("assertWindowRunway:窗口末日距今不足 minDays 天 → 抛错并指向重导命令;够则返回剩余天数", () => {
  const short = buildTodayWindow({
    dates: ["2026-12-20", "2026-12-21", "2026-12-22"],
    entries: [[1], [2], [3]],
    buildDay: "2026-12-20",
  });
  assert.equal(assertWindowRunway(short, at("2026-12-20"), 1), 2);
  assert.equal(assertWindowRunway(short, at("2026-12-21"), 1), 1);
  assert.throws(() => assertWindowRunway(short, at("2026-12-21"), 2), /窗口到 2026-12-22 只剩 1 天\(< 2 天\),先跑 python3 tools\/export_site_calendar.py/);
  // 窗口已过完
  assert.throws(() => assertWindowRunway(short, at("2027-01-01"), 30), /只剩 -10 天/);
  // 日界按东八区算:12-21 00:30 +08:00(= 12-20 16:30Z)已是 21 日,余量少一天
  assert.throws(() => assertWindowRunway(short, Date.UTC(2026, 11, 20, 16, 30, 0), 2), /只剩 1 天/);
});

test("serializeForInlineJson:「<」转义成 \\u003c,解析后原样还原", () => {
  const text = serializeForInlineJson({ b: "</script><script>alert(1)</script>", d: [["<"]] });
  assert.equal(text.includes("<"), false);
  assert.deepEqual(JSON.parse(text), { b: "</script><script>alert(1)</script>", d: [["<"]] });
});

test("pickToday:命中返回 { key, entry };窗口缺失 / 形状不对 / 不在窗口内 → null 且每一种都 warn", () => {
  const warnings = [];
  const deps = { warn: (m) => warnings.push(m) };
  // 2026-12-21 00:30 +08:00 = 12-20 16:30Z → 第二条
  const hit = pickToday(win, Date.UTC(2026, 11, 20, 16, 30, 0), deps);
  assert.deepEqual(hit, { key: "2026-12-21", entry: ["一, 12月21日", "己巳"] });
  // 构建日当天 23:59 +08:00 仍是 12-20(日界在 UTC 16:00)
  const same = pickToday(win, Date.UTC(2026, 11, 20, 15, 59, 59), deps);
  assert.equal(same.key, win.b);
  assert.equal(same.entry, win.d[0]);
  // 末日
  assert.equal(pickToday(win, at("2026-12-23"), deps).entry, win.d[3]);
  assert.deepEqual(warnings, []);

  // 窗口外:前一天 / 后一天
  assert.equal(pickToday(win, at("2026-12-19"), deps), null);
  assert.equal(pickToday(win, at("2026-12-24"), deps), null);
  assert.deepEqual(warnings, [
    "[today] visitor date 2026-12-19 is outside the inline window (2026-12-20…2026-12-23); keeping the build-day (2026-12-20) render",
    "[today] visitor date 2026-12-24 is outside the inline window (2026-12-20…2026-12-23); keeping the build-day (2026-12-20) render",
  ]);
  warnings.length = 0;

  // 窗口缺失 / 空对象 / n 与 d 不符 / 首日非法 / 条目不是数组 → null + warn(不抛、不静默)
  const malformed = [
    [null, /inline window is missing/],
    [undefined, /inline window is missing/],
    [42, /malformed \(expected an object, got number\)/],
    ["2026-12-20", /malformed \(expected an object, got string\)/],
    [{}, /inline window is malformed \(s \/ n \/ d\)/],
    [{ b: "x", d: [] }, /malformed/],
    [{ s: 7, n: 1, d: [[1]] }, /malformed/],
    [{ s: "2026-12-20", n: 2, d: [[1]] }, /malformed/],
    [{ s: "garbage", n: 1, b: "2026-12-20", d: [[1]] }, /inline window start "garbage" is not a date/],
    [{ s: "", n: 1, b: "2026-12-20", d: [[1]] }, /is not a date/],
    [{ s: "2026-12-20", n: 1, b: "2026-12-20", d: [null] }, /entry for 2026-12-20 is malformed/],
    [{ s: "2026-12-20", n: 1, b: "2026-12-20", d: ["戊辰"] }, /entry for 2026-12-20 is malformed/],
  ];
  for (const [bad, re] of malformed) {
    assert.equal(pickToday(bad, at("2026-12-20"), deps), null, JSON.stringify(bad));
    assert.match(warnings.at(-1), re, JSON.stringify(bad));
  }
  assert.equal(warnings.length, malformed.length);

  // 缺省 warn = console.warn(浏览器端留痕)
  const original = console.warn;
  const seen = [];
  console.warn = (m) => seen.push(m);
  try {
    assert.equal(pickToday(null, at("2026-12-20")), null);
  } finally {
    console.warn = original;
  }
  assert.deepEqual(seen, ["[today] inline window is missing; keeping the build-day (unknown) render"]);
});

test("STRIP_FIELDS:字段名单一事实源——无重复,今日条各处只认这些名字", () => {
  assert.deepEqual([...STRIP_FIELDS], ["date", "y", "m", "d", "lunar", "jq", "jqEn", "nj", "nd"]);
  assert.equal(new Set(STRIP_FIELDS).size, STRIP_FIELDS.length);
  assert.ok(Object.isFrozen(STRIP_FIELDS));
});

test("真实数据:calendar.json 的 400 天窗口形状——首日 = 构建日、逐日连续、导出当天余量 > 365 天、条目 = [日柱]", () => {
  // 锚在 calendar.json 自己的 buildDay 上,不读墙钟:窗口「是否过期」由构建期护栏
  // (assertWindowRunway,不足 30 天构建失败)负责,测试不随日期自然变红
  const data = JSON.parse(read("../src/data/calendar.json"));
  const real = buildTodayWindow({ dates: data.days.map((d) => d.date), entries: data.days.map((d) => [d.d]), buildDay: data.buildDay });
  assert.equal(real.n, 400);
  assert.equal(real.s, data.buildDay, "导出窗口应从构建日起算");
  assert.equal(assertWindowRunway(real, at(data.buildDay), 365), 399, "刚导出的 400 天窗口余量应 > 365 天");
  const picked = pickToday(real, at(data.buildDay), { warn: (m) => assert.fail(m) });
  assert.ok(picked);
  assert.equal(picked.key, data.buildDay);
  assert.equal(picked.entry[0], data.days[0].d);
  for (const row of real.d) assert.equal(row.length, 1, "六十甲子格条目应为 [日柱干支]");
});

test("模板挂点:首页两腿 / 甲子格 / 辞典页都带着刷新用的钩子与内联窗口;今日条钩子名 = STRIP_FIELDS,初始文案取自同一个 row", () => {
  const en = read("../src/pages/en/index.astro");
  const hant = read("../src/pages/zh-hant/index.astro");
  // 英文腿 9 个字段全挂;繁中腿不挂英文节气名(窗口里这一位是空串);下一节气没有英文名位
  for (const [src, rowFn, fields] of [
    [en, "stripRowEn", [...STRIP_FIELDS]],
    [hant, "stripRowZhHant", STRIP_FIELDS.filter((f) => f !== "jqEn")],
  ]) {
    assert.match(src, /data-today-scope="strip"/);
    assert.match(src, /<script type="application\/json" data-today-window="strip" set:html=\{stripJson\}/);
    assert.match(src, /import \{ refreshTodayStrip \} from "..\/..\/scripts\/today-refresh\.mjs";\s+refreshTodayStrip\(\);/);
    // 构建期渲染与内联窗口同一个来源:row 由 stripRow* 算出,窗口由 todayStripWindow* 打包
    assert.match(src, new RegExp(`const today = todayEntry\\(\\);\\s+const row = ${rowFn}\\(today\\);`));
    assert.match(src, new RegExp(`serializeForInlineJson\\(todayStripWindow(En|ZhHant)\\(\\)\\)`));
    // 每个钩子的初始文案必须是同一字段的 row 值(反向引用锁死「钩子名 ↔ 字段」),
    // 否则无 JS 回落与浏览器端刷新显示的不是同一份文案
    const hooks = [...src.matchAll(/data-today="([a-zA-Z]+)">\{row\.([a-zA-Z]+)\}</g)];
    assert.deepEqual(hooks.map((m) => `${m[1]}:${m[2]}`), fields.map((f) => `${f}:${f}`));
    assert.doesNotMatch(src, /data-today="[a-zA-Z]+">(?!\{row\.)/, "今日条钩子的初始文案必须取自 row(与窗口同源)");
  }
  assert.doesNotMatch(hant, /data-today="jqEn"/);

  // 六十甲子格:容器、每格干支、内联窗口、刷新调用
  const grid = read("../src/components/JiaziGrid.astro");
  assert.match(grid, /data-today-grid/);
  assert.match(grid, /data-gz=\{e\.gz\}/);
  assert.match(grid, /<script type="application\/json" data-today-window="grid" set:html=\{gridJson\}/);
  assert.match(grid, /serializeForInlineJson\(todayGridWindow\(\)\)/);
  assert.match(grid, /import \{ refreshTodayGrid \} from "..\/scripts\/today-refresh\.mjs";\s+refreshTodayGrid\(\);/);
  // 辞典页表头「今日日柱」跟着刷新
  for (const rel of ["../src/pages/en/library.astro", "../src/pages/zh-hant/library.astro"]) {
    assert.match(read(rel), /data-today="gz">\{todayGz\}/, `${rel} 缺 data-today="gz"`);
  }
});

test("calendar.ts:三个窗口函数都经 todayWindow() 打包(余量护栏只有这一处);今日条条目按 STRIP_FIELDS 排、缺字段构建期抛错", () => {
  const calendar = read("../src/data/calendar.ts");
  assert.match(calendar, /function todayWindow\([\s\S]*?return withRunway\(\s*buildTodayWindow\(\{ buildDay, dates: days\.map\(\(x\) => x\.date\), entries \}\),?\s*\);/);
  for (const [fn, body] of [
    ["todayStripWindowEn", /return todayWindow\(days\.map\(\(x\) => stripEntry\(stripRowEn\(x\)\)\)\);/],
    ["todayStripWindowZhHant", /return todayWindow\(days\.map\(\(x\) => stripEntry\(stripRowZhHant\(x\)\)\)\);/],
    ["todayGridWindow", /return todayWindow\(days\.map\(\(x\): \[string\] => \[x\.d\]\)\);/],
  ]) {
    const src = calendar.slice(calendar.indexOf(`export function ${fn}()`));
    assert.ok(src, `${fn} 不存在`);
    assert.match(src.slice(0, src.indexOf("\n}\n")), body, `${fn} 须经 todayWindow()`);
  }
  // 条目字段顺序只有 STRIP_FIELDS 一份:两个 stripRow 都按它取名,stripEntry 按它排并逐个校验
  const rowKeys = (fn) => {
    const src = calendar.slice(calendar.indexOf(`export function ${fn}(`));
    const body = src.slice(0, src.indexOf("\n}\n"));
    return [...body.matchAll(/^\s+([a-zA-Z]+): /gm)].map((m) => m[1]);
  };
  for (const fn of ["stripRowEn", "stripRowZhHant"]) {
    assert.deepEqual(rowKeys(fn).sort(), [...STRIP_FIELDS].sort(), `${fn} 的键集合 ≠ STRIP_FIELDS`);
  }
  assert.match(calendar, /STRIP_FIELDS\.map\(\(field\) => \{[\s\S]*?if \(typeof value !== "string"\) throw new Error\(/);
});

test("构建产物同源:今日条各钩子的构建期文案 = 内联窗口里构建日那一条;辞典页今日标记 = grid 窗口里构建日那一条", (t) => {
  if (!existsSync(new URL("../dist/", import.meta.url))) {
    t.skip("site/dist 不存在——先 cd site && npm run build 再跑");
    return;
  }
  for (const [lang, fields] of [["en", [...STRIP_FIELDS]], ["zh-hant", [...STRIP_FIELDS].filter((f) => f !== "jqEn")]]) {
    const html = read(`../dist/${lang}.html`);
    const start = html.indexOf('data-today-scope="strip"');
    assert.ok(start >= 0, `${lang}.html 缺今日条 scope`);
    const section = html.slice(start, html.indexOf("</section>", start));
    const payload = section.match(/<script type="application\/json" data-today-window="strip">([\s\S]*?)<\/script>/);
    assert.ok(payload, `${lang}.html 缺内联窗口`);
    const win = JSON.parse(payload[1]);
    const entry = win.d[dayIndex(win.s, win.b)];
    const hooks = Object.fromEntries(
      [...section.matchAll(/data-today="([a-zA-Z]+)">([^<]*)</g)].map((m) => [m[1], decodeText(m[2])]),
    );
    assert.deepEqual(Object.keys(hooks).sort(), [...fields].sort(), `${lang}.html 今日条钩子集合不对`);
    STRIP_FIELDS.forEach((field, i) => {
      if (field in hooks) assert.equal(hooks[field], entry[i], `${lang}.html 的 data-today="${field}" 构建期文案 ≠ 窗口条目`);
    });

    const lib = read(`../dist/${lang}/library.html`);
    const gridPayload = lib.match(/<script type="application\/json" data-today-window="grid">([\s\S]*?)<\/script>/);
    assert.ok(gridPayload, `${lang}/library.html 缺 grid 窗口`);
    const gridWin = JSON.parse(gridPayload[1]);
    const gz = gridWin.d[dayIndex(gridWin.s, gridWin.b)][0];
    const marked = [...lib.matchAll(/class="cell today" data-gz="([^"]+)"/g)].map((m) => m[1]);
    assert.deepEqual(marked, [gz], `${lang}/library.html 的今日标记 ≠ grid 窗口里构建日的日柱`);
    assert.match(lib, new RegExp(`data-today="gz">${gz}</span>`), `${lang}/library.html 表头日柱 ≠ grid 窗口`);
  }
});

// ---------- 浏览器端 DOM 写入(src/scripts/today-refresh.mjs)----------

/** 极简元素替身:只实现 today-refresh 用到的 textContent / setAttribute / classList.toggle / dataset */
function fakeElement({ textContent = "", dataset = {}, classes = [] } = {}) {
  const own = new Set(classes);
  const el = {
    textContent,
    dataset,
    attrs: {},
    setAttribute(name, value) {
      el.attrs[name] = String(value);
    },
    classList: {
      toggle(name, force) {
        const on = force === undefined ? !own.has(name) : Boolean(force);
        if (on) own.add(name);
        else own.delete(name);
        return on;
      },
    },
    has: (name) => own.has(name),
  };
  return el;
}

/**
 * 查询替身:today-refresh 只发四种选择器,这里按「原样字符串」登记应答——选择器被改坏
 * (拼错属性名、换引号)就查不到节点,用例随之变红。页面侧的真 HTML 由上面的
 * 「模板挂点」与「构建产物同源」两条用例负责。
 */
function fakeDoc({ windows = {}, lists = {} } = {}) {
  /** 被问过的选择器(按序),用来断言「只发了这几个选择器」 */
  const asked = [];
  return {
    asked,
    querySelector: (sel) => {
      asked.push(sel);
      return windows[sel] ?? null;
    },
    querySelectorAll: (sel) => {
      asked.push(sel);
      return lists[sel] ?? [];
    },
  };
}

/** 在静音 console 的前提下跑一段会留痕的代码,返回它写的 console.warn / console.error 文案 */
function withCapturedConsole(fn) {
  const original = { warn: console.warn, error: console.error };
  const out = { warn: [], error: [] };
  const fmt = (args) => args.map((a) => (a instanceof Error ? `${a.name}: ${a.message}` : String(a))).join(" ");
  console.warn = (...args) => out.warn.push(fmt(args));
  console.error = (...args) => out.error.push(fmt(args));
  try {
    const value = fn();
    return { value, ...out };
  } finally {
    console.warn = original.warn;
    console.error = original.error;
  }
}

const stripWindowSel = 'script[type="application/json"][data-today-window="strip"]';
const gridWindowSel = 'script[type="application/json"][data-today-window="grid"]';
const stripScopeSel = '[data-today-scope="strip"]';
const hookSel = (field) => `[data-today-scope="strip"] [data-today="${field}"]`;
const gridSel = "[data-today-grid]";
const gzHeaderSel = '[data-today="gz"]';

test("refreshTodayStrip:按访客当天把窗口条目逐字段写进 data-today 钩子(下标 = STRIP_FIELDS),scope 上留 data-today-key", () => {
  // 4 天窗口,每天 9 个字段全不同,错位 / 串位一眼可见
  const rows = dates.map((d, i) => STRIP_FIELDS.map((f) => `${d}/${i}/${f}`));
  const win = buildTodayWindow({ dates, entries: rows, buildDay: dates[0] });
  const hooks = Object.fromEntries(STRIP_FIELDS.map((f) => [hookSel(f), [fakeElement({ textContent: `build:${f}` }), fakeElement({ textContent: `build:${f}#2` })]]));
  const scope = fakeElement();
  const doc = fakeDoc({ windows: { [stripWindowSel]: fakeElement({ textContent: serializeForInlineJson(win) }) }, lists: { ...hooks, [stripScopeSel]: [scope] } });
  // 2026-12-22 00:30 +08:00 = 12-21 16:30Z → 第三条
  const run = withCapturedConsole(() => refreshTodayStrip(Date.UTC(2026, 11, 21, 16, 30, 0), doc));
  assert.equal(run.value, true);
  assert.deepEqual(run.warn, []);
  assert.deepEqual(run.error, []);
  STRIP_FIELDS.forEach((f, i) => {
    for (const el of hooks[hookSel(f)]) assert.equal(el.textContent, `${dates[2]}/2/${f}`, `data-today="${f}"`);
  });
  assert.equal(scope.attrs["data-today-key"], "2026-12-22");
  // 只发这几种选择器:内联窗口、9 个字段钩子、scope——别的什么都不碰
  assert.deepEqual(
    [...doc.asked].sort(),
    [stripWindowSel, stripScopeSel, ...STRIP_FIELDS.map(hookSel)].sort(),
  );
});

test("refreshTodayStrip / refreshTodayGrid:窗口合规但页面上一个钩子 / 网格都没有(模板被改坏)→ false + 留痕,不伪装成成功", () => {
  const rows = dates.map((d) => [d, "丙午", "庚子", "戊辰", "十一月十二", "大雪", "Major Snow", "冬至", "Dec 22"]);
  const stripWin = buildTodayWindow({ dates, entries: rows, buildDay: dates[0] });
  const scope = fakeElement();
  const stripDoc = fakeDoc({ windows: { [stripWindowSel]: fakeElement({ textContent: serializeForInlineJson(stripWin) }) }, lists: { [stripScopeSel]: [scope] } });
  const r1 = withCapturedConsole(() => refreshTodayStrip(at(dates[1]), stripDoc));
  assert.deepEqual(r1, { value: false, warn: ["[today] no data-today hook found on this page; keeping the build-day render"], error: [] });
  assert.equal(scope.attrs["data-today-key"], undefined);

  const gridWin = buildTodayWindow({ dates, entries: [["戊辰"], ["己巳"], ["庚午"], ["辛未"]], buildDay: dates[0] });
  const header = fakeElement({ textContent: "戊辰" });
  const gridDoc = fakeDoc({ windows: { [gridWindowSel]: fakeElement({ textContent: serializeForInlineJson(gridWin) }) }, lists: { [gzHeaderSel]: [header] } });
  const r2 = withCapturedConsole(() => refreshTodayGrid(at(dates[1]), gridDoc));
  assert.deepEqual(r2, { value: false, warn: ["[today] the Jiazi grid is missing or has no cell for day pillar 己巳; keeping the build-day render"], error: [] });
  assert.equal(header.textContent, "戊辰");
});

test("refreshTodayStrip:繁中腿不挂英文节气名节点照样通过;构建日当天写回的就是构建期文案", () => {
  const rows = dates.map((d) => [d, "丙午", "庚子", "戊辰", "十一月十二", "大雪", "", "冬至", "12月22日"]);
  const win = buildTodayWindow({ dates, entries: rows, buildDay: dates[0] });
  const lists = { [stripScopeSel]: [fakeElement()] };
  for (const f of STRIP_FIELDS.filter((x) => x !== "jqEn")) lists[hookSel(f)] = [fakeElement({ textContent: `old:${f}` })];
  const doc = fakeDoc({ windows: { [stripWindowSel]: fakeElement({ textContent: serializeForInlineJson(win) }) }, lists });
  const run = withCapturedConsole(() => refreshTodayStrip(at(dates[0]), doc));
  assert.equal(run.value, true);
  assert.deepEqual(run.warn, []);
  for (const f of STRIP_FIELDS.filter((x) => x !== "jqEn")) assert.equal(lists[hookSel(f)][0].textContent, rows[0][STRIP_FIELDS.indexOf(f)]);
});

test("refreshTodayStrip / refreshTodayGrid:读不到窗口、日期不在窗口内、条目形状不对 → 返回 false 且一个节点都不动,并留痕", () => {
  const good = [dates[0], "丙午", "庚子", "戊辰", "十一月十二", "大雪", "", "冬至", "12月22日"];
  const short = good.slice(0, 8); // 少一位
  const nonString = [...good.slice(0, 4), 12, ...good.slice(5)]; // 混进非字符串
  const win = buildTodayWindow({ dates, entries: [good, short, good, nonString], buildDay: dates[0] });
  const freshDoc = () => {
    const hooks = Object.fromEntries(STRIP_FIELDS.map((f) => [hookSel(f), [fakeElement({ textContent: `build:${f}` })]]));
    const scope = fakeElement();
    return { hooks, scope, doc: fakeDoc({ windows: { [stripWindowSel]: fakeElement({ textContent: serializeForInlineJson(win) }) }, lists: { ...hooks, [stripScopeSel]: [scope] } }) };
  };
  const texts = (h) => STRIP_FIELDS.map((f) => h[hookSel(f)][0].textContent);
  const untouched = Array(STRIP_FIELDS.length).fill(0).map((_, i) => `build:${STRIP_FIELDS[i]}`);

  // 内联窗口节点缺失(模板被改坏)
  const a = freshDoc();
  const r1 = withCapturedConsole(() => refreshTodayStrip(at(dates[1]), fakeDoc({ lists: { ...a.hooks, [stripScopeSel]: [a.scope] } })));
  assert.deepEqual(r1, { value: false, warn: ['[today] inline window "strip" not found on this page'], error: [] });
  assert.deepEqual(texts(a.hooks), untouched);
  assert.equal(a.scope.attrs["data-today-key"], undefined);

  // 内联窗口 JSON 坏了
  const b = freshDoc();
  const r2 = withCapturedConsole(() => refreshTodayStrip(at(dates[1]), fakeDoc({ windows: { [stripWindowSel]: fakeElement({ textContent: '{"s":"2026-12-20"' }) }, lists: { ...b.hooks, [stripScopeSel]: [b.scope] } })));
  assert.equal(r2.value, false);
  assert.equal(r2.error.length, 1);
  assert.match(r2.error[0], /^\[today\] failed to parse the inline window "strip" SyntaxError/);
  assert.deepEqual(texts(b.hooks), untouched);

  // 访客日期在窗口之后
  const c = freshDoc();
  const r3 = withCapturedConsole(() => refreshTodayStrip(at("2027-01-01"), c.doc));
  assert.equal(r3.value, false);
  assert.deepEqual(r3.warn, ["[today] visitor date 2027-01-01 is outside the inline window (2026-12-20…2026-12-23); keeping the build-day (2026-12-20) render"]);
  assert.deepEqual(texts(c.hooks), untouched);
  assert.equal(c.scope.attrs["data-today-key"], undefined);

  // 条目位数不足(第二天)/ 含非字符串(第四天):整条拒收,不能把半截数据写上页面
  for (const [day, expect] of [
    [dates[1], /strip entry for 2026-12-21 is malformed/],
    [dates[3], /strip entry for 2026-12-23 is malformed/],
  ]) {
    const h = freshDoc();
    const r = withCapturedConsole(() => refreshTodayStrip(at(day), h.doc));
    assert.equal(r.value, false, day);
    assert.equal(r.warn.length, 1, day);
    assert.match(r.warn[0], expect);
    assert.deepEqual(texts(h.hooks), untouched, day);
    assert.equal(h.scope.attrs["data-today-key"], undefined, day);
  }

  // 六十甲子格:窗口缺失 / 条目不是 [字符串] → false,格子与表头不动
  const cells = ["甲子", "己巳", "戊辰"].map((gz) => fakeElement({ dataset: { gz }, classes: gz === "戊辰" ? ["today"] : [] }));
  const grid = { querySelectorAll: (sel) => (sel === ".cell[data-gz]" ? cells : []) };
  const header = fakeElement({ textContent: "戊辰" });
  const gridLists = { [gridSel]: [grid], [gzHeaderSel]: [header] };
  const r4 = withCapturedConsole(() => refreshTodayGrid(at(dates[1]), fakeDoc({ lists: gridLists })));
  assert.deepEqual(r4, { value: false, warn: ['[today] inline window "grid" not found on this page'], error: [] });
  assert.deepEqual(cells.map((c) => c.has("today")), [false, false, true]);
  assert.equal(header.textContent, "戊辰");
  // 窗口本身合规、只是第二天的条目不是字符串(数据在传输中被改坏)
  const badGrid = buildTodayWindow({ dates, entries: [["戊辰"], ["己巳"], ["庚午"], ["辛未"]], buildDay: dates[0] });
  const r5 = withCapturedConsole(() => refreshTodayGrid(at(dates[1]), fakeDoc({ windows: { [gridWindowSel]: fakeElement({ textContent: JSON.stringify({ ...badGrid, d: [["戊辰"], [12], ["庚午"], ["辛未"]] }) }) }, lists: gridLists })));
  assert.equal(r5.value, false);
  assert.match(r5.warn[0], /grid entry for 2026-12-21 is malformed/);
  assert.deepEqual(cells.map((c) => c.has("today")), [false, false, true]);
});

test("refreshTodayGrid:今日标记挪到访客当天的日柱格(构建日那个清掉),表头 data-today=\"gz\" 跟着改;格子里没有该日柱则整条拒收并留痕", () => {
  const win = buildTodayWindow({ dates, entries: [["戊辰"], ["己巳"], ["庚午"], ["癸亥"]], buildDay: dates[0] });
  const make = () => {
    const cells = ["甲子", "己巳", "戊辰"].map((gz) => fakeElement({ dataset: { gz }, classes: gz === "戊辰" ? ["today"] : [] }));
    const header = fakeElement({ textContent: "戊辰" });
    const doc = fakeDoc({
      windows: { [gridWindowSel]: fakeElement({ textContent: serializeForInlineJson(win) }) },
      lists: { [gridSel]: [{ querySelectorAll: (sel) => (sel === ".cell[data-gz]" ? cells : []) }], [gzHeaderSel]: [header] },
    });
    return { cells, header, doc };
  };
  const a = make();
  const r1 = withCapturedConsole(() => refreshTodayGrid(Date.UTC(2026, 11, 20, 16, 30, 0), a.doc)); // 12-21 00:30 +08:00
  assert.deepEqual(r1, { value: true, warn: [], error: [] });
  assert.deepEqual(a.cells.map((c) => c.has("today")), [false, true, false]);
  assert.equal(a.header.textContent, "己巳");
  assert.deepEqual([...a.doc.asked].sort(), [gridWindowSel, gridSel, gzHeaderSel].sort());

  // 第三天的 庚午 不在这三格的表里 → 数据或格子被改坏:标记与表头都不动(停在构建日 戊辰),warn 留痕
  const b = make();
  const r2 = withCapturedConsole(() => refreshTodayGrid(at(dates[2]), b.doc));
  assert.deepEqual(r2, { value: false, warn: ["[today] the Jiazi grid is missing or has no cell for day pillar 庚午; keeping the build-day render"], error: [] });
  assert.deepEqual(b.cells.map((c) => c.has("today")), [false, false, true]);
  assert.equal(b.header.textContent, "戊辰");
  // 表里有:末日 癸亥 不在,换成第一格是 癸亥 的表 → 正常命中
  const c = make();
  c.cells[0].dataset.gz = "癸亥";
  const r3 = withCapturedConsole(() => refreshTodayGrid(at(dates[3]), c.doc));
  assert.deepEqual(r3, { value: true, warn: [], error: [] });
  assert.deepEqual(c.cells.map((x) => x.has("today")), [true, false, false]);
  assert.equal(c.header.textContent, "癸亥");
});

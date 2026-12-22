// TASK-45.2:网页城市搜索(site/src/lib/city-search.mjs)对 iOS 金标准的回归。
// 数据 = tools/export_site_cities.py 的产物 site/src/data/cities.json(人口 ≥ 15 万 ∪ 全部首都),
// 金标准 = tools/city-data/golden_queries.json(iOS XCTest GoldenQueriesTests 与
// tools/check_golden_queries.py 读的同一份)。三端(iOS Swift / Python 复刻 / 网页 JS)各写一份
// 排序,靠这份表防漂移:
//   - 期望城市在导出子集里的条目:top=1 的网页第 1 名必须命中;top>1 的须落在前 top 名内
//     (子集是全库的真子集,去掉竞争者只会让名次持平或前移,不会后退)
//   - 至少 N 条被覆盖(防「子集空了 / 金标准换了键」导致的空转通过)
// 运行:node --test site/tests/city-search.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  countryOf, createCityIndex, normalizeKey, placeLabels, resolvePlaceText, searchCities, splitPlaceText,
  utcOffsetLabel,
} from "../src/lib/city-search.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const siteRoot = join(here, "..");
const data = JSON.parse(readFileSync(join(siteRoot, "src", "data", "cities.json"), "utf8"));
const golden = JSON.parse(readFileSync(join(siteRoot, "..", "tools", "city-data", "golden_queries.json"), "utf8"));
const index = createCityIndex(data);
const MIN_EXERCISED = 80;
const pick = (r) => (r ? { admin1: r.city.admin1, exact: r.exact } : null); // 105 条里实测 98 条的期望城市落在子集;低于 80 说明子集或金标准变了

/** 被查的条目数不够就说明这份测试在空转——单独一条用例点名 */
test(`金标准覆盖面:至少 ${MIN_EXERCISED} 条 golden query 的期望城市在导出子集里`, () => {
  const subset = new Set(index.cities.map((c) => `${c.name}|${c.cc}`));
  const exercised = golden.filter((q) => q.expect.some((e) => subset.has(`${e[0]}|${e[1]}`)));
  assert.ok(exercised.length >= MIN_EXERCISED,
    `只有 ${exercised.length} / ${golden.length} 条的期望城市在子集里(cities.json 变了?或 golden_queries.json 换了键)`);
});

test("归一化:与 build_city_db.normalize_key / Swift normalizeKey 同规则", () => {
  const cases = [
    ["Xi'an", "xian"], ["XI’AN", "xian"], ["Xi-an", "xian"], ["  beijing  ", "beijing"],
    ["Ürümqi", "urumqi"], ["São Paulo", "saopaulo"], ["Straße", "strasse"], ["ΣΊΣΥΦΟΣ", "σισυφοσ"],
    ["Ｔｏｋｙｏ", "tokyo"], ["北京", "北京"], ["台北, 台灣", "台北台灣"], ["", ""], ["···", ""],
  ];
  for (const [raw, key] of cases) assert.equal(normalizeKey(raw), key, `normalizeKey(${JSON.stringify(raw)})`);
  assert.throws(() => normalizeKey(null), TypeError);
});

test("索引:cities.json 形态与自洽性(列序 / 排序 / 时区下标 / 国家表)", () => {
  assert.equal(data._meta.columns.length, 10);
  assert.equal(data._meta.counts.cities, index.cities.length);
  assert.equal(data._meta.counts.searchKeys, index.cities.reduce((n, c) => n + c.keys.length, 0));
  const ids = index.cities.map((c) => c.id);
  assert.deepEqual(ids, [...ids].sort((a, b) => a - b), "cities 须按 geoname_id 升序");
  for (const c of index.cities) {
    assert.ok(c.keys.length > 0 && c.keys.every((k) => k === normalizeKey(k) && k !== ""), `${c.name}: 搜索键须是归一化形态`);
    assert.ok(index.tz.includes(c.tz) && c.tz.includes("/"), `${c.name}: 时区须是 IANA 名`);
    assert.ok(Array.isArray(index.countries[c.cc]) && index.countries[c.cc].length === 2, `${c.name}: 国家表缺 ${c.cc}`);
    // 人口可以是 0(法理首都在库里人口为 0,如蒙特塞拉特 Plymouth;「全部首都」照收)
    assert.ok(Math.abs(c.lon) <= 180 && Math.abs(c.lat) <= 90 && Number.isInteger(c.pop) && c.pop >= 0,
      `${c.name}: 坐标 / 人口异常`);
  }
  // 人口门槛:子集里低于 15 万的只能是补进来的首都(数量与 _meta 一致)
  assert.equal(index.cities.filter((c) => c.pop < 150000).length, data._meta.counts.capitalsAdded);
  assert.throws(() => createCityIndex({ cities: [] }), /unexpected cities.json shape/);
  assert.throws(() => createCityIndex({ ...data, _meta: { columns: ["x"] } }), /column order/);
});

test("金标准:期望城市在子集里的条目,网页排序与 iOS 一致(第 1 名 / 前 top 名)", () => {
  const subset = new Set(index.cities.map((c) => `${c.name}|${c.cc}`));
  const misses = [];
  for (const q of golden) {
    const expected = q.expect.filter((e) => subset.has(`${e[0]}|${e[1]}`));
    if (expected.length === 0) continue;
    const results = searchCities(index, q.query, 30);
    const top = results.slice(0, q.top ?? 1).map((c) => `${c.name}|${c.cc}`);
    for (const e of expected) {
      if (!top.includes(e.join("|"))) {
        misses.push(`${JSON.stringify(q.query)}(${q.note}):期望 ${e} 在前 ${q.top ?? 1} 名,实际 ${top.slice(0, 6)}`);
      }
    }
  }
  assert.deepEqual(misses, [], `网页排序与 iOS 金标准漂移:\n${misses.join("\n")}`);
});

test("搜索:空查询 / 上限 / 确定性 / 中国加权", () => {
  assert.deepEqual(searchCities(index, ""), []);
  assert.deepEqual(searchCities(index, "   "), []);
  assert.deepEqual(searchCities(index, "zzzzqqqq"), []);
  assert.equal(searchCities(index, "san", 5).length, 5);
  assert.deepEqual(searchCities(index, "beijing", 8), searchCities(index, "beijing", 8));
  // 同一城市:前缀命中永远排在包含命中之前("木齐" 是包含命中,不会混进 "乌鲁" 的前缀层前面)
  const w = searchCities(index, "乌鲁木齐", 8);
  assert.equal(w[0].name, "Ürümqi");
  // 汉字查询触发中国优先(公式第 3 层):金标准里的单字前缀全部第 1 名命中,这里抽一条
  assert.equal(searchCities(index, "\u5317", 1)[0].name, "Beijing");
});

test("自由文本解析:'城市, 国家' 提示 / 精确命中标记 / 解析不到", () => {
  const bj = resolvePlaceText(index, "Beijing, China");
  assert.equal(bj.city.name, "Beijing");
  assert.equal(bj.city.cc, "CN");
  assert.equal(bj.exact, true);
  assert.equal(resolvePlaceText(index, "Beijing").exact, true);
  // 首页表单的国家提示能把同名城市挑到正确国家(London:英国 / 加拿大)
  assert.equal(resolvePlaceText(index, "London").city.cc, "GB");
  assert.equal(resolvePlaceText(index, "London, Canada").city.cc, "CA");
  assert.equal(resolvePlaceText(index, "London, 加拿大").city.cc, "CA");
  assert.equal(resolvePlaceText(index, "London, CA").city.cc, "CA");
  // 提示对不上任何结果 → 退回第一名,不报错
  assert.equal(resolvePlaceText(index, "London, Atlantis").city.cc, "GB");
  // 三段写法「城市, 一级行政区, 国家」(表单回显 / 带参网址 c= 的形态):同名同国的城市靠一级行政区分开——
  // 只带国家时 Springfield 会落到人口最大的密苏里州那座(时区 America/Chicago),马萨诸塞州那座是 America/New_York
  const mo = resolvePlaceText(index, "Springfield, United States");
  assert.equal(mo.city.admin1, "Missouri");
  assert.equal(mo.city.tz, "America/Chicago");
  assert.equal(mo.exact, false); // 只带国家:同名同国的还有马萨诸塞州那座(时区不同)→ 有歧义,不自动排
  const ma = resolvePlaceText(index, "Springfield, Massachusetts, United States");
  assert.equal(ma.city.admin1, "Massachusetts");
  assert.equal(ma.city.tz, "America/New_York");
  assert.equal(ma.exact, true); // 一级行政区把范围收到一座
  // 一级行政区对不上任何同名城市 → 退到国家对上的第一名,不报错(仍有歧义 → 不 exact)
  assert.deepEqual(pick(resolvePlaceText(index, "Springfield, Atlantis, United States")), { admin1: "Missouri", exact: false });
  // 两段写法只带一级行政区(不带国家):没有国家提示 → 不加约束,退回第一名(查询词照常)
  assert.equal(resolvePlaceText(index, "Springfield, Massachusetts").city.admin1, "Missouri");
  // 只写城市名:同名城市跨时区 → 有歧义(London 英 / 加;Salem 印度 / 美国俄勒冈);带国家收到一座 → exact
  assert.equal(resolvePlaceText(index, "London").exact, false);
  assert.equal(resolvePlaceText(index, "London, Canada").exact, true);
  assert.equal(resolvePlaceText(index, "Salem").exact, false);
  // 同名同时区(库里 Hong Kong Island 也挂 hongkong 别名键)不算歧义:盘面一样
  assert.equal(resolvePlaceText(index, "Hong Kong").exact, true);
  assert.equal(resolvePlaceText(index, "Taipei").exact, true);
  assert.equal(resolvePlaceText(index, "Singapore").exact, true);
  // 国家表:缺表项显式报错(两种语言的回显都经它)
  assert.equal(countryOf(index, ma.city).en, "United States");
  assert.throws(() => countryOf({ countries: {} }, ma.city), /countries table lacks US/);
  // 前缀 / 包含命中不算 exact(排盘器据此不自动排盘,等用户从列表里选)
  assert.equal(resolvePlaceText(index, "Beij").exact, false);
  // 城市名本身含逗号(库里 "Mianzhu, Deyang, Sichuan"):回显 "Mianzhu, Deyang, Sichuan, Sichuan, China"
  // 要从末尾拆(倒数两段 = 一级行政区 + 国家,其余拼回城市名),按开头取「第一段 = 城市」会把它劈坏
  assert.deepEqual(splitPlaceText("Mianzhu, Deyang, Sichuan, Sichuan, China"),
    { query: "Mianzhu, Deyang, Sichuan", country: "china", admin1: "sichuan" });
  assert.deepEqual(splitPlaceText("  Beijing, Beijing, China "), { query: "Beijing", country: "china", admin1: "beijing" });
  assert.deepEqual(splitPlaceText("London, Canada"), { query: "London", country: "canada", admin1: "" });
  assert.deepEqual(splitPlaceText("Taipei"), { query: "Taipei", country: "", admin1: "" });
  assert.equal(splitPlaceText("  , , "), null);
  assert.equal(splitPlaceText(42), null);
  const mz = resolvePlaceText(index, "Mianzhu, Deyang, Sichuan, Sichuan, China");
  assert.equal(mz.city.name, "Mianzhu, Deyang, Sichuan");
  assert.equal(mz.exact, true); // 带参网址回填能直接排
  // 繁体国家名提示:回显「Springfield, Massachusetts, 美國」里的国家段是繁体(cities.json 国家表只有英文 / 简体),
  // 解析时要把页面数据岛的繁体名也算进去——否则国家提示失效,只剩一级行政区兜底
  const hant = JSON.parse(readFileSync(join(siteRoot, "src", "data", "site-countries.json"), "utf8"))["zh-hant"];
  assert.equal(resolvePlaceText(index, "Springfield, Massachusetts, 美國", hant).city.tz, "America/New_York");
  // 没有一级行政区可兜底时(合成索引:两国同名的城市,人口大的那个不是要找的国家),只有认繁体国名才挑得对
  const two = {
    cities: [
      { id: 1, name: "Xtown", nameZh: null, cc: "US", admin1: null, lat: 0, lon: 0, tz: "America/New_York", pop: 100, keys: ["xtown"] },
      { id: 2, name: "Xtown", nameZh: null, cc: "GB", admin1: null, lat: 0, lon: 0, tz: "Europe/London", pop: 200, keys: ["xtown"] },
    ],
    tz: ["America/New_York", "Europe/London"],
    countries: { US: ["United States", "美国"], GB: ["United Kingdom", "英国"] },
  };
  assert.equal(resolvePlaceText(two, "Xtown, 美國").city.cc, "GB"); // 不传繁体表:提示对不上 → 退回人口第一名
  assert.equal(resolvePlaceText(two, "Xtown, 美國", hant).city.cc, "US"); // 传了 → 认「美國」
  assert.equal(resolvePlaceText(two, "Xtown, 美國", hant).exact, true);
  assert.equal(resolvePlaceText(two, "Xtown, United States").city.cc, "US"); // 英文提示照旧
  assert.equal(resolvePlaceText(index, "   "), null);
  assert.equal(resolvePlaceText(index, "zzzzqqqq"), null);
  assert.equal(resolvePlaceText(index, 42), null);
});

test("展示文案:en / zh-hant 两种语言的地区串、回显与偏移标签", () => {
  const hant = JSON.parse(readFileSync(join(siteRoot, "src", "data", "site-countries.json"), "utf8"))["zh-hant"];
  // 子集里每个国家码都要有繁体名(页面数据岛直接取这张表,缺一个 = 繁中页城市列表构建期炸)
  for (const cc of Object.keys(index.countries)) {
    assert.equal(typeof hant[cc], "string", `site-countries.json 缺 ${cc} 的繁体名`);
  }
  const springfield = index.cities.find((c) => c.name === "Springfield" && c.admin1 === "Missouri");
  const bj = index.cities.find((c) => c.name === "Beijing");
  const hk = index.cities.find((c) => c.name === "Hong Kong");
  assert.ok(springfield && bj && hk, "子集里应有 Springfield(Missouri)/ Beijing / Hong Kong(夹具自检)");
  const jan = new Date("2026-01-15T00:00:00Z");
  const en = placeLabels(index, springfield, "en", {}, jan);
  assert.equal(en.name, "Springfield");
  assert.equal(en.region, "Missouri, United States");
  assert.equal(en.value, "Springfield, Missouri, United States");
  assert.equal(en.hint, "UTC−6 · 93.30°W");
  // zh-hant:英文城市名 + 英文一级行政区 + 繁体国家名(没有简体城市名)
  const tw = placeLabels(index, bj, "zh-hant", hant, jan);
  assert.equal(tw.name, "Beijing");
  assert.equal(tw.region, "Beijing, 中國");
  assert.equal(tw.value, "Beijing, Beijing, 中國");
  assert.equal(tw.hint, "UTC+8 · 116.40°E");
  // UTC+0:ICU shortOffset 对零偏移输出 "GMT"(无符号无数字),同样给出偏移标签,不是只有经度
  const london = index.cities.find((c) => c.name === "London" && c.cc === "GB");
  assert.ok(london, "子集里应有 London(夹具自检)");
  assert.equal(utcOffsetLabel("Europe/London", jan), "UTC+0");
  assert.equal(placeLabels(index, london, "en", {}, jan).hint, "UTC+0 · 0.13°W");
  assert.equal(utcOffsetLabel("Asia/Kolkata", jan), "UTC+5:30");
  assert.equal(utcOffsetLabel("America/St_Johns", jan), "UTC−3:30");
  assert.equal(utcOffsetLabel("Mars/Olympus", jan), null); // 非法时区名 → null(RangeError),别的异常照常上抛
  // 没有一级行政区的城市(城市国家 / .00 伪码)只给国家名
  const hkTw = placeLabels(index, hk, "zh-hant", hant, jan);
  assert.equal(hkTw.region, "中國香港");
  assert.equal(hkTw.value, "Hong Kong, 中國香港");
  // 繁体国家名缺失(页面数据岛没覆盖)显式报错,不回落英文
  assert.throws(() => placeLabels(index, bj, "zh-hant", {}), /no zh-Hant country name for CN/);
  assert.throws(() => placeLabels(index, bj, "ja", {}), /language not registered/);
});

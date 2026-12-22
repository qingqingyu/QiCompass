// TASK-45.3:排盘器结果区纯函数(site/src/lib/calculator-view.mjs / calculator-strings.mjs /
// calculator-data.mjs)的回归。响应夹具 = fixtures/public-chart/*.json(本地后端 POST /api/public/chart
// 的真实响应:1992 金样本 / 时辰未知 / 从格 / 立春日时辰未知 / 夏令时跳过段 / 春节立春口径不一致)。
// 这里锁的是「渲染只读响应、不在浏览器推断」:各态的显示、内链与灰显、查表缺键显式报错、转义。
// 运行:node --test site/tests/calculator-view.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  assertChartResponse, birthQueryString, buildChartRequest, buildDayMasterRequest, clockOf, currentLuckIndex,
  dateLabel, offsetLabel, parseBirthParams, renderChart, renderDayMasterResult, renderError,
} from "../src/lib/calculator-view.mjs";
import { CALC_STRINGS, fill, pickStrings, stringsFor } from "../src/lib/calculator-strings.mjs";
import {
  DATA_ISLAND_TYPE, SURFACE_ISLAND_TYPE, buildCalculatorData, buildDayMasterData, buildSurfaceIsland, serializeCalculatorData,
} from "../src/lib/calculator-data.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const siteRoot = join(here, "..");
const fixture = (name) => JSON.parse(readFileSync(join(here, "fixtures", "public-chart", `${name}.json`), "utf8"));
const sources = {
  terms: JSON.parse(readFileSync(join(siteRoot, "src", "data", "terms.json"), "utf8")),
  zodiac: JSON.parse(readFileSync(join(siteRoot, "src", "data", "zodiac.json"), "utf8")),
  termDefs: JSON.parse(readFileSync(join(siteRoot, "src", "data", "term-defs.json"), "utf8")),
  siteCountries: JSON.parse(readFileSync(join(siteRoot, "src", "data", "site-countries.json"), "utf8")),
};
const DATA = { en: buildCalculatorData("en", sources), "zh-hant": buildCalculatorData("zh-hant", sources) };
const beijing = {
  id: 1816670, name: "Beijing", latitude: 39.9075, longitude: 116.3972, timezone: "Asia/Shanghai",
  countryEn: "China", admin1En: "Beijing", label: "Beijing, Beijing, China",
};
const ctxFor = (lang, extra = {}) => ({
  lang, glossary: DATA[lang].glossary, links: DATA[lang].links, strings: CALC_STRINGS[lang],
  now: new Date("2026-06-01T00:00:00Z"),
  form: { date: "1992-04-18", time: "09:30", hourKnown: true }, placeLabel: beijing.label, ...extra,
});
const F = CALC_STRINGS.en.form;

test("请求体:表单状态 → PublicChartRequest(裸钟面 + IANA 时区 + 经纬度,不带 utc_offset_seconds)", () => {
  const r = buildChartRequest({ date: "1992-04-18", time: "09:30", hourKnown: true, lateNight: undefined, gender: "male", place: beijing }, F);
  assert.equal(r.ok, true);
  assert.deepEqual(r.body, {
    birth_datetime: "1992-04-18T09:30:00", timezone: "Asia/Shanghai", gender: "male", longitude: 116.3972,
    latitude: 39.9075, place_name: "Beijing", geoname_id: 1816670, hour_known: true,
  });
  assert.ok(!("utc_offset_seconds" in r.body));
  // 时辰未知:钟面用 12:00 占位(服务端只取日期),late_night 三态原样传
  const u = buildChartRequest({ date: "1990-03-15", time: "", hourKnown: false, lateNight: null, gender: "female", place: beijing }, F);
  assert.equal(u.body.birth_datetime, "1990-03-15T12:00:00");
  assert.equal(u.body.hour_known, false);
  assert.equal(u.body.late_night, null);
  // 校验:日期 / 时间 / 半夜问题 / 出生地 / 性别 各自点名字段
  assert.deepEqual(buildChartRequest({ date: "1992-02-30", time: "09:30", hourKnown: true, gender: "male", place: beijing }, F),
    { ok: false, field: "date", message: F.dateRequired });
  assert.deepEqual(buildChartRequest({ date: "1992-04-18", time: "25:00", hourKnown: true, gender: "male", place: beijing }, F),
    { ok: false, field: "time", message: F.timeRequired });
  assert.equal(buildChartRequest({ date: "1992-04-18", time: "", hourKnown: false, lateNight: undefined, gender: "male", place: beijing }, F).field, "lateNight");
  assert.equal(buildChartRequest({ date: "1992-04-18", time: "09:30", hourKnown: true, gender: "male", place: null }, F).field, "place");
  assert.equal(buildChartRequest({ date: "1992-04-18", time: "09:30", hourKnown: true, gender: null, place: beijing }, F).field, "gender");
  // 日主查询:恒 hour_known=false
  const dm = buildDayMasterRequest({ date: "1992-04-18", lateNight: false, gender: "female", place: beijing }, F);
  assert.equal(dm.body.hour_known, false);
  assert.equal(dm.body.late_night, false);
});

test("网址参数:解析 ↔ 序列化往返;nt / ln / g 三种缩写;没有 d → null", () => {
  assert.equal(parseBirthParams(""), null);
  assert.equal(parseBirthParams("?utm=x"), null);
  const state = { date: "1992-04-18", time: "09:30", hourKnown: true, lateNight: undefined, gender: "female" };
  const qs = birthQueryString(state, beijing);
  // 出生地带一级行政区(「城市, 一级行政区, 国家」):同名同国的城市靠它分开(见 city-search.test.mjs)
  assert.deepEqual(parseBirthParams(`?${qs}`), { ...state, lateNight: undefined, placeText: "Beijing, Beijing, China" });
  const noAdmin1 = new URLSearchParams(birthQueryString(state, { ...beijing, admin1En: null }));
  assert.equal(noAdmin1.get("c"), "Beijing, China"); // 城市国家 / .00 伪码:没有一级行政区就两段
  const unknown = { date: "1990-03-15", time: "", hourKnown: false, lateNight: true, gender: "male" };
  const qs2 = birthQueryString(unknown, beijing);
  assert.ok(qs2.includes("nt=1") && qs2.includes("ln=yes") && qs2.includes("g=m") && !/(^|&)t=/.test(qs2), qs2);
  assert.equal(parseBirthParams("?d=1990-03-15&nt=1&ln=unsure").lateNight, null);
  assert.equal(parseBirthParams("?d=1990-03-15&nt=1").lateNight, undefined);
  // 首页原生表单的形态:?d=&t=&c=Beijing,+China(空格是 +)
  const home = parseBirthParams("?d=1992-04-18&t=09%3A30&c=Beijing%2C+China&nt=on");
  assert.deepEqual(home, { date: "1992-04-18", time: "09:30", hourKnown: false, lateNight: undefined, placeText: "Beijing, China", gender: null });
  // 残缺 / 非法参数不抛,交表单校验
  assert.equal(parseBirthParams("?d=1992-13-99&t=99").date, "");
  assert.equal(parseBirthParams("?d=1992-13-99&t=99").time, "");
});

test("文案小件:偏移量标签 / 钟面切片 / 当前大运下标 / 日期回显", () => {
  const t = CALC_STRINGS.en.result;
  assert.equal(offsetLabel(-13.63, t), "−14 min");
  assert.equal(offsetLabel(5.4, t), "+5 min");
  assert.equal(offsetLabel(0, t), "±0 min");
  assert.equal(offsetLabel(-0.4, t), "±0 min"); // 取整后是 0 → ±0,不是「−0」
  assert.equal(offsetLabel(0.49, t), "±0 min");
  assert.equal(offsetLabel(-13.63, CALC_STRINGS["zh-hant"].result), "−14 分鐘");
  assert.equal(clockOf("1992-04-18T09:16:22+08:00"), "09:16");
  assert.equal(clockOf(null), "");
  assert.equal(clockOf("short"), "");
  const luck = [{ start_year: 1998, end_year: 2007 }, { start_year: 2008, end_year: 2017 }, { start_year: 2018, end_year: 2027 }];
  assert.equal(currentLuckIndex(luck, new Date("2026-06-01T00:00:00Z")), 2);
  assert.equal(currentLuckIndex(luck, new Date("2030-01-01T00:00:00Z")), -1);
  assert.equal(dateLabel("1992-04-18", "en"), "18 Apr 1992");
  assert.equal(dateLabel("1992-04-18", "zh-hant"), "1992 年 4 月 18 日");
  assert.equal(fill("{a} and {b}", { a: 1, b: "x" }), "1 and x");
  assert.throws(() => fill("{a} {missing}", { a: 1 }), /missing param/);
  assert.throws(() => pickStrings(CALC_STRINGS.en, "nope"), /missing copy key/);
  assert.throws(() => pickStrings(undefined, "form"), /copy table missing/); // 数据岛没带 strings
  assert.throws(() => stringsFor("ja"), /language not registered/);
  assert.equal(stringsFor("zh-hant").finder.submit, "查我的日主");
});

test("响应形状:缺关键字段显式报错", () => {
  assert.throws(() => assertChartResponse(null), /not an object/);
  assert.throws(() => assertChartResponse({ pillars: {} }), /element_balance missing/);
  assert.throws(() => assertChartResponse({ pillars: {}, element_balance: {}, luck_pillars: "x" }), /luck_pillars missing/);
  for (const name of ["golden-1992-beijing", "hour-unknown-beijing", "lichun-day-hour-unknown"]) {
    assert.doesNotThrow(() => assertChartResponse(fixture(name)));
  }
});

test("金样本 1992-04-18 09:30 北京 男:四柱 / 大运 / 内链 / 灰显 / 真太阳时注记(en)", () => {
  const html = renderChart(fixture("golden-1992-beijing"), ctxFor("en"));
  const stems = [...html.matchAll(/class="gz reveal-col c\d[^"]*" data-col="(year|month|day|hour)">.*?<span class="gz-ch[^"]*">(.)<\/span>/gs)]
    .map((m) => `${m[1]}:${m[2]}`);
  assert.deepEqual(stems.filter((s) => !s.includes("unset")), ["year:壬", "month:甲", "day:甲", "hour:己", "year:申", "month:辰", "day:子", "hour:巳"]);
  assert.match(html, /Day Master: Jia Wood/);
  assert.match(html, /<a[^>]*class="chip" href="\/en\/day-master\/jia-wood"/);
  assert.match(html, /href="\/en\/ten-gods\/indirect-resource"[^>]*data-zh="偏印" data-title="Indirect Resource" data-def="/);
  // 生肖分区 2026-12-22 上线(TASK-46.6)→ 生肖 chip 是链到生肖页的链接;神煞分区仍未上线 → 灰显 span
  assert.match(html, /<a[^>]*class="chip" href="\/en\/zodiac\/monkey"[^>]*>[^<]*Year of the Monkey/);
  assert.doesNotMatch(html, /not-launched">Year of the Monkey/);
  assert.match(html, /<span class="chip star-chip not-launched"><span class="zh">文昌<\/span> Academic Star<span class="pos"> · Hour<\/span><\/span>/);
  // 真太阳时:09:16(−14 min),钟表时柱与真太阳时柱同支 → still 巳时
  assert.match(html, /True Solar Time ≈ 09:16 \(−14 min\) · <span class="zh">still 巳时<\/span>/);
  // 大运:首步乙巳 7 岁;访客 2026 年落在第三步(2018–2027)→ 朱点
  assert.match(html, /Ten-year cycles · start age 7/);
  assert.match(html, /<div class="luck-item cur" aria-current="true"><span class="age">27<\/span>.*?2018 · now<\/span>/);
  assert.equal((html.match(/luck-item cur/g) || []).length, 1);
  // 旺衰弱,喜木水、忌火土金(喜忌 chips 灰显到五行页,五行字着色)
  assert.match(html, /<b>Weak<\/b>/);
  assert.match(html, /<span class="zh el-wood">木<\/span> <span>Wood<\/span>/);
  // 元信息回显
  assert.match(html, /<span class="when">18 Apr 1992 · 09:30 · Beijing, Beijing, China<\/span>/);
  // 藏干行:en 页同时带英文与简体两个 span(窄屏由 CSS 切换)
  assert.match(html, /<span class="hide-row"><a class="zh el-water"[^>]*>癸<\/a> <a class="god-link term"[^>]*><span class="n-en">Direct Resource<\/span><span class="n-zh">正印<\/span><\/a><\/span>/);
  // 不含任何历法推断:页面上没有「方向 forward / backward」之类需要天干顺序才能算的字样
  assert.doesNotMatch(html, /forward|backward/i);
});

test("金样本 zh-hant:日主 chip / 真太阳时注记 / 术语繁体 / 不叠简体", () => {
  const html = renderChart(fixture("golden-1992-beijing"), ctxFor("zh-hant", { placeLabel: "Beijing, Beijing, 中國" }));
  assert.match(html, /日主:甲木/);
  assert.match(html, /真太陽時 ≈ 09:16\(−14 分鐘\) · <span class="zh">仍是巳時<\/span>/);
  assert.match(html, /日柱天干為甲|甲 · 陽木/);
  assert.match(html, /<span class="zh el-earth">土<\/span>(?! <span>)/); // 五行 chips 只有一个汉字
  assert.match(html, /<span class="chip star-chip not-launched">太極貴人<span class="pos"> · 日柱<\/span>/);
  assert.match(html, /納音/);
  assert.match(html, /<div class="god" data-col="year">劍鋒金<\/div>/);
  assert.match(html, /十二長生/);
  assert.match(html, /<span class="caption">旺衰<\/span><b>弱<\/b>/);
  // 繁中页不出现简体术语(神煞键是简体,只做查表)
  assert.doesNotMatch(html, /太极贵人|剑锋金|七杀|华盖|驿马/); // 偏印 / 天德 等简繁同形,不在此列
  // 十神链接的释义卡属性:zh-hant 页 data-zh 是繁体名、无 data-title
  assert.match(html, /href="\/zh-hant\/ten-gods\/indirect-resource" data-zh="偏印"/);
});

test("时辰未知:时柱整列虚线圆位(6 格)+ 标签只说一次;喜忌未判定,不猜", () => {
  const res = fixture("hour-unknown-beijing");
  const html = renderChart(res, ctxFor("en", { form: { date: "1990-03-15", time: "", hourKnown: false } }));
  assert.equal((html.match(/unset-cell/g) || []).length, 6);
  // 不确定格保留所在行的类:天干 / 地支行是 gz(CSS 给大一号的虚线圆位),其余四行是 god
  assert.deepEqual([...html.matchAll(/class="(god|gz) unset-cell" data-col="hour"/g)].map((m) => m[1]), ["god", "gz", "gz", "god", "god"]);
  assert.equal((html.match(/class="[^"]*\bunset-cell\b[^"]*" data-col="(?!hour)/g) || []).length, 0); // 只有时柱一列不确定
  assert.equal((html.match(/Hour unknown<\/span>/g) || []).length, 1);
  assert.match(html, /<span class="when">15 Mar 1990 · hour unknown · Beijing, Beijing, China<\/span><\/div>/);
  assert.match(html, /<b>Not judged — hour unknown<\/b>/);
  assert.match(html, /Preferences need all eight characters; the hour is unknown\./);
  assert.match(html, /Hour-based stars are missing — the hour is unknown\./);
  assert.doesNotMatch(html, /True Solar Time/);
});

test("立春日 + 时辰未知:年 / 月柱不确定(接口 null),页面上说明并保留日柱", () => {
  const html = renderChart(fixture("lichun-day-hour-unknown"), ctxFor("en", { form: { date: "1990-02-04", time: "", hourKnown: false } }));
  assert.equal((html.match(/unset-cell/g) || []).length, 6 * 3); // 年 / 月 / 时三列不确定
  assert.match(html, /Born on a solar-term boundary with the hour unknown: the Year \/ Month can't be settled\. Cast again with a time\./);
  assert.match(html, /Luck pillars need the month pillar, which can't be settled without the hour\./);
  // 年柱不确定 → 没有生肖 chip;按可用柱查到的神煞照常列出(此处 将星 · Day)
  assert.doesNotMatch(html, /Year of the/);
});

test("从格:旺衰 Special pattern,喜忌 left open;zh-hant 從格 · 留空不猜", () => {
  const res = fixture("special-pattern-beijing");
  const en = renderChart(res, ctxFor("en", { form: { date: "1961-11-07", time: "10:00", hourKnown: true } }));
  assert.match(en, /<b>Special pattern<\/b>/);
  assert.equal((en.match(/<b class="els">left open<\/b>/g) || []).length, 2);
  assert.match(en, /Special pattern — the rule engine doesn't guess preferences here\./);
  const hant = renderChart(res, ctxFor("zh-hant"));
  assert.match(hant, /從格 · 專旺\(特殊格局\)/);
  assert.equal((hant.match(/留空不猜/g) || []).length, 2); // 喜 / 忌两格
});

test("夏令时跳过段 / 春节立春口径不一致:只读响应里的显式标记", () => {
  const dst = renderChart(fixture("dst-gap-detroit"), ctxFor("en", { placeLabel: "Detroit, Michigan, United States" }));
  assert.match(dst, /This clock time didn't exist on that date \(daylight-saving change\)/);
  assert.match(dst, /Daylight-saving time changed that day/);
  const lny = renderChart(fixture("lunar-new-year-mismatch"), ctxFor("en"));
  assert.match(lny, /By the lunar-new-year reckoning this is 乙丑 \(Ox\); BaZi switches the year at Lichun instead\./);
  const lnyHant = renderChart(fixture("lunar-new-year-mismatch"), ctxFor("zh-hant"));
  assert.match(lnyHant, /按春節換年是乙丑\(牛\)年;八字以立春換年。/);
});

test("查表缺键 / 未知枚举:抛错点名(不静默漏项)", () => {
  const res = fixture("golden-1992-beijing");
  const badStar = { ...res, shensha: [{ name: "不存在的神煞", position: "年柱" }] };
  assert.throws(() => renderChart(badStar, ctxFor("en")), /glossary\.shensha lacks "不存在的神煞"/);
  const badStrength = { ...res, day_master_strength: "very_strong" };
  assert.throws(() => renderChart(badStrength, ctxFor("en")), /day_master_strength value not registered: very_strong/);
  const badDst = { ...res, dst_flags: ["dst_wat"] };
  assert.throws(() => renderChart(badDst, ctxFor("en")), /dst_flags value not registered: dst_wat/);
  const badGz = { ...res, luck_pillars: [{ gan_zhi: "X", start_year: 1, end_year: 2, start_age: 1, end_age: 2 }] };
  assert.throws(() => renderChart(badGz, ctxFor("en")), /malformed luck pillar gan_zhi/);
  // 大运的起止年 / 起运年龄直接进 HTML 与比较:不是有限数字就报错,不让 NaN 或任意字符串落到页面上
  assert.throws(() => renderChart({ ...res, luck_pillars: [{ gan_zhi: "乙巳", start_year: "soon", end_year: 2007, start_age: 7 }] }, ctxFor("en")),
    /malformed luck pillar numbers/);
  assert.throws(() => renderChart({ ...res, luck_pillars: [{ gan_zhi: "乙巳", start_year: 1998, end_year: 2007 }] }, ctxFor("en")),
    /malformed luck pillar numbers/);
  assert.throws(() => renderChart({ ...res, luck_pillars: [{ gan_zhi: "乙巳", start_year: NaN, end_year: 2007, start_age: 7 }] }, ctxFor("en")),
    /malformed luck pillar numbers/);
  // 农历新年口径对照块:形状不对按预期外内容报错,不把 undefined 拼进句子
  assert.throws(() => renderChart({ ...res, lunar_new_year_year: { gan_zhi: "乙丑" } }, ctxFor("en")), /malformed lunar_new_year_year/);
  const badBalance = { ...res, element_balance: { wood: 1 } };
  assert.throws(() => renderChart(badBalance, ctxFor("en")), /element_balance lacks fire/);
  assert.throws(() => renderChart(res, { lang: "en", glossary: DATA.en.glossary, links: {} }), /copy table missing/); // 数据岛没带 strings
});

test("转义:城市名 / 术语值里的 HTML 不进 DOM", () => {
  const res = fixture("golden-1992-beijing");
  const html = renderChart(res, ctxFor("en", { placeLabel: '<img src=x onerror="alert(1)">, China' }));
  assert.doesNotMatch(html, /<img src=x/);
  assert.match(html, /&lt;img src=x onerror=&quot;alert\(1\)&quot;&gt;, China/);
  const evil = { ...ctxFor("en"), glossary: JSON.parse(JSON.stringify(DATA.en.glossary)) };
  evil.glossary.nayin["剑锋金"] = { name: '<script>alert(1)</script>' };
  const html2 = renderChart(res, evil);
  assert.doesNotMatch(html2, /<script>alert/);
});

test("错误态:五种失败的文案与重试按钮;未登记的类型抛错", () => {
  const errCtx = (lang) => ({ lang, strings: CALC_STRINGS[lang] });
  for (const [kind, expect] of [["rateLimited", /try again in 30 s/], ["serverError", /Nothing was stored/],
    ["networkError", /Can't reach the chart service/], ["timeout", /took too long/], ["badResponse", /unexpected answer/]]) {
    const html = renderError(kind, errCtx("en"), { s: 30 });
    assert.match(html, new RegExp(`class="calc-error" role="alert" data-error="${kind}"`));
    assert.match(html, expect);
    assert.match(html, /<button type="button" class="btn btn-ghost retry">Try again<\/button>/);
  }
  // 422:后端校验原文(pydantic 英文 + 中文校验句)不进页面——只说人话,技术细节在控制台
  const bad = renderError("badRequest", errCtx("en"), { msg: "body.timezone: Value error, 必须是 IANA" });
  assert.match(bad, /isn't valid\. Check the date, time and city, then try again\./);
  assert.doesNotMatch(bad, /body\.timezone|IANA/);
  assert.match(renderError("badRequest", errCtx("zh-hant")), /出生資料有誤,請檢查日期、時間與城市後再試。/);
  assert.match(renderError("rateLimited", errCtx("zh-hant"), { s: 12 }), /請 12 秒後再試。/);
  assert.throws(() => renderError("nope", errCtx("en")), /unregistered error kind/);
  assert.throws(() => renderError("timeout", { lang: "en" }), /copy table missing/);
});

test("数据岛:glossary 覆盖接口会返回的全部键;不可达目标灰显;序列化转义键与 <", () => {
  // 四份夹具里出现过的全部术语键都在表里(接口值域 ⊆ 术语表)
  const names = ["golden-1992-beijing", "hour-unknown-beijing", "special-pattern-beijing", "lichun-day-hour-unknown", "dst-gap-detroit", "lunar-new-year-mismatch"];
  const groups = { stems: "gan", nayin: "nayin", stages: "dishi" };
  for (const lang of ["en", "zh-hant"]) {
    const g = DATA[lang].glossary;
    for (const name of names) {
      for (const p of Object.values(fixture(name).pillars)) {
        if (!p) continue;
        for (const [group, field] of Object.entries(groups)) assert.ok(Object.hasOwn(g[group], p[field]), `${lang} ${group} ${p[field]}`);
        assert.ok(Object.hasOwn(g.tenGods, p.shishen_gan));
        for (const god of p.shishen_zhi) assert.ok(Object.hasOwn(g.tenGods, god));
        assert.ok(Object.hasOwn(g.branches, p.zhi));
      }
      for (const s of fixture(name).shensha) assert.ok(Object.hasOwn(g.shensha, s.name));
    }
    assert.equal(g.tenGods["日主"].path, null);
    assert.equal(Object.keys(g.elements).sort().join(), "earth,fire,metal,water,wood");
    assert.equal(g.elementsByZh["木"].key, "wood");
    assert.equal(g.stems["甲"].polarity, "yang");
    assert.equal(g.stems["乙"].polarity, "yin");
    assert.equal(g.branches["申"].path, "/zodiac/monkey");
    assert.equal(g.branches["申"].element, "metal");
  }
  // en 路径不读数据岛的国家名(走 cities.json 的 countries 表):空表,省掉每个 en 页 ~6 KB 的死数据;
  // zh-hant 的繁体名只有这里有
  assert.deepEqual(DATA.en.countryNames, {});
  assert.equal(DATA["zh-hant"].countryNames.CN, "中國");
  assert.equal(DM["zh-hant"].countryNames.CN, "中國");
  assert.equal(DATA.en.links["/day-master/jia-wood"], true);
  assert.equal(DATA.en.links["/ten-gods/companion"], true);
  assert.equal(DATA.en.links["/zodiac/monkey"], true); // 生肖分区 2026-12-22 上线(TASK-46.6),可达
  assert.equal(DATA.en.links["/stars/nobleman"], false);
  assert.equal(DATA["zh-hant"].links["/five-elements/wood"], false);
  // 文案随数据岛下发(字体链的页面取字只看 HTML ∪ 页面直接引用的脚本;这些文案由系统无衬线渲染,
  // 查表岛是 vendor 类型不进繁体第 0 片——放 HTML 里只为缺字检查规则 3 的全页比对看得到)
  assert.equal(DATA.en.strings, CALC_STRINGS.en);
  assert.equal(DATA["zh-hant"].strings.errors.networkError, CALC_STRINGS["zh-hant"].errors.networkError);
  // 序列化:不显示的键转义成 \uXXXX(JSON.parse 后仍是原字),< 转义,round-trip 相等,确定性
  const text = serializeCalculatorData(DATA.en);
  assert.ok(!text.includes('"年柱"') && JSON.parse(text).strings.result.positions["时柱"] === "Hour"); // strings 的键递归转义
  assert.ok(text.includes("Season adjustment")); // 值照常字面
  const parsed = JSON.parse(text);
  assert.equal(parsed.glossary.nayin["剑锋金"].name, "Sword Metal");
  assert.ok(!text.includes("剑锋金") && text.includes("\\u5251\\u950b\\u91d1"));
  assert.ok(text.includes('"七杀"')); // en 页十神键显示在释义卡头 → 保留字面
  assert.ok(text.includes('"太极贵人"')); // en 页神煞键显示在 chip 的 .zh 里 → 保留字面
  const hant = serializeCalculatorData(DATA["zh-hant"]);
  assert.ok(!hant.includes('"七杀"') && JSON.parse(hant).glossary.tenGods["七杀"].name === "七殺");
  assert.ok(!hant.includes('"太极贵人"') && JSON.parse(hant).glossary.shensha["太极贵人"].name === "太極貴人"); // 繁中页神煞键不显示 → 转义(简体字不进字体)
  assert.ok(!hant.includes('"时柱"') && hant.includes("請檢查網路連線後再試")); // 键转义、错误文案字面
  assert.deepEqual(JSON.parse(hant).strings, CALC_STRINGS["zh-hant"]);
  assert.equal(serializeCalculatorData(DATA.en), text);
  const withLt = serializeCalculatorData({ ...DATA.en, escapeKeyGroups: [], countryNames: { X: "<b>" } });
  assert.ok(!withLt.includes("<b>") && JSON.parse(withLt).countryNames.X === "<b>");
  assert.ok(!/undefined/.test(text));
});

// ---------- 日主查询(TASK-45.4)----------
const dmEntries = {
  en: Object.entries(JSON.parse(readFileSync(join(siteRoot, "src", "data", "terms.json"), "utf8")).groups.heavenlyStems)
    .map(([stem, s]) => ({ data: { slug: s.path.split("/").pop(), inShort: `Your day pillar's stem is ${stem}: test sentence.` } })),
};
dmEntries["zh-hant"] = dmEntries.en.map((e) => ({ data: { slug: e.data.slug, inShort: `日柱天干為測試:${e.data.slug}` } }));
const DM = {
  en: { ...buildDayMasterData("en", sources, dmEntries.en), apiBaseUrl: "https://api.example" }, // 端点基址由调用方展开(与 .astro 同一写法)
  "zh-hant": buildDayMasterData("zh-hant", sources, dmEntries["zh-hant"]),
};
const dmCtx = (lang, extra = {}) => ({
  lang, glossary: DM[lang].glossary, dayMasters: DM[lang].dayMasters, links: DM[lang].links, strings: CALC_STRINGS[lang], ...extra,
});

test("日主查询数据岛:精简(只带天干 / 五行表)、日主表齐全、可达集只留日主页与排盘器", () => {
  const d = DM.en;
  assert.deepEqual(Object.keys(d.glossary).sort(), ["elements", "elementsByZh", "stems"]);
  assert.equal(Object.keys(d.dayMasters).length, 10);
  assert.deepEqual(Object.keys(d.strings).sort(), ["errors", "finder", "form"]); // 只带小工具用到的三组
  assert.equal(d.dayMasters["甲"].name, "Jia Wood");
  assert.equal(d.dayMasters["甲"].path, "/day-master/jia-wood");
  assert.equal(d.dayMasters["甲"].reachable, true);
  assert.equal(d.apiBaseUrl, "https://api.example");
  assert.deepEqual(Object.keys(d.links).filter((k) => !k.startsWith("/day-master/")), ["/bazi-calculator"]);
  assert.equal(DM["zh-hant"].dayMasters["癸"].name, "癸水");
  assert.throws(() => buildDayMasterData("en", sources, dmEntries.en.slice(1)), /lacks an entry for 甲/);
  const text = serializeCalculatorData(DM.en);
  assert.ok(!text.includes("剑锋金") && JSON.parse(text).dayMasters["甲"].name === "Jia Wood");
  assert.deepEqual(JSON.parse(text).glossary, DM.en.glossary);
  assert.deepEqual(JSON.parse(text).strings, DM.en.strings);
});

test("日主查询结果:1992-04-18 → 甲 / Jia Wood + 日主页链接 + In short + 带参的完整排盘链接", () => {
  const html = renderDayMasterResult(fixture("golden-1992-beijing"), dmCtx("en", {
    dateLabel: dateLabel("1992-04-18", "en"), placeLabel: "Beijing, Beijing, China",
  }), "d=1992-04-18&nt=1&ln=no&c=Beijing%2C+China");
  assert.match(html, /<span class="glyph el-wood" aria-hidden="true">甲<\/span>/);
  assert.match(html, /<p class="kicker">Your Day Master<\/p><p class="nm">Jia Wood<\/p>/);
  assert.match(html, /Day pillar <span class="zh">甲子<\/span> · 18 Apr 1992 · Beijing, Beijing, China/);
  assert.match(html, /<p class="ins">Your day pillar's stem is 甲: test sentence\.<\/p>/);
  assert.match(html, /<a class="link-arrow" href="\/en\/day-master\/jia-wood">What Jia Wood means<\/a>/);
  assert.match(html, /<a class="caption full-link" href="\/en\/bazi-calculator\?d=1992-04-18&amp;nt=1&amp;ln=no&amp;c=Beijing%2C\+China">See the full chart<\/a>/);
  const hant = renderDayMasterResult(fixture("golden-1992-beijing"), dmCtx("zh-hant", {
    dateLabel: dateLabel("1992-04-18", "zh-hant"), placeLabel: "Beijing, 中國",
  }));
  assert.match(hant, /<p class="nm">甲木<\/p>/);
  assert.match(hant, /日柱天干為測試:jia-wood/);
  assert.match(hant, /甲木是什麼意思/);
  assert.match(hant, /看完整命盤/);
  // 时辰未知但日柱确定(立春日案例的日柱 庚子)→ 照常给日主
  const geng = renderDayMasterResult(fixture("lichun-day-hour-unknown"), dmCtx("en", {
    dateLabel: "4 Feb 1990", placeLabel: "Beijing, China",
  }));
  assert.match(geng, /<p class="nm">Geng Metal<\/p>/);
});

test("日主查询结果:日柱不确定(半夜答「不确定」)→ 诚实留白 + 指向完整排盘器,不给日主;坏响应 / 缺表抛错", () => {
  const html = renderDayMasterResult(fixture("day-unsettled-midnight-unsure"), dmCtx("en", {
    dateLabel: "15 Mar 1990", placeLabel: "Beijing, China",
  }), "d=1990-03-15&nt=1&ln=unsure&c=Beijing%2C+China");
  assert.match(html, /class="dm-result unsettled"/);
  assert.match(html, /The day pillar can't be settled/);
  assert.match(html, /href="\/en\/bazi-calculator\?d=1990-03-15&amp;nt=1&amp;ln=unsure&amp;c=Beijing%2C\+China"/);
  assert.doesNotMatch(html, /day-master\//);
  assert.throws(() => renderDayMasterResult({ pillars: {} }, { lang: "en" }), /unexpected chart response shape/);
  assert.throws(() => renderDayMasterResult(fixture("golden-1992-beijing"), {
    lang: "en", glossary: DM.en.glossary, dayMasters: {}, links: {}, dateLabel: "x", placeLabel: "y",
  }), /copy table missing/);
  assert.throws(() => renderDayMasterResult(fixture("golden-1992-beijing"), dmCtx("en", {
    dayMasters: {}, dateLabel: "x", placeLabel: "y",
  })), /dayMasters lacks "甲"/);
});

test("数据岛与 TASK-48 字体分片的配合:查表岛用 vendor 类型(不进第 0 片),渲染面小岛只列真正走 TC 字体的运行时整句", () => {
  // tools/tc_font_slices.page_json_data_chars 把 type="application/json" 数据块的全部字符串值当成渲染面
  // 整包放进繁中唯一预载的第 0 片——排盘器查表岛有一千多个汉字,实测把第 0 片从 91KB 撑到 249KB
  assert.notEqual(DATA_ISLAND_TYPE, "application/json");
  assert.equal(SURFACE_ISLAND_TYPE, "application/json");
  assert.equal(buildSurfaceIsland("en", DATA.en), null); // en 腿不分片,不需要
  assert.throws(() => buildSurfaceIsland("ja", DATA.en), /language not registered/);
  const R = CALC_STRINGS["zh-hant"].result;
  const surface = buildSurfaceIsland("zh-hant", DATA["zh-hant"]);
  // 只有真太阳时注记两句整句:结果区其余用 TC 渲染的都是单字(干支 22 字在分片工具的保险集里,五行字在
  // 静态渲染面里);神煞 chip 在繁中页没有 .zh、由系统无衬线渲染,不列——列了只是让每个繁中页预载的
  // 第 0 片多背几十个字
  assert.deepEqual(surface, { zh: [R.hourStill, R.hourMoves] });
  const hantChart = renderChart(fixture("golden-1992-beijing"), ctxFor("zh-hant"));
  for (const star of Object.values(DATA["zh-hant"].glossary.shensha)) {
    assert.ok(!surface.zh.some((s) => s.includes(star.name)), star.name);
    assert.doesNotMatch(hantChart, new RegExp(`class="zh">${star.name}<`)); // 渲染器确实不给繁中神煞 chip 包 .zh
  }
  // 分区标题不带 .zh 副题(设计稿的「Luck pillars 大运」形态没有采用):结果区标题只有该语言的主词
  assert.doesNotMatch(hantChart, /<h2 id="res-[a-z]+">[^<]*<span class="zh">/);
  // 产物层面:zh-hant 排盘器页的 application/json 数据块只有渲染面小岛,查表岛是 vendor 类型(构建后才有 dist)
  const page = join(siteRoot, "dist", "zh-hant", "bazi-calculator.html");
  if (existsSync(page)) {
    const html = readFileSync(page, "utf-8");
    const jsonBlocks = [...html.matchAll(/<script type="application\/json"[^>]*>([\s\S]*?)<\/script>/g)].map((m) => m[1]);
    assert.equal(jsonBlocks.length, 1, `zh-hant 排盘器页应有且只有 1 个 application/json 数据块(渲染面小岛),实际 ${jsonBlocks.length}`);
    const parsed = JSON.parse(jsonBlocks[0]);
    assert.deepEqual(parsed, surface);
    assert.ok(html.includes(`type="${DATA_ISLAND_TYPE}" data-calc-data`));
  }
  // 字体层面:繁中页运行时真正用 TC 字体渲染的字 ⊆ 第 0 片(coverage.json 在 git 里)。小岛或文案改了而
  // 字体没按链重建 → 在这里红,而不是等繁中用户排完第一次盘去拉尾片。运行时 TC 渲染面 = 注记两句
  // (+ 地支字)+ 日主 / 日柱 / 年支 chip 的干支 + 四柱干支与藏干天干 + 喜忌五行字 + 大运干支 + 释义卡头的
  // 十神繁体名(enhance.ts 把 data-zh 渲染进 .pop .zh);错误态 / 城市列表 / 神煞 chip 走系统字体,不计
  const coveragePath = join(siteRoot, "public", "fonts", "coverage.json");
  if (existsSync(coveragePath)) {
    const cov = JSON.parse(readFileSync(coveragePath, "utf8"));
    const entry = cov.fonts.find((f) => f.file === "knowfate-tc-0.woff2");
    assert.ok(entry, "coverage.json 没有繁体第 0 片 knowfate-tc-0.woff2(字体产物变了?)");
    const slice0 = new Set(entry.codepoints);
    const g = DATA["zh-hant"].glossary;
    const runtimeTc = [
      ...surface.zh, ...Object.keys(g.stems), ...Object.keys(g.branches),
      ...Object.values(g.elements).map((e) => e.name), ...Object.values(g.tenGods).map((t) => t.name),
    ].join("").replace(/\{[a-z]+\}/g, ""); // 模板占位符运行时换成地支字(干支键已在集合里)
    const missing = [...new Set(runtimeTc)].filter((ch) => !slice0.has(ch.codePointAt(0)));
    assert.deepEqual(missing, [], `运行时用 TC 渲染却不在第 0 片的字(改了文案 / 小岛后要按字体链重建:build_site_fonts.py → build_site_og.py)`);
  }
});

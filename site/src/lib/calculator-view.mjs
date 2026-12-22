// 排盘器结果区的纯函数(TASK-45.3):表单状态 → 请求体、网址参数 ↔ 表单状态、接口响应 → HTML 字符串。
// 不碰 DOM、不发请求、不做任何历法计算——命盘里的每个事实都来自 POST /api/public/chart 的响应,
// 这里只做查表(terms.json / zodiac.json 经页面数据岛传入的 glossary)、拼文案、决定内链还是灰显。
// 浏览器脚本(site/src/scripts/calculator.ts)负责把它拼好的 HTML 放进结果区;node 测试
// (site/tests/calculator-view.test.mjs)拿固定响应夹具直接跑这里。
//
// 安全:所有进 HTML 的动态值经 esc()(接口字段、城市名、错误文案);glossary / 文案是构建期数据,
// 也一律转义。glossary 缺某个接口返回的键(后端新增神煞、术语表漂移)→ 抛错点名,由页面层按
// 「服务回了预期外的内容」显式报错,不静默漏项。
//
// glossary 的形状(页面数据岛,site/src/lib/calculator-data.mjs 产出):
//   stems      { 甲: { name, path, element(en key), polarity } }
//   branches   { 子: { name, animal, path, element } }
//   elements   { wood: { key, zh(木), name, path } }  按英文键(接口 element_balance 的键)
//   elementsByZh { 木: 同上 }                          按中文键(接口 favorable_elements 的值)
//   tenGods    { 七杀: { name, path, def? } }          键 = 接口返回的简体名;另有 日主 一条
//   nayin      { 剑锋金: { name } } / stages { 绝: { name } }
//   shensha    { 文昌: { name, path } }
//   zodiacByEn { Monkey: { animal(繁中生肖字), slug } }
// links: { "/day-master/jia-wood": true, … } 构建期页面级可达集(isReachable);缺键按不可达灰显
import { fill, pickStrings } from "./calculator-strings.mjs";

const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
const TIME_RE = /^\d{2}:\d{2}$/;
const ELEMENT_ORDER = ["wood", "fire", "earth", "metal", "water"];
const PILLAR_ORDER = ["year", "month", "day", "hour"];

/** 四柱每列的晕墨类名(0 / .3 / .6 / .9s 依次;减少动态效果时 CSS 同时显示)。 */
export const REVEAL_COLUMNS = { year: "c1", month: "c2", day: "c3", hour: "c4" };

export function esc(value) {
  return String(value)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function isValidDate(date) {
  if (typeof date !== "string" || !DATE_RE.test(date)) return false;
  const d = new Date(`${date}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === date;
}

function isValidTime(time) {
  if (typeof time !== "string" || !TIME_RE.test(time)) return false;
  const [h, m] = time.split(":").map(Number);
  return h >= 0 && h <= 23 && m >= 0 && m <= 59;
}

// ---------- 请求 / 网址 ----------

/**
 * 表单状态 → 请求体(PublicChartRequest:裸钟面 + IANA 时区 + 物理真值;不带 utc_offset_seconds,
 * 偏移恒由服务端解析)。校验不过返回 { ok: false, field, message },message 取文案表。
 * state = { date, time, hourKnown, lateNight(true|false|null), gender("male"|"female"|null),
 *           place: { id, name, latitude, longitude, timezone, countryEn, admin1En? } | null }
 */
export function buildChartRequest(state, formStrings) {
  if (!isValidDate(state.date)) return { ok: false, field: "date", message: formStrings.dateRequired };
  if (state.hourKnown && !isValidTime(state.time)) {
    return { ok: false, field: "time", message: formStrings.timeRequired };
  }
  if (!state.hourKnown && ![true, false, null].includes(state.lateNight)) {
    return { ok: false, field: "lateNight", message: formStrings.lateNightRequired };
  }
  if (!state.place || typeof state.place.longitude !== "number" || typeof state.place.timezone !== "string") {
    return { ok: false, field: "place", message: formStrings.placeRequired };
  }
  if (state.gender !== "male" && state.gender !== "female") {
    return { ok: false, field: "gender", message: formStrings.sexRequired };
  }
  const body = {
    birth_datetime: `${state.date}T${state.hourKnown ? `${state.time}:00` : "12:00:00"}`,
    timezone: state.place.timezone,
    gender: state.gender,
    longitude: state.place.longitude,
    latitude: state.place.latitude,
    place_name: state.place.name,
    geoname_id: state.place.id,
    hour_known: state.hourKnown,
  };
  if (!state.hourKnown) body.late_night = state.lateNight; // true / false / null(不确定)
  return { ok: true, body };
}

/**
 * 日主查询(TASK-45.4)的请求体:只填日期 + 出生地 + 半夜问题,hour_known 恒 false
 * (日柱是否确定取决于真太阳时偏移,出生地仍然必填——见实施记录「45.4 对 timezone / longitude 的处理」)。
 */
export function buildDayMasterRequest(state, formStrings) {
  return buildChartRequest({ ...state, hourKnown: false, time: "" }, formStrings);
}

/**
 * 网址参数 → 表单状态(首页原生 GET 表单与排盘器自身提交的 ?d=&t=&c=&nt=&ln=&g=)。
 * 没有 d → null(页面按空态处理)。参数残缺时取能取的,交由表单校验补齐;
 * lateNight 为 undefined = 网址里没答(用户须补答才能排)。
 */
export function parseBirthParams(search) {
  const q = new URLSearchParams(typeof search === "string" ? search : "");
  const date = q.get("d");
  if (!date) return null;
  const time = q.get("t");
  const ln = q.get("ln");
  const g = q.get("g");
  return {
    date: isValidDate(date) ? date : "",
    time: time && TIME_RE.test(time) ? time : "",
    hourKnown: !(q.has("nt") && q.get("nt") !== "0"),
    lateNight: ln === "yes" ? true : ln === "no" ? false : ln === "unsure" ? null : undefined,
    placeText: q.get("c") ?? "",
    gender: g === "f" ? "female" : g === "m" ? "male" : null,
  };
}

/**
 * 表单状态 → 网址查询串(不含问号;出生数据只在网址参数与内存里,不写 localStorage / cookie)。
 * 出生地写成「城市, 一级行政区, 国家」(没有一级行政区的城市是「城市, 国家」)——与表单回显同一串,
 * resolvePlaceText 能按一级行政区把同名同国的城市分开(只带国家时 Springfield, Massachusetts
 * 会被解析成人口最大的 Springfield, Missouri,时区都不同)。
 */
export function birthQueryString(state, place) {
  const q = new URLSearchParams();
  q.set("d", state.date);
  if (state.hourKnown) q.set("t", state.time);
  else {
    q.set("nt", "1");
    q.set("ln", state.lateNight === true ? "yes" : state.lateNight === false ? "no" : "unsure");
  }
  if (place) q.set("c", [place.name, place.admin1En, place.countryEn].filter(Boolean).join(", "));
  if (state.gender) q.set("g", state.gender === "female" ? "f" : "m");
  return q.toString();
}

/** 响应形状的最小校验:缺关键字段当作「服务回了预期外的内容」,不让后面的查表抛 TypeError。 */
export function assertChartResponse(res) {
  const problems = [];
  if (!res || typeof res !== "object" || Array.isArray(res)) problems.push("response is not an object");
  else {
    if (!res.pillars || typeof res.pillars !== "object") problems.push("pillars missing");
    if (!res.element_balance || typeof res.element_balance !== "object") problems.push("element_balance missing");
    if (typeof res.true_solar_offset_minutes !== "number") problems.push("true_solar_offset_minutes missing");
    if (!Array.isArray(res.luck_pillars)) problems.push("luck_pillars missing");
    if (!Array.isArray(res.shensha)) problems.push("shensha missing");
    if (!Array.isArray(res.favorable_elements) || !Array.isArray(res.unfavorable_elements)) problems.push("favorable/unfavorable lists missing");
  }
  if (problems.length) throw new Error(`unexpected chart response shape: ${problems.join(" / ")}`);
}

// ---------- 文案小件 ----------

/** 偏移量标签:"−14 min" / "+6 分鐘";取整后为 0 → "±0 min"(−0.4 分钟显示 ±0,不是「−0」)。用 U+2212 负号(与设计稿的 −14 一致)。 */
export function offsetLabel(minutes, t) {
  const n = Math.round(Math.abs(minutes));
  const sign = n === 0 ? "±" : minutes < 0 ? "−" : "+";
  return fill(t.offsetMinutes, { sign, n });
}

/** ISO 钟面(1992-04-18T09:16:22+08:00)→ "09:16":只切片,不做日期运算。 */
export function clockOf(iso) {
  return typeof iso === "string" && iso.length >= 16 ? iso.slice(11, 16) : "";
}

/** 访客当年落在哪一步大运(下标;不在任何一步 → -1)。「当前」按访客本地年份,不按构建日。 */
export function currentLuckIndex(luckPillars, now = new Date()) {
  const year = now.getFullYear();
  return luckPillars.findIndex((p) => p.start_year <= year && year <= p.end_year);
}

/** 日期回显:en "18 Apr 1992";zh-hant "1992 年 4 月 18 日"(只格式化用户填的公历日期)。 */
export function dateLabel(date, lang) {
  const [y, m, d] = date.split("-").map(Number);
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  if (lang === "zh-hant") return `${y} 年 ${m} 月 ${d} 日`;
  return `${d} ${months[m - 1]} ${y}`;
}

// ---------- 术语查表(glossary = 页面数据岛;缺键 = 数据漂移,抛错点名) ----------

function lookup(glossary, group, key) {
  const table = glossary ? glossary[group] : undefined;
  const hit = table && Object.hasOwn(table, key) ? table[key] : undefined;
  if (hit === undefined) {
    throw new Error(`glossary.${group} lacks "${key}" (API returned a value outside terms.json / zodiac.json; re-export needed?)`);
  }
  return hit;
}

function isReachable(ctx, path) {
  return typeof path === "string" && path !== "" && !!ctx.links && Object.hasOwn(ctx.links, path) && ctx.links[path] === true;
}

/** 内链或灰显:目标页构建期可达 → <a>,否则 <span class="not-launched">(与全站灰链同一口径)。 */
function linkOrGray(ctx, path, inner, cls = "") {
  if (isReachable(ctx, path)) {
    return `<a${cls ? ` class="${cls}"` : ""} href="/${esc(ctx.lang)}${esc(path)}">${inner}</a>`;
  }
  return `<span class="${cls ? `${cls} ` : ""}not-launched">${inner}</span>`;
}

function elClass(elementKey) {
  return elementKey ? ` el-${esc(elementKey)}` : "";
}

function stemAnchor(ctx, gan) {
  const stem = lookup(ctx.glossary, "stems", gan);
  return linkOrGray(ctx, stem.path, `<span class="gz-ch${elClass(stem.element)}">${esc(gan)}</span>`);
}

/**
 * 十神名:可达 → 带释义卡属性的 <a class="term">(enhance.ts 的悬停卡读 data-zh / data-title /
 * data-def,与内容页 remark-term-links 产出的属性同一口径:en 页 data-zh = 简体键、data-title =
 * 英文名、data-def = term-defs 的 en;zh-hant 页 data-zh = 繁体名、无 data-title、data-def = zhHant);
 * 不可达 → 灰显 span(不挂 .term,没有可点的条目就不弹卡)。
 */
function tenGodHtml(ctx, key, compact = false) {
  const { lang } = ctx;
  const god = lookup(ctx.glossary, "tenGods", key);
  const attrs = lang === "en"
    ? ` data-zh="${esc(key)}" data-title="${esc(god.name)}"`
    : ` data-zh="${esc(god.name)}"`;
  const def = god.def ? ` data-def="${esc(god.def)}"` : "";
  // compact(藏干行):en 页同时带英文名与简体名两个 span,CSS 在窄屏只显示两个字的中文名
  // (设计稿口径「庚 七杀」),宽屏显示英文名;zh-hant 页本来就只有繁体名
  const label = compact && lang === "en"
    ? `<span class="n-en">${esc(god.name)}</span><span class="n-zh">${esc(key)}</span>`
    : esc(god.name);
  if (isReachable(ctx, god.path)) {
    return `<a class="god-link term" href="/${esc(ctx.lang)}${esc(god.path)}"${attrs}${def}>${label}</a>`;
  }
  return `<span class="god-link not-launched">${label}</span>`;
}

// ---------- 结果区各块 ----------

function renderMeta(res, ctx) {
  const { t, form } = ctx;
  const when = [dateLabel(form.date, ctx.lang), form.hourKnown ? form.time : t.hourUnknownShort, ctx.placeLabel]
    .map(esc).join(" · ");
  let solar;
  if (typeof res.true_solar_time === "string") {
    const hour = res.pillars.hour;
    const clockHour = res.clock_time_pillars && res.clock_time_pillars.hour;
    let note = "";
    if (hour && typeof clockHour === "string" && clockHour.length === 2) {
      note = hour.zhi === clockHour.charAt(1)
        ? fill(t.hourStill, { zhi: hour.zhi })
        : fill(t.hourMoves, { from: clockHour.charAt(1), to: hour.zhi });
    }
    solar = `${esc(fill(t.trueSolar, { time: clockOf(res.true_solar_time), offset: offsetLabel(res.true_solar_offset_minutes, t) }))}`
      + `${note ? ` · <span class="zh">${esc(note)}</span>` : ""}`;
  } else {
    solar = ""; // 时辰未知:when 那段已经写了「时辰未知」,右侧不再重复一句
  }
  return `<div class="res-meta"><span class="when">${when}</span>${solar ? `<span class="caption num">${solar}</span>` : ""}</div>`;
}

function renderChips(res, ctx) {
  const { t, lang, glossary: g } = ctx;
  const out = [];
  const day = res.pillars.day;
  if (day) {
    const stem = lookup(g, "stems", day.gan);
    const el = lookup(g, "elements", stem.element);
    const name = lang === "en" ? `${stem.name} ${el.name}` : `${stem.name}${el.name}`;
    out.push(linkOrGray(ctx, stem.path,
      `<span class="zh${elClass(stem.element)}">${esc(day.gan)}</span> ${esc(fill(t.chipDayMaster, { name }))}`, "chip"));
    out.push(`<span class="chip"><span class="zh">${esc(day.gan_zhi)}</span> ${esc(t.chipDayPillar)}</span>`);
  } else {
    out.push(`<span class="chip"><i class="unset-circle" aria-hidden="true"></i>${esc(t.dayUnsettled)}</span>`);
  }
  const year = res.pillars.year;
  if (year && typeof res.year_branch_zodiac === "string") {
    const branch = lookup(g, "branches", year.zhi);
    const animal = lang === "en" ? res.year_branch_zodiac : branch.animal;
    out.push(linkOrGray(ctx, branch.path,
      `${esc(fill(t.chipZodiac, { animal }))}<span class="zh"> ${esc(year.zhi)}</span>`, "chip"));
  }
  let note = "";
  const lny = res.lunar_new_year_year;
  if (lny && typeof lny === "object") {
    // 两口径年柱不同时才有这一块(后端 LunarNewYearYear:gan_zhi + 英文生肖名);形状不对按预期外内容报错,
    // 不让 undefined 拼进句子
    if (typeof lny.gan_zhi !== "string" || typeof lny.zodiac !== "string") {
      throw new Error(`malformed lunar_new_year_year: ${JSON.stringify(lny)}`);
    }
    const animal = lang === "en" ? lny.zodiac : lookup(g, "zodiacByEn", lny.zodiac).animal;
    note = `<p class="caption" style="margin:12px 0 0">${esc(fill(t.lunarNewYearNote, { gz: lny.gan_zhi, animal }))}</p>`;
  }
  return `<div class="res-chips">${out.join("")}</div>${note}`;
}

function pillarCells(res, ctx) {
  const { t, glossary: g } = ctx;
  // 每格 = 一个 div;日柱列整列 .dm(cinnabarSoft 通栏底 + 左右朱线,iOS 细目页同口径)
  const cell = (pos, cls, inner) => `<div class="${cls}${pos === "day" ? " dm" : ""}" data-col="${pos}">${inner}</div>`;
  // 不确定 / 未知的柱:整列虚线圆位,文字只在该列第一格说一次(时辰未知 / 日柱歧义 / 节气交界)。
  // 保留所在行的类(十神 / 纳音 / 长生行 = god,天干 / 地支行 = gz):CSS 按它给大一行的不确定圆位
  const unsetCell = (pos, withLabel, rowCls) => {
    const label = pos === "hour" ? t.hourUnknown : pos === "day" ? t.dayUnsettled : t.pillarUnsettled;
    return cell(pos, `${rowCls} unset-cell`, `<span class="unset"><i class="unset-circle" aria-hidden="true"></i>${withLabel ? esc(label) : ""}</span>`);
  };
  let html = '<div class="rl hd" aria-hidden="true"></div>';
  for (const pos of PILLAR_ORDER) {
    html += `<div class="hd${pos === "day" ? " dm dm-tag" : ""}">${esc(t.columns[pos])}</div>`;
  }
  // 行渲染器返回 { cls, inner };天干 / 地支两格带 reveal-col(晕墨按列 0 / .3 / .6 / .9s)
  const rows = [
    ["tenGod", "god", (p, pos) => ({
      cls: "god", inner: pos === "day" ? `<span class="dm-tag">${esc(t.dayMaster)}</span>` : tenGodHtml(ctx, p.shishen_gan),
    })],
    ["stem", "gz", (p, pos) => {
      const stem = lookup(g, "stems", p.gan);
      const el = lookup(g, "elements", stem.element);
      const sub = esc(fill(t.stemSub, { pinyin: stem.name, polarity: stem.polarity === "yang" ? t.yang : t.yin, element: el.name }));
      return { cls: `gz reveal-col ${REVEAL_COLUMNS[pos]}${elClass(stem.element)}`, inner: `${stemAnchor(ctx, p.gan)}<small>${sub}</small>` };
    }],
    ["branch", "gz", (p, pos) => {
      const branch = lookup(g, "branches", p.zhi);
      const sub = esc(fill(t.branchSub, { pinyin: branch.name, animal: branch.animal }));
      return {
        cls: `gz reveal-col ${REVEAL_COLUMNS[pos]}${elClass(branch.element)}`,
        inner: `${linkOrGray(ctx, branch.path, `<span class="gz-ch${elClass(branch.element)}">${esc(p.zhi)}</span>`)}<small>${sub}</small>`,
      };
    }],
    ["hidden", "hide", (p) => ({
      cls: "hide", inner: p.hide_gan.map((gan, i) => {
        const stem = lookup(g, "stems", gan);
        if (i >= p.shishen_zhi.length) throw new Error(`hidden stems / ten gods length mismatch: ${p.gan_zhi}`);
        return `<span class="hide-row">${linkOrGray(ctx, stem.path, esc(gan), `zh${elClass(stem.element)}`)} ${tenGodHtml(ctx, p.shishen_zhi[i], true)}</span>`;
      }).join(""),
    })],
    ["nayin", "god", (p) => ({ cls: "god", inner: esc(lookup(g, "nayin", p.nayin).name) })],
    ["stage", "god", (p) => ({ cls: "god muted", inner: esc(lookup(g, "stages", p.dishi).name) })],
  ];
  rows.forEach(([rowKey, rowCls, render], rowIndex) => {
    html += `<div class="rl">${esc(t.rows[rowKey])}</div>`;
    for (const pos of PILLAR_ORDER) {
      const p = res.pillars[pos];
      if (!p) { html += unsetCell(pos, rowIndex === 0, rowCls); continue; }
      const { cls, inner } = render(p, pos);
      html += cell(pos, cls, inner);
    }
  });
  return `<div class="pillars" role="table" aria-label="${esc(t.fourPillars)}">${html}</div>`;
}

function renderElements(res, ctx) {
  const { glossary: g } = ctx;
  const parts = ELEMENT_ORDER.map((key) => {
    const n = res.element_balance[key];
    if (typeof n !== "number") throw new Error(`element_balance lacks ${key}`);
    const el = lookup(g, "elements", key);
    return { key, n, el };
  });
  const bar = parts.filter((p) => p.n > 0)
    .map((p) => `<span style="flex:${p.n};background:var(--${p.key})"></span>`).join("");
  // en:「Wood 木」;zh-hant:展示名本身就是汉字(木),不再叠一个字
  const legend = parts.map((p) => `<div><b>${p.n}</b><span>${esc(p.el.name)}${ctx.lang === "en" ? ` <span class="zh${elClass(p.key)}">${esc(p.el.zh)}</span>` : ""}</span></div>`)
    .join("");
  const aria = parts.map((p) => `${p.el.name} ${p.n}`).join(", ");
  return `<div class="elbar" role="img" aria-label="${esc(aria)}">${bar}</div><div class="ellegend">${legend}</div>`;
}

function elementChips(ctx, keys) {
  return keys.map((zh) => {
    const el = lookup(ctx.glossary, "elementsByZh", zh);
    const inner = ctx.lang === "en"
      ? `<span class="zh${elClass(el.key)}">${esc(zh)}</span> <span>${esc(el.name)}</span>`
      : `<span class="zh${elClass(el.key)}">${esc(el.name)}</span>`;
    return linkOrGray(ctx, el.path, inner, "el-chip");
  }).join("");
}

function renderStrength(res, ctx) {
  const { t } = ctx;
  const strength = res.day_master_strength;
  if (strength !== null && strength !== undefined && !Object.hasOwn(t.strengthValue, strength)) {
    throw new Error(`day_master_strength value not registered: ${strength}`);
  }
  const special = strength === "special_pattern";
  const unknown = strength === "unknown_hour" || strength === null || strength === undefined;
  const fav = special || unknown ? "" : elementChips(ctx, res.favorable_elements);
  const unfav = special || unknown ? "" : elementChips(ctx, res.unfavorable_elements);
  const openText = special ? t.leftOpen : "—";
  let note = "";
  if (special) note = t.specialNote;
  else if (unknown) note = t.unknownHourNote;
  else if (res.tiaoshou_applied) note = t.tiaoshouNote;
  const strengthText = unknown ? t.strengthValue.unknown_hour : t.strengthValue[strength];
  return `<div class="strength"><div><span class="caption">${esc(t.strengthLabel)}</span><b>${esc(strengthText)}</b></div>`
    + `<div><span class="caption">${esc(t.favLabel)}</span><b class="els">${fav || esc(openText)}</b></div>`
    + `<div><span class="caption">${esc(t.unfavLabel)}</span><b class="els">${unfav || esc(openText)}</b></div></div>`
    + (note ? `<p class="caption calc-note">${esc(note)}</p>` : "");
}

function renderLuck(res, ctx) {
  const { t, glossary: g } = ctx;
  if (!res.luck_pillars.length) return `<p class="caption" style="margin:0">${esc(t.luckNone)}</p>`;
  const cur = currentLuckIndex(res.luck_pillars, ctx.now);
  const items = res.luck_pillars.map((p, i) => {
    if (typeof p.gan_zhi !== "string" || p.gan_zhi.length !== 2) throw new Error(`malformed luck pillar gan_zhi: ${p.gan_zhi}`);
    // 起止年 / 起运年龄直接进 HTML 与算术(currentLuckIndex 比较 start_year),不是数字就按预期外内容报错——
    // 不让 NaN / 任意字符串落到页面上
    const { start_year: startYear, end_year: endYear, start_age: startAge } = p;
    if (![startYear, endYear, startAge].every((n) => typeof n === "number" && Number.isFinite(n))) {
      throw new Error(`malformed luck pillar numbers: ${p.gan_zhi}`);
    }
    const stem = lookup(g, "stems", p.gan_zhi.charAt(0));
    const branch = lookup(g, "branches", p.gan_zhi.charAt(1));
    const isCur = i === cur;
    const years = isCur ? `${startYear} · ${esc(t.luckNow)}` : `${startYear}–${endYear}`;
    return `<div class="luck-item${isCur ? " cur" : ""}"${isCur ? ' aria-current="true"' : ""}>`
      + `<span class="age">${startAge}</span>`
      + `<span class="g"><span class="${elClass(stem.element).trim()}">${esc(p.gan_zhi.charAt(0))}</span>`
      + `<span class="${elClass(branch.element).trim()}">${esc(p.gan_zhi.charAt(1))}</span></span>`
      + `<span class="y">${years}</span></div>`;
  }).join("");
  return `<p class="caption" style="margin:0 0 12px">${esc(fill(t.luckNote, { age: res.luck_pillars[0].start_age }))}</p>`
    + `<div class="luck">${items}</div>`;
}

function renderStars(res, ctx) {
  const { t, glossary: g } = ctx;
  if (!res.shensha.length) return `<p class="caption" style="margin:0">${esc(t.starsNone)}</p>`;
  const byName = new Map();
  for (const s of res.shensha) {
    if (!byName.has(s.name)) byName.set(s.name, []);
    byName.get(s.name).push(s.position);
  }
  const chips = [...byName.entries()].map(([name, positions]) => {
    const star = lookup(g, "shensha", name);
    const pos = positions.map((p) => {
      if (!Object.hasOwn(t.positions, p)) throw new Error(`shensha position not registered: ${p}`);
      return t.positions[p];
    }).join(" / ");
    // en:「文昌 Academic Star · Hour」;zh-hant:展示名已是繁体,不再叠简体键
    const label = ctx.lang === "en" ? `<span class="zh">${esc(name)}</span> ${esc(star.name)}` : esc(star.name);
    return linkOrGray(ctx, star.path, `${label}<span class="pos"> · ${esc(pos)}</span>`, "chip star-chip");
  }).join("");
  const note = res.shensha_incomplete ? `<p class="caption calc-note">${esc(t.starsIncomplete)}</p>` : "";
  return `<div class="res-chips">${chips}</div>${note}`;
}

function renderNotes(res, ctx) {
  const { t } = ctx;
  const out = [];
  const amb = res.pillar_ambiguity;
  if (amb && (amb.year || amb.month)) {
    const parts = [];
    if (amb.year) parts.push(t.columns.year);
    if (amb.month) parts.push(t.columns.month);
    out.push(`<p class="caption calc-note">${esc(fill(t.boundaryNote, { pillars: parts.join(" / ") }))}</p>`);
  }
  for (const flag of Array.isArray(res.dst_flags) ? res.dst_flags : []) {
    if (!Object.hasOwn(t.dstNote, flag)) throw new Error(`dst_flags value not registered: ${flag}`);
    out.push(`<p class="caption calc-note">${esc(t.dstNote[flag])}</p>`);
  }
  return out.join("");
}

/**
 * 接口响应 → 结果区 HTML。ctx = { lang, glossary, links, strings, now,
 *   form: { date, time, hourKnown }, placeLabel };strings = 页面数据岛下发的该语言文案表
 * (结果区文案在 strings.result)。
 * 时辰未知 / 日柱歧义 / 从格 / 节气交界 / 夏令时边角各态都只读响应里的显式标记,不在浏览器推断。
 */
export function renderChart(res, ctx) {
  assertChartResponse(res);
  const c = { ...ctx, t: pickStrings(ctx.strings, "result") };
  const { t } = c;
  const section = (id, title, inner) => `<section class="res-block" aria-labelledby="${id}">`
    + `<header><h2 id="${id}">${esc(title)}</h2></header>${inner}</section>`;
  return renderMeta(res, c)
    + renderChips(res, c)
    + section("res-pillars", t.fourPillars, pillarCells(res, c))
    + renderNotes(res, c)
    + section("res-elements", t.fiveElements, renderElements(res, c))
    + section("res-strength", t.strength, renderStrength(res, c))
    + section("res-luck", t.luck, renderLuck(res, c))
    + section("res-stars", t.stars, renderStars(res, c))
    + `<p class="caption calc-note">${esc(t.disclaimer)}</p>`;
}

/**
 * 日主查询结果(TASK-45.4)HTML。ctx = { lang, glossary(只用 stems / elements), dayMasters, links, strings,
 *   dateLabel, placeLabel }。dayMasters = 数据岛里的 { 甲: { name, path, inShort, reachable } };
 * strings = 数据岛下发的该语言文案表(用到 strings.finder)。
 * 只读响应:pillars.day 为 null(半夜 / 节气交界,歧义)→ 诚实留白 + 指向完整排盘器;有日柱 →
 * 日主字形 + 名称 + 日柱 + 该日主页的 In short 那句 + 两个出口(日主页 / 完整命盘,出生日期与
 * 出生地随网址参数带过去)。
 */
export function renderDayMasterResult(res, ctx, carryQuery = "") {
  assertChartResponse(res);
  const { lang } = ctx;
  const t = pickStrings(ctx.strings, "finder");
  const dm = res.pillars.day;
  const fullHref = `/${esc(lang)}/bazi-calculator${carryQuery ? `?${esc(carryQuery)}` : ""}`;
  if (!dm) {
    return `<div class="dm-result unsettled"><span class="glyph" aria-hidden="true"></span><div>`
      + `<p class="nm">${esc(t.unsettled)}</p>`
      + `<a class="link-arrow" href="${fullHref}">${esc(t.fullChart)}</a></div></div>`;
  }
  const stem = lookup(ctx.glossary, "stems", dm.gan);
  const el = lookup(ctx.glossary, "elements", stem.element);
  const page = ctx.dayMasters && Object.hasOwn(ctx.dayMasters, dm.gan) ? ctx.dayMasters[dm.gan] : undefined;
  if (!page) throw new Error(`dayMasters lacks "${dm.gan}" (day-master content collection out of sync with the API?)`);
  const meta = [ctx.dateLabel, ctx.placeLabel].map(esc).join(" · ");
  const readLabel = esc(fill(t.readPage, { name: page.name }));
  const readLink = page.reachable
    ? `<a class="link-arrow" href="/${esc(lang)}${esc(page.path)}">${readLabel}</a>`
    : `<span class="not-launched">${readLabel}</span>`;
  return `<div class="dm-result"><span class="glyph${elClass(stem.element)}" aria-hidden="true">${esc(dm.gan)}</span><div>`
    + `<p class="kicker">${esc(t.kicker)}</p>`
    + `<p class="nm">${esc(page.name)}</p>`
    + `<p class="caption dp">${esc(t.dayPillar)} <span class="zh">${esc(dm.gan_zhi)}</span> · ${meta}</p>`
    + (page.inShort ? `<p class="ins">${esc(page.inShort)}</p>` : "")
    + readLink
    + `<a class="caption full-link" href="${fullHref}">${esc(t.fullChart)}</a>`
    + `</div></div>`;
}

/** 错误态 HTML:kind ∈ rateLimited / serverError / networkError / badRequest / badResponse。ctx = { strings }。 */
export function renderError(kind, ctx, params = {}) {
  const e = pickStrings(ctx.strings, "errors");
  if (!Object.hasOwn(e, kind)) throw new Error(`renderError: unregistered error kind ${kind}`);
  return `<div class="calc-error" role="alert" data-error="${esc(kind)}"><p>${esc(fill(e[kind], params))}</p>`
    + `<button type="button" class="btn btn-ghost retry">${esc(e.retry)}</button></div>`;
}

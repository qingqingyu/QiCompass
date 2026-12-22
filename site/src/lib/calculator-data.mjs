// 排盘器 / 日主查询页面的数据岛(TASK-45.3 / 45.4):把结果区脚本要查的表在**构建期**算好,
// 作为 <script type=DATA_ISLAND_TYPE> 放进页面 HTML,浏览器脚本不再 import terms.json /
// zodiac.json(它们只在构建期读一次,产物里是给脚本读的数据岛,不是第二个 JS bundle)。
//
// 为什么放 HTML 而不是打进 JS:字体子集按「zh-hant 页面 HTML ∪ 页面引用的 _astro/*.js」取字,
// 数据岛在 HTML 里,繁体术语(劍鋒金 / 釵釧金 …)与繁体国家名才会进繁体字体子集;放 JS 里
// en 页面的简体十神字反而扫不到(SC 腿只扫 HTML)。
//
// 为什么是 vendor 类型而不是 application/json(TASK-48 合并后,2026-12-22):繁体字体拆片的
// tools/tc_font_slices.page_json_data_chars 把每个 type="application/json" 数据块的**全部字符串值**
// 当成「客户端脚本会渲染到页面上、走 TC 字体」的渲染面,整包放进繁中页唯一预载的第 0 片——
// 那条规则是为首页今日条那种几十字的小数据写的;排盘器的查表数据岛(国家名 / 术语 / 界面文案)
// 有一千多个汉字,实测把第 0 片从 91 KB 撑到 249 KB(预算 120 KB)。查表数据岛用 vendor 类型:
// 不进第 0 片,仍按页面文字进尾片(check_site_glyphs 的全页 CJK 比对照旧;这些文案在页面上由系统
// 无衬线渲染,尾片不会被取);真正用 TC 字体渲染的运行时整句(结果区里 .zh 的真太阳时注记)另放
// 一个小的 application/json「渲染面」数据岛(buildSurfaceIsland),这才是那条规则本来要收的东西。
//
// 单一事实源:术语译名 = terms.json(export_site_terms.py 的产物)、生肖 slug = zodiac.json
// (export_site_programmatic.py 的产物)、释义 = term-defs.json、国家名 = site-countries.json
// (export_site_cities.py 的产物)、干支五行 / 天干顺序 = daymaster.mjs、可达集 = reachability.mjs。
// 这里只做拼装与查表,结构不符直接抛错(构建期炸,不带着坏数据岛上线)。
// 四份 JSON 由调用方(.astro frontmatter 经 Vite / node 测试经 fs)传进来,本模块不静态 import:
// 裸 Node 的 ESM 读 JSON 要 import attribute,Vite 侧又不认,两边跑同一份代码只能走参数。
import { STEM_ELEMENT, STEM_ORDER } from "./daymaster.mjs";
import { stringsFor } from "./calculator-strings.mjs";
import { isReachable } from "../data/reachability.mjs";

const ELEMENT_KEYS = { 木: "wood", 火: "fire", 土: "earth", 金: "metal", 水: "water" };

/** 查表数据岛的 <script type>(见文件头:application/json 会被 TASK-48 的分片工具当成渲染面整包进第 0 片)。 */
export const DATA_ISLAND_TYPE = "application/vnd.knowfate.data+json";
/** 「渲染面」数据岛的 <script type>:必须是 application/json,分片工具靠它认。 */
export const SURFACE_ISLAND_TYPE = "application/json";

function group(sources, name) {
  const g = sources.terms.groups && sources.terms.groups[name];
  if (!g || typeof g !== "object") throw new Error(`calculator-data: terms.json 缺 groups.${name}`);
  return g;
}

function entry(table, key, where) {
  const hit = Object.hasOwn(table, key) ? table[key] : undefined;
  if (!hit || typeof hit !== "object") throw new Error(`calculator-data: ${where} 缺「${key}」`);
  return hit;
}

function zodiacAnimals(sources) {
  const byBranch = {};
  for (const a of sources.zodiac.animals) {
    if (byBranch[a.branch]) throw new Error(`calculator-data: zodiac.json 地支 ${a.branch} 重复`);
    byBranch[a.branch] = a;
  }
  return byBranch;
}

function buildGlossary(lang, sources) {
  const name = (t) => (lang === "en" ? t.en : t.zhHant);
  const stems = {};
  const elements = {};      // 英文键(接口 element_balance / 干支五行的键)→ 记录
  const elementsByZh = {};  // 中文键(接口 favorable_elements 的值)→ 同一条记录
  for (const [zh, el] of Object.entries(group(sources, "fiveElements"))) {
    const key = ELEMENT_KEYS[zh];
    if (!key) throw new Error(`calculator-data: 五行「${zh}」没有英文键(ELEMENT_KEYS 漏了?)`);
    elements[key] = { key, zh, name: name(el), path: el.path }; // zh = 汉字键(木),name = 该语言的展示名
    elementsByZh[zh] = elements[key];
  }
  STEM_ORDER.forEach((stem, i) => {
    const t = entry(group(sources, "heavenlyStems"), stem, "heavenlyStems");
    const elZh = STEM_ELEMENT[stem];
    if (!elementsByZh[elZh]) throw new Error(`calculator-data: 天干 ${stem} 的五行 ${elZh} 不在 fiveElements 里`);
    stems[stem] = {
      name: name(t), path: t.path, element: elementsByZh[elZh].key, polarity: i % 2 === 0 ? "yang" : "yin",
    };
  });
  const animals = zodiacAnimals(sources);
  const branches = {};
  const zodiacByEn = {};
  for (const [branch, t] of Object.entries(group(sources, "earthlyBranches"))) {
    const a = animals[branch];
    if (!a) throw new Error(`calculator-data: zodiac.json 缺地支 ${branch} 的生肖`);
    branches[branch] = {
      name: name(t), animal: lang === "en" ? a.en : a.zhHant, path: `/zodiac/${a.slug}`, element: a.element,
    };
    // animal(繁体生肖字)只有繁中页会显示(农历新年口径对照那句);en 页不带,免得白进 SC 字体子集
    zodiacByEn[a.en] = lang === "en" ? { slug: a.slug } : { animal: a.zhHant, slug: a.slug };
  }
  const def = (key) => {
    const d = Object.hasOwn(sources.termDefs, key) ? sources.termDefs[key] : undefined;
    if (!d) return undefined;
    return lang === "en" ? d.en : d.zhHant; // zhHant 缺省 = 繁中页不弹卡(不拿英文兜底)
  };
  const tenGods = {};
  for (const [key, t] of Object.entries(group(sources, "tenGods"))) {
    tenGods[key] = { name: name(t), path: t.path, def: def(key) };
  }
  tenGods["日主"] = { name: lang === "en" ? "Day Master" : "日主", path: null, def: undefined };
  const simple = (groupName) => Object.fromEntries(
    Object.entries(group(sources, groupName)).map(([k, t]) => [k, { name: name(t) }]));
  return {
    stems, branches, elements, elementsByZh, tenGods,
    nayin: simple("nayin"), stages: simple("twelveStages"),
    shensha: Object.fromEntries(Object.entries(group(sources, "shensha")).map(([k, t]) => [k, { name: name(t), path: t.path }])),
    zodiacByEn,
  };
}

/** 结果区可能出现的全部内链目标 → 构建期可达(分区已开 ∧ 目标页存在)。 */
function buildLinks(lang, glossary) {
  const paths = new Set();
  const add = (p) => { if (typeof p === "string" && p) paths.add(p); };
  Object.values(glossary.stems).forEach((s) => add(s.path));
  Object.values(glossary.branches).forEach((b) => add(b.path));
  Object.values(glossary.elements).forEach((e) => add(e.path));
  Object.values(glossary.tenGods).forEach((t) => add(t.path));
  Object.values(glossary.shensha).forEach((s) => add(s.path));
  add("/bazi-calculator");
  add("/day-master-calculator");
  const links = {};
  for (const p of paths) links[p] = isReachable(`/${lang}${p}`);
  return links;
}

/**
 * 页面数据岛:glossary(术语表)+ links(可达集)+ countryNames(该语言的国家展示名,城市列表用)
 * + strings(该语言的整份界面文案:结果区 / 错误态 / 城市列表的文案由浏览器脚本拼进 DOM;文案放在
 * HTML 里,字体链的页面取字才看得到——见 calculator-strings.mjs 头注)。
 * sources = { terms, zodiac, termDefs, siteCountries }(四份 site/src/data/*.json 的解析结果)。
 * 可达集经 reachability.mjs 在构建进程内取(纯 .mjs,node 测试同样可用)。
 */
export function buildCalculatorData(lang, sources) {
  if (lang !== "en" && lang !== "zh-hant") throw new Error(`calculator-data: 语言未登记 ${lang}`);
  const glossary = buildGlossary(lang, sources);
  const countryTable = sources.siteCountries[lang];
  if (!countryTable || typeof countryTable !== "object") throw new Error(`calculator-data: site-countries.json 缺 ${lang}`);
  // en 路径不读数据岛的国家名(countryDisplayName / countryOf 都走 cities.json 的 countries 表,英文 / 简体名
  // 都在),带上去只是让 en 页多 ~6 KB HTML;zh-hant 的繁体名只有这里有,必须带
  const countryNames = lang === "en" ? {} : countryTable;
  return {
    lang,
    glossary,
    links: buildLinks(lang, glossary),
    countryNames,
    strings: stringsFor(lang),
    // 这些组的**键**页面不显示(纳音 / 十二长生的键是简体中文名,两种语言都只显示值;繁中页十神与
    // 神煞的键也是简体、只显示繁体值):序列化时把键里的非 ASCII 写成 \uXXXX——查表用的键不该被当成
    // 正文用字收进字体(繁中页 HTML 里的简体字按「Big5 外归 SC 腿」进简体字体;en 页的十神 / 神煞键
    // 要显示在释义卡头 / chip 里,保持字面)
    escapeKeyGroups: lang === "en" ? ["nayin", "stages"] : ["nayin", "stages", "tenGods", "shensha"],
  };
}

/**
 * 「渲染面」数据岛(TASK-48 合并后补):排盘器结果区里由 TC 字体(.zh)渲染、却只在运行时才进 DOM
 * 的**整句**文案——真太阳时注记两句(仍是巳時 / 時柱由X時改為Y時)。静态分析看不见运行时 DOM,
 * 这些字若不进第 0 片,繁中用户排完第一次盘会去拉尾片。只对 zh-hant 有意义(en 腿是不分片的简体
 * 单文件,这些字本来就在页面文字里)→ en 返回 null,模板不输出。
 *
 * 只列真正走 TC 字体的整句:结果区其余用 TC 渲染的都是单字——干支 22 字在分片工具的保险集里
 * (date_varying_chars),五行字来自静态渲染面(首页五行图 / 日主页的点缀),不必在这里重复;
 * 神煞 chip 在繁中页是 `<a class="chip star-chip">太極貴人…`,没有 .zh、`.chip` 不设字体 →
 * 系统无衬线渲染,**不**列(列了只是让所有繁中页预载的第 0 片多背几十个字)。
 * 返回 { zh: string[] }。
 */
export function buildSurfaceIsland(lang, data) {
  if (lang === "en") return null;
  if (lang !== "zh-hant") throw new Error(`calculator-data: language not registered: ${lang}`);
  const { result } = data.strings;
  return { zh: [result.hourStill, result.hourMoves] };
}

/**
 * 日主查询页 / 日主页右栏小工具的数据岛(TASK-45.4):**精简**数据岛——小工具只查天干与五行,
 * 不带纳音 / 长生 / 神煞 / 十神 / 生肖表(en 日主页会把简体键当正文用字收进 SC 字体子集,白背几十个字),
 * 可达集只留日主页与排盘器。dayMasters = 日主 → { name, path, inShort, reachable },inShort 取日主页
 * frontmatter 的答案框那句,entries = getCollection("day-master") 里**该语言**的条目;缺任何一个天干
 * 的条目 → 抛错(日主内容与术语表漂移)。端点基址 apiBaseUrl 由调用方在返回值上展开
 * (与排盘器页同一写法:{ ...buildDayMasterData(...), apiBaseUrl })。
 */
export function buildDayMasterData(lang, sources, entries) {
  const base = buildCalculatorData(lang, sources);
  const glossary = {
    stems: base.glossary.stems,
    elements: base.glossary.elements,
    elementsByZh: base.glossary.elementsByZh,
  };
  const links = Object.fromEntries(Object.entries(base.links)
    .filter(([p]) => p.startsWith("/day-master/") || p === "/bazi-calculator"));
  const dayMasters = {};
  for (const [stem, s] of Object.entries(glossary.stems)) {
    const hit = entries.find((e) => e.data.slug === s.path.split("/").pop());
    if (!hit) throw new Error(`calculator-data: day-master collection lacks an entry for ${stem} (${lang})`);
    if (typeof hit.data.inShort !== "string" || hit.data.inShort === "") {
      throw new Error(`calculator-data: ${lang}/day-master/${hit.data.slug} has no inShort`);
    }
    dayMasters[stem] = {
      name: lang === "en" ? `${s.name} ${glossary.elements[s.element].name}` : `${s.name}${glossary.elements[s.element].name}`,
      path: s.path,
      inShort: hit.data.inShort,
      reachable: base.links[s.path] === true,
    };
  }
  // 小工具只用到表单 / 结果 / 错误三组文案(排盘器结果区那组不带:en 日主页不为它背简体字)
  const S = base.strings;
  return {
    lang, glossary, links, countryNames: base.countryNames, dayMasters,
    strings: { form: S.form, finder: S.finder, errors: S.errors },
  };
}

function escapeJsonString(s) {
  return JSON.stringify(s).replace(/[\u0080-\uffff]/g, (ch) =>
    `\\u${ch.charCodeAt(0).toString(16).padStart(4, "0")}`);
}

/** escapeKeys 递归生效:该对象及其所有下级对象的**键**里非 ASCII 写成 \uXXXX(值照常字面)。 */
function serializeValue(value, escapeKeys) {
  if (value === undefined) return undefined; // 与 JSON.stringify 同口径:undefined 的属性整个省略
  if (Array.isArray(value)) return `[${value.map((v) => serializeValue(v, escapeKeys) ?? "null").join(",")}]`;
  if (value !== null && typeof value === "object") {
    const entries = Object.entries(value)
      .filter(([, v]) => v !== undefined)
      .map(([k, v]) => `${escapeKeys ? escapeJsonString(k) : JSON.stringify(k)}:${serializeValue(v, escapeKeys)}`);
    return `{${entries.join(",")}}`;
  }
  return JSON.stringify(value);
}

/**
 * 数据岛 JSON 文本:确定性手写序列化(不用 JSON.stringify 的 replacer——它改不了键的写法)。
 * glossary 里 escapeKeyGroups 列出的组,键的非 ASCII 字符写成 \uXXXX(JSON.parse 后仍是原字,
 * 字体扫描器看到的只是 ASCII);strings 同理且递归(接口枚举键如 positions 的 时柱 不显示);
 * `<` 一律转义(set:html 不转义,</script> 序列会截断标签)。
 * 键序 = 对象字面量顺序(buildCalculatorData 的返回顺序),重跑逐字节相同。
 */
export function serializeCalculatorData(data) {
  const { escapeKeyGroups = [], glossary, dayMasters, strings, ...rest } = data;
  const groups = Object.entries(glossary).map(([group, table]) =>
    `${JSON.stringify(group)}:${serializeValue(table, escapeKeyGroups.includes(group))}`);
  const parts = [
    ...Object.entries(rest).map(([k, v]) => `${JSON.stringify(k)}:${serializeValue(v, false)}`),
    `"glossary":{${groups.join(",")}}`,
    ...(dayMasters ? [`"dayMasters":${serializeValue(dayMasters, false)}`] : []), // 键 = 天干字,页面显示 → 字面
    ...(strings ? [`"strings":${serializeValue(strings, true)}`] : []), // 值 = 页面显示;键(接口枚举)转义
  ];
  return `{${parts.join(",")}}`.replace(/</g, "\\u003c");
}

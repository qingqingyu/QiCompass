// 城市自动补全:搜索 / 解析 / 展示文案(TASK-45.2)。纯逻辑、零依赖、不碰 DOM——
// 浏览器脚本(scripts/calculator.ts)与 node 测试(tests/city-search.test.mjs)共用同一份。
//
// 排序与归一化照搬 iOS CitySearchEngine.swift(CitySearchEngine.swift 类注释的 Q6 公式),
// 三端(iOS / Python 复刻 tools/check_golden_queries.py / 这里)读同一份金标准
// tools/city-data/golden_queries.json——node 测试逐条比对,防两端排序漂移:
//   匹配质量(前缀 > 包含)> 人口降序 > 输入含汉字时中国城市优先 > geoname_id 升序(确定性)
// 归一化 = tools/build_city_db.py normalize_key 的 JS 复刻:NFC → NFKD → 去组合符号 →
// 小写(casefold 与 toLowerCase 的两处分歧 ß→ss / ς→σ 手工对齐,同 Swift)→ 只留字母数字。
//
// 数据是 tools/export_site_cities.py 的产物 site/src/data/cities.json(人口 ≥ 15 万 ∪ 全部首都,
// 首屏不加载):createCityIndex 把数组形态解成对象,tz_index 解回 IANA 名。
// 这里不做任何历法计算;UTC 偏移标签只是用平台 Intl 把 IANA 时区名换个写法给用户看。

/** 归一化键(与 build_city_db.normalize_key / Swift normalizeKey 同规则)。 */
export function normalizeKey(raw) {
  if (typeof raw !== "string") {
    throw new TypeError(`normalizeKey: expected a string, got ${typeof raw}`);
  }
  const nfkd = raw.normalize("NFC").normalize("NFKD");
  let s = "";
  for (const ch of nfkd) {
    if (/\p{M}/u.test(ch)) continue; // 组合符号(变音符等)≈ unicodedata.combining != 0
    s += ch;
  }
  return s
    .toLowerCase()
    .replace(/ß/g, "ss")
    .replace(/ς/g, "σ")
    .replace(/[^\p{L}\p{N}]+/gu, "");
}

/** 查询是否触发「中国城市优先」加权:含基本区汉字(U+4E00–U+9FFF,同 Swift isCJKIdeograph)。 */
export function queryPrefersChina(normalizedQuery) {
  return /[\u4e00-\u9fff]/.test(normalizedQuery);
}

/**
 * cities.json → 索引。结构异常显式抛错(数据是生成的,坏了该在导出侧修,不在这里兜)。
 * 返回 { cities, tz, countries }:cities 每项 { id, name, nameZh, cc, admin1, lat, lon, tz, pop, keys }。
 */
export function createCityIndex(data) {
  if (!data || typeof data !== "object" || !Array.isArray(data.cities) || !Array.isArray(data.tz)
      || !data.countries || typeof data.countries !== "object") {
    throw new Error("city-search: unexpected cities.json shape (needs cities[] / tz[] / countries{})");
  }
  const cols = data._meta?.columns;
  const expected = ["geoname_id", "name_en", "name_zh", "country_code", "admin1_en",
    "latitude", "longitude", "tz_index", "population", "search_keys"];
  if (!Array.isArray(cols) || cols.join() !== expected.join()) {
    throw new Error(`city-search: cities.json _meta.columns differs from the expected column order (${JSON.stringify(cols)}); update this module when the exporter changes the order`);
  }
  const cities = data.cities.map((row, i) => {
    if (!Array.isArray(row) || row.length !== expected.length) {
      throw new Error(`city-search: cities[${i}] is not a ${expected.length}-column array`);
    }
    const [id, name, nameZh, cc, admin1, lat, lon, tzIndex, pop, keys] = row;
    const tz = data.tz[tzIndex];
    if (typeof tz !== "string" || !Array.isArray(keys) || keys.length === 0) {
      throw new Error(`city-search: cities[${i}](${name}) has an out-of-range tz_index or no search keys`);
    }
    return { id, name, nameZh, cc, admin1, lat, lon, tz, pop, keys };
  });
  return { cities, tz: data.tz, countries: data.countries };
}

/** 排序键(四层,与 iOS RankedRecord.< 逐层一致)。 */
function rankOf(city, matchQuality, boostChina) {
  return [matchQuality, -city.pop, boostChina && city.cc !== "CN" ? 1 : 0, city.id];
}

function compareRank(a, b) {
  for (let i = 0; i < a.length; i += 1) {
    if (a[i] !== b[i]) return a[i] < b[i] ? -1 : 1;
  }
  return 0;
}

/**
 * 搜索:前缀匹配优先,不足再补包含匹配;同层按人口降序。空查询 → []。
 * limit 是返回上限(iOS 默认 30;网页列表取 8)。
 */
export function searchCities(index, rawQuery, limit = 8) {
  const key = normalizeKey(rawQuery);
  if (key === "") return [];
  const boostChina = queryPrefersChina(key);
  const prefix = [];
  const contains = [];
  for (const city of index.cities) {
    let isPrefix = false;
    let isContains = false;
    for (const k of city.keys) {
      if (k.startsWith(key)) { isPrefix = true; break; }
      if (!isContains && k.includes(key)) isContains = true;
    }
    if (isPrefix) prefix.push(city);
    else if (isContains) contains.push(city);
  }
  const all = [
    ...prefix.map((c) => [rankOf(c, 0, boostChina), c]),
    ...contains.map((c) => [rankOf(c, 1, boostChina), c]),
  ];
  all.sort((a, b) => compareRank(a[0], b[0]));
  return all.slice(0, Math.max(0, limit)).map((x) => x[1]);
}

/** 城市的国家英文名 / 简体名(cities.json countries 表:[en, zh]);缺表项显式报错。 */
export function countryOf(index, city) {
  const entry = index.countries[city.cc];
  if (!Array.isArray(entry) || entry.length !== 2) {
    throw new Error(`city-search: countries table lacks ${city.cc} (exported subset and country table out of sync?)`);
  }
  return { en: entry[0], zh: entry[1] };
}

const RESOLVE_CANDIDATES = 10; // 提示只在前若干名里挑(与列表上限同一量级;再往后用户也看不过来)

/**
 * 出生地文本三段拆解(从末尾数,不从开头数):placeLabels 的回显是「城市, 一级行政区, 国家」,而城市名
 * 本身可以含逗号(库里有 "Mianzhu, Deyang, Sichuan")——按开头取「第一段 = 城市」会把它劈坏。
 *   ≥3 段:最后一段 = 国家提示,倒数第二段 = 一级行政区提示,其余拼回查询词
 *   2 段:  最后一段 = 国家提示,其余拼回查询词(首页速填表单「City, Country」的提示写法)
 *   1 段:  整段是查询词,没有提示
 * 提示都归一化(与搜索键 / admin1 同一归一化);空串 = 没有这一段提示。
 */
export function splitPlaceText(text) {
  if (typeof text !== "string") return null;
  const parts = text.trim().split(",").map((part) => part.trim()).filter((part) => part !== "");
  if (parts.length === 0) return null;
  const country = parts.length >= 2 ? normalizeKey(parts[parts.length - 1]) : "";
  const admin1 = parts.length >= 3 ? normalizeKey(parts[parts.length - 2]) : "";
  const query = parts.slice(0, parts.length - (parts.length >= 3 ? 2 : parts.length >= 2 ? 1 : 0)).join(", ");
  return { query, country, admin1 };
}

/**
 * 解析自由文本为城市。三段写法「城市, 一级行政区, 国家」(表单回显 / 带参网址 c= 的形态)与
 * 两段写法「城市, 国家」(首页速填表单的提示)都认(拆法见 splitPlaceText):查询词搜城市,最后一段是
 * 国家提示(cities.json 国家表的英文名 / 简体名、页面数据岛的繁体名 countryNames[国家码]、或国家码,
 * 任一相等即可,不区分大小写),倒数第二段是一级行政区提示(英文,归一化后与城市的 admin1 相等)。
 * 提示只在前 RESOLVE_CANDIDATES 个结果里挑:国家 + 一级行政区都对上的优先,其次只对上国家的,再退回
 * 第一名——同名同国的城市(Springfield, Massachusetts / Springfield, Missouri 时区不同)靠一级行政区
 * 才分得开。没有任何结果 → null(调用方按「城市未选」处理)。
 * 返回 { city, exact }:exact = **没有歧义**——查询词的归一化键正好等于该城市某个搜索键(前缀 / 包含
 * 命中不算),且套上提示之后前 RESOLVE_CANDIDATES 个结果里叫这个名字的只有它这一座(只写 "London"
 * 有英国 / 加拿大两座,不算;写全 "Springfield, Massachusetts, United States" 才算)。排盘器据它
 * 决定从带参网址进来时能不能直接排:不 exact 就让用户从列表里选,不替人猜城市。同名同时区的
 * 候选(库里的别名键所致)不算歧义——盘面一样。
 */
export function resolvePlaceText(index, text, countryNames = {}) {
  const split = splitPlaceText(text);
  if (!split) return null;
  const { query, country: countryHint, admin1: admin1Hint } = split;
  const results = searchCities(index, query, RESOLVE_CANDIDATES);
  if (results.length === 0) return null;
  const inCountry = (c) => {
    const names = Object.values(countryOf(index, c)).map(normalizeKey);
    // 繁体国家名随页面数据岛来(回显「Beijing, Beijing, 中國」里的那一段),cities.json 的国家表没有它
    const hant = Object.hasOwn(countryNames, c.cc) ? countryNames[c.cc] : "";
    if (typeof hant === "string" && hant !== "") names.push(normalizeKey(hant));
    return names.includes(countryHint) || c.cc.toLowerCase() === countryHint;
  };
  // 提示圈定的范围:没有提示 = 全部结果;只有国家 = 该国的结果(对不上任何结果时退回全部);带一级行政区 = 那一座
  let scope = results;
  if (countryHint !== "") {
    const sameCountry = results.filter(inCountry);
    if (sameCountry.length > 0) scope = sameCountry;
  }
  if (admin1Hint !== "") {
    const sameAdmin1 = scope.find((c) => c.admin1 && normalizeKey(c.admin1) === admin1Hint);
    if (sameAdmin1) scope = [sameAdmin1];
  }
  const city = scope[0];
  const queryKey = normalizeKey(query);
  // 同名的候选里只有**时区不同**的才算歧义(排盘只取决于时区与经度):库里 Hong Kong Island 也挂着
  // hongkong 别名键,与 Hong Kong 同时区、经度只差 0.04°,盘面一样,不必让用户二选一
  const conflicting = scope.filter((c) => c.keys.includes(queryKey) && c.tz !== city.tz);
  return { city, exact: city.keys.includes(queryKey) && conflicting.length === 0 };
}

/** 经度展示("116.41°E" / "74.01°W");东经为正。 */
export function longitudeLabel(lon) {
  return `${Math.abs(lon).toFixed(2)}°${lon >= 0 ? "E" : "W"}`;
}

/**
 * IANA 时区名 → 当前 UTC 偏移标签("UTC+8" / "UTC−5:30" / "UTC+0"),用平台 Intl 取(只做展示,
 * 与排盘无关——后端按出生地时区自己解析偏移)。浏览器不支持 shortOffset(旧 Safari)时
 * 返回 null,调用方省略这一段;只接 RangeError(= 不支持 / 时区名非法),别的异常照常上抛。
 * ICU 对零偏移输出 "GMT"(没有符号与数字:伦敦冬季 / 阿克拉 / 雷克雅未克),同样给出 "UTC+0"。
 */
export function utcOffsetLabel(tz, now = new Date()) {
  let parts;
  try {
    parts = new Intl.DateTimeFormat("en", { timeZone: tz, timeZoneName: "shortOffset" })
      .formatToParts(now);
  } catch (e) {
    if (e instanceof RangeError) return null;
    throw e;
  }
  const name = parts.find((p) => p.type === "timeZoneName")?.value ?? "";
  if (name === "GMT") return "UTC+0";
  const m = name.match(/^GMT([+-]\d{1,2})(?::(\d{2}))?$/);
  if (!m) return null;
  const sign = m[1].startsWith("-") ? "−" : "+";
  const hours = m[1].slice(1);
  return `UTC${sign}${hours}${m[2] ? `:${m[2]}` : ""}`;
}

/**
 * 城市所属国家的展示名:en → countries 表的英文名;zh-hant → 繁体名表(页面数据岛,
 * CLDR zh-Hant,cities.json 不带繁体——字体子集要扫到它,所以随页面走)。
 * zh-hant 表缺该国家码 → 显式报错(页面数据岛必须覆盖导出子集里的全部国家码)。
 */
export function countryDisplayName(index, city, lang, countryNamesZhHant) {
  if (lang !== "en" && lang !== "zh-hant") {
    throw new Error(`countryDisplayName: language not registered: ${lang}`);
  }
  if (lang === "en") return countryOf(index, city).en;
  const hant = Object.hasOwn(countryNamesZhHant, city.cc) ? countryNamesZhHant[city.cc] : undefined;
  if (typeof hant !== "string" || hant === "") {
    throw new Error(`countryDisplayName: no zh-Hant country name for ${city.cc} (page data island does not cover every country code of the exported subset)`);
  }
  return hant;
}

/**
 * 列表行与表单回显用的文案:
 *   name    城市英文名(两种语言都用英文城市名:城市库没有繁体城市名,任务书 45.2 繁中页不显示简体)
 *   region  「一级行政区, 国家」(没有一级行政区的城市只给国家;城市国家 / GeoNames 的 .00 伪码)
 *   value   表单回显 "城市, 一级行政区, 国家"(iOS 表单回显口径是「城市, 国家」,网页多带
 *           一级行政区,同名城市要靠它区分;resolvePlaceText / splitPlaceText 从末尾拆这段回显)
 *   hint    列表行右侧小字 "UTC+8 · 116.41°E"(偏移标签取不到时只有经度)
 */
export function placeLabels(index, city, lang, countryNamesZhHant, now = new Date()) {
  const country = countryDisplayName(index, city, lang, countryNamesZhHant);
  const region = city.admin1 ? `${city.admin1}, ${country}` : country;
  const offset = utcOffsetLabel(city.tz, now);
  return {
    name: city.name,
    region,
    value: `${city.name}, ${region}`,
    hint: `${offset ? `${offset} · ` : ""}${longitudeLabel(city.lon)}`,
  };
}

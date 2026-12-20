// 「今天」的判定与窗口查找(官网首页今日条 / 辞典页六十甲子格今日标记共用)。
//
// 背景(2026-12-20 根治):今日条原为构建期写死(取 calendar.json 的 buildDay),
// 官网改成本机构建直传后没有每日重建,线上一直停在导出那天。现在页面把
// calendar.json 已含的 400 天窗口随 HTML 内联,浏览器按**东八区日历日**(与导出
// 锚点 12:00 +08:00 同口径)选条,覆盖构建期渲染;无 JS / 窗口缺失 / 日期不在
// 窗口内 → 保留构建日渲染(留痕,不静默编造)。
//
// 本文件只做「取哪一条」与打包校验,不做任何历法计算——数据全部来自构建期的
// calendar.json(tools/export_site_calendar.py,lunar_python + setSect(1))。
//
// 窗口形态:条目逐日连续,所以不存每条的日期——只存首日 key 与载荷数组,
// 下标 = 访客日期 − 首日 的天数差(纯日期算术)。构建期校验连续性,坏了就炸。

const DAY_MS = 24 * 60 * 60 * 1000;

/** 东八区偏移(中国无夏令时,固定 +8)。 */
export const CN_OFFSET_MS = 8 * 60 * 60 * 1000;

/** "YYYY-MM-DD" → 当天 00:00Z 的 Unix 毫秒(非法 → NaN)。 */
function utcDayMs(key) {
  return Date.parse(`${key}T00:00:00Z`);
}

/** 当天 00:00Z 的 Unix 毫秒 → "YYYY-MM-DD"。 */
function utcDayKey(ms) {
  return new Date(ms).toISOString().slice(0, 10);
}

/**
 * 某一时刻在东八区的日历日 key(YYYY-MM-DD)。
 * @param {number} [nowMs] Unix 毫秒;缺省取当前时间
 * @returns {string}
 */
export function todayKeyUTC8(nowMs = Date.now()) {
  return new Date(nowMs + CN_OFFSET_MS).toISOString().slice(0, 10);
}

/**
 * 构建期:把逐日连续的条目连同构建日打包成内联对象。fail-loud——条目必须非空、
 * 日期严格逐日连续、构建日在窗口内(与 calendar.ts todayEntry 的校验同口径,
 * 坏了在构建期就炸,不带着残缺窗口上线)。
 * @template T
 * @param {{ dates: readonly string[], entries: readonly (readonly T[])[], buildDay: string }} args
 *   dates[i] 是 entries[i] 的日期 key
 * @returns {{ s: string, n: number, b: string, d: readonly (readonly T[])[] }}
 *   s = 首日 key;n = 条数;b = 构建日(回落渲染用的那天);d = 载荷
 */
export function buildTodayWindow({ dates, entries, buildDay }) {
  if (!Array.isArray(entries) || entries.length === 0) {
    throw new Error("today-window: 窗口为空");
  }
  if (dates.length !== entries.length) {
    throw new Error(`today-window: 日期数 ${dates.length} ≠ 条目数 ${entries.length}`);
  }
  let prev = utcDayMs(dates[0]);
  if (Number.isNaN(prev)) throw new Error(`today-window: 首日非法 ${dates[0]}`);
  for (let i = 1; i < dates.length; i += 1) {
    const cur = utcDayMs(dates[i]);
    if (Number.isNaN(cur) || cur - prev !== DAY_MS) {
      throw new Error(`today-window: 窗口须逐日连续,第 ${i} 条 ${dates[i - 1]} → ${dates[i]}`);
    }
    prev = cur;
  }
  if (dayIndex(dates[0], buildDay) < 0 || dayIndex(dates[0], buildDay) >= entries.length) {
    throw new Error(`today-window: 构建日 ${buildDay} 不在窗口内`);
  }
  return { s: dates[0], n: entries.length, b: buildDay, d: entries };
}

/**
 * 日期 key 相对窗口首日的天数下标(可为负 / 超出窗口;非法日期 → NaN)。
 * @param {string} start 首日 key
 * @param {string} key
 * @returns {number}
 */
export function dayIndex(start, key) {
  return Math.round((utcDayMs(key) - utcDayMs(start)) / DAY_MS);
}

/**
 * 构建期护栏:窗口末日在 now 之后至少 minDays 天,否则构建失败——今日条的浏览器端
 * 重取全靠这段窗口,到期不重导 calendar.json 就会悄悄退回「停在构建日」的老问题,
 * 提前一个月在构建期喊出来。只在构建期调用(依赖墙钟,不进产物)。
 * @param {{ s: string, n: number }} win
 * @param {number} [nowMs]
 * @param {number} [minDays]
 * @returns {number} 剩余天数
 */
export function assertWindowRunway(win, nowMs = Date.now(), minDays = 30) {
  const endKey = utcDayKey(utcDayMs(win.s) + (win.n - 1) * DAY_MS);
  const left = dayIndex(todayKeyUTC8(nowMs), endKey);
  if (!(left >= minDays)) {
    throw new Error(
      `today-window: 窗口到 ${endKey} 只剩 ${left} 天(< ${minDays} 天),先跑 python3 tools/export_site_calendar.py 重导干支历数据`,
    );
  }
  return left;
}

/**
 * 内联进 <script type="application/json"> 前的转义:把 "<" 写成 \u003c 转义序列,
 * 防止数据里出现 "</script" 提前闭合脚本块。
 * @param {unknown} value
 * @returns {string}
 */
export function serializeForInlineJson(value) {
  return JSON.stringify(value).replace(/</g, "\\u003c");
}

/**
 * 访客「今天」(东八区)对应的窗口条目;窗口缺失 / 形状不对 / 日期不在窗口内 → null,
 * 调用方保留构建日渲染。不在窗口内时经 warn 留痕(默认 console.warn;测试注入)。
 * @template T
 * @param {{ s?: string, n?: number, b?: string, d?: readonly (readonly T[])[] } | null | undefined} win 内联窗口
 * @param {number} [nowMs]
 * @param {{ warn?: (message: string) => void }} [deps]
 * @returns {{ key: string, entry: readonly T[], isBuildDay: boolean } | null}
 */
export function pickToday(win, nowMs = Date.now(), { warn = (m) => console.warn(m) } = {}) {
  if (!win || typeof win.s !== "string" || !Array.isArray(win.d) || win.d.length === 0) return null;
  const key = todayKeyUTC8(nowMs);
  const idx = dayIndex(win.s, key);
  if (!(idx >= 0 && idx < win.d.length)) {
    const last = utcDayKey(utcDayMs(win.s) + (win.d.length - 1) * DAY_MS);
    warn(`[today] 访客日期 ${key} 不在窗口内(${win.s}…${last}),保留构建日 ${win.b} 的渲染`);
    return null;
  }
  return { key, entry: win.d[idx], isBuildDay: key === win.b };
}

// 今日条 / 六十甲子格今日标记的浏览器端刷新(2026-12-20 根治「今日条停在导出日」)。
//
// 页面在构建期把 calendar.json 的 400 天窗口内联成
// <script type="application/json" data-today-window="strip|grid">,这里按访客的
// 东八区日历日选条,用 textContent 覆盖构建期渲染(构建期渲染 = 无 JS 回落)。
// 不做历法计算,文案也全是构建期格式化好的;条目下标 = lib/today-window.mjs 的
// STRIP_FIELDS(唯一事实源),数据侧见 src/data/calendar.ts 的 stripRow* / todayGridWindow。
//
// 写成 .mjs(无 TS 语法)并把 document 做成可注入参数,是为了让 site/tests 用一个
// 查询替身就能直接导入跑 DOM 这一段(Node 23.5 的测试跑不进 .ts);页面侧照常经
// Astro 打包成模块脚本。
//
// 诊断文案一律英文:本文件会打进客户端脚本,中文字面量会被字体字集扫描
// (build_site_fonts / check_site_glyphs 规则 6)当成页面用字收进字体。
import { pickToday, STRIP_FIELDS } from "../lib/today-window.mjs";

/**
 * 窗口条目:若干字符串,下标 = STRIP_FIELDS(今日条)或 [日柱干支](六十甲子格)。
 * @typedef {readonly string[]} Entry
 */

/**
 * 内联窗口(构建期由 lib/today-window.mjs 的 buildTodayWindow 打包)。
 * @typedef {{ s: string, n: number, b: string, d: readonly Entry[] }} TodayWindow
 */

/**
 * 本模块用到的最小文档接口(浏览器里就是全局 document):querySelector 找内联窗口,
 * querySelectorAll 找钩子节点与今日标记格,节点按 HTMLElement 用(textContent / dataset /
 * classList)。测试注入替身,DOM 写入这一段因此有自动化用例。
 * @typedef {{
 *   querySelector(selector: string): HTMLElement | null,
 *   querySelectorAll(selector: string): NodeListOf<HTMLElement>,
 * }} DocumentLike
 */

/**
 * @param {string} scope "strip" | "grid"
 * @param {DocumentLike} doc
 * @returns {TodayWindow | null}
 */
function readWindow(scope, doc) {
  const node = doc.querySelector(`script[type="application/json"][data-today-window="${scope}"]`);
  if (!node) {
    // 刷新脚本与内联窗口写在同一个模板里,节点缺失 = 模板被改坏,不能悄悄当没事
    console.warn(`[today] inline window "${scope}" not found on this page`);
    return null;
  }
  try {
    return JSON.parse(node.textContent ?? "");
  } catch (error) {
    console.error(`[today] failed to parse the inline window "${scope}"`, error);
    return null;
  }
}

/**
 * 条目必须是恰好 arity 个字符串的数组;不是就整条拒收(宁可停在构建日,也不把半截数据写上页面)。
 * @param {unknown} value
 * @param {number} arity
 * @returns {value is Entry}
 */
function isEntry(value, arity) {
  return Array.isArray(value) && value.length === arity && value.every((v) => typeof v === "string");
}

/**
 * 首页今日条:选到条目才改 DOM;返回是否真的写了页面。
 * 读不到窗口 / 访客日期不在窗口内 / 条目被拒 / 页面上一个钩子都没有 → 不动 DOM、返回 false
 * (各自已 console 留痕)。繁中腿不挂英文节气名钩子,属正常,少几个钩子不算失败。
 * @param {number} [nowMs]
 * @param {DocumentLike} [doc]
 * @returns {boolean}
 */
export function refreshTodayStrip(nowMs = Date.now(), doc = document) {
  const win = readWindow("strip", doc);
  if (!win) return false;
  const picked = pickToday(win, nowMs);
  if (!picked) return false;
  const values = picked.entry;
  if (!isEntry(values, STRIP_FIELDS.length)) {
    console.warn(`[today] strip entry for ${picked.key} is malformed; keeping the build-day render`);
    return false;
  }
  let written = 0;
  for (const [i, field] of STRIP_FIELDS.entries()) {
    for (const el of doc.querySelectorAll(`[data-today-scope="strip"] [data-today="${field}"]`)) {
      el.textContent = values[i];
      written += 1;
    }
  }
  // 一个钩子都没写 = 模板被改坏;返回 true 会把「什么都没发生」伪装成成功
  if (written === 0) {
    console.warn("[today] no data-today hook found on this page; keeping the build-day render");
    return false;
  }
  // 留痕:实际显示的是哪一天(与 data-today-window 的 b 不同即说明发生过覆盖)
  for (const el of doc.querySelectorAll('[data-today-scope="strip"]')) {
    el.setAttribute("data-today-key", picked.key);
  }
  return true;
}

/**
 * 六十甲子格今日标记 + 表头「今日日柱」:窗口条目 = [日柱干支]。
 * 读不到窗口 / 访客日期不在窗口内 / 条目被拒 / 页面上没有网格或格子里没有该日柱 →
 * 不动 DOM、返回 false(各自已 console 留痕)——与其他降级同一口径:宁可停在构建日,
 * 也不留下半截状态。
 * @param {number} [nowMs]
 * @param {DocumentLike} [doc]
 * @returns {boolean}
 */
export function refreshTodayGrid(nowMs = Date.now(), doc = document) {
  const win = readWindow("grid", doc);
  if (!win) return false;
  const picked = pickToday(win, nowMs);
  if (!picked) return false;
  if (!isEntry(picked.entry, 1)) {
    console.warn(`[today] grid entry for ${picked.key} is malformed; keeping the build-day render`);
    return false;
  }
  const gz = picked.entry[0];
  const grids = Array.from(doc.querySelectorAll("[data-today-grid]"), (grid) => {
    /** @type {HTMLElement[]} */
    const cells = Array.from(grid.querySelectorAll(".cell[data-gz]"));
    return { cells };
  });
  // 先核一遍再动,免得标记清空、表头却照写:页面上得有网格,且日柱必在六十甲子表里
  if (grids.length === 0 || grids.some(({ cells }) => !cells.some((cell) => cell.dataset.gz === gz))) {
    console.warn(`[today] the Jiazi grid is missing or has no cell for day pillar ${gz}; keeping the build-day render`);
    return false;
  }
  for (const { cells } of grids) {
    for (const cell of cells) cell.classList.toggle("today", cell.dataset.gz === gz);
  }
  // 表头「今日日柱」文案在页面模板里(不在本组件内),全页按 data-today="gz" 找
  for (const el of doc.querySelectorAll('[data-today="gz"]')) el.textContent = gz;
  return true;
}

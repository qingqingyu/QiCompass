// 今日条 / 六十甲子格今日标记的浏览器端刷新(2026-12-20 根治「今日条停在导出日」)。
//
// 页面在构建期把 calendar.json 的 400 天窗口内联成
// <script type="application/json" data-today-window="strip|grid">,这里按访客的
// 东八区日历日选条,用 textContent 覆盖构建期渲染(构建期渲染 = 无 JS 回落)。
// 不做历法计算,文案也全是构建期格式化好的;字段下标契约见
// src/data/calendar.ts 的 todayStripWindow* / todayGridWindow。
import { pickToday } from "../lib/today-window.mjs";

type Entry = readonly string[];
interface TodayWindow {
  /** 首日 key;条目逐日连续,下标 = 访客日期 − 首日 */
  s: string;
  b: string;
  d: Entry[];
}

/** 今日条各字段在窗口条目里的顺序(与 calendar.ts 的 TodayStripEntry 一一对应)。 */
const STRIP_FIELDS = [
  "date", // 0 日期文案
  "y", // 1 年柱
  "m", // 2 月柱
  "d", // 3 日柱
  "lunar", // 4 农历文案
  "jq", // 5 节气(中文)
  "jqEn", // 6 节气英文(zh-hant 腿为空串,模板不挂节点)
  "nj", // 7 下一节气(中文;英文腿也只显示中文名)
  "nd", // 8 下一节气日期文案
] as const;

function readWindow(scope: string): TodayWindow | null {
  const node = document.querySelector<HTMLScriptElement>(
    `script[type="application/json"][data-today-window="${scope}"]`,
  );
  if (!node) return null;
  try {
    return JSON.parse(node.textContent ?? "") as TodayWindow;
  } catch (error) {
    console.error("[today] 内联窗口 JSON 解析失败", error);
    return null;
  }
}

/** 首页今日条:选到条目才改 DOM;返回是否命中窗口。 */
export function refreshTodayStrip(nowMs: number = Date.now()): boolean {
  const picked = pickToday(readWindow("strip"), nowMs);
  if (!picked) return false;
  const values = picked.entry;
  STRIP_FIELDS.forEach((field, i) => {
    const value = values[i] ?? "";
    document
      .querySelectorAll<HTMLElement>(`[data-today-scope="strip"] [data-today="${field}"]`)
      .forEach((el) => {
        el.textContent = value;
      });
  });
  // 留痕:实际显示的是哪一天(与 data-today-window 的 b 不同即说明发生过覆盖)
  document
    .querySelectorAll<HTMLElement>('[data-today-scope="strip"]')
    .forEach((el) => el.setAttribute("data-today-key", picked.key));
  return true;
}

/** 六十甲子格今日标记 + 表头「今日日柱」:窗口条目 = [日柱干支]。 */
export function refreshTodayGrid(nowMs: number = Date.now()): boolean {
  const picked = pickToday(readWindow("grid"), nowMs);
  if (!picked) return false;
  const gz = picked.entry[0];
  document.querySelectorAll<HTMLElement>("[data-today-grid]").forEach((grid) => {
    let matched = false;
    grid.querySelectorAll<HTMLElement>(".cell[data-gz]").forEach((cell) => {
      const hit = cell.dataset.gz === gz;
      cell.classList.toggle("today", hit);
      if (hit) matched = true;
    });
    if (!matched) console.warn(`[today] 甲子格里没有日柱 ${gz} 的格子`);
  });
  // 表头「今日日柱」文案在页面模板里(不在本组件内),全页按 data-today="gz" 找
  document
    .querySelectorAll<HTMLElement>('[data-today="gz"]')
    .forEach((el) => {
      el.textContent = gz;
    });
  return true;
}

// 命书捌章清单(App 深度解析的八章;TASK-45.3 起为单一事实源)。
// 消费方:/app 页(App 介绍)、排盘器结果区的「The reading」锁框(设计稿 calculator.html 的
// reading 清单)。此前两份各写一遍(en/app.astro 与 zh-hant/app.astro 的页面常量),排盘器
// 再抄第三份就漂了——章名与「前两章免费 / 其余一次性解锁」的标记只在这里改。
// 章号(壹–捌)由消费方按语言从 numerals.mjs 取,与这里的顺序一一对应(长度不符调用方抛错)。
// 口径(DESIGN.md / MONETIZATION.md):第 1–2 章免费,第 3–8 章一次性解锁;不写订阅。

export const CHAPTERS = {
  en: [
    { name: "Your main thread", note: "Free in the app" },
    { name: "Native talents", note: "Free in the app" },
    { name: "High gear vs. low gear", note: "One-time unlock", locked: true },
    { name: "Operating manual", note: "One-time unlock", locked: true },
    { name: "Energy curve", note: "One-time unlock", locked: true },
    { name: "How you make money", note: "One-time unlock", locked: true },
    { name: "Upgrade path", note: "One-time unlock", locked: true },
    { name: "Field manual — the next 90 days", note: "One-time unlock", locked: true },
  ],
  "zh-hant": [
    { name: "人生主線", note: "App 內免費" },
    { name: "原生天賦", note: "App 內免費" },
    { name: "高檔與低檔", note: "一次性解鎖", locked: true },
    { name: "操作手冊", note: "一次性解鎖", locked: true },
    { name: "能量曲線", note: "一次性解鎖", locked: true },
    { name: "你怎麼賺錢", note: "一次性解鎖", locked: true },
    { name: "升級路徑", note: "一次性解鎖", locked: true },
    { name: "實戰手冊——未來九十天", note: "一次性解鎖", locked: true },
  ],
};

/** 按语言取章名 + 章号(numerals 的 大写数字,顺序一一对应;长度不符显式抛错)。 */
export function chaptersWithNumerals(lang, numerals) {
  const list = CHAPTERS[lang];
  if (!list) throw new Error(`chapters.mjs: 语言未登记 ${lang}`);
  if (!Array.isArray(numerals) || numerals.length !== list.length) {
    throw new Error(`chapters.mjs(${lang}): numerals ${numerals?.length} 项 ≠ 章名表 ${list.length} 项——numerals.mjs 与 CHAPTERS 必须同步改`);
  }
  return list.map((chapter, i) => ({ ...chapter, numeral: numerals[i] }));
}

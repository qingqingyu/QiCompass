// numerals.mjs 的类型声明(裸 Node 与 Vite 共用一份实现,TS 侧经此拿到类型)。

/** 大写数字壹–捌,按语言腿取简/繁(zh-hant 用 貳/參/陸,en 腿简体)。 */
export function numerals(lang: 'en' | 'zh-hant'): string[];

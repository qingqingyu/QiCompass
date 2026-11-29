// 十神页模板的确定性常量(古典子平通识 + lunar_python SHI_SHEN 权威表核对,
// 与 backend 引擎同源;S07 批次三恢复 S03 时删掉的 tenGodFromPair,现按消费方
// 需要重立全量)。译名一律走 terms.json,这里只放事实与展示推导,
// 不做任何命理判断——喜忌/旺弱仍属 App 引擎与付费内容。
// 表内容正确性由 site/tests/test-tengods.mjs 从五行生克 + 阴阳规则独立重推导锁定。

/** 十神速查序(传统子平序;偏官=七杀同页,不单列)。 */
export const TEN_GOD_ORDER = [
  "比肩", "劫财", "食神", "伤官", "偏财", "正财", "正官", "七杀", "正印", "偏印",
];

/** 五族分组(知识库 rail 与 Library 的十神分组同口径)。 */
export const GOD_FAMILY = [
  { key: "companions", gods: ["比肩", "劫财"] },
  { key: "output", gods: ["食神", "伤官"] },
  { key: "wealth", gods: ["偏财", "正财"] },
  { key: "officer", gods: ["正官", "七杀"] },
  { key: "resource", gods: ["正印", "偏印"] },
];

/** 关系定义(相对日主):五行方向 + 是否同阴阳。
 *  偏/七杀/食神/比肩 = 同阴阳;正X/伤官/劫财 = 异阴阳(子平命名通则)。 */
export const GOD_RELATION = {
  比肩: { relation: "peer", samePolarity: true },
  劫财: { relation: "peer", samePolarity: false },
  食神: { relation: "output", samePolarity: true },
  伤官: { relation: "output", samePolarity: false },
  偏财: { relation: "wealth", samePolarity: true },
  正财: { relation: "wealth", samePolarity: false },
  正官: { relation: "officer", samePolarity: false },
  七杀: { relation: "officer", samePolarity: true },
  正印: { relation: "resource", samePolarity: false },
  偏印: { relation: "resource", samePolarity: true },
};

/** 十神产生干(日主 → 该神所在天干);逐项取自 lunar_python 1.4.8
 *  LunarUtil.SHI_SHEN 全 100 项权威表(2026-11-29 导出核对),
 *  site/tests/test-tengods.mjs 按五行生克 + 阴阳独立重推导全量断言。 */
export const TEN_GOD_STEMS = {
  比肩: { 甲: "甲", 乙: "乙", 丙: "丙", 丁: "丁", 戊: "戊", 己: "己", 庚: "庚", 辛: "辛", 壬: "壬", 癸: "癸" },
  劫财: { 甲: "乙", 乙: "甲", 丙: "丁", 丁: "丙", 戊: "己", 己: "戊", 庚: "辛", 辛: "庚", 壬: "癸", 癸: "壬" },
  食神: { 甲: "丙", 乙: "丁", 丙: "戊", 丁: "己", 戊: "庚", 己: "辛", 庚: "壬", 辛: "癸", 壬: "甲", 癸: "乙" },
  伤官: { 甲: "丁", 乙: "丙", 丙: "己", 丁: "戊", 戊: "辛", 己: "庚", 庚: "癸", 辛: "壬", 壬: "乙", 癸: "甲" },
  偏财: { 甲: "戊", 乙: "己", 丙: "庚", 丁: "辛", 戊: "壬", 己: "癸", 庚: "甲", 辛: "乙", 壬: "丙", 癸: "丁" },
  正财: { 甲: "己", 乙: "戊", 丙: "辛", 丁: "庚", 戊: "癸", 己: "壬", 庚: "乙", 辛: "甲", 壬: "丁", 癸: "丙" },
  正官: { 甲: "辛", 乙: "庚", 丙: "癸", 丁: "壬", 戊: "乙", 己: "甲", 庚: "丁", 辛: "丙", 壬: "己", 癸: "戊" },
  七杀: { 甲: "庚", 乙: "辛", 丙: "壬", 丁: "癸", 戊: "甲", 己: "乙", 庚: "丙", 辛: "丁", 壬: "戊", 癸: "己" },
  正印: { 甲: "癸", 乙: "壬", 丙: "乙", 丁: "甲", 戊: "丁", 己: "丙", 庚: "己", 辛: "戊", 壬: "辛", 癸: "庚" },
  偏印: { 甲: "壬", 乙: "癸", 丙: "甲", 丁: "乙", 戊: "丙", 己: "丁", 庚: "戊", 辛: "己", 壬: "庚", 癸: "辛" },
};

/** 同族另一神(正官↔七杀 / 食神↔伤官 / …)。 */
export function godSibling(god) {
  for (const fam of GOD_FAMILY) {
    const hit = fam.gods.find((g) => g !== god);
    if (fam.gods.includes(god)) return hit;
  }
  throw new Error(`godSibling: 非十神输入 ${god}`);
}

/** 十神列表前驱/后继(环形:偏印 → 比肩)。 */
export function godNeighbor(god, delta) {
  const idx = TEN_GOD_ORDER.indexOf(god);
  if (idx === -1) throw new Error(`godNeighbor: 非十神输入 ${god}`);
  // 双取模:JS % 保留被除数符号,单 +10 只护住 delta ≥ -10;大步长会得负下标
  return TEN_GOD_ORDER[((idx + delta) % 10 + 10) % 10];
}

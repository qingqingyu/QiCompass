// 十神查表正确性锁(S07 批次三):TEN_GOD_STEMS 全 100 项从五行生克 + 阴阳
// 规则独立重推导,与 lunar_python SHI_SHEN 权威表导出的嵌入值逐项断言——
// 手抄 100 项的笔误在这里拦,不在上线后拦。
// 另锁「内容页手写十神表 ↔ 权威表」:md 章壹的 10 行产生干表格是用户实际
// 看到的数据,手抄无对账 = 权威表白锁——逐格对 TEN_GOD_STEMS 断言。
// 运行:node --test site/tests/test-tengods.mjs(或随全量 node --test 跑)
import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import {
  TEN_GOD_ORDER, GOD_FAMILY, GOD_RELATION, TEN_GOD_STEMS,
  godSibling, godNeighbor,
} from "../src/lib/tengods.mjs";
import { STEM_ORDER, STEM_ELEMENT } from "../src/lib/daymaster.mjs";

const terms = JSON.parse(
  readFileSync(join(dirname(fileURLToPath(import.meta.url)), "..", "src", "data", "terms.json"), "utf8"),
);

// 五行生克(展示层复述古典通识;引擎侧同规则在 backend)
const PRODUCES = { 木: "火", 火: "土", 土: "金", 金: "水", 水: "木" };
const CONTROLS = { 木: "土", 土: "水", 水: "火", 火: "金", 金: "木" };
const ELEMENT_STEMS = { 木: ["甲", "乙"], 火: ["丙", "丁"], 土: ["戊", "己"], 金: ["庚", "辛"], 水: ["壬", "癸"] };
const YANG = new Set(["甲", "丙", "戊", "庚", "壬"]);

// 由关系推导目标五行
function targetElement(relation, dayEl) {
  switch (relation) {
    case "peer": return dayEl;
    case "output": return PRODUCES[dayEl];   // 我生
    case "wealth": return CONTROLS[dayEl];    // 我剋
    case "officer": return Object.keys(CONTROLS).find((k) => CONTROLS[k] === dayEl); // 剋我
    case "resource": return Object.keys(PRODUCES).find((k) => PRODUCES[k] === dayEl); // 生我
    default: throw new Error(`未知关系 ${relation}`);
  }
}

test("TEN_GOD_STEMS 全 100 项与五行生克+阴阳推导一致", () => {
  for (const [god, def] of Object.entries(GOD_RELATION)) {
    for (const day of STEM_ORDER) {
      const dayEl = STEM_ELEMENT[day];
      const el = targetElement(def.relation, dayEl);
      const [yangStem, yinStem] = ELEMENT_STEMS[el];
      // samePolarity=true 取与日主同阴阳的干;false 取异阴阳
      const expected = (YANG.has(day) === YANG.has(yangStem)) === def.samePolarity ? yangStem : yinStem;
      assert.equal(TEN_GOD_STEMS[god][day], expected,
        `${god}/${day}: 表值 ${TEN_GOD_STEMS[god][day]} ≠ 推导 ${expected}(${el} 族,同阴阳=${def.samePolarity})`);
    }
  }
});

test("五族分组 = 十神全覆盖且不重叠", () => {
  const all = GOD_FAMILY.flatMap((f) => f.gods);
  assert.equal(new Set(all).size, 10);
  assert.deepEqual([...all].sort(), [...TEN_GOD_ORDER].sort());
});

test("godSibling 同族配对(正官↔七杀 等)", () => {
  assert.equal(godSibling("正官"), "七杀");
  assert.equal(godSibling("七杀"), "正官");
  assert.equal(godSibling("食神"), "伤官");
  assert.equal(godSibling("偏印"), "正印");
  for (const god of TEN_GOD_ORDER) {
    assert.equal(godSibling(godSibling(god)), god);
  }
});

test("godNeighbor 环形(偏印→比肩;非法输入抛错)", () => {
  assert.equal(godNeighbor("偏印", 1), "比肩");
  assert.equal(godNeighbor("比肩", -1), "偏印");
  // 大步长跨环也不许出负下标(JS % 带符号,-11 ≡ 9 (mod 10))
  assert.equal(godNeighbor("比肩", -11), "偏印");
  assert.equal(godNeighbor("比肩", 21), "劫财");
  assert.throws(() => godNeighbor("偏官", 1), /非十神输入/);
});

// ---- 内容页手写十神表 ↔ 权威表对账(S07 批次三 review 补)----
// 用户看到的产生干表格手写在 md 章壹里;权威表只被上一条测试锁「表↔五行生克」,
// 没人对账 md 抄写。这里逐格断言,顺手校验拉丁标签与 terms.json 一致
// (防「Geng Metal 庚」式标签错配)。
const CONTENT_DIR = join(dirname(fileURLToPath(import.meta.url)), "..", "src", "content", "ten-gods");
const STEM_EN = Object.fromEntries(Object.entries(terms.groups.heavenlyStems).map(([k, v]) => [k, v.en]));
const ELEMENT_EN = Object.fromEntries(Object.entries(terms.groups.fiveElements).map(([k, v]) => [k, v.en]));

/** 收集 {lang}/{slug}.md 全部条目:frontmatter god + 章壹表格行。 */
function collectContentPages() {
  const out = [];
  for (const lang of readdirSync(CONTENT_DIR, { withFileTypes: true })) {
    if (!lang.isDirectory()) continue; // 跳过 .gitkeep 等散文件
    const langDir = join(CONTENT_DIR, lang.name);
    for (const f of readdirSync(langDir)) {
      if (!f.endsWith(".md")) continue;
      const text = readFileSync(join(langDir, f), "utf8");
      const god = /^god:\s*(\S+)$/m.exec(text)?.[1];
      if (!god) throw new Error(`${lang}/${f}: frontmatter 缺 god,无法对账十神表`);
      out.push({ file: `${lang}/${f}`, god, text });
    }
  }
  return out;
}

test("内容页十神表逐格 = TEN_GOD_STEMS(章壹 10 行全覆盖,拉丁标签与 terms.json 一致)", () => {
  const pages = collectContentPages();
  assert.ok(pages.length > 0, "ten-gods 内容目录为空——对账无从谈起,先写内容");
  // 行形制两套:en 腿 `| [Jia Wood 甲](…,"future" 可选) | Geng Metal 庚 |`;
  // zh-hant 腿 `| [甲木](…) | 庚金 |`(zh 腿无拉丁标签,只对账干)
  const ROW_EN = /\|\s*\[([A-Za-z]+) (\w+) ([甲乙丙丁戊己庚辛壬癸])\]\([^)]*\)\s*\|([^|]+)\|/g;
  const ROW_ZH = /\|\s*\[([甲乙丙丁戊己庚辛壬癸])[木火土金水]\]\([^)]*\)\s*\|([^|]+)\|/g;
  for (const page of pages) {
    const rows = [
      ...[...page.text.matchAll(ROW_EN)].map((m) => ({ dayZh: m[3], cell: m[4], dayLabel: `${m[1]} ${m[2]}` })),
      ...[...page.text.matchAll(ROW_ZH)].map((m) => ({ dayZh: m[1], cell: m[2], dayLabel: null })),
    ];
    assert.equal(rows.length, 10, `${page.file}: 章壹表格应为 10 行(实得 ${rows.length};行形制改了请同步本测试的 ROW 正则)`);
    const seenDays = new Set();
    for (const { dayZh, cell, dayLabel } of rows) {
      assert.ok(!seenDays.has(dayZh), `${page.file}: 日主 ${dayZh} 重复出现`);
      seenDays.add(dayZh);
      let targetZh;
      let targetLabel = null;
      if (dayLabel) {
        const m = /^\s*([A-Za-z]+) (\w+) ([甲乙丙丁戊己庚辛壬癸])\s*$/.exec(cell);
        assert.ok(m, `${page.file}: 目标格「${cell.trim()}」不是「<en> <element> <干>」形制`);
        targetZh = m[3];
        targetLabel = `${m[1]} ${m[2]}`;
      } else {
        const m = /^\s*([甲乙丙丁戊己庚辛壬癸])[木火土金水]\s*$/.exec(cell);
        assert.ok(m, `${page.file}: 目标格「${cell.trim()}」不是「<干><五行>」形制`);
        targetZh = m[1];
      }
      // 拉丁标签 ↔ terms.json(仅 en 行有;日主列 + 目标列)
      if (dayLabel) {
        assert.equal(dayLabel, `${STEM_EN[dayZh]} ${ELEMENT_EN[STEM_ELEMENT[dayZh]]}`,
          `${page.file}: 日主 ${dayZh} 标签「${dayLabel}」与 terms.json 不符`);
      }
      if (targetLabel) {
        assert.equal(targetLabel, `${STEM_EN[targetZh]} ${ELEMENT_EN[STEM_ELEMENT[targetZh]]}`,
          `${page.file}: 目标 ${targetZh} 标签「${targetLabel}」与 terms.json 不符`);
      }
      // 权威表对账(核心)
      assert.equal(targetZh, TEN_GOD_STEMS[page.god][dayZh],
        `${page.file}: ${dayZh} 的${page.god}表值 ${targetZh} ≠ 权威表 ${TEN_GOD_STEMS[page.god][dayZh]}`);
    }
  }
});

// Library 页结构化数据与描述(TASK-39.5)的产物断言 + library-jsonld.mjs 单元用例。
// 产物口径:DefinedTermSet 的词条集合 == 页面上真实 <a> 词条(day-master / ten-gods /
// elements / stars 的可达链接),灰显词条不列;每个已上线词条的 name / alternateName 逐条
// 等于「本页语言显示名 / 另一种写法」(TERMS 表,2026-12-17 总 review 补:此前只断言非空且
// 两者不同,把 en 的 alternateName 改成「甲」、繁中的改成「Jia」照样全绿);meta description
// == CollectionPage.description(同一句)。
// 另锁「分区已上线」两侧口径一致:gen-llms 传 dist 可收录页路径、Library 页传可达路由全集
// (sections.mjs 的 sectionIsLive 文档写了两者何时等价、预览构建的唯一分叉)。
// 运行:node --test site/tests/library-jsonld.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { libraryDescription, pickDescription, definedTermSetNode } from "../src/lib/library-jsonld.mjs";
import { SECTIONS, liveSections, sectionIsLive } from "../src/lib/sections.mjs";
import { knownReachableRoutes } from "../src/data/reachability.mjs";

const DOMAIN = "https://knowfate.app";
const distDir = new URL("../dist/", import.meta.url);
const hasDist = existsSync(distDir);

// 已上线词条的三种写法:[路径(不带语言段), 英文, en 页 alternateName(简体汉字), 繁中页显示名]。
// en 页 name = 英文、alternateName = 简体汉字(页面数组自带的 .zh);繁中页 name = 繁中显示名、
// alternateName = 英文(日主由 terms.json 的天干 en + 五行 en 拼出,页面数组不带)。
// 五行 / 神煞上线后在这里补行(表外的词条只查非空且两种写法不同)。
const TERMS = [
  ["day-master/jia-wood", "Jia Wood", "甲木", "甲木"],
  ["day-master/yi-wood", "Yi Wood", "乙木", "乙木"],
  ["day-master/bing-fire", "Bing Fire", "丙火", "丙火"],
  ["day-master/ding-fire", "Ding Fire", "丁火", "丁火"],
  ["day-master/wu-earth", "Wu Earth", "戊土", "戊土"],
  ["day-master/ji-earth", "Ji Earth", "己土", "己土"],
  ["day-master/geng-metal", "Geng Metal", "庚金", "庚金"],
  ["day-master/xin-metal", "Xin Metal", "辛金", "辛金"],
  ["day-master/ren-water", "Ren Water", "壬水", "壬水"],
  ["day-master/gui-water", "Gui Water", "癸水", "癸水"],
  ["ten-gods/companion", "Companion", "比肩", "比肩"],
  ["ten-gods/rob-wealth", "Rob Wealth", "劫财", "劫財"],
  ["ten-gods/eating-god", "Eating God", "食神", "食神"],
  ["ten-gods/hurting-officer", "Hurting Officer", "伤官", "傷官"],
  ["ten-gods/indirect-wealth", "Indirect Wealth", "偏财", "偏財"],
  ["ten-gods/direct-wealth", "Direct Wealth", "正财", "正財"],
  ["ten-gods/seven-killings", "Seven Killings", "七杀", "七殺"],
  ["ten-gods/direct-officer", "Direct Officer", "正官", "正官"],
  ["ten-gods/indirect-resource", "Indirect Resource", "偏印", "偏印"],
  ["ten-gods/direct-resource", "Direct Resource", "正印", "正印"],
];

function jsonldNodes(html) {
  const nodes = [];
  for (const m of html.matchAll(/<script type="application\/ld\+json"[^>]*>([\s\S]*?)<\/script>/g)) {
    const d = JSON.parse(m[1]);
    nodes.push(...(d["@graph"] ?? [d]));
  }
  return nodes;
}

/** 页面上真实出链的词条(链接形态的 lib-item;灰显的 div.not-launched 不算)。 */
function anchorTermUrls(html) {
  const urls = new Set();
  for (const m of html.matchAll(/<a class="[^"]*lib-item[^"]*" href="([^"]+)"/g)) urls.add(m[1]);
  return urls;
}

// 单遍还原 HTML 实体(term-cards.test.mjs 同款:两段式替换会把「&#65;」这类字面
// 数值实体二次还原,故合并成一个正则一次走完)。meta 的 content 是 Astro 转义态、
// JSON-LD 是原文,比较与分带测量都必须在还原后(check_site_seo.py 规则 2 按
// unescape 后的值计)。
function unescapeEntities(s) {
  return s.replace(/&(?:amp|lt|gt|quot|apos|#[0-9]+|#[xX][0-9a-fA-F]+);/g, (e) => {
    switch (e) {
      case "&amp;": return "&";
      case "&lt;": return "<";
      case "&gt;": return ">";
      case "&quot;": return '"';
      case "&apos;": return "'";
      default: {
        const body = e.slice(2, -1);
        const cp = body.startsWith("x") || body.startsWith("X")
          ? parseInt(body.slice(1), 16)
          : parseInt(body, 10);
        return String.fromCodePoint(cp);
      }
    }
  });
}

/** dist 里可收录页的 canonical 路径(gen-llms.mjs 的输入:robots 含 noindex 的页不进)。 */
function indexableDistPaths() {
  const paths = new Set();
  const distPath = fileURLToPath(distDir);
  (function walk(dir) {
    for (const ent of readdirSync(dir, { withFileTypes: true })) {
      const p = `${dir}/${ent.name}`;
      if (ent.isDirectory()) {
        walk(p);
      } else if (ent.name.endsWith(".html")) {
        const html = readFileSync(p, "utf-8");
        if (/<meta name="robots" content="[^"]*noindex/.test(html)) continue;
        const canonical = html.match(/<link rel="canonical" href="([^"]*)"/)?.[1];
        assert.ok(canonical, `${p} 无 canonical`);
        paths.add(new URL(canonical).pathname.replace(/\/+$/, "") || "/");
      }
    }
  })(distPath);
  return paths;
}

for (const lang of ["en", "zh-hant"]) {
  test(`[${lang}] dist:DefinedTermSet 词条集合 == 页面真实 <a> 词条,灰显不列;name / alternateName 逐条等于两种写法`, () => {
    if (!hasDist) return; // 未构建时跳过(与 term-cards.test.mjs 同口径;构建链始终盯着真实产物)
    const html = readFileSync(new URL(`../dist/${lang}/library.html`, import.meta.url), "utf-8");
    const set = jsonldNodes(html).find((n) => n["@type"] === "DefinedTermSet");
    assert.ok(set, "DefinedTermSet 节点缺失");
    assert.ok(typeof set.name === "string" && set.name.length > 0, "DefinedTermSet 缺 name(集合标题)");
    const terms = set.hasDefinedTerm;
    assert.ok(terms.length >= 20, `词条数 ${terms.length} 应 ≥ 20(日主 10 + 十神 10)`);
    const anchors = anchorTermUrls(html);
    const listed = new Set(terms.map((t) => new URL(t.url).pathname));
    assert.deepEqual(listed, anchors);
    const byPath = new Map(terms.map((t) => [new URL(t.url).pathname, t]));
    const setUrl = `${DOMAIN}/${lang}/library`;
    for (const t of terms) {
      assert.ok(t.name && t.alternateName && t.name !== t.alternateName, `词条缺 name/alternateName:${t.name}`);
      assert.equal(t.inDefinedTermSet, setUrl);
    }
    // 逐条写法锁:页面把 alternateName 拼坏(少五行字 / 少英文单词)时这里红,而不是靠肉眼读 JSON-LD
    let checked = 0;
    for (const [suffix, en, sc, hant] of TERMS) {
      const path = `/${lang}/${suffix}`;
      if (!anchors.has(path)) continue; // 未上线(灰显)的不列,与页面一致;总数下限上面已断言
      const [name, alternateName] = lang === "en" ? [en, sc] : [hant, en];
      assert.deepEqual(byPath.get(path), {
        "@type": "DefinedTerm",
        name,
        alternateName,
        url: DOMAIN + path,
        inDefinedTermSet: setUrl,
      }, `${lang} ${path} 的词条写法`);
      checked += 1;
    }
    assert.equal(checked, 20, `${lang} 页应有 20 个已上线词条逐条核对(实际 ${checked})`);
  });

  test(`[${lang}] dist:meta description == CollectionPage.description(同一句)`, () => {
    if (!hasDist) return;
    const html = readFileSync(new URL(`../dist/${lang}/library.html`, import.meta.url), "utf-8");
    const meta = html.match(/<meta name="description" content="([^"]*)"/)?.[1];
    const page = jsonldNodes(html).find((n) => n["@type"] === "CollectionPage");
    assert.ok(meta && page?.description, "meta 或 JSON-LD description 缺失");
    const text = unescapeEntities(meta); // 还原实体后再比较与测量(与 checker 同口径)
    assert.equal(text, page.description);
    const [min, max] = lang === "en" ? [140, 160] : [60, 90];
    const n = text.trim().length; // checker 按 len(desc.strip()) 计,这里同口径
    assert.ok(n >= min && n <= max, `描述 ${n} 出带 ${min}–${max}:${text}`);
  });
}

test("libraryDescription:返回锁定句(en / zh-hant;文案经用户过目,改句须同步这里)", () => {
  if (!hasDist) return; // 可达集来自真实站点状态,与 dist 构建同源
  // 锁定句按真实站点状态选:三个分区(TASK-42 用户过目)/ 四个分区(生肖分区 2026-12-22 发布,
  // 用户 2026-12-22 过目:富版 187 / 简版 228 出带,退到下面的短名版)
  const zodiacLive = liveSections(knownReachableRoutes()).some((s) => s.key === "zodiac"); // 与 site-copy.test.mjs 同一条判定
  const [en, hant] = zodiacLive
    ? ["Every term in a BaZi chart, explained plainly: Day Masters, Ten Gods, Pairs and Zodiac, each with a one-line definition and a note on its classical source.",
       "命盤裡的每一個字、每一個術語,用平實的話解釋:十日主、十神、55 組日主合盤配對,以及十二生肖——每頁開頭一句簡答,附出處,持續增補。"]
    : ["Every term in a BaZi chart, explained plainly: the ten Day Masters, the Ten Gods and the 55 Day Master compatibility pairs, each with a one-line definition.",
       "命盤裡的每一個字、每一個術語,用平實的話解釋:十日主、十神,以及 55 組日主合盤配對——每頁開頭一句簡答,附出處,持續增補。"];
  assert.equal(libraryDescription("en"), en);
  assert.equal(libraryDescription("zh-hant"), hant);
});

test("已上线分区口径一致:gen-llms 的输入(dist 可收录页)与 Library 页的输入(可达路由全集)对每个分区判定相同", () => {
  if (!hasDist) return;
  const byDist = SECTIONS.filter((s) => sectionIsLive(s, indexableDistPaths())).map((s) => s.key);
  const byReach = SECTIONS.filter((s) => sectionIsLive(s, knownReachableRoutes())).map((s) => s.key);
  assert.deepEqual(byDist, byReach,
    "两侧分叉:可收录页 = 已发布 ∧ 分区已开(规则 13 孤页检查兜底);若 dist 是预览构建(SITE_PREVIEW_DRAFTS=1,草稿可达但 noindex)先重跑默认 npm run build");
});

test("pickDescription:富版在带内取富版;富版出带、简版在带内退简版(分区减少后的形态)", () => {
  const en = ["the ten Day Masters", "the Ten Gods", "the 55 Day Master compatibility pairs"];
  const hant = ["十日主", "十神", "55 組日主合盤配對"];
  assert.equal(pickDescription("en", en),
    "Every term in a BaZi chart, explained plainly: the ten Day Masters, the Ten Gods and the 55 Day Master compatibility pairs, each with a one-line definition.");
  assert.equal(pickDescription("zh-hant", hant),
    "命盤裡的每一個字、每一個術語,用平實的話解釋:十日主、十神,以及 55 組日主合盤配對——每頁開頭一句簡答,附出處,持續增補。");
  // 单个分区:富版短于下限 → 简版(尾部更长)在带内
  const enOne = pickDescription("en", en.slice(0, 1));
  assert.equal(enOne, "Plain-English BaZi reference: the ten Day Masters — one-line definitions with classical sources, from a deterministic engine, no predictions.");
  assert.ok(enOne.trim().length >= 140 && enOne.trim().length <= 160, `en 单分区 ${enOne.trim().length} 出带`);
  const hantOne = pickDescription("zh-hant", hant.slice(0, 1));
  assert.equal(hantOne, "八字知識庫,用平實的話解釋:十日主——每頁開頭一句簡答,附《三命通會》等古典出處,由確定性引擎核對,不作預測,持續增補。");
  assert.ok(hantOne.trim().length >= 60 && hantOne.trim().length <= 90, `zh-hant 单分区 ${hantOne.trim().length} 出带`);
  // 两个分区:繁中富版短于下限 → 简版;「以及」后接汉字不留空格(此前恒留,生成「以及 十神」)
  const hantTwo = pickDescription("zh-hant", hant.slice(0, 2));
  assert.equal(hantTwo, "八字知識庫,用平實的話解釋:十日主,以及十神——每頁開頭一句簡答,附《三命通會》等古典出處,由確定性引擎核對,不作預測,持續增補。");
  assert.ok(!/[　-鿿] [　-鿿]/.test(hantTwo), `汉字之间不该有空格:${hantTwo}`);
  // 两个分区(en):富版 118 出带,简版 158 在带内 → 简版
  assert.equal(pickDescription("en", en.slice(0, 2)),
    "Plain-English BaZi reference: the ten Day Masters and the Ten Gods — one-line definitions with classical sources, from a deterministic engine, no predictions.");
});

test("pickDescription:四个分区都上线(TASK-46.3 生肖分区登记后)→ en 退到宽版(短名;用户 2026-12-22 过目),zh-hant 仍是富版", () => {
  const en = ["the ten Day Masters", "the Ten Gods", "the 55 Day Master compatibility pairs", "the 12 Chinese zodiac animals"];
  const enShort = ["Day Masters", "Ten Gods", "Pairs", "Zodiac"];
  const hant = ["十日主", "十神", "55 組日主合盤配對", "十二生肖"];
  const hantShort = ["日主", "十神", "合盤配對", "生肖"];
  const enFour = pickDescription("en", en, enShort);
  assert.equal(enFour, "Every term in a BaZi chart, explained plainly: Day Masters, Ten Gods, Pairs and Zodiac, each with a one-line definition and a note on its classical source.");
  assert.ok(enFour.trim().length >= 140 && enFour.trim().length <= 160, `en 四分区 ${enFour.trim().length} 出带`);
  // 前提:四个分区的富版 187 / 简版 228 都出带,所以必须换短名
  assert.throws(() => pickDescription("en", en, enShort.slice(0, 3)), /名词短语 4 条与短名 3 条对不上/);
  const hantFour = pickDescription("zh-hant", hant, hantShort);
  assert.equal(hantFour, "命盤裡的每一個字、每一個術語,用平實的話解釋:十日主、十神、55 組日主合盤配對,以及十二生肖——每頁開頭一句簡答,附出處,持續增補。");
  assert.ok(hantFour.trim().length >= 60 && hantFour.trim().length <= 90, `zh-hant 四分区 ${hantFour.trim().length} 出带`);
  // 十五种分区组合:除「只有十神」外都落带(只有十神是 TASK-42.1 之前就出带的既有边界——
  // 富版 93 / 简版 134 / 宽版 124 / 简版短名 130,四个候选都短于 140;日主分区自首批起就在线,
  // 这种形态现实到不了,不为它新写一句永远不显示的文案)
  const all = [["十日主", "the ten Day Masters", "日主", "Day Masters"], ["十神", "the Ten Gods", "十神", "Ten Gods"],
    ["55 組日主合盤配對", "the 55 Day Master compatibility pairs", "合盤配對", "Pairs"], ["十二生肖", "the 12 Chinese zodiac animals", "生肖", "Zodiac"]];
  for (let mask = 1; mask < 16; mask += 1) {
    const picked = all.filter((_, i) => mask & (1 << (3 - i)));
    if (mask === 4) continue; // 4 = 只有十神(bit:日主 8 / 十神 4 / 配对 2 / 生肖 1)
    for (const [lang, mi, si, band] of [["en", 1, 3, [140, 160]], ["zh-hant", 0, 2, [60, 90]]]) {
      const d = pickDescription(lang, picked.map((x) => x[mi]), picked.map((x) => x[si]));
      assert.ok(d.trim().length >= band[0] && d.trim().length <= band[1], `${lang} mask=${mask} 描述 ${d.trim().length} 出带:${d}`);
    }
  }
});

test("pickDescription:所有模板都出带 / 分区为 0 / 语言未登记(含撞原型链)→ 抛错点名", () => {
  // 繁中两个分区若把末项换成很长的 mention 使简版也超 90:这里用超长 mention 直接构造
  const tooLong = ["十日主".repeat(30), "十神".repeat(30)];
  assert.throws(() => pickDescription("zh-hant", tooLong), /生成的描述长度超出 60–90\(候选 \d+ 字 \/ \d+ 字/);
  assert.throws(() => pickDescription("en", []), /已上线内容分区为 0/);
  assert.throws(() => pickDescription("zh-hant", []), /已上线内容分区为 0/);
  assert.throws(() => pickDescription("ja", ["x"]), /library-jsonld\(ja\): 语言未登记/);
  assert.throws(() => pickDescription("constructor", ["x"]), /语言未登记/, "撞原型链的语言段须按未登记报错,而不是 TypeError");
});

test("definedTermSetNode:可达词条列出、灰显过滤、空集合抛错", () => {
  const setUrl = `${DOMAIN}/en/library`;
  const opts = { domain: DOMAIN, setUrl, name: "The BaZi Library" };
  // href 用真实站点路由:jia-wood 可达,nobleman(stars 分区未发布)不可达
  const node = definedTermSetNode("en", opts, [
    { name: "Jia Wood", alternateName: "甲木", href: "/en/day-master/jia-wood" },
    { name: "Nobleman", alternateName: "天乙貴人", href: "/en/stars/nobleman" },
  ]);
  assert.equal(node["@type"], "DefinedTermSet");
  assert.equal(node.name, "The BaZi Library");
  assert.equal(node.url, setUrl);
  assert.deepEqual(node.hasDefinedTerm.map((t) => t.name), ["Jia Wood"]);
  assert.deepEqual(node.hasDefinedTerm[0], {
    "@type": "DefinedTerm",
    name: "Jia Wood",
    alternateName: "甲木",
    url: `${DOMAIN}/en/day-master/jia-wood`,
    inDefinedTermSet: setUrl,
  });
  assert.throws(() => definedTermSetNode("en", opts, [
    { name: "Nobleman", alternateName: "天乙貴人", href: "/en/stars/nobleman" },
  ]), /可达词条为 0/);
  assert.throws(() => definedTermSetNode("en", { domain: DOMAIN, setUrl }, [
    { name: "Jia Wood", alternateName: "甲木", href: "/en/day-master/jia-wood" },
  ]), /name 缺失/);
});

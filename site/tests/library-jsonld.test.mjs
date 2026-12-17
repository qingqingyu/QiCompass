// Library 页结构化数据与描述(TASK-39.5)的产物断言 + library-jsonld.mjs 单元用例。
// 产物口径:DefinedTermSet 的词条集合 == 页面上真实 <a> 词条(dashboard / gods / elements /
// stars 的可达链接),灰显词条不列;meta description == CollectionPage.description(同一句)。
// 运行:node --test site/tests/library-jsonld.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import { libraryDescription, definedTermSetNode } from "../src/lib/library-jsonld.mjs";

const distDir = new URL("../dist/", import.meta.url);
const hasDist = existsSync(distDir);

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

for (const lang of ["en", "zh-hant"]) {
  test(`[${lang}] dist:DefinedTermSet 词条集合 == 页面真实 <a> 词条,灰显不列`, () => {
    if (!hasDist) return; // 未构建时跳过(与 term-cards.test.mjs 同口径;构建链始终盯着真实产物)
    const html = readFileSync(new URL(`../dist/${lang}/library.html`, import.meta.url), "utf-8");
    const set = jsonldNodes(html).find((n) => n["@type"] === "DefinedTermSet");
    assert.ok(set, "DefinedTermSet 节点缺失");
    assert.ok(typeof set.name === "string" && set.name.length > 0, "DefinedTermSet 缺 name(集合标题)");
    const terms = set.hasDefinedTerm;
    assert.ok(terms.length >= 20, `词条数 ${terms.length} 应 ≥ 20(日主 10 + 十神 10)`);
    const listed = new Set(terms.map((t) => new URL(t.url).pathname));
    assert.deepEqual(listed, anchorTermUrls(html));
    for (const t of terms) {
      assert.ok(t.name && t.alternateName && t.name !== t.alternateName, `词条缺 name/alternateName:${t.name}`);
      assert.equal(t.inDefinedTermSet, set.url);
    }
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
  assert.equal(libraryDescription("en"),
    "Every term in a BaZi chart, explained plainly: the ten Day Masters, the Ten Gods and the 55 Day Master compatibility pairs, each with a one-line definition.");
  assert.equal(libraryDescription("zh-hant"),
    "命盤裡的每一個字、每一個術語,用平實的話解釋:十日主、十神,以及 55 組日主合盤配對——每頁開頭一句簡答,附出處,持續增補。");
});

test("definedTermSetNode:可达词条列出、灰显过滤、空集合抛错", () => {
  const domain = "https://knowfate.app";
  const setUrl = `${domain}/en/library`;
  const opts = { domain, setUrl, name: "The BaZi Library" };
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
    url: `${domain}/en/day-master/jia-wood`,
    inDefinedTermSet: setUrl,
  });
  assert.throws(() => definedTermSetNode("en", opts, [
    { name: "Nobleman", alternateName: "天乙貴人", href: "/en/stars/nobleman" },
  ]), /可达词条为 0/);
  assert.throws(() => definedTermSetNode("en", { domain, setUrl }, [
    { name: "Jia Wood", alternateName: "甲木", href: "/en/day-master/jia-wood" },
  ]), /name 缺失/);
});

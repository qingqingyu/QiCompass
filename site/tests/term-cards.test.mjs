// 释义卡产物断言(TASK-26,2026-11-30):dist 里的 .term 属性必须与数据文件
// 逐条一致——这是对 remark-term-links 渲染结果的独立第二实现(不 import 插件),
// 插件回归(如属性错位、语言取值串了)在这里以产物口径暴露。
//   en 页     data-zh=terms 组键(简体)  data-title=en 名      data-def=defs[key].en
//   zh-hant 页 data-zh=terms.zhHant      无 data-title         data-def=defs[key].zhHant
//               zhHant 缺省 → 无 data-def(卡不弹);有 data-def 时不得含拉丁字母
// dist 不存在(未构建)时整文件跳过——node --test 环境不强制先 build,
// 与 test_s02 的 venv 跳过同口径;构建链(check_site_glyphs)始终盯着真实产物。
// 运行:node --test site/tests/term-cards.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";

const siteRoot = fileURLToPath(new URL("..", import.meta.url));
const distDir = new URL("./dist/", import.meta.url);
const hasDist = existsSync(distDir);

const readJson = (url) => JSON.parse(readFileSync(url, "utf-8"));
const terms = hasDist ? readJson(new URL("../src/data/terms.json", import.meta.url)) : null;
const defs = hasDist && existsSync(new URL("../src/data/term-defs.json", import.meta.url))
  ? readJson(new URL("../src/data/term-defs.json", import.meta.url))
  : {};

// href(/en/ten-gods/companion)→ 术语组键;以数据文件为准,不解析插件
const keyByHref = { en: new Map(), "zh-hant": new Map() };
const zhHantByKey = new Map(); // 组键 → 繁体字头(terms.json 唯一来源)
for (const entries of Object.values(terms?.groups ?? {})) {
  for (const [key, t] of Object.entries(entries)) {
    if (!t.path) continue;
    keyByHref.en.set(`/en${t.path}`, key);
    keyByHref["zh-hant"].set(`/zh-hant${t.path}`, key);
    if (t.zhHant) zhHantByKey.set(key, t.zhHant);
  }
}

function unescapeEntities(s) {
  return s
    .replace(/&(amp|lt|gt|quot|#39|apos);/g, (_, e) => (
      { amp: "&", lt: "<", gt: ">", quot: '"', "#39": "'", apos: "'" }[e]
    ))
    .replace(/&#(\d+);/g, (_, n) => String.fromCodePoint(Number(n)));
}

function termTags(html) {
  const out = [];
  const re = /<(a|span)\b[^>]*\bclass="term[^"]*"[^>]*>/g;
  for (const m of html.matchAll(re)) {
    const tag = m[0];
    const attr = (name) => {
      const a = new RegExp(`\\b${name}="([^"]*)"`).exec(tag);
      return a ? unescapeEntities(a[1]) : null;
    };
    out.push({
      tag: m[1],
      href: attr("href"),
      zh: attr("data-zh"),
      title: attr("data-title"),
      def: attr("data-def"),
    });
  }
  return out;
}

function htmlFiles(sub) {
  const dir = new URL(`./dist/${sub}/`, import.meta.url);
  if (!existsSync(dir)) return [];
  const walk = (u, base = "") => readdirSync(u, { withFileTypes: true }).flatMap((e) => {
    const p = new URL(e.name + (e.isDirectory() ? "/" : ""), u);
    return e.isDirectory() ? walk(p, `${base}${e.name}/`) : (e.name.endsWith(".html") ? [`${base}${e.name}`] : []);
  });
  return walk(dir);
}

if (!hasDist) {
  test("dist 不存在,跳过产物断言(先 cd site && npm run build)", () => {
    assert.ok(true, "skip: no dist");
  });
} else {
  for (const lang of ["en", "zh-hant"]) {
    test(`${lang} 页 .term 属性与数据文件逐条一致`, () => {
      const problems = [];
      let checked = 0;
      for (const rel of htmlFiles(lang)) {
        const html = readFileSync(new URL(`./dist/${lang}/${rel}`, import.meta.url), "utf-8");
        for (const t of termTags(html)) {
          const key = lang === "en" ? keyByHref.en.get(t.href) : keyByHref["zh-hant"].get(t.href);
          if (!key) continue; // href="#" 的组件样例(KitchenSink)不在数据文件口径内
          const d = defs[key];
          checked += 1;
          if (lang === "en") {
            if (t.zh !== key) problems.push(`${rel}: data-zh 应为组键「${key}」,实际「${t.zh}」`);
            if (d && t.def !== d.en) problems.push(`${rel}: ${key} data-def 与 defs.en 不一致`);
            if (!d && t.def) problems.push(`${rel}: ${key} 无释义却有 data-def`);
          } else {
            const zhHant = zhHantByKey.get(key);
            if (t.zh !== zhHant) problems.push(`${rel}: data-zh 应为繁体「${zhHant}」,实际「${t.zh}」`);
            if (t.title !== null) problems.push(`${rel}: ${key} zh-hant 卡不应有 data-title`);
            if (d?.zhHant) {
              if (t.def !== d.zhHant) problems.push(`${rel}: ${key} data-def 与 defs.zhHant 不一致`);
              if (/[A-Za-z]/.test(t.def ?? "")) problems.push(`${rel}: ${key} zh-hant data-def 含拉丁字母`);
            } else if (t.def !== null) {
              problems.push(`${rel}: ${key} zhHant 缺省却带 data-def(${t.def.slice(0, 30)}…)——禁止英文兜底`);
            }
          }
        }
      }
      assert.ok(checked > 0, "至少核对一条 .term(0 条说明选择器失配)");
      assert.equal(problems.length, 0, `\n${problems.join("\n")}`);
    });
  }

  test("zh-hant 产物没有任何 data-title(含手写卡)", () => {
    const hits = [];
    for (const rel of htmlFiles("zh-hant")) {
      const html = readFileSync(new URL(`./dist/zh-hant/${rel}`, import.meta.url), "utf-8");
      if (/class="term[^"]*"[^>]*\bdata-title=/.test(html) || /\bdata-title=[^>]*\bclass="term[^"]*"/.test(html)) {
        hits.push(rel);
      }
    }
    assert.deepEqual(hits, [], `zh-hant 页不应有释义卡标题属性:${hits.join(", ")}`);
  });
}

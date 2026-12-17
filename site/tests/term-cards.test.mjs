// 释义卡产物断言(TASK-26,2026-11-30):dist 里的 .term 属性必须与数据文件
// 逐条一致——这是对 remark-term-links 渲染结果的独立第二实现(不 import 插件),
// 插件回归(如属性错位、语言取值串了)在这里以产物口径暴露。
//   en 页     data-zh=terms 组键(简体)  data-title=en 名      data-def=defs[key].en
//   zh-hant 页 data-zh=terms.zhHant      无 data-title         data-def=defs[key].zhHant
//               zhHant 缺省 → 无 data-def(卡不弹);有 data-def 时不得含拉丁字母
//   href 只能定位到键组:别名键共享同一路径(七杀/偏官 → seven-killings),
//   具体键由产物 data-zh 指认后逐属性核对
// dist 不存在(未构建)时整文件跳过——node --test 环境不强制先 build,
// 与 test_s02 的 venv 跳过同口径;构建链(check_site_glyphs)始终盯着真实产物。
// 运行:node --test site/tests/term-cards.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync, readdirSync } from "node:fs";

// dist 相对本文件是 ../dist(site/tests/ 的上一级);曾误写 "./dist/" 解析到
// site/tests/dist(永不存在)导致整组断言静默空转,勿回退
const distDir = new URL("../dist/", import.meta.url);
const hasDist = existsSync(distDir);

const readJson = (url) => JSON.parse(readFileSync(url, "utf-8"));
const terms = hasDist ? readJson(new URL("../src/data/terms.json", import.meta.url)) : null;
const defs = hasDist && existsSync(new URL("../src/data/term-defs.json", import.meta.url))
  ? readJson(new URL("../src/data/term-defs.json", import.meta.url))
  : {};

// href(/en/ten-gods/companion)→ 术语组键;以数据文件为准,不解析插件。
// 值为键**数组**:别名键共享同一路径(七杀/偏官 → /ten-gods/seven-killings),
// 渲染用哪个键由产物 data-zh 指认(en=组键,zh-hant=繁体字头),不能靠
// Map 覆盖二选一
const keysByHref = { en: new Map(), "zh-hant": new Map() };
const zhHantByKey = new Map(); // 组键 → 繁体字头(terms.json 唯一来源)
const enNameByKey = new Map(); // 组键 → en 名(标题口径)
for (const entries of Object.values(terms?.groups ?? {})) {
  for (const [key, t] of Object.entries(entries)) {
    if (!t.path) continue;
    for (const l of ["en", "zh-hant"]) {
      const href = `/${l}${t.path}`;
      if (!keysByHref[l].has(href)) keysByHref[l].set(href, []);
      keysByHref[l].get(href).push(key);
    }
    if (t.zhHant) zhHantByKey.set(key, t.zhHant);
    if (t.en) enNameByKey.set(key, t.en);
  }
}

// 单遍还原(Astro 对字面 & 转义为 &amp;,两段式替换会把「&#65;」这类
// 字面数值实体二次还原成字母,故合并成一个正则一次走完);十进制 &#39;
// 与十六进制 &#x27;(Astro 转义撇号用的就是后者)都要认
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

function termTags(html) {
  const out = [];
  // 属性名锚用 (?<![\w-]):\b 在连字符后成立,data-x-title 这类变体会从名字
  // 中段被误吸(与 check_site_glyphs 同一坑);<a|span 的 \b 是标签名边界,保留
  const re = /<(a|span)\b[^>]*(?<![\w-])class="term[^"]*"[^>]*>/g;
  for (const m of html.matchAll(re)) {
    const tag = m[0];
    const attr = (name) => {
      const a = new RegExp(`(?<![\\w-])${name}="([^"]*)"`).exec(tag);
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

// 语言腿页面全集 = dist/{sub}/ 子目录(插件渲染页)+ dist/{sub}.html(顶层首页,
// 手写释义卡在此),与 check_site_glyphs 的页面口径一致;返回 dist 相对路径
// (子目录 walk 以 `{sub}/` 为 base 起步,与顶层文件同一前缀口径,读取处单一拼接)
function htmlFiles(sub) {
  const out = [];
  const dir = new URL(`../dist/${sub}/`, import.meta.url);
  if (existsSync(dir)) {
    const walk = (u, base = "") => readdirSync(u, { withFileTypes: true }).flatMap((e) => {
      const p = new URL(e.name + (e.isDirectory() ? "/" : ""), u);
      return e.isDirectory() ? walk(p, `${base}${e.name}/`) : (e.name.endsWith(".html") ? [`${base}${e.name}`] : []);
    });
    out.push(...walk(dir, `${sub}/`));
  }
  if (existsSync(new URL(`../dist/${sub}.html`, import.meta.url))) out.push(`${sub}.html`);
  return out;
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
        const html = readFileSync(new URL(`../dist/${rel}`, import.meta.url), "utf-8");
        for (const t of termTags(html)) {
          const candidates = keysByHref[lang].get(t.href);
          if (!candidates) continue; // href="#" 的组件样例(KitchenSink)不在数据文件口径内
          // 同一 href 的别名键靠 data-zh 指认(en=组键,zh-hant=繁体字头);
          // 0 个 = 未知字头,>1 个 = 别名键字头撞车——两种都不许静默选第一个
          const matched = lang === "en"
            ? candidates.filter((k) => k === t.zh)
            : candidates.filter((k) => zhHantByKey.get(k) === t.zh);
          if (matched.length !== 1) {
            problems.push(
              `${rel}: href ${t.href} + data-zh「${t.zh}」指认到 ${matched.length} 个键` +
              `[${candidates.join("/")}]——字头须唯一对应别名键`,
            );
            continue;
          }
          const key = matched[0];
          const d = defs[key];
          checked += 1;
          if (lang === "en") {
            if (t.title !== (enNameByKey.get(key) ?? null)) {
              problems.push(`${rel}: ${key} data-title 应为 en 名「${enNameByKey.get(key)}」,实际「${t.title}」`);
            }
            if (d && t.def !== d.en) problems.push(`${rel}: ${key} data-def 与 defs.en 不一致`);
            if (!d && t.def) problems.push(`${rel}: ${key} 无释义却有 data-def`);
          } else {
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
      const html = readFileSync(new URL(`../dist/${rel}`, import.meta.url), "utf-8");
      if (/class="term[^"]*"[^>]*\bdata-title=/.test(html) || /\bdata-title=[^>]*\bclass="term[^"]*"/.test(html)) {
        hits.push(rel);
      }
    }
    assert.deepEqual(hits, [], `zh-hant 页不应有释义卡标题属性:${hits.join(", ")}`);
  });
}

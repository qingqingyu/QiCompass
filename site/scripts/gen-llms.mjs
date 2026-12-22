// TASK-39.4:构建后按 dist 产物生成两个给 LLM 看的文件,取代 public/ 下手写的静态 llms.txt
// (内容上线前写的,早已过期:三个「总览」都指向 /en/library、154 篇内容页一篇没列、写着
// 还没发布的神煞与六十日柱)。
//   dist/llms.txt       站点目录(llmstxt.org 格式):简介 + Method + 按分区列出每个可收录页
//                       (`- [标题](网址): In short 那句`),繁中页单独一节
//   dist/llms-full.txt  每个可收录页的标题、网址、In short(站务页用 meta description)与全部
//                       问答,每条问答带锚点网址 `网址#faq-{id}`
// 数据源 = dist(与 gen-sitemap 同一事实源),只取可收录页:robots meta 含 noindex 的页
// (组件演示页 / 404 / 草稿)不进。分区按路径:/{lang}/{section}/{slug} 是分区详情页,
// /{lang}/{section} 是分区总览页或站务页;分区内小节(/{lang}/{section}/{小节}/{slug},SECTIONS 的
// subsections,TASK-47 生肖配对)归所属分区、llms.txt 里另起一行小节标题,/{lang}/{section}/{小节}
// 是分区内总览页、归 Overviews;分区名与「分区已上线」判定取
// src/lib/sections.mjs(TASK-39.5 的 Library 页描述、TASK-42.1 的标题 / 首页描述共用同一份),
// 没登记的分区 → 抛错。
// 顺序(TASK-42.2):输入按网址字母排;日主、十神、合盘配对、生肖四个分区的详情页改按领域顺序
// (甲→癸 / 十神表 / 配对的两个天干 / 生肖子→亥 → 年份页 → 生肖配对,src/lib/section-order.mjs),
// 其余保持网址顺序——
// llms.txt 各分区小节与 llms-full.txt 的整表同一套顺序;认不出的 slug → 抛错。输出确定:
// 重跑逐字节相同(site/tests/test_s06.py 锁)。
// 错误显式传播:缺 canonical / 缺 <title> / 文章页缺 In short / 问答缺锚点或缺问答文本 / 未登记
// 或非法的 HTML 实体 / 未登记的分区 → 抛错终止构建并点名页面(本脚本挂在 check_site_seo 之前,
// SEO checker 再按产物反向校验这两个文件里的每个网址与锚点)。
// --dist <path>:测试用(site/tests/test_s06.py),默认 site/dist
import { readFileSync, writeFileSync, existsSync, readdirSync, statSync } from "node:fs";
import { join, dirname, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { PAGE_GROUPS, SECTIONS, hasSubsection, isSection, joinEn, liveSections, sectionName, subsectionName } from "../src/lib/sections.mjs";
import { buildSectionOrder, orderPages } from "../src/lib/section-order.mjs";
// 锚点前缀 / 答案框 id 直接取唯一实现,不在这里另抄一份(faq-anchor.mjs 是纯 ESM,裸 Node 能 import;
// check_site_seo.py 那份副本是因为 stdlib 脚本 import 不了 mjs)
import { FAQ_ANCHOR_PREFIX, IN_SHORT_ID } from "../src/lib/faq-anchor.mjs";

const siteRoot = join(dirname(fileURLToPath(import.meta.url)), "..");
const argv = process.argv.slice(2);
let dist = join(siteRoot, "dist");
{
  const i = argv.indexOf("--dist");
  if (i !== -1) {
    if (i + 1 >= argv.length) throw new Error("--dist 须带目录参数");
    dist = resolve(argv[i + 1]);
  }
}
if (!existsSync(dist)) {
  throw new Error(`dist 不存在:${dist}——本脚本须在 astro build 之后运行`);
}

// 域名与 <title> 品牌后缀的单一事实源 = src/data/site.ts 的 SITE(TS 文件,裸 Node 不 import,
// 按字面量正则读取;site.ts 的写法变了就抛错,而不是在这里另抄一份等着漂移)。后缀 =
// BaseHead 拼的 " " + titleSuffix(拼接后超 60 字符的页裸出主词,不以它结尾就不剥);
// 目录里重复 168 次「| KnowFate」没有信息量,去掉
const TITLE_SUFFIX_RES = {
  en: /\ben:\s*\{\s*word:\s*'[^']*',\s*titleSuffix:\s*'([^']*)'/,
  "zh-hant": /'zh-hant':\s*\{\s*word:\s*'[^']*',\s*titleSuffix:\s*'([^']*)'/,
};
function readSiteConsts() {
  const ts = readFileSync(join(siteRoot, "src/data/site.ts"), "utf8");
  const pick = (re, what) => {
    const m = ts.match(re);
    if (!m) throw new Error(`site.ts 里解析不出 ${what}(写法变了?同步 gen-llms.mjs 的正则)`);
    return m[1];
  };
  return {
    domain: pick(/\bdomain:\s*'([^']+)'/, "SITE.domain"),
    brandSuffix: {
      en: ` ${pick(TITLE_SUFFIX_RES.en, "en 的 titleSuffix")}`,
      "zh-hant": ` ${pick(TITLE_SUFFIX_RES["zh-hant"], "zh-hant 的 titleSuffix")}`,
    },
  };
}
const { domain: DOMAIN, brandSuffix: BRAND_SUFFIX } = readSiteConsts();

// 名次规则:三个术语分区(甲→癸 / 十神表 / 配对天干)取 terms.json 的三个组,与 gen-pair-redirects.mjs
// 同一份数据、同一张 slug ↔ 天干表(daymaster.mjs 的 stemSlugRanks);生肖分区(TASK-46 的生肖页 / 年份页
// 按 terms.json earthlyBranches,TASK-47 的生肖配对页)按子→亥名次取 zodiac-pairs.json 的 animals
// (buildSectionOrder 的第二个参数,与 gen-pair-redirects 同一份)
const TERMS = JSON.parse(readFileSync(join(siteRoot, "src/data/terms.json"), "utf8"));
const ZODIAC_PAIRS = JSON.parse(readFileSync(join(siteRoot, "src/data/zodiac-pairs.json"), "utf8"));
const rankerOfSection = buildSectionOrder(TERMS.groups, ZODIAC_PAIRS.animals);

const ROBOTS_RE = /<meta name="robots" content="([^"]*)"/;
const CANONICAL_RE = /<link rel="canonical" href="([^"]*)"/;
const TITLE_RE = /<title>([\s\S]*?)<\/title>/;
const DESC_RE = /<meta name="description" content="([^"]*)"/;
const JSONLD_RE = /<script type="application\/ld\+json"[^>]*>([\s\S]*?)<\/script>/g;
const IN_SHORT_RE = new RegExp(`<div class="answer"[^>]*\\bid="${IN_SHORT_ID}"[^>]*>([\\s\\S]*?)</div>`);
const DETAILS_RE = /<details\b([^>]*)>([\s\S]*?)<\/details>/g;
const SUMMARY_RE = /<summary[^>]*>([\s\S]*?)<\/summary>/;
const ANS_RE = /<div class="ans"[^>]*>([\s\S]*?)<\/div>/;
const ID_ATTR_RE = /(?<![\w-])id="([^"]*)"/;
const COMMENT_RE = /<!--[\s\S]*?-->/g;
const TAG_RE = /<[^>]+>/g;
// 答案框里的 kicker(en「In short」/ zh-hant「簡答」)与问答问题前的大写数字圆(壹 / 貳)是装饰,
// 不是正文:取文本前剥掉
const ANSWER_P_RE = /<p[^>]*>([\s\S]*?)<\/p>/g;
const NUMERAL_SPAN_RE = /<span class="numeral"[^>]*>[\s\S]*?<\/span>/g;

// Astro 产物用到的 HTML 实体(数值实体十进制 / 十六进制都认;未登记的命名实体 = 数据形态
// 变了,抛错而不是把 `&foo;` 原样写进 LLM 文件)。nbsp 写成转义:裸的 U+00A0 与普通空格
// 肉眼无异,编辑器随手「修正」空白就改了语义
const NAMED_ENTITIES = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: "\u00a0" };

/** where = 页面相对路径:解不出来的实体要点名是哪一页(与同文件其他报错同一前缀)。 */
function decodeEntities(s, where) {
  return s.replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (whole, body) => {
    if (body[0] === "#") {
      const cp = body[1].toLowerCase() === "x" ? parseInt(body.slice(2), 16) : parseInt(body.slice(1), 10);
      // 码位越界 fromCodePoint 抛的是裸 RangeError(不带页面),落在代理区则静默产出孤代理项
      // (写进 UTF-8 文件变成 U+FFFD)——两种都不是「解码成功」,按数据形态变了报错
      if (!(cp >= 0 && cp <= 0x10ffff) || (cp >= 0xd800 && cp <= 0xdfff)) {
        throw new Error(`${where}: 非法数值实体 ${whole}`);
      }
      return String.fromCodePoint(cp);
    }
    // 只认自有键:普通对象下标查找会命中原型链,`&constructor;` 绕过下面的 undefined 判断、
    // 把函数源码当解码结果静默写进文件(2026-12-17 双 review 轮 2 实测)
    const key = body.toLowerCase();
    const decoded = Object.hasOwn(NAMED_ENTITIES, key) ? NAMED_ENTITIES[key] : undefined;
    if (decoded === undefined) throw new Error(`${where}: 未登记的 HTML 实体 ${whole}(请补进 gen-llms.mjs 的 NAMED_ENTITIES)`);
    return decoded;
  });
}

/** 标记 → 纯文本:去标签、解实体、折叠空白。where = 页面相对路径,报错点名用。 */
function plainText(markup, where) {
  return decodeEntities(markup.replace(TAG_RE, ""), where).replace(/\s+/g, " ").trim();
}

/** schema.org 的 @type 等单值与数组两种写法都合法,统一成列表。 */
function asList(value) {
  if (value === undefined || value === null) return [];
  return Array.isArray(value) ? value : [value];
}

function jsonldNodes(live) {
  const nodes = [];
  for (const m of live.matchAll(JSONLD_RE)) {
    let data;
    try {
      data = JSON.parse(m[1]);
    } catch (e) {
      throw new Error(`JSON-LD 解析失败(${e.message})——check_site_seo 规则 5 会点名,llms 无从生成`);
    }
    const graph = Array.isArray(data) ? data : data?.["@graph"] ?? [data];
    nodes.push(...graph.filter((n) => n && typeof n === "object"));
  }
  return nodes;
}

function parsePage(file, html) {
  const rel = relative(dist, file);
  const live = html.replace(COMMENT_RE, ""); // 注释不是 DOM:注释掉的旧问答 / 答案框不算
  const canonical = html.match(CANONICAL_RE)?.[1];
  if (!canonical) throw new Error(`${rel}: 无 canonical——BaseHead 没跑或被绕过`);
  if (!canonical.startsWith(`${DOMAIN}/`)) throw new Error(`${rel}: canonical ${canonical} 不以 ${DOMAIN}/ 开头`);
  const lang = canonical.slice(DOMAIN.length + 1).split("/", 1)[0];
  if (!Object.hasOwn(BRAND_SUFFIX, lang)) throw new Error(`${rel}: canonical ${canonical} 的语言段 ${lang} 未登记`);
  const fullTitle = plainText(html.match(TITLE_RE)?.[1] ?? "", rel);
  const title = fullTitle.endsWith(BRAND_SUFFIX[lang]) ? fullTitle.slice(0, -BRAND_SUFFIX[lang].length) : fullTitle;
  // 剥后缀后为空 = 没有 <title> 或只剩品牌后缀:与缺 canonical / 缺 In short 同口径抛错,
  // 不静默写出 `- [](网址)`(check_site_seo 规则 1 事后会点名,但坏文件已经落盘)
  if (!title) throw new Error(`${rel}: <title> 为空或只剩品牌后缀,llms 无从生成`);
  const metaDescription = plainText(html.match(DESC_RE)?.[1] ?? "", rel);
  const isArticle = jsonldNodes(live).some((n) => asList(n["@type"]).includes("Article"));
  // 答案框正文 = 最后一个 <p>(前面是 kicker 小标);没有 <p> 的答案框算缺
  const answerPs = [...(live.match(IN_SHORT_RE)?.[1] ?? "").matchAll(ANSWER_P_RE)];
  const inShort = plainText(answerPs.length ? answerPs[answerPs.length - 1][1] : "", rel);
  if (isArticle && !inShort) throw new Error(`${rel}: 文章页缺 In short(答案框 id="${IN_SHORT_ID}"),llms-full 无从生成`);
  const summary = inShort || metaDescription;
  if (!summary) throw new Error(`${rel}: 既无 In short 也无 meta description`);
  const faqs = [];
  for (const m of live.matchAll(DETAILS_RE)) {
    const id = m[1].match(ID_ATTR_RE)?.[1];
    if (!id || !id.startsWith(FAQ_ANCHOR_PREFIX)) throw new Error(`${rel}: <details> 缺 id="${FAQ_ANCHOR_PREFIX}…" 锚点`);
    const q = plainText((m[2].match(SUMMARY_RE)?.[1] ?? "").replace(NUMERAL_SPAN_RE, ""), rel);
    const a = plainText(m[2].match(ANS_RE)?.[1] ?? "", rel);
    if (!q || !a) throw new Error(`${rel}: 问答 #${id} 缺问题或答案`);
    faqs.push({ id, q, a, url: `${canonical}#${id}` });
  }
  const path = canonical.slice(DOMAIN.length);
  return { rel, url: canonical, lang, path, title, inShort, summary, faqs, ...classify(path, rel) };
}

/** 路径 → 分组:section = 某分区的详情页;overview = 分区总览页;pages = 站务页(含首页)。
 *  分区内小节(TASK-47 生肖配对,SECTIONS 的 subsections):/{lang}/{分区}/{小节}/{slug} 归所属分区并带
 *  subsection(llms.txt 里单独成小节);/{lang}/{分区}/{小节} 是分区内总览页,归 overview 组。 */
function classify(path, rel) {
  const [, , ...rest] = path.split("/");
  if (rest.length === 0) return { group: "pages" };
  if (rest.length === 1) return isSection(rest[0]) ? { group: "overview" } : { group: "pages" };
  if (!isSection(rest[0])) throw new Error(`${rel}: 未登记的内容分区 ${path}(在 site/src/lib/sections.mjs 登记)`);
  const section = SECTIONS.find((s) => s.key === rest[0]);
  if (rest.length === 2 && hasSubsection(section, rest[1])) return { group: "overview" };
  if (rest.length >= 3 && hasSubsection(section, rest[1])) {
    return { group: "section", section: rest[0], subsection: rest[1] };
  }
  return { group: "section", section: rest[0] };
}

/** 某分区在某语言下的页面,按 llms.txt 的写法:分区正文页(不带小节)在前,然后每个登记的小节
 *  各带一行小节标题(该小节没有可收录页就不写,不留空小节)。pages 已按名次排好,这里只分段;
 *  分区自己没有正文页、只有小节页时,小节标题直接跟在分区标题后面(不先垫一个空行)。 */
function sectionBlocks(lang, section, pages, subHeading) {
  const own = pages.filter((p) => !p.subsection);
  const line = (p) => `- [${p.title}](${p.url}): ${p.summary}`;
  const out = own.map(line);
  for (const key of Object.keys(section.subsections ?? {})) {
    const sub = pages.filter((p) => p.subsection === key);
    if (sub.length === 0) continue;
    if (out.length > 0) out.push("");
    out.push(`${subHeading} ${subsectionName(section, lang, key)}`, "", ...sub.map(line));
  }
  return out;
}

function collectPages() {
  const files = [];
  (function walk(dir) {
    for (const name of readdirSync(dir).sort()) {
      const p = join(dir, name);
      if (statSync(p).isDirectory()) walk(p);
      else if (name.endsWith(".html")) files.push(p);
    }
  })(dist);
  const pages = [];
  for (const file of files) {
    const html = readFileSync(file, "utf8");
    const robots = html.match(ROBOTS_RE);
    if (robots && robots[1].includes("noindex")) continue;
    pages.push(parsePage(file, html));
  }
  if (pages.length === 0) throw new Error("dist 中没有任何可收录页——llms 无从生成");
  pages.sort((a, b) => (a.url < b.url ? -1 : a.url > b.url ? 1 : 0));
  // 网址顺序打底,再把日主 / 十神 / 配对 / 生肖四个分区的详情页换成领域顺序(两个文件共用这一份)
  return orderPages(pages, rankerOfSection);
}

function renderLlms(pages) {
  const live = liveSections(pages.map((p) => p.path));
  const out = [];
  out.push("# KnowFate", "");
  // 分区名一律经 sectionName 取(下面的分区标题同):字段缺失在那里抛错——直接下标取到 undefined
  // 会静默拼出「## undefined」「library of …, undefined.」,构建照绿
  // 「站上有哪些内容」= 有可收录页的分区;一个分区都没有时整个介词短语不写(句子照旧成立),
  // 而不是留个「of .」——sections.mjs 的 joinEn 对空列表直接抛错,不许把空串拼进去
  const libraryOf = live.length ? ` of ${joinEn(live.map((s) => sectionName(s, "en", "mention")))}` : "";
  out.push(
    `> KnowFate (Chinese name 觀命 / 观命) is an honest BaZi (Four Pillars of Destiny, 八字) site: ` +
    `deterministic chart calculation plus a plain-language knowledge library${libraryOf}. ` +
    `No predictions, no fortune-telling, no remedies to sell.`,
    "",
  );
  out.push("## Method", "");
  for (const line of METHOD_LINES) out.push(`- ${line}`);
  out.push("");
  const byGroup = (lang, group, section) =>
    pages.filter((p) => p.lang === lang && p.group === group && (group !== "section" || p.section === section));
  // 英文:每个分区一个 H2,再总览页、站务页
  for (const s of live) {
    out.push(`## ${sectionName(s, "en", "heading")}`, "");
    out.push(...sectionBlocks("en", s, byGroup("en", "section", s.key), "###"));
    out.push("");
  }
  out.push(`## ${PAGE_GROUPS.overview.en.heading}`, "");
  for (const p of byGroup("en", "overview")) out.push(`- [${p.title}](${p.url}): ${p.summary}`);
  out.push("");
  out.push(`## ${PAGE_GROUPS.pages.en.heading}`, "");
  for (const p of byGroup("en", "pages")) out.push(`- [${p.title}](${p.url}): ${p.summary}`);
  out.push("");
  // 繁中:单独一节,格式相同(分区用 H3)
  out.push("## Traditional Chinese pages (繁體中文頁面)", "");
  for (const s of live) {
    out.push(`### ${sectionName(s, "zh-hant", "heading")}`, "");
    out.push(...sectionBlocks("zh-hant", s, byGroup("zh-hant", "section", s.key), "####"));
    out.push("");
  }
  for (const group of ["overview", "pages"]) {
    out.push(`### ${PAGE_GROUPS[group]["zh-hant"].heading}`, "");
    for (const p of byGroup("zh-hant", group)) out.push(`- [${p.title}](${p.url}): ${p.summary}`);
    out.push("");
  }
  out.push("## Optional", "");
  out.push(`- [llms-full.txt](${DOMAIN}/llms-full.txt): every indexed page with its In short line (or page summary) and all questions, each with its own anchor URL`);
  out.push("");
  return out.join("\n");
}

// Method 一节:沿用原手写版 llms.txt 的要点(方法陈述,不随页面增减)。术语表那句 2026-12-21
// 改过(TASK-42.3):原文说 shared with "this site's glossary",而术语表分区还没上线。
const METHOD_LINES = [
  "Charts are computed by a deterministic engine, not a language model: True Solar Time correction, a 23:00 day boundary, month pillars set by solar terms. The same birth data always yields the same chart.",
  "Favorable/unfavorable elements (喜忌) come from a fixed rule engine (support-and-suppress plus climate adjustment, with special patterns left open rather than guessed).",
  "Symbolic stars (神煞) are looked up from a fixed list of 20, single-sourced from Sanming Tonghui (《三命通会》).",
  "A language model only phrases the wording of interpretations; it never judges chart outcomes, and hard \"structure\" classifications are deliberately avoided.",
  "English-Chinese terminology is anchored to one translation table shared with the app and every page on this site.",
  "Content is for entertainment and self-reflection only.",
];

function renderLlmsFull(pages) {
  const out = [
    "# KnowFate — full content index",
    "",
    `Every indexed page on ${DOMAIN.split("://")[1]}: title, URL, its In short line (page summary for non-article pages) and all questions, each question with its own anchor URL. Generated from the built site; llms.txt is the short index.`,
    "",
  ];
  for (const p of pages) {
    out.push("---", "", `# ${p.title}`, "", `URL: ${p.url}`, `${p.inShort ? "In short" : "Summary"}: ${p.summary}`, "");
    if (p.faqs.length > 0) {
      out.push("## Questions", "");
      for (const f of p.faqs) {
        out.push(`### ${f.q}`, "", `URL: ${f.url}`, "", f.a, "");
      }
    }
  }
  return out.join("\n");
}

const pages = collectPages();
const llms = renderLlms(pages);
const llmsFull = renderLlmsFull(pages);
writeFileSync(join(dist, "llms.txt"), llms);
writeFileSync(join(dist, "llms-full.txt"), llmsFull);
console.log(`gen-llms: ${pages.length} 页 / ${pages.reduce((n, p) => n + p.faqs.length, 0)} 条问答 → llms.txt + llms-full.txt`);

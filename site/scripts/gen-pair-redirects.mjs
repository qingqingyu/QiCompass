// S06:合盘(二期)成对页 URL 归一——`b-and-a` 形式 301 到正序的 `a-and-b`(规格 README §6)。
// 两类配对页,同一套规则:
//   日主配对   /{lang}/compatibility/{a}-and-{b}          天干顺序(STEM_ORDER),2026-12-16 发布后
//              每次构建产出 90 条规则(45 对 × 2 种语言;自配对不出规则);分区没有已发布页时空跑
//   生肖配对   /{lang}/zodiac/compatibility/{a}-and-{b}   地支顺序子→亥(TASK-47;zodiac-pairs.json
//              的 animals),66 对 × 2 种语言 = 132 条规则;页面全是草稿(published: false)时目录
//              不在 dist,空跑
//
// 规则产出(2026-11-28 review 修正,Codex P1):每个「正序页」(a-and-b)
// 都要产出它的反序别名规则(b-and-a → a-and-b),不依赖反序文件真的存在
// ——只有反序文件存在才出规则 = 用户访问 b-and-a 时无规则、直接 404。
// 反序文件若也存在,则同样归一到正序页(两路规则经 Set 去重)。
//
// 顺序与术语 slug 均取既有单一事实源,本脚本不自带第二份天干表 / 生肖表:
// 天干 = STEM_ORDER / terms.json(daymaster.mjs 的 stemSlugRanks);生肖 = zodiac-pairs.json 的
// animals(section-order.mjs 的 animalSlugRanks,与 llms.txt 的生肖配对排序共用)。
// 自配对页(x-and-x)是规划内的页面(日主 10 个、生肖 12 个):它的规范网址就是自己,「反序」
// 与正序同一个网址,产出重定向规则 = 自己跳自己的死循环——因此**不产出任何规则**,直接跳过;
// slug 解析不出天干 / 生肖仍抛错(排 -1 会静默产生错误排序,2026-11-28 review A7)。
import { readFileSync, writeFileSync, existsSync, readdirSync } from "node:fs";
import { join, dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { stemSlugRanks } from "../src/lib/daymaster.mjs";
import { animalSlugRanks } from "../src/lib/section-order.mjs";

const siteRoot = join(dirname(fileURLToPath(import.meta.url)), "..");

// --dist <path>:负向/夹具测试用(site/tests/test_s06.py),默认 site/dist
const argv = process.argv.slice(2);
let dist = join(siteRoot, "dist");
{
  const i = argv.indexOf("--dist");
  if (i !== -1) {
    if (i + 1 >= argv.length) throw new Error("--dist 须带目录参数");
    dist = resolve(argv[i + 1]);
  }
}

const MARKER = "# generated: pair canonicalization (gen-pair-redirects.mjs) — do not edit below";

if (!existsSync(dist)) {
  throw new Error(`dist 不存在:${dist}——本脚本须在 astro build 之后运行`);
}
const redirectsPath = join(dist, "_redirects");
if (!existsSync(redirectsPath)) {
  throw new Error(`_redirects 不存在:${redirectsPath}(public/_redirects 缺失或未随构建拷贝)`);
}

// slug → 天干序号,自 terms.json heavenlyStems 的 path 末段反推(甲 → jia-wood → 0);
// 反推在 daymaster.mjs 的 stemSlugRanks(TASK-42.2 起与 gen-llms.mjs 的排序共用,缺 path /
// 末段重复 / 不在 STEM_ORDER 都在那里抛错)
const terms = JSON.parse(readFileSync(join(siteRoot, "src/data/terms.json"), "utf8"));
// slug → 生肖序号(子 → rat → 0 … 亥 → pig → 11),自 zodiac-pairs.json 的 animals(导出产物,
// 地支顺序;缺 slug / 重复 / 不是 12 条在 section-order.mjs 的 animalSlugRanks 抛错)
const zodiacPairs = JSON.parse(readFileSync(join(siteRoot, "src/data/zodiac-pairs.json"), "utf8"));

const LANGS = ["en", "zh-hant"];

function parsePair(slug, slugRank) {
  const m = slug.match(/^(.+)-and-(.+)$/);
  if (!m) return null;
  const a = slugRank.get(m[1]);
  const b = slugRank.get(m[2]);
  // 自配对(a === b)合法:返回 lo === hi,由调用方跳过规则产出(TASK-27)
  if (a === undefined || b === undefined) return null;
  return { lo: Math.min(a, b), hi: Math.max(a, b), straight: a < b };
}

// 一类配对页目录({lang}/{dirName})的归一规则;目录不在 dist(分区没有已发布页)= 空跑。
// Set 去重由调用方持有:正序页产出的反序别名规则,与反序文件自身产出的归一规则可能同一条。
function collectPairRules(rules, lang, dirName, slugRank, what) {
  const dir = join(dist, lang, dirName);
  if (!existsSync(dir)) return;
  const rankToSlug = new Map([...slugRank].map(([slug, r]) => [r, slug]));
  for (const name of readdirSync(dir).sort()) {
    if (!name.endsWith(".html")) continue;
    // 分区总览页(index.html → /{lang}/{dirName})不是配对页,显式跳过;
    // 其余解析不出已知天干 / 生肖的文件仍抛错(TASK-27:只豁免点名的 index,
    // 不放宽成「认不出就跳过」——那会把拼错的配对文件静默漏掉)
    if (name === "index.html") continue;
    const slug = name.replace(/\.html$/, "");
    const pair = parsePair(slug, slugRank);
    if (!pair) {
      throw new Error(
        `${lang}/${dirName}/${name}: slug 解析不出两个已知${what}(命名约定 <x>-and-<x>,` +
        `slug 取 terms.json path 末段 / zodiac-pairs.json animals[].slug)`,
      );
    }
    const canonical = `${rankToSlug.get(pair.lo)}-and-${rankToSlug.get(pair.hi)}`;
    if (pair.lo === pair.hi) {
      // 自配对页:规范网址就是它自己,不产出规则(自己跳自己 = 死循环,TASK-27)
      continue;
    }
    // 反序文件:自身 301 到正序页
    if (!pair.straight) {
      rules.add(`/${lang}/${dirName}/${slug} /${lang}/${dirName}/${canonical} 301`);
    }
    // 正序页:产出反序别名规则(反序 URL 没有对应文件也要能 301 到这里)
    const reverse = `${rankToSlug.get(pair.hi)}-and-${rankToSlug.get(pair.lo)}`;
    rules.add(`/${lang}/${dirName}/${reverse} /${lang}/${dirName}/${canonical} 301`);
  }
}

// Set 去重:正序页产出的反序别名规则,与反序文件自身产出的归一规则可能同一条
const rules = new Set();
const stemSlugRank = stemSlugRanks(terms.groups.heavenlyStems);
const animalSlugRank = animalSlugRanks(zodiacPairs.animals);
for (const lang of LANGS) {
  collectPairRules(rules, lang, "compatibility", stemSlugRank, "天干");
  collectPairRules(rules, lang, "zodiac/compatibility", animalSlugRank, "生肖");
}
const lines = [...rules].sort();

// 幂等:重跑替换 marker 之后的生成段,marker 之前(手写规则)原样保留
const base = readFileSync(redirectsPath, "utf8");
const kept = base.includes(MARKER) ? base.slice(0, base.indexOf(MARKER)) : (base.endsWith("\n") ? base : base + "\n");
const block = lines.length === 0
  ? ""
  : `${MARKER}\n${lines.join("\n")}\n`;
writeFileSync(redirectsPath, kept + block);
console.log(`gen-pair-redirects: ${lines.length} 条归一规则`);

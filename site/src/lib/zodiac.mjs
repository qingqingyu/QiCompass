// 生肖页 / 年份页 / 生肖总览页与 Library / 页脚共用的取数与展示推导(TASK-46.3)。
//
// 单一事实源:事实一律取 src/data/zodiac.json(tools/export_site_programmatic.py 自 backend
// 导出:地支 / 五行 / 阴阳 / 藏干 / 月份 / 时辰 / 好朋友 / 需磨合 / 1924–2043 生肖年份表 /
// 2026·2027 年份页数据),译名与地支链接取 terms.json(earthlyBranches.path 自 TASK-46.2
// 起挂动物名)。本模块只做查表与顺序推导,不做任何命理判断;未知网址段 / 未知地支 /
// 两份数据对不上 → 抛错点名(错误显式传播,不回落默认值)。
//
// 纯模块:不 import JSON、不 import site.ts(TS,裸 Node 测不了)、不 import reachability
// (组件自己判可达)——数据由调用方读入后交给 createZodiac(node --test 可直接测,
// site/tests/zodiac.test.mjs)。组件侧的统一入口是 lib/zodiac-data.mjs(读两份 JSON 调一次)。

export const BRANCH_ORDER = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"];

/** 五行 → 着色 class(与 DayMasterPage / CompatibilityPairPage 的 EL_CLASS 同一张)。 */
export const EL_CLASS = {
  木: "el-wood", 火: "el-fire", 土: "el-earth", 金: "el-metal", 水: "el-water",
};

/** 年份页网址的形态 year-of-the-{animal}-{year}(与 zodiac.json yearPages[].slug 同一规则;
 *  section-order.mjs 排序也认它;捕获组 = 生肖网址段、年份)。 */
export const YEAR_SLUG_RE = /^year-of-(?:[a-z]+-)*?([a-z]+)-(\d{4})$/;

/** 正文里的占位注释:页面层把它替换成由 zodiac.json 渲染的区块(md 只放叙述,事实不手写)。
 *  每个生肖页 / 年份页 / 总览页的 md 都要带对应占位,缺了或多了一份组件抛错——否则事实表
 *  静默消失。写成 HTML 注释:remark 原样透传、rehype 灰链插件不碰、check_site_glyphs /
 *  gen-llms 都剥注释,独有正文计数也把它当标签剥掉。 */
export const PLACEHOLDERS = {
  years: "<!-- zodiac-years -->",          // 生肖页:该生肖的 10 行年份表
  relations: "<!-- zodiac-relations -->",  // 年份页:12 生肖与该年的关系表
  animals: "<!-- zodiac-animals -->",      // 总览页:12 个生肖入口
  lichun: "<!-- zodiac-lichun -->",        // 总览页:三年立春 / 春节对照表
  lookup: "<!-- zodiac-lookup -->",        // 总览页:生肖查询工具位置(46.5 前是一句说明)
};

// 两支关系标签的站点译名(年份页关系表 / TASK-47 生肖配对共用这一份)。标签原文来自
// backend branch_relations.PAIR_RELATION_ORDER(zodiac.json relations[] 的值);英文写法沿用
// backend term_translations.py COMPAT_TERMS_EN / BRANCH_RELATION_TERMS_EN 的 Six Harmony /
// Three Harmony / Six Clash / Harm / Punishment 放在括号里,前半句用 App 的口径(好朋友 / 需磨合;
// 相害 / 相刑写成「需要多沟通 / 多点耐性」,不用吓人的词,TASK-47 任务书 47.3)。这些标签不在
// terms.json 的七组里(backend 的 COMPAT_TERMS 未导出到站点),所以在这里登记,别处不另抄。
export const RELATION_LABELS = {
  本命: { en: "Same animal: its own benming year", zhHant: "本命年(同一生肖)" },
  六合: { en: "Natural friend (Six Harmony)", zhHant: "好朋友(六合)" },
  三合: { en: "Natural friend (Three Harmony)", zhHant: "好朋友(三合)" },
  六冲: { en: "Needs patience (Six Clash)", zhHant: "需磨合(六沖)" },
  相害: { en: "Needs more communication (Harm)", zhHant: "需要多溝通(相害)" },
  相刑: { en: "Needs more patience (Punishment)", zhHant: "需要多點耐性(相刑)" },
};

/** 关系标签 → 站点文案(按语言);空数组 = 无特殊关系;标签未登记 → 抛错(不静默漏一行)。 */
export function relationText(labels, lang) {
  if (!Array.isArray(labels)) fail(`关系标签不是数组:${labels}`);
  if (labels.length === 0) return lang === "en" ? "No special relation" : "無特殊關係";
  return labels
    .map((l) => {
      const hit = Object.hasOwn(RELATION_LABELS, l) ? RELATION_LABELS[l] : undefined;
      if (!hit) fail(`关系标签 ${l} 未登记(RELATION_LABELS)`);
      return lang === "en" ? hit.en : hit.zhHant;
    })
    .join(lang === "en" ? "; " : ";");
}

function fail(msg) {
  throw new Error(`zodiac.mjs: ${msg}`);
}

/**
 * 配对页网址段(/{lang}/zodiac/compatibility/{a}-and-{b};TASK-47.5 第 4 步起生肖页事实格的
 * 「好朋友 / 需磨合」名单链到这里)。配对页只按地支顺序(子→亥)建页——反序网址只有 301
 * (gen-pair-redirects.mjs)没有页面,所以两个生肖先按地支序排好再拼:入参顺序无关,自配对
 * (a、b 同支)合法。a / b = 带 branch 与 slug 的生肖(zodiac.json animals[] 条目)。任一地支不在
 * BRANCH_ORDER → 抛错点名:indexOf 的 −1 若不拦,认不出的支会被静默排到前面,拼出一个只有
 * 301 没有页面的网址。与 zodiac-pairs.json pairs[].slug 同一规则(site/tests/zodiac.test.mjs
 * 锁 12 × 12 恰好 78 个、与它逐一相等)。
 */
export function pairSlug(a, b) {
  const ia = BRANCH_ORDER.indexOf(a?.branch);
  const ib = BRANCH_ORDER.indexOf(b?.branch);
  if (ia === -1 || ib === -1) {
    fail(`配对页网址段无从拼:地支 ${JSON.stringify([a?.branch, b?.branch])} 不在子→亥 12 支里`);
  }
  const [first, second] = ia <= ib ? [a, b] : [b, a];
  return `${first.slug}-and-${second.slug}`;
}

// ---------- 数据形状守卫 ----------
// zodiac.json 由导出脚本生成、tools/tests 锁过结构,但站点侧仍逐字段校验:页面层直接拿这些
// 字段渲染,缺了 / 坏了要在构建期点名,不能渲染成「undefined–undefined」、不能让 polarity 的
// 二元三元式把坏值静默落到「陰」(错误显式传播)。格式与 zodiac.json _meta.conventions 同口径。
const HOUR_RE = /^\d{2}:\d{2}$/;
const ISO_DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
const ISO_MINUTE_RE = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/; // content.config.ts 的 isoMoment 同格式
const GANZHI_RE = /^[\u4e00-\u9fff]{2}$/; // 端点用 \u 转义(字面区间端点会被 build_site_fonts 当正文用字扫进字体)

function requireText(v, where) {
  if (typeof v !== "string" || v === "") fail(`${where} 应为非空字符串(实得 ${JSON.stringify(v) ?? String(v)})`);
  return v;
}
function requireMatch(re, v, where, shape) {
  if (typeof v !== "string" || !re.test(v)) fail(`${where} 应为${shape}(实得 ${JSON.stringify(v) ?? String(v)})`);
  return v;
}
function requireBranchList(v, n, where) {
  if (!Array.isArray(v) || v.length !== n || v.some((b) => !BRANCH_ORDER.includes(b))) {
    fail(`${where} 应为 ${n} 个地支的数组(实得 ${JSON.stringify(v) ?? String(v)})`);
  }
  return v;
}
function requireObject(v, where) {
  if (v === null || typeof v !== "object" || Array.isArray(v)) fail(`${where} 应为对象(实得 ${JSON.stringify(v) ?? String(v)})`);
  return v;
}

/** animals[] 单条:名字 / 五行 / 阴阳 / 藏干 / 月份 / 时辰 / 好朋友 / 需磨合 逐字段。 */
function checkAnimal(a) {
  requireObject(a, "zodiac.json animals[] 条目");
  const where = `zodiac.json animals[${a.branch}]`;
  requireText(a.en, `${where}.en`);
  requireText(a.zh, `${where}.zh`);
  requireText(a.zhHant, `${where}.zhHant`);
  requireText(a.element, `${where}.element`);
  if (!EL_CLASS[a.elementZh]) fail(`${where}.elementZh=${a.elementZh} 不在五行着色表里`);
  if (a.polarity !== "yang" && a.polarity !== "yin") {
    fail(`${where}.polarity 应为 yang / yin(实得 ${JSON.stringify(a.polarity) ?? String(a.polarity)})`);
  }
  if (!Array.isArray(a.hideGan) || a.hideGan.length === 0 || a.hideGan.some((s) => typeof s !== "string" || s === "")) {
    fail(`${where}.hideGan 应为非空字符串数组(实得 ${JSON.stringify(a.hideGan) ?? String(a.hideGan)})`);
  }
  if (!Number.isInteger(a.month) || a.month < 1 || a.month > 12) {
    fail(`${where}.month 应为 1–12 的整数(实得 ${JSON.stringify(a.month) ?? String(a.month)})`);
  }
  requireObject(a.hour, `${where}.hour`);
  requireMatch(HOUR_RE, a.hour.start, `${where}.hour.start`, "HH:MM");
  requireMatch(HOUR_RE, a.hour.end, `${where}.hour.end`, "HH:MM");
  requireBranchList(a.friends, 3, `${where}.friends`);
  if (!BRANCH_ORDER.includes(a.clash)) fail(`${where}.clash 应为地支(实得 ${JSON.stringify(a.clash) ?? String(a.clash)})`);
}

/** years[] 逐行:公历年连续升序、年柱两字、年支与生肖一致、立春 / 春节格式。 */
function checkYears(years, bySlug) {
  years.forEach((y, i) => {
    requireObject(y, `zodiac.json years[${i}]`);
    const where = `zodiac.json years[${i}](year=${JSON.stringify(y.year)})`;
    if (!Number.isInteger(y.year)) fail(`${where} .year 应为整数`);
    if (i > 0 && y.year !== years[i - 1].year + 1) fail(`${where} 公历年应连续升序(上一行 ${years[i - 1].year})`);
    const animal = bySlug.get(y.animal);
    if (!animal) fail(`${where} .animal=${JSON.stringify(y.animal)} 不是生肖网址段`);
    requireMatch(GANZHI_RE, y.yearPillar, `${where}.yearPillar`, "两个汉字的干支");
    if (y.yearPillar[1] !== animal.branch || y.branch !== animal.branch) {
      fail(`${where} 年支 ${y.yearPillar[1]}(branch=${y.branch})与生肖 ${y.animal} 的地支 ${animal.branch} 不一致`);
    }
    requireMatch(ISO_MINUTE_RE, y.lichun, `${where}.lichun`, "YYYY-MM-DDTHH:mm");
    requireMatch(ISO_MINUTE_RE, y.lichunUtc, `${where}.lichunUtc`, "YYYY-MM-DDTHH:mm");
    requireMatch(ISO_DATE_RE, y.springFestival, `${where}.springFestival`, "YYYY-MM-DD");
  });
}

/**
 * yearPages[] 单条:网址段 = year-of-{animal}-{year}、起止时刻格式、与 years[] 同源互验
 * (起点 = 当年立春、止点 = 次年立春、年柱同)、relations 12 条子→亥各一且标签都已登记。
 * yearByNum = years[] 的 year → 行。 */
function checkYearPage(p, i, bySlug, byBranch, yearByNum) {
  requireObject(p, `zodiac.json yearPages[${i}]`);
  const where = `zodiac.json yearPages[${i}]`;
  if (!Number.isInteger(p.year)) fail(`${where}.year 应为整数`);
  const slugMatch = typeof p.slug === "string" ? p.slug.match(YEAR_SLUG_RE) : null;
  if (!slugMatch) fail(`${where}.slug 网址段异常(应形如 year-of-the-{animal}-{year}):${JSON.stringify(p.slug)}`);
  const animal = bySlug.get(p.animal);
  if (!animal) fail(`${where}.animal=${JSON.stringify(p.animal)} 不是生肖网址段`);
  // 网址段里的生肖与年份须与字段一致(网址段前缀的 the- 等修饰词不参与比对,由导出脚本决定)
  if (slugMatch[1] !== p.animal || Number(slugMatch[2]) !== p.year) {
    fail(`${where}.slug=${p.slug} 与 animal=${p.animal} / year=${p.year} 对不上`);
  }
  requireMatch(GANZHI_RE, p.yearPillar, `${where}.yearPillar`, "两个汉字的干支");
  if (p.branch !== animal.branch || p.yearPillar[1] !== animal.branch) {
    fail(`${where} 年支 ${p.yearPillar[1]}(branch=${p.branch})与生肖 ${p.animal} 的地支 ${animal.branch} 不一致`);
  }
  for (const k of ["startsAt", "endsAt", "startsAtUtc", "endsAtUtc"]) {
    requireMatch(ISO_MINUTE_RE, p[k], `${where}.${k}`, "YYYY-MM-DDTHH:mm");
  }
  if (!(p.startsAt < p.endsAt)) fail(`${where} 起止颠倒:${p.startsAt} → ${p.endsAt}`);
  requireMatch(ISO_DATE_RE, p.springFestival, `${where}.springFestival`, "YYYY-MM-DD");
  const row = yearByNum.get(p.year);
  const next = yearByNum.get(p.year + 1);
  if (!row || !next) fail(`${where} 的 ${p.year} / ${p.year + 1} 不在 years[] 里(起止时刻无从互验)`);
  if (row.yearPillar !== p.yearPillar || row.lichun !== p.startsAt || next.lichun !== p.endsAt) {
    fail(`${where} 与 years[] 对不上(年柱 ${row.yearPillar};立春 ${row.lichun} → ${next.lichun})`);
  }
  if (!Array.isArray(p.relations) || p.relations.map((r) => r && r.branch).join("") !== BRANCH_ORDER.join("")) {
    fail(`${where}.relations 应为子→亥 12 条各一(实得 ${JSON.stringify(p.relations && p.relations.map((r) => r && r.branch))})`);
  }
  for (const r of p.relations) {
    if (r.animal !== byBranch.get(r.branch).slug) fail(`${where}.relations[${r.branch}].animal=${JSON.stringify(r.animal)} 与地支对不上`);
    if (!Array.isArray(r.relations) || r.relations.some((l) => !Object.hasOwn(RELATION_LABELS, l))) {
      fail(`${where}.relations[${r.branch}] 的关系标签未登记(实得 ${JSON.stringify(r.relations)})`);
    }
  }
}

/**
 * 由 zodiac.json 与 terms.json 的 groups 建一份查表对象(构建进程内调用一次即可;
 * 校验两份数据互相一致,任一处对不上立即抛错)。
 * @param {object} zodiacData site/src/data/zodiac.json 的解析结果
 * @param {Record<string, Record<string, {en: string, zhHant: string, path?: string|null}>>} groups terms.json 的 groups
 */
export function createZodiac(zodiacData, groups) {
  const animals = zodiacData?.animals;
  if (!Array.isArray(animals) || animals.length !== 12) {
    fail(`zodiac.json animals 应为 12 条(实得 ${Array.isArray(animals) ? animals.length : typeof animals})`);
  }
  if (animals.map((a) => a && a.branch).join("") !== BRANCH_ORDER.join("")) {
    fail(`zodiac.json animals 不是子→亥 12 支各一条:${JSON.stringify(animals.map((a) => a && a.branch))}`);
  }
  const seenSlugs = new Set();
  for (const a of animals) {
    if (typeof a.slug !== "string" || !/^[a-z]+$/.test(a.slug)) fail(`地支 ${a.branch} 的网址段异常:${JSON.stringify(a.slug)}`);
    if (seenSlugs.has(a.slug)) fail(`生肖网址段重复:${a.slug}`);
    seenSlugs.add(a.slug);
    checkAnimal(a);
  }
  // terms.json 的地支链接 ↔ zodiac.json 的生肖网址段:两支导出同一张 backend 表,逐支对不上即抛
  const branchEntries = groups?.earthlyBranches;
  if (!branchEntries || typeof branchEntries !== "object") fail("terms.json 缺 groups.earthlyBranches(先跑 export_site_terms.py)");
  for (const a of animals) {
    const path = branchEntries[a.branch]?.path;
    const last = typeof path === "string" ? path.replace(/\/+$/, "").split("/").pop() : null;
    if (last !== a.slug) {
      fail(`terms.json earthlyBranches.${a.branch}.path=${path} 与 zodiac.json 网址段 ${a.slug} 对不上(两支导出须同批重跑)`);
    }
  }
  const years = zodiacData?.years;
  const yearPages = zodiacData?.yearPages;
  if (!Array.isArray(years) || years.length === 0) fail("zodiac.json years 缺失或为空");
  if (!Array.isArray(yearPages) || yearPages.length === 0) fail("zodiac.json yearPages 缺失或为空");

  /** 12 生肖(子→亥),每条 = zodiac.json animals[] 原样。 */
  const ANIMALS = animals;
  /** 年份页数据(按年升序)。 */
  const YEAR_PAGES = [...yearPages].sort((a, b) => a.year - b.year);
  /** 生肖年份表(公历年升序,原样)。 */
  const YEARS = years;

  const bySlug = new Map(ANIMALS.map((a) => [a.slug, a]));
  const byBranch = new Map(ANIMALS.map((a) => [a.branch, a]));
  checkYears(years, bySlug);
  const yearByNum = new Map(years.map((y) => [y.year, y]));
  yearPages.forEach((p, i) => checkYearPage(p, i, bySlug, byBranch, yearByNum));

  return {
    ANIMALS,
    YEARS,
    YEAR_PAGES,

    /** 按网址段取生肖;认不出 → 抛错点名(不回落)。 */
    animalBySlug(slug) {
      const hit = bySlug.get(slug);
      if (!hit) fail(`zodiac.json 里没有生肖网址段 ${slug}`);
      return hit;
    },
    /** 按地支取生肖;认不出 → 抛错点名。 */
    animalByBranch(branch) {
      const hit = byBranch.get(branch);
      if (!hit) fail(`zodiac.json 里没有地支 ${branch}`);
      return hit;
    },
    /** 按网址段取年份页数据;认不出 → 抛错点名。 */
    yearPageBySlug(slug) {
      const hit = YEAR_PAGES.find((p) => p.slug === slug);
      if (!hit) fail(`zodiac.json yearPages 里没有 ${slug}`);
      return hit;
    },
    /** 生肖环形前驱 / 后继(亥 → 子 回绕)。 */
    animalNeighbor(slug, delta) {
      const idx = ANIMALS.findIndex((a) => a.slug === slug);
      if (idx === -1) fail(`非生肖网址段 ${slug}`);
      return ANIMALS[(idx + delta + ANIMALS.length) % ANIMALS.length];
    },
    /** 某生肖的 10 行年份表(公历年升序);条数不足 10 = 数据坏了,抛错不渲染残表。 */
    yearsOfAnimal(slug) {
      const rows = YEARS.filter((y) => y.animal === slug);
      if (rows.length !== 10) fail(`生肖 ${slug} 的年份表应为 10 行(实得 ${rows.length};zodiac.json 导出窗口变了?)`);
      return rows;
    },
    /** 某公历年的年份表行;不在导出窗口 → 抛错点名。 */
    yearRow(year) {
      const hit = YEARS.find((y) => y.year === year);
      if (!hit) fail(`zodiac.json years 里没有 ${year} 年(导出窗口之外)`);
      return hit;
    },
    /** 地支 → 术语条目(译名 + 路径);terms.json 缺该支 → 抛错。 */
    branchTerm(branch) {
      const hit = branchEntries[branch];
      if (!hit?.path) fail(`terms.json 缺 earthlyBranches.${branch}`);
      return hit;
    },
    /** 天干 → 术语条目;缺 → 抛错。 */
    stemTerm(stem) {
      const hit = groups?.heavenlyStems?.[stem];
      if (!hit?.path) fail(`terms.json 缺 heavenlyStems.${stem}`);
      return hit;
    },
    /** 五行 → 术语条目;缺 → 抛错。 */
    elementTerm(elementZh) {
      const hit = groups?.fiveElements?.[elementZh];
      if (!hit?.path) fail(`terms.json 缺 fiveElements.${elementZh}`);
      return hit;
    },
    /** 纳音 → 术语条目(nayin 无独立页,path 为 null);缺 → 抛错。 */
    nayinTerm(nayin) {
      const hit = groups?.nayin?.[nayin];
      if (!hit) fail(`terms.json 缺 nayin.${nayin}`);
      return hit;
    },
  };
}

/** 把 HTML 片段插进渲染后的正文:占位注释必须恰好出现一次,否则抛错(事实表静默消失 = 坏页)。 */
export function injectBlock(articleHtml, placeholder, html, where) {
  const count = articleHtml.split(placeholder).length - 1;
  if (count !== 1) {
    fail(`${where}: 正文占位 ${placeholder} 应恰好出现一次(实际 ${count} 次)——事实表由页面层渲染,md 里要留这一行`);
  }
  return articleHtml.replace(placeholder, html);
}

// ---------- 由 zodiac.json 渲染的事实区块(HTML 字符串;页面层用 injectBlock 插进正文) ----------
// 为什么是字符串而不是组件:事实区块要落在 md 正文的某个章节之内(ArticleLayout 的 html 是
// 渲染后的字符串),所以由页面层生成 HTML 再替换占位注释。表格用 ArticleLayout 的
// .prose table 样式,不另写 CSS。链接由调用方的 link(href, inner) 决定形态——这条 HTML
// 不经 rehype 灰链插件,可达性(未发布 / 分区未开 → 灰 span)要在 link 里自己判。

/** HTML 转义:值来自导出 JSON 与 terms.json,不是用户输入,仍逐值转义(不赌数据永远干净)。 */
export function esc(value) {
  return String(value)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function table(head, rows) {
  return (
    `<table class="zodiac-table"><thead><tr>${head.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead>` +
    `<tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table>`
  );
}

/** 生肖页的年份表(10 行):公历年 | 年柱 | 纳音 | 立春(开始,北京时间) | 春节(对照)。
 *  有年份页的行(2026 / 2027)年份数字链到年份页。rows = Z.yearsOfAnimal(slug)。 */
export function renderYearsTable(rows, lang, Z, link) {
  const zh = lang !== "en";
  const head = zh
    ? ["年", "年柱", "納音", "立春(開始,北京時間)", "春節(對照)"]
    : ["Year", "Year pillar", "Na Yin", "Lichun (starts, Beijing time)", "Spring Festival (for comparison)"];
  return table(head, rows.map((y) => {
    Z.animalBySlug(y.animal); // 认不出的网址段在这里就抛,不等到表渲染一半
    const nayin = Z.nayinTerm(y.nayin);
    // 年份页网址段取 zodiac.json yearPages[](year-of-the-{animal}-{year}),不在这里另拼
    const yearPage = Z.YEAR_PAGES.find((p) => p.year === y.year);
    const yearText = esc(y.year);
    return [
      yearPage ? link(`/zodiac/${yearPage.slug}`, yearText) : yearText,
      `<span class="zh">${esc(y.yearPillar)}</span>`,
      esc(zh ? nayin.zhHant : nayin.en),
      esc(y.lichun.replace("T", " ")),
      esc(y.springFestival),
    ];
  }));
}

/** 年份页的关系表(12 行,子→亥):生肖 | 地支 | 与这一年的关系。link 同上。 */
export function renderRelationsTable(yearPage, lang, Z, link) {
  const zh = lang !== "en";
  const head = zh ? ["生肖", "地支", "與這一年的關係"] : ["Animal", "Branch", "Relation to this year"];
  return table(head, yearPage.relations.map((r) => {
    const animal = Z.animalByBranch(r.branch);
    const name = zh ? animal.zhHant : `${animal.en} · <span class="zh">${esc(animal.zh)}</span>`;
    return [
      link(`/zodiac/${animal.slug}`, name),
      `<span class="zh ${EL_CLASS[animal.elementZh]}">${esc(r.branch)}</span>`,
      esc(relationText(r.relations, lang)),
    ];
  }));
}

/** 总览页的三年对照表:公历年 | 立春(北京时间) | 春节 | 两种算法结果不同的出生日期。
 *  差别窗口由数据推:春节晚于立春 → 立春(含时刻)到春节前一天;春节早于立春 → 春节到立春
 *  (立春当天只到时刻为止,时刻之前仍属上一个生肖)。 */
export function renderLichunTable(years, lang, Z, link) {
  const zh = lang !== "en";
  const head = zh
    ? ["年", "年柱", "立春(北京時間)", "春節", "兩種算法結果不同的出生日期"]
    : ["Year", "Year pillar", "Lichun (Beijing time)", "Spring Festival", "Birth dates where the two rules differ"];
  return table(head, years.map((year) => {
    const row = Z.yearRow(year);
    const prev = Z.yearRow(year - 1);
    const a = Z.animalBySlug(row.animal);
    const b = Z.animalBySlug(prev.animal);
    const lichunDay = row.lichun.slice(0, 10);
    const lichunTime = row.lichun.slice(11);
    const animalName = (x) => (zh ? x.zhHant : x.en);
    let window;
    if (row.springFestival > lichunDay) {
      const until = dayBefore(row.springFestival);
      window = zh
        ? `${lichunDay} ${lichunTime} 之後到 ${until} 出生:按立春屬${animalName(a)},按春節屬${animalName(b)}`
        : `Born ${lichunDay} (after ${lichunTime}) to ${until}: ${animalName(a)} by Lichun, ${animalName(b)} by Spring Festival`;
    } else {
      window = zh
        ? `${row.springFestival} 到 ${lichunDay} ${lichunTime} 之前出生:按春節屬${animalName(a)},按立春屬${animalName(b)}`
        : `Born ${row.springFestival} to ${lichunDay} (before ${lichunTime}): ${animalName(a)} by Spring Festival, ${animalName(b)} by Lichun`;
    }
    const yearPage = Z.YEAR_PAGES.find((p) => p.year === row.year);
    const yearText = esc(row.year);
    return [
      yearPage ? link(`/zodiac/${yearPage.slug}`, yearText) : yearText,
      `<span class="zh">${esc(row.yearPillar)}</span>`,
      esc(row.lichun.replace("T", " ")),
      esc(row.springFestival),
      esc(window),
    ];
  }));
}

function dayBefore(isoDate) {
  const [y, m, d] = isoDate.split("-").map(Number);
  const t = Date.UTC(y, m - 1, d) - 24 * 60 * 60 * 1000;
  const date = new Date(t);
  const pad = (n) => String(n).padStart(2, "0");
  return `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())}`;
}

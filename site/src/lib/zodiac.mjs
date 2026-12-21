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

/** 生肖分区路径段:总览页 /{lang}/zodiac,生肖页 /{lang}/zodiac/{animal},年份页
 *  /{lang}/zodiac/year-of-{animal}-{year}(TASK-47 的生肖配对在 /{lang}/zodiac/compatibility/…)。 */
export const ZODIAC_PATH = "/zodiac";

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
  if (animals.map((a) => a.branch).join("") !== BRANCH_ORDER.join("")) {
    fail(`zodiac.json animals 不是子→亥 12 支各一条:${animals.map((a) => a.branch)}`);
  }
  const seenSlugs = new Set();
  for (const a of animals) {
    if (typeof a.slug !== "string" || !/^[a-z]+$/.test(a.slug)) fail(`地支 ${a.branch} 的网址段异常:${a.slug}`);
    if (seenSlugs.has(a.slug)) fail(`生肖网址段重复:${a.slug}`);
    seenSlugs.add(a.slug);
    if (!EL_CLASS[a.elementZh]) fail(`地支 ${a.branch} 的五行 ${a.elementZh} 不在五行着色表里`);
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
  for (const p of yearPages) {
    if (typeof p.slug !== "string" || !YEAR_SLUG_RE.test(p.slug)) fail(`yearPages 的网址段异常:${p.slug}`);
    if (!Array.isArray(p.relations) || p.relations.length !== 12) fail(`yearPages ${p.slug} 的 relations 应为 12 条`);
  }

  /** 12 生肖(子→亥),每条 = zodiac.json animals[] 原样。 */
  const ANIMALS = animals;
  /** 年份页数据(按年升序)。 */
  const YEAR_PAGES = [...yearPages].sort((a, b) => a.year - b.year);
  /** 生肖年份表(公历年升序,原样)。 */
  const YEARS = years;

  const bySlug = new Map(ANIMALS.map((a) => [a.slug, a]));
  const byBranch = new Map(ANIMALS.map((a) => [a.branch, a]));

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

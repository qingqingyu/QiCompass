// 内容分区名表(TASK-39):`gen-llms.mjs`(llms.txt 的分区标题、「站上有哪些内容」那句)、
// Library 页的结构化数据 / meta description(按已上线分区生成的那句话,TASK-39.5)、
// Library 页标题与首页描述(TASK-42.1,src/lib/site-copy.mjs)共用这一份数据与同一条
// 「分区已上线」判定——新增分区时在这里登记,各处自动跟随;gen-llms.mjs 遇到没登记的
// 分区直接抛错(不静默漏列)。并列名词短片的拼法 joinEn / joinZh 也只在这里有一份
// (TASK-42.1 收成一份;site/tests/sections.test.mjs 锁全站没有第二份)。
//
// key = URL 里语言段之后的首段(/{lang}/{key}/… 详情页,/{lang}/{key} 总览页)。
// heading = 分区标题;mention = 句子里用的名词短语(带数量,数量是领域事实:十天干、
// 十神、55 对、5 行、20 颗、60 柱);title = <title> 里用的短名(<title> 连同品牌后缀
// 须 ≤ 60 字符,heading 放不下时靠它——en 的「Compatibility Pairs」连同另外两个分区放不进
// 60,用「Pairs」;与 heading 相同就写同一个词;生肖分区同理用「Zodiac」)。

export const LANGS = ["en", "zh-hant"];

/** 内容分区(按展示顺序)。 */
export const SECTIONS = [
  {
    key: "day-master",
    en: { heading: "Day Masters", mention: "the ten Day Masters", title: "Day Masters" },
    "zh-hant": { heading: "日主", mention: "十日主", title: "日主" },
  },
  {
    key: "ten-gods",
    en: { heading: "Ten Gods", mention: "the Ten Gods", title: "Ten Gods" },
    "zh-hant": { heading: "十神", mention: "十神", title: "十神" },
  },
  {
    key: "compatibility",
    en: { heading: "Compatibility Pairs", mention: "the 55 Day Master compatibility pairs", title: "Pairs" },
    "zh-hant": { heading: "合盤配對", mention: "55 組日主合盤配對", title: "合盤配對" },
  },
  {
    // TASK-46.3(2026-12-21):生肖 12 页 + 总览 + 年份页;title 用短名 Zodiac——四个分区的
    // heading 连同品牌后缀放不进 60 字符(site-copy.mjs 的 Library 标题按需退到短名版)
    key: "zodiac",
    en: { heading: "Chinese Zodiac", mention: "the 12 Chinese zodiac animals", title: "Zodiac" },
    "zh-hant": { heading: "生肖", mention: "十二生肖", title: "生肖" },
    // 分区内的小节(TASK-47 生肖配对,2026-12-22 接入):/{lang}/zodiac/compatibility/{a}-and-{b} 归
    // zodiac 分区管(launch.json 的同一个前缀开关),但 llms.txt 里单独成小节;key = 分区之后的
    // 网址段。gen-llms 的 classify 与小节标题都从这里取;分区内总览页 /{lang}/zodiac/compatibility
    // (比详情页少一段)按 overview 组列
    subsections: {
      compatibility: { en: { heading: "Chinese Zodiac Compatibility" }, "zh-hant": { heading: "生肖配對" } },
    },
  },
];

/** 分区总览页(/{lang}/{key})与站务页两组的标题(不是内容分区,不进「站上有哪些内容」那句)。 */
export const PAGE_GROUPS = {
  overview: { en: { heading: "Overviews" }, "zh-hant": { heading: "總覽" } },
  pages: { en: { heading: "Site pages" }, "zh-hant": { heading: "站務頁" } },
};

/** key 是否是已登记的内容分区。 */
export function isSection(key) {
  return SECTIONS.some((s) => s.key === key);
}

/**
 * 分区是否已上线 = 站点里至少有一个它的页面(总览页或任一详情页)。routes 是带语言前缀的
 * 站点路径集合(gen-llms 传 dist 可收录页的路径,Library 页 / 首页传可达路由全集),同一分区
 * 任一语言腿有页就算。
 *
 * 两份输入在默认构建下对每个分区判定相同(可收录内容页 = 已发布 ∧ 分区开关已开,即
 * isReachable;已发布但分区关着的页没有站内入链,由 check_site_seo 规则 13 的孤页检查拦下)
 * ——site/tests/library-jsonld.test.mjs 按真实 dist 锁两侧判定一致。预览构建
 * (SITE_PREVIEW_DRAFTS=1)是已知的唯一分叉:草稿页可达但 noindex,只有草稿的分区 Library 页
 * 会算作已上线(页面上它确实可点)、llms.txt 不列;预览产物不部署,默认构建不受影响。
 */
export function sectionIsLive(section, routes) {
  for (const lang of LANGS) {
    const prefix = `/${lang}/${section.key}`;
    for (const r of routes) {
      if (r === prefix || r.startsWith(prefix + "/")) return true;
    }
  }
  return false;
}

/**
 * 已上线的内容分区(按展示顺序)。页面侧的四处生成文案(Library 描述 / Library 标题 /
 * 首页描述)与 gen-llms 的分区标题都经这里取名单——同一份名表、同一条判定。
 */
export function liveSections(routes) {
  return SECTIONS.filter((s) => sectionIsLive(s, routes));
}

/** 分区是否登记了某个小节(key = 分区之后的网址段;见 SECTIONS 的 subsections)。 */
export function hasSubsection(section, key) {
  return Object.hasOwn(section.subsections ?? {}, key);
}

/** 分区内小节的标题按语言取;分区没登记该小节 / 缺标题 → 抛错点名(不静默拼出「### undefined」)。 */
export function subsectionName(section, lang, key) {
  if (!hasSubsection(section, key)) {
    throw new Error(`sections.mjs: 分区 ${section.key} 没登记小节 ${key}(在 SECTIONS 的 subsections 登记)`);
  }
  const sub = section.subsections[key];
  if (sub === null || typeof sub !== "object") {
    throw new Error(`sections.mjs: 分区 ${section.key} 的小节 ${key} 须是 { en: { heading }, "zh-hant": { heading } } 形态`);
  }
  const names = sub[lang] ?? sub.en;
  const name = names?.heading;
  if (typeof name !== "string" || name.trim() === "") {
    throw new Error(`sections.mjs: 分区 ${section.key} 的小节 ${key} 缺 ${lang}.heading`);
  }
  return name;
}

/** 分区名按语言取(field = heading / mention / title)。缺该语言回落 en;字段本身缺失 / 为空
 *  → 抛错点名。不返回 undefined:它会被 join(", ") / 模板串静默拼成「The BaZi Library — , , Pairs」
 *  「library of undefined」,长度规则拦不住(2026-12-21 双 review 轮 1 实测),而部署只跑
 *  npm run build、不跑 node 测试——登记分区时三种写法都要给,别指望 sections.test.mjs 兜。 */
export function sectionName(section, lang, field = "heading") {
  const names = section[lang] ?? section.en;
  const name = names?.[field];
  if (typeof name !== "string" || name.trim() === "") {
    throw new Error(
      `sections.mjs: 分区 ${section.key} 的 ${lang}.${field} 缺失(heading / mention / title 登记分区时都要给;` +
      `缺了会被静默拼进标题 / 描述)`);
  }
  return name;
}

/**
 * 英文并列:A and B / A, B and C;单个原样。空列表抛错:零个分区时句子该长什么样
 * (整段不写 / 换一句 / 直接报错)是调用方按页面语义定的,拼一个空串进模板只会得到
 * 「library of .」这种残句(2026-12-17 实测),而且长度检查未必拦得住。
 */
export function joinEn(items) {
  if (items.length === 0) throw new Error("joinEn: 空列表(零个分区时由调用方决定句子的形态,不要把空串拼进模板)");
  return items.length === 1 ? items[0] : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;
}

/**
 * 中文并列:A、B,以及 C;单个原样。connector = 末项前的连接段(含它自己的标点),默认
 * 「,以及」;首页描述那种后面直接接「的」的句子传「與」(「附日主、十神與合盤配對的繁體中文
 * 知識庫」,「以及」留给后面接破折号的句子)。连接段与末项之间只在末项以 ASCII 字母 /
 * 数字开头时留一个空格(站内中英混排口径:「以及 55 組日主合盤配對」),汉字开头不留——
 * 此前恒留,两个分区时生成「十日主,以及 十神」(2026-12-17 总 review 实测)。
 * 空列表同样抛错(理由同 joinEn)。
 */
export function joinZh(items, connector = ",以及") {
  if (items.length === 0) throw new Error("joinZh: 空列表(零个分区时由调用方决定句子的形态,不要把空串拼进模板)");
  if (items.length === 1) return items[0];
  const last = items[items.length - 1];
  return `${items.slice(0, -1).join("、")}${connector}${/^[A-Za-z0-9]/.test(last) ? " " : ""}${last}`;
}

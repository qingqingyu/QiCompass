// 站点常量与 i18n UI 词条(S01 基础版;术语译名一律等 S02 从 backend 导出,不在这里另起)。

export const SITE = {
  domain: 'https://knowfate.app',
  email: 'hello@knowfate.app',
  /** <title> 后缀与品牌字样,按语言取(规格 README §13) */
  brand: {
    en: { word: 'KNOWFATE', titleSuffix: '| KnowFate', seal: '观', copyright: '© 2026 KnowFate' },
    'zh-hant': { word: '觀命', titleSuffix: '| 觀命 KnowFate', seal: '觀', copyright: '© 2026 觀命 KnowFate' },
  },
} as const;

export type Lang = keyof typeof SITE.brand;

export const LANGS: Lang[] = ['en', 'zh-hant'];

export function isLang(v: string): v is Lang {
  return v === 'en' || v === 'zh-hant';
}

/** en 页面中文用 SC 字体族;zh-hant 页面用 TC */
export function zhFamily(lang: Lang): string {
  return lang === 'en' ? 'zh' : 'tc';
}

/** 从任意 path 剥掉语言前缀 */
export function stripLang(path: string): { lang: Lang; rest: string } {
  const parts = path.replace(/\/+$/, '').split('/').filter(Boolean);
  const first = parts[0];
  if (isLang(first)) {
    return { lang: first, rest: '/' + parts.slice(1).join('/') };
  }
  // 无语言前缀(理论只在 _redirects 前的 / 出现)按默认语言 en
  return { lang: 'en', rest: path };
}

/** 给 rest 加上目标语言前缀;根为 /en */
export function langPath(lang: Lang, rest: string): string {
  const clean = rest.replace(/\/+$/, '');
  return '/' + lang + (clean === '' || clean === '/' ? '' : clean);
}

/** OG 静态图的页面类型(S06 降级方案:每类型 × 语言一张 1200×630,
 *  由 tools/build_site_og.py 生成到 site/public/og/;guides 等 S07 落地时
 *  再入列)。Satori 获批改构建期逐页生成后此枚举退役。 */
export const OG_TYPES = ['home', 'library', 'calculator', 'day-master', 'ten-gods', 'page'] as const;
export type OgType = (typeof OG_TYPES)[number];

/** OG 图站点路径(相对);BaseHead 要绝对 URL,由调用方拼 SITE.domain。 */
export function ogPath(type: OgType, lang: Lang): string {
  return `/og/${type}-${lang}.png`;
}

type UiStrings = {
  nav: { calculator: string; library: string; guides: string; today: string; app: string };
  getTheApp: string;
  /** 页头按钮 prelaunch 态且 cta.notifyForm=true 时(TASK-19):锚到首页 App 区的邮箱表单(#app;
   *  2026-12-21 TASK-45.5 起 hero 是排盘速填表单,邮箱表单只在 App 区);notifyForm=false 时页头改用 nav.app 指向 /app */
  notifyMe: string;
  /** 未上线灰显占位的悬停提示(Header 导航) */
  comingSoon: string;
  /** cta.notifyForm=false(prelaunch 且邮箱表单下线)时,表单位置的静态文案;
   *  NotifyOrAppStore / CtaPanel 共用这一份(CJK 用词 ⊂ comingSoon,不引入新字形) */
  comingSoonCta: string;
  /** 主导航 aria-label(Header <nav>) */
  navAria: string;
  skipToContent: string;
  langSwitch: { current: string; other: string };
  menuLabel: string;
  homeAria: string;
  footer: {
    tagline: string;
    colDayMasters: string;
    colTenGods: string;
    /** 生肖列(TASK-46.3):12 生肖入口 + 总览 */
    colZodiac: string;
    colZodiacOverview: string;
    colElements: string;
    colTools: string;
    allDayPillars: string;
    disclaimer: string;
  };
};

export const UI: Record<Lang, UiStrings> = {
  en: {
    nav: { calculator: 'Calculator', library: 'Library', guides: 'Guides', today: 'Today', app: 'The App' },
    getTheApp: 'Get the app',
    notifyMe: 'Notify me',
    comingSoon: 'Coming soon',
    comingSoonCta: 'Coming soon to the App Store.',
    navAria: 'Primary',
    skipToContent: 'Skip to content',
    langSwitch: { current: 'EN', other: '繁' },
    menuLabel: 'Menu',
    homeAria: 'KnowFate home',
    footer: {
      tagline: 'A BaZi (Four Pillars) reference and free calculator. Deterministic charts, careful words — for self-reflection, not prediction.',
      colDayMasters: 'Day Masters',
      colTenGods: 'Ten Gods',
      colZodiac: 'Chinese Zodiac',
      colZodiacOverview: 'All 12 animals',
      colElements: 'Elements & Stars',
      colTools: 'Tools & Guides',
      allDayPillars: 'All 60 day pillars',
      disclaimer: 'For entertainment and self-reflection only. No predictions, no promises.',
    },
  },
  'zh-hant': {
    nav: { calculator: '排盤器', library: '辭典', guides: '指南', today: '今日', app: 'App' },
    getTheApp: '取得 App',
    notifyMe: '上架通知我',
    comingSoon: '即將上線',
    comingSoonCta: '即將上線 App Store。',
    navAria: '主選單',
    skipToContent: '跳到主要內容',
    langSwitch: { current: '繁', other: 'EN' },
    menuLabel: '選單',
    homeAria: '觀命 KnowFate 首頁',
    footer: {
      tagline: '八字(四柱)知識站與免費排盤器。確定性排盤,措辭克制——供自我認識,不作預測。',
      colDayMasters: '十日主',
      colTenGods: '十神',
      colZodiac: '生肖',
      colZodiacOverview: '十二生肖總覽',
      colElements: '五行與神煞',
      colTools: '工具與指南',
      allDayPillars: '六十甲子日柱',
      disclaimer: '內容僅供娛樂與自我認識參考,不作預測與承諾。',
    },
  },
};

// 上线开关(TASK-18,2026-11-27;语义 TASK-22 修订,2026-11-30):唯一事实源是
// site/src/data/launch.json——翻开关只改那一个文件;校验脚本
// (check_site_content.py)与可达性数据层(reachability.mjs)都消费它。
// 匹配核心在 launch.mjs(TS 与裸 Node 测试共用),Python 侧按同一规则另有一份
// 实现,行为一致性由两侧共读的 site/tests/fixtures/launch-cases.json 锁定。
//
// 分区开关的含义(TASK-22 起改为「该分区允许出链」):开关开着 ∧ 目标页存在
// 才出链(页面级可达 isReachable,见 reachability.mjs),没写的目标照旧灰显——
// 每发布一批内容页即可开放对应分区,不必等整个分区写完;反过来,关分区前必须
// 先把该分区已发布的页改回 published: false,否则 check_site_seo 的孤页检查
// 会拦下。组件侧不再有 isLaunched:出链一律过 reachability.mjs 的 isReachable
// (此前三种判断并存的根源,已收敛为单一数据层)。

/** 页头主导航(hreflang 互指 + 面包屑都以这些路径为骨架)。
 * path 一律存「rest 形态」(不带语言前缀)——langPath(lang, path) 的契约如此,
 * 带前缀的字面量会被二次前缀(曾产出 /en/en/bazi-calculator 全站断链)。 */
export const NAV = [
  { key: 'calculator', path: '/bazi-calculator' },
  { key: 'library', path: '/library' },
  { key: 'guides', path: '/guides' },
  { key: 'today', path: '/today' },
  { key: 'app', path: '/app' },
] as const;

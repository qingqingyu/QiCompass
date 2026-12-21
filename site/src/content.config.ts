// Astro 5 content collections(S02 #3)。每种页面类型一个 collection。
// 术语枚举(stem/god/star/element)直接取自 src/data/terms.json——单一事实源,
// backend 改词 → 重跑 export_site_terms.py → 枚举自动跟随,无第二处词表。
// reviewedBy 门槛是 superRefine(构建失败,不是警告):published: true 必须有人工过目记录。
// 结构注意:superRefine 返回 ZodEffects(没有 .extend),所以 refine 必须放在
// 每个 collection 的 extend() **之后**统一挂 refineBase,不能挂在 base 上。
import { defineCollection, z } from 'astro:content';
import { glob } from 'astro/loaders';
import terms from './data/terms.json';
import zodiacPairs from './data/zodiac-pairs.json';
import { STEM_ORDER } from './lib/daymaster.mjs';

const stemKeys = Object.keys(terms.groups.heavenlyStems) as [string, ...string[]];
const branchKeys = Object.keys(terms.groups.earthlyBranches) as [string, ...string[]];
const godKeys = Object.keys(terms.groups.tenGods) as [string, ...string[]];
const starKeys = Object.keys(terms.groups.shensha) as [string, ...string[]];
const elementKeys = Object.keys(terms.groups.fiveElements) as [string, ...string[]];

const dateStr = z.string().regex(/^\d{4}-\d{2}-\d{2}$/, '日期格式 YYYY-MM-DD');
const isoMoment = z.string().regex(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/, '时刻格式 YYYY-MM-DDTHH:mm(北京时间)');
const urlSlug = z.string().regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/, 'slug 格式:小写字母数字加连字符');
// FAQ 条目固定 id(TASK-39.1):页内锚点 `faq-{id}`(FaqList / FaqBlock / 首页)与 FAQPage
// 结构化数据的 Question.url 都靠它,外部链接与 AI 引用一旦出现就永不改(规则见
// CONTENT_GUIDE.md)。格式同 slug,≤48 字符;渲染时带 faq- 前缀,与章节锚点(不得以
// faq- 开头)、答案框 in-short 互不冲突,生成时不必避让。生成:python3 tools/add_faq_ids.py
const faqId = z.string()
  .regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/, 'faq id 格式:小写字母数字加连字符')
  .max(48, 'faq id ≤48 字符');

// 双语腿 entry id(S07 批次一实测修):astro glob loader 的默认 id 优先取
// frontmatter slug(generateIdDefault),而双腿 slug 天然同名(jia-wood 的
// en/zh-hant 两腿都叫 jia-wood)→ 撞 id,字典序靠后的腿(zh-hant)静默覆盖
// 靠前的(en 五页整批从 collection 消失、不进 dist,只留一条 WARN)。id 改用
// 「语言目录/文件名」(entry = base 起的 posix 相对路径,如 en/jia-wood.md),
// 语言内天然唯一;URL 仍由 frontmatter slug 承担,不受影响。
const langLegId = ({ entry }: { entry: string }) => entry.replace(/\.md$/, '');

// H2 章节约定(详见 CONTENT_GUIDE.md):正文用 `## 壹|人生主线` 形式,
// 模板按 `{中文数字}|{标题}` 拆分渲染大写数字编号;不用 frontmatter sections 数组。
const base = z.object({
  /** 页面主词(en ≤60 字符;zh-hant 同限,含标点)。品牌后缀「| 觀命 KnowFate」
   *  由布局层拼接,**超 60 时布局不加后缀**(规格 §6;拼接规则见 Base.astro →
   *  BaseHead.astro 的 fullTitle)——此处 60 是主词自身上限,不含后缀。 */
  title: z.string().min(1).max(60),
  /** meta description:一句完整回答,长度按语言分档(refineBase 校验)——
   *  en 140–160 字符(规格原口径);zh-hant 60–90 字(2026-11-27 外评修订:
   *  140–160 是英文搜索摘要口径,中文这么长会被搜索引擎截断,规格原稿未分语言) */
  description: z.string().min(1),
  /** URL slug;须与文件名一致(由 check_site_content.py 校验) */
  slug: urlSlug,
  /** 语言;须与目录段一致(src/content/{type}/{lang}/{slug}.md) */
  lang: z.enum(['en', 'zh-hant']),
  /** In short 答案框:en ≤60 词 / zh-hant ≤120 字(refineBase 校验) */
  inShort: z.string().min(1),
  /** 内容更新日期(非发布日期;JSON-LD dateModified 用) */
  updated: dateStr,
  /** 发布开关;true 必须有 reviewedBy(人工过目) */
  published: z.boolean().default(false),
  /** FAQ 2–4 条,与 FAQPage JSON-LD 一一对应(S03 模板落);每条带固定 id(锚点 faq-{id},
   *  TASK-39.1),同页唯一(refineBase);en / zh-hant 双胞胎页按位置同 id(tools/check_site_content.py) */
  faq: z.array(z.object({ q: z.string().min(1), a: z.string().min(1), id: faqId })).min(2).max(4),
  /** 人工过目记录;published: true 时非空(refineBase 强制) */
  reviewedBy: z
    .object({ date: dateStr, reviewer: z.string().min(1) })
    .nullable()
    .default(null),
  /** 本页自身的术语键(自动内链跳过;一般不需要手填——插件按页面 URL 自动跳过) */
  selfTermKeys: z.array(z.string()).default([]),
  /** 竖排题签(hero 右侧装饰,如「参天之木」;可选,≤8 字) */
  vtext: z.string().min(1).max(8).optional(),
});

function refineBase(data, ctx) {
  if (data.published && !data.reviewedBy) {
    ctx.addIssue({
      code: z.ZodIssueCode.custom,
      path: ['reviewedBy'],
      message: 'published: true 需要 reviewedBy(人工过目:日期 + 审阅人);缺审不许发布',
    });
  }
  // 长度分语言(2026-11-27 外评修订,原 140–160 为英文口径套全员)
  const descLimit = data.lang === 'zh-hant'
    ? { min: 60, max: 90, label: '60–90 字' }
    : { min: 140, max: 160, label: '140–160 字符' };
  if (data.description.length < descLimit.min || data.description.length > descLimit.max) {
    ctx.addIssue({
      code: z.ZodIssueCode.custom,
      path: ['description'],
      message: `description ${data.lang} 需 ${descLimit.label}(当前 ${data.description.length})`,
    });
  }
  // 正则端点一律用 \u 转义(2026-11-27 外评修复):字面区间端点(U+9FFF/U+FAFF
  // 等非映射码位)会被 build_site_fonts.py 当正文用字扫进硬性要求,字体必缺。
  const hasCJK = /[\u3000-\u9FFF\uF900-\uFAFF]/.test(data.inShort);
  if (hasCJK) {
    if (data.inShort.length > 120) {
      ctx.addIssue({ code: z.ZodIssueCode.custom, path: ['inShort'], message: 'inShort 中文 ≤120 字(答案框定义句)' });
    }
  } else if (data.inShort.trim().split(/\s+/).length > 60) {
    ctx.addIssue({ code: z.ZodIssueCode.custom, path: ['inShort'], message: 'inShort 英文 ≤60 词(答案框定义句)' });
  }
  // faq id 同页唯一(锚点 faq-{id} 是页内 DOM id,重复 = 浏览器只滚到第一条)
  const dup = data.faq.find((f, i) => data.faq.findIndex((g) => g.id === f.id) !== i);
  if (dup) {
    ctx.addIssue({ code: z.ZodIssueCode.custom, path: ['faq'], message: `faq id "${dup.id}" 同页重复` });
  }
}

const dayMaster = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/day-master', generateId: langLegId }),
  schema: base
    .extend({
      /** 日主天干(甲…癸;术语枚举来自 terms.json) */
      stem: z.enum(stemKeys),
      element: z.enum(elementKeys),
      polarity: z.enum(['yang', 'yin']),
      /** OG 图 / 视觉素材引用(S06 OG 生成前可空) */
      image: z.string().optional(),
    })
    .superRefine(refineBase),
});

const tenGods = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/ten-gods', generateId: langLegId }),
  schema: base
    .extend({
      /** 十神(比肩…偏印;偏官与七杀同页) */
      god: z.enum(godKeys),
    })
    .superRefine(refineBase),
});

const fiveElements = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/five-elements', generateId: langLegId }),
  schema: base
    .extend({
      /** 五行(木火土金水;规格 §3 一批含 5 个总览页,S07 产出) */
      element: z.enum(elementKeys),
    })
    .superRefine(refineBase),
});

const stars = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/stars', generateId: langLegId }),
  schema: base
    .extend({
      /** 神煞(天乙贵人…红艳,20 个) */
      star: z.enum(starKeys),
      /** 查法一句话(按日干或年支查表;《三命通会》单一来源) */
      lookupBasis: z.string().min(1),
    })
    .superRefine(refineBase),
});

const guides = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/guides', generateId: langLegId }),
  schema: base
    .extend({
      /** 阅读时长(分钟;首页 Guides 列表展示) */
      readingMinutes: z.number().int().positive(),
    })
    .superRefine(refineBase),
});

const zodiac = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/zodiac', generateId: langLegId }),
  schema: base
    .extend({
      /** 生肖(地支与生肖合一,规格 §3) */
      animal: z.string().min(1),
      /** 地支(子…亥) */
      branch: z.enum(branchKeys),
      element: z.enum(elementKeys),
      /** 好朋友(六合 1 + 三合 2)/ 需磨合(六冲 1):构建期从后端 branch_relations.py
       *  导出的 terms.json branchRelations 取,不手填;手填值若与导出不一致
       *  由 check_site_content.py FAIL(frontmatter 可整字段省略) */
      friends: z.array(z.string()).optional(),
      clash: z.string().optional(),
    })
    .superRefine(refineBase),
});

const zodiacYear = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/zodiac-year', generateId: langLegId }),
  schema: base
    .extend({
      /** 年份(公历) */
      year: z.number().int(),
      /** 该年年柱干支(2 字,如 丙午;端点 \u 转义,同上) */
      yearPillar: z.string().regex(/^[\u4e00-\u9fff]{2}$/, '年柱干支 2 个汉字(区间端点用转义写法,同 hasCJK 注)'),
      /** 起止 = 立春到次年立春(北京时间;引擎导出,不手填) */
      startsAt: isoMoment,
      endsAt: isoMoment,
    })
    .superRefine(refineBase),
});

// 分区总览页(ten-gods / five-elements / … 分区的 /{lang}/{section} 根路径):
// slug = 分区名(路由段),URL 无集合段。页面层 pages/[lang]/{section}.astro 按
// slug 硬映射(新分区须同步建页面文件);用 dynamic [lang] 换 getStaticPaths
// 草稿门(published:false 不进 dist,同各 [slug].astro)。check_site_content.py
// 对本集合做路由推导特例(/{lang}/{slug},无 /overview 段)。
const overview = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/overview', generateId: langLegId }),
  schema: base.superRefine(refineBase),
});

// 合盘配对页(TASK-37,S11「配对」类):55 对 × en / zh-hant。页面上的事实(十神、
// 生克方向、合冲)从 src/data/compat-pairs.json 取(export_site_programmatic.py 导出),
// md 正文只放叙述;frontmatter 只登记两个日主。slug 必须等于两干 slug 按天干顺序拼成
// 的 {a}-and-{b}(含自配对 x-and-x)——与 gen-pair-redirects.mjs、check_site_content.py
// 同一规则:配对页只按正序建页,反序网址只做 301。
const stemSlugOf = (stem: string): string => {
  const entry = (terms.groups.heavenlyStems as Record<string, { path: string | null }>)[stem];
  if (!entry || !entry.path) throw new Error(`terms.json 缺 heavenlyStems.${stem} 的 path`);
  return entry.path.replace(/\/+$/, '').split('/').pop() as string;
};
const compatibility = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/compatibility', generateId: langLegId }),
  schema: base
    .extend({
      /** 配对的两个日主(甲…癸);A 按 STEM_ORDER 不晚于 B */
      stemA: z.enum(stemKeys),
      stemB: z.enum(stemKeys),
    })
    .superRefine((data, ctx) => {
      refineBase(data, ctx);
      const ia = STEM_ORDER.indexOf(data.stemA);
      const ib = STEM_ORDER.indexOf(data.stemB);
      if (ia > ib) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['stemB'],
          message: `配对须按天干顺序:A(${data.stemA}) 应不晚于 B(${data.stemB})——反序网址只做 301,没有页面`,
        });
      }
      const expected = `${stemSlugOf(data.stemA)}-and-${stemSlugOf(data.stemB)}`;
      if (data.slug !== expected) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['slug'],
          message: `slug 须等于两干 slug 按正序拼成的 ${expected}(当前 ${data.slug})`,
        });
      }
    }),
});

// 生肖配对页(TASK-47,/{lang}/zodiac/compatibility/{a}-and-{b}):78 对 × en / zh-hant(66 个不同
// 生肖组合 + 12 个自配对)。页面上的事实(两地支的全部关系、组五行、五行生克)从
// src/data/zodiac-pairs.json 取(export_site_programmatic.py 导出),md 正文只放叙述;frontmatter
// 只登记两个生肖。两个生肖按地支顺序(子→亥,zodiac-pairs.json animals 的序)、slug 必须等于
// {a}-and-{b}——与 gen-pair-redirects.mjs、check_site_content.py 同一规则:配对页只按正序建页,
// 反序网址只做 301。本集合的 URL 不走默认的 /{lang}/{collection}/{slug}:
// reachability.mjs 的 contentRoute 与 check_site_content.py 的 content_route 各有一处特例。
const animalSlugs = (zodiacPairs.animals as { slug: string }[]).map((a) => a.slug);
const zodiacCompatibility = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/zodiac-compatibility', generateId: langLegId }),
  schema: base
    .extend({
      /** 配对的两个生肖(网址段:rat / ox / …);A 按地支顺序不晚于 B */
      animalA: z.string().min(1),
      animalB: z.string().min(1),
    })
    .superRefine((data, ctx) => {
      refineBase(data, ctx);
      for (const field of ['animalA', 'animalB'] as const) {
        if (!animalSlugs.includes(data[field])) {
          ctx.addIssue({
            code: z.ZodIssueCode.custom,
            path: [field],
            message: `${field}=${data[field]} 不是 zodiac-pairs.json 里的生肖网址段(${animalSlugs.join(' / ')})`,
          });
        }
      }
      const ia = animalSlugs.indexOf(data.animalA);
      const ib = animalSlugs.indexOf(data.animalB);
      if (ia < 0 || ib < 0) return;
      if (ia > ib) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['animalB'],
          message: `配对须按地支顺序:A(${data.animalA}) 应不晚于 B(${data.animalB})——反序网址只做 301,没有页面`,
        });
        // 反序时不再比对 slug(拿反序的 a-and-b 当预期值会再报一条自相矛盾的「slug 须等于 …」)
        return;
      }
      const expected = `${data.animalA}-and-${data.animalB}`;
      if (data.slug !== expected) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['slug'],
          message: `slug 须等于两生肖正序拼成的 ${expected}(当前 ${data.slug})`,
        });
      }
    }),
});

// 生肖配对总览页(TASK-47,/{lang}/zodiac/compatibility):只有一页两腿,frontmatter 的 slug 固定
// (URL 无 slug 段,由 contentRoute / content_route 的特例出);页面在 pages/[lang]/zodiac/
// compatibility.astro,78 对入口表由页面读 zodiac-pairs.json 渲染,不写在正文里
const zodiacCompatibilityOverview = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/zodiac-compatibility-overview', generateId: langLegId }),
  schema: base
    .extend({ slug: z.literal('zodiac-compatibility') })
    .superRefine(refineBase),
});

export const collections = {
  'day-master': dayMaster,
  compatibility,
  'zodiac-compatibility': zodiacCompatibility,
  'zodiac-compatibility-overview': zodiacCompatibilityOverview,
  'ten-gods': tenGods,
  'five-elements': fiveElements,
  stars,
  guides,
  zodiac,
  'zodiac-year': zodiacYear,
  overview,
};

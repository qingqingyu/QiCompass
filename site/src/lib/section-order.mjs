// llms.txt / llms-full.txt 的条目顺序(TASK-42.2)。gen-llms.mjs 的输入按网址字母排,
// 日主于是成了 Bing、Ding、Geng、Gui、Ji、Jia……,读者(包括 AI)看到的顺序没有意义;
// 四个分区改按领域顺序排,其余(总览页、站务页、没登记名次规则的分区)保持网址顺序:
//   day-master     甲→癸(STEM_ORDER;slug ↔ 天干取 terms.json heavenlyStems 的 path 末段,
//                  与 gen-pair-redirects.mjs 同一张表 daymaster.mjs 的 stemSlugRanks)
//   ten-gods       terms.json tenGods 组的条目顺序(比肩、劫财、食神、伤官、偏财、正财、
//                  正官、七杀、正印、偏印);别名「偏官」与七杀同一路径,只算一个
//   compatibility  正序配对的两个天干,先比第一个再比第二个
//   zodiac         生肖页按子→亥(slug ↔ 地支取 terms.json earthlyBranches 的 path 末段,
//                  TASK-46.2 起是动物名),年份页 year-of-the-{animal}-{year} 排在全部生肖页
//                  之后、按年升序(TASK-46.3),生肖配对页 compatibility/{a}-and-{b} 再排在全部
//                  年份页之后、先第一生肖再第二生肖(TASK-47,子→亥取 zodiac-pairs.json 的 animals;
//                  2026-12-22 TASK-46 × TASK-47 集成时接进来)
// 四个分区里出现认不出的 slug → 抛错点名页面、终止构建,不静默排到末尾。
//
// 纯函数:terms / animals 由调用方读入传入(gen-llms.mjs 是裸 Node 脚本;本模块可在 node --test 里
// 直接测,site/tests/section-order.test.mjs)。名次只在同一语言、同一分区的详情页之间比较,
// 页面在整体列表里占的位置不变(llms-full.txt 因此与 llms.txt 同一套顺序)。
import { stemSlugRanks } from "./daymaster.mjs";
import { YEAR_SLUG_RE } from "./zodiac.mjs";

/**
 * 组内 slug → 名次,按 terms.json 该组的条目顺序。同路径同 en = 别名(偏官 / 七杀),
 * 名次取首次出现;同路径不同 en = 两个术语抢一个页面,数据漂移,抛错;条目缺 path 同样抛错;
 * 组本身缺失 → 抛错(吞成空表 = 该分区的页全部报「认不出」,根因被盖住)。
 * @param {Record<string, {en: string, path: string}>} group terms.json 的某个组
 * @param {string} name 组名(报错用)
 * @returns {Map<string, number>}
 */
export function pathRanks(group, name) {
  if (group === null || typeof group !== "object" || Array.isArray(group)) {
    throw new Error(`terms.json 缺 ${name} 组(或不是对象),slug 名次无从取(terms.json 结构变了?)`);
  }
  const ranks = new Map();
  const first = new Map(); // slug → 首次出现的条目 { key, en }
  let i = 0;
  for (const [key, t] of Object.entries(group)) {
    if (typeof t?.path !== "string" || t.path === "") {
      throw new Error(`terms.json ${name} 组 ${key} 缺 path,slug 无从取`);
    }
    const slug = t.path.split("/").filter(Boolean).pop();
    // path 只有斜杠 / 纯空白 → 没有末段:不把 undefined / 空白注册成 slug 键
    if (typeof slug !== "string" || slug.trim() === "") {
      throw new Error(`terms.json ${name} 组 ${key} 的 path「${t.path}」没有末段,slug 无从取`);
    }
    const seen = first.get(slug);
    if (seen) {
      if (seen.en !== t.en) {
        throw new Error(
          `terms.json ${name} 组 ${seen.key}(en=${seen.en})/ ${key}(en=${t.en})同路径 ${t.path} 而译名不同,无法确定谁代表这个页面`);
      }
      continue; // 别名:同一个页面的另一种写法,只记首次出现的名次
    }
    ranks.set(slug, i++);
    first.set(slug, { key, en: t.en });
  }
  return ranks;
}

/**
 * 四个分区的名次规则。groups = terms.json 的 groups。
 * 返回 section → ranker:ranker(slug) 给出名次数组(认不出 → null);没有名次规则的分区
 * 返回 undefined(保持网址顺序)。只认自有键:普通对象下标对 "constructor" 这类撞原型链的
 * 分区名不报错,会把 Object 函数当 ranker 往下走。
 *
 * animals = zodiac-pairs.json 的 animals(TASK-47 起):zodiac 分区的名次里生肖配对页
 * ([2, 第一生肖, 第二生肖],排在 12 生肖页 [0, 地支序] 与年份页 [1, 年份] 之后)按它取子→亥序;
 * 条目不对由 animalSlugRanks 抛错点名。
 */
export function buildSectionOrder(groups, animals) {
  const stem = stemSlugRanks(groups.heavenlyStems);
  const god = pathRanks(groups.tenGods, "tenGods");
  const branch = pathRanks(groups.earthlyBranches, "earthlyBranches");
  const pair = zodiacPairRanker(animals);
  const rankers = {
    "day-master": (slug) => (stem.has(slug) ? [stem.get(slug)] : null),
    "ten-gods": (slug) => (god.has(slug) ? [god.get(slug)] : null),
    compatibility: (slug) => {
      const m = slug.match(/^(.+)-and-(.+)$/);
      return m && stem.has(m[1]) && stem.has(m[2]) ? [stem.get(m[1]), stem.get(m[2])] : null;
    },
    // 生肖页 [0, 地支序],年份页 [1, 年份](12 生肖页之后、按年升序),生肖配对页 [2, 第一生肖,
    // 第二生肖](TASK-47,再之后;子→亥序取 zodiac-pairs.json 的 animals);年份页网址里的生肖
    // 也须在 earthlyBranches 表里,认不出 → null → orderPages 抛错点名
    zodiac: (slug) => {
      const year = slug.match(YEAR_SLUG_RE);
      if (year) return branch.has(year[1]) ? [1, Number(year[2])] : null;
      const paired = slug.match(/^(.+)-and-(.+)$/) ? pair(slug) : null;
      if (paired) return [2, paired[0], paired[1]];
      return branch.has(slug) ? [0, branch.get(slug)] : null;
    },
  };
  return (section) => (Object.hasOwn(rankers, section) ? rankers[section] : undefined);
}

const lastSegment = (path) => path.split("/").filter(Boolean).pop();

function compareRanks(a, b) {
  for (let i = 0; i < Math.min(a.length, b.length); i += 1) {
    if (a[i] !== b[i]) return a[i] - b[i];
  }
  return a.length - b.length;
}

/**
 * 按名次重排。pages 已按网址排好;同一语言、同一分区的详情页本来就按网址连成一段,这里
 * 只把每一段的内部换成领域顺序,它们在整体列表里占的位置不变——总览页、站务页、别的
 * 分区一律不动。名次相同(表里不会出现)再按网址,保证重跑逐字节相同。
 * 有名次规则的分区里出现认不出的 slug → 抛错点名页面(rel = dist 相对路径)。
 */
export function orderPages(pages, rankerOf) {
  const out = pages.slice();
  const slots = new Map(); // `${lang}/${section}` → 该组在 pages 里的下标(按原顺序)
  pages.forEach((p, i) => {
    if (p.group !== "section") return;
    const key = `${p.lang}/${p.section}`;
    if (!slots.has(key)) slots.set(key, []);
    slots.get(key).push(i);
  });
  for (const idxs of slots.values()) {
    const { section } = pages[idxs[0]];
    const ranker = rankerOf(section);
    if (!ranker) continue;
    const ranked = idxs.map((i) => {
      const ranks = ranker(lastSegment(pages[i].path));
      if (ranks === null) {
        throw new Error(
          `${pages[i].rel}: 分区 ${section} 的 slug「${lastSegment(pages[i].path)}」认不出` +
          `(日主 / 十神 / 合盘配对 / 生肖页 / 年份页的 slug 须对得上 terms.json,生肖配对页须对得上 zodiac-pairs.json;` +
          `新页面类型请在 section-order.mjs 登记名次规则)`);
      }
      return { i, ranks };
    });
    ranked.sort((a, b) => compareRanks(a.ranks, b.ranks) || (pages[a.i].url < pages[b.i].url ? -1 : 1));
    idxs.forEach((pos, k) => {
      out[pos] = pages[ranked[k].i];
    });
  }
  return out;
}

// ---------- 生肖配对页的名次(TASK-47)----------
// 与上面的天干 / 十神规则分开放:生肖顺序(子→亥)的单一事实源是 zodiac-pairs.json 的 animals
// (按地支顺序导出),本模块不另抄生肖表。gen-pair-redirects.mjs(生肖配对网址归一:反序
// b-and-a 301 到正序 a-and-b)与 llms.txt 的排序共用这一张 slug ↔ 名次表。总览页 / 生肖页 /
// 年份页的名次规则一并在 buildSectionOrder 里(2026-12-22 接入:zodiac 分区三类页的名次都在那)。

/**
 * 生肖网址段 → 名次(子→亥 = 0 … 11),自 zodiac-pairs.json 的 animals 取(数组序即地支序)。
 * 条目缺 slug / slug 重复 / 数量不是 12 → 抛错;animals 本身不是数组 → 抛错(吞成空表 =
 * 该分区的页全部报「认不出」,根因被盖住)。
 * @param {{slug: string}[]} animals zodiac-pairs.json 的 animals
 * @returns {Map<string, number>}
 */
export function animalSlugRanks(animals) {
  if (!Array.isArray(animals)) {
    throw new Error("zodiac-pairs.json 的 animals 不是数组,生肖 slug 名次无从取(数据结构变了?)");
  }
  const ranks = new Map();
  for (const a of animals) {
    if (typeof a?.slug !== "string" || a.slug === "") {
      throw new Error("zodiac-pairs.json animals 里有条目缺 slug,生肖 slug 名次无从取");
    }
    if (ranks.has(a.slug)) {
      throw new Error(`zodiac-pairs.json animals 里 slug 重复:${a.slug}`);
    }
    ranks.set(a.slug, ranks.size);
  }
  if (ranks.size !== 12) {
    throw new Error(`zodiac-pairs.json 的 animals 应是 12 生肖(实得 ${ranks.size}),生肖 slug 名次不完整`);
  }
  return ranks;
}

/**
 * 生肖配对页(/{lang}/zodiac/compatibility/{a}-and-{b})的名次规则:先比第一个生肖再比第二个
 * (自配对 a === b 合法)。返回 ranker(slug) → 名次数组;不是 a-and-b 形态、或任一生肖认不出
 * → null(orderPages 据此抛错点名页面,不静默排到末尾)。
 * @param {{slug: string}[]} animals zodiac-pairs.json 的 animals
 */
export function zodiacPairRanker(animals) {
  const rank = animalSlugRanks(animals);
  return (slug) => {
    const m = slug.match(/^(.+)-and-(.+)$/);
    return m && rank.has(m[1]) && rank.has(m[2]) ? [rank.get(m[1]), rank.get(m[2])] : null;
  };
}

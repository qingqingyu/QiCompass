// 日主页模板的确定性常量(古典教科书事实,非译名;译名一律走 terms.json)。
// 天干五合为经典通识(与 backend 引擎同源规则)。这里只做展示推导,
// 不做任何命理判断——喜忌/旺弱仍属 App 引擎与付费内容。
// (十神查表 tenGodFromPair 已删:S03 无消费方,ten-gods 页 slice 需要时
//  从 git 历史恢复,避免无测死代码。)
// stemSlugRanks:天干 slug ↔ 序号的反推,给构建脚本排网址用(TASK-42.2),纯函数。

export const STEM_ORDER = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"];

/**
 * slug → 天干序号(甲 → 0 … 癸 → 9):自 terms.json heavenlyStems 组各条目 path 的末段反推
 * (甲 → /day-master/jia-wood → jia-wood)。gen-pair-redirects.mjs(配对页网址归一)与
 * gen-llms.mjs / section-order.mjs(llms.txt 里日主、配对的排序,TASK-42.2)共用这一张表——
 * 天干顺序只有 STEM_ORDER 一份、slug 只有 terms.json 一份,两侧都不另抄。
 * 条目缺 path / path 末段重复 / 键不在 STEM_ORDER 里 / 组本身缺失 → 抛错(数据漂移,不是「跳过」;
 * 组缺失若吞成空表,gen-pair-redirects 要等到有配对页才报「解析不出天干」,根因被盖住)。
 * @param {Record<string, {path: string}>} heavenlyStems terms.json groups.heavenlyStems
 * @returns {Map<string, number>}
 */
export function stemSlugRanks(heavenlyStems) {
  const ranks = new Map();
  if (heavenlyStems === null || typeof heavenlyStems !== "object" || Array.isArray(heavenlyStems)) {
    throw new Error("terms.json 缺 heavenlyStems 组(或不是对象),天干 slug 无从反推(terms.json 结构变了?)");
  }
  for (const [stem, t] of Object.entries(heavenlyStems)) {
    if (typeof t?.path !== "string" || t.path === "") {
      throw new Error(`terms.json heavenlyStems ${stem} 缺 path,天干 slug 无从取`);
    }
    const slug = t.path.split("/").filter(Boolean).pop();
    // path 只有斜杠 / 纯空白(「/」「///」「  」)→ 没有末段:不把 undefined / 空白注册成 slug 键
    if (typeof slug !== "string" || slug.trim() === "") {
      throw new Error(`terms.json heavenlyStems ${stem} 的 path「${t.path}」没有末段,天干 slug 无从取`);
    }
    if (ranks.has(slug)) {
      throw new Error(`terms.json heavenlyStems path 末段重复:${slug}`);
    }
    const rank = STEM_ORDER.indexOf(stem);
    if (rank < 0) {
      throw new Error(`terms.json 天干 ${stem} 不在 STEM_ORDER(${STEM_ORDER.join(",")})——两侧单一事实源漂移`);
    }
    ranks.set(slug, rank);
  }
  return ranks;
}

export const STEM_ELEMENT = {
  甲: "木", 乙: "木", 丙: "火", 丁: "火", 戊: "土",
  己: "土", 庚: "金", 辛: "金", 壬: "水", 癸: "水",
};

// 当令季节(展示用粗口径;精确月令由引擎按节气判定)
export const ELEMENT_SEASON = {
  木: { en: "Spring", zhHant: "春" },
  火: { en: "Summer", zhHant: "夏" },
  土: { en: "Season transitions", zhHant: "四季之交" },
  金: { en: "Autumn", zhHant: "秋" },
  水: { en: "Winter", zhHant: "冬" },
};

// 天干五合(甲己/乙庚/丙辛/丁壬/戊癸)
export const STEM_COMBINE = {
  甲: "己", 乙: "庚", 丙: "辛", 丁: "壬", 戊: "癸",
  己: "甲", 庚: "乙", 辛: "丙", 壬: "丁", 癸: "戊",
};

/** 日主列表里的前驱/后继(环形:癸 → 甲)。 */
export function stemNeighbor(stem, delta) {
  const idx = STEM_ORDER.indexOf(stem);
  if (idx === -1) throw new Error(`stemNeighbor: 非天干输入 ${stem}`);
  return STEM_ORDER[(idx + delta + 10) % 10];
}

// Library 词条 → terms.json 路径对表(TASK-22,2026-11-30 外评:词条目标页
// 已发布且分区已上线时出链,否则灰显)。
//
// 为什么需要对表:Library 两个语言页的词条数组是设计稿逐字移植的本地展示数据
// (en 名 / 繁中名 / data-q),不带 path;path 的单一事实源是 terms.json
// (后端导出),不允许在页面另起一份(术语单一事实源红线)。
//
// 对表键的选择:
//   日主 / 五行按汉字键(DMS/ELS 的 ch = 甲…癸 / 木…水,与 terms.json 组键
//   同字面)直接取;
//   十神 / 神煞按 en 译名反查——zh-hant 页词条主名是繁体(劫財 / 天乙貴人),
//   terms.json 组键是简体(劫财 / 天乙贵人),en 字段两侧词条都带,以它对表
//   不失单一事实源(译名仍出自 terms.json,页面只消费)。
//
// 对不上 = 数据漂移:构建期显式抛错(文件名 + 缺哪个键),不静默灰显——
// 静默灰显正是 TASK-22 要根治的「孤页/永灰」形态的孪生兄弟。

/**
 * 由 terms.groups 构建 Library 出链查表。
 * @param {Record<string, Record<string, {en: string, zhHant: string, path: string}>>} groups
 * @returns {{ stem: (ch: string) => string, element: (ch: string) => string,
 *             god: (en: string) => string, star: (en: string) => string }}
 */
export function libraryLinks(groups) {
  const stem = byChKey(groups.heavenlyStems, "heavenlyStems");
  const element = byChKey(groups.fiveElements, "fiveElements");
  const god = byEnKey(groups.tenGods, "tenGods");
  const star = byEnKey(groups.shensha, "shensha");
  return { stem, element, god, star };
}

/** 按汉字键取 path(键缺 = 数据漂移,抛错)。 */
function byChKey(group, name) {
  return (ch) => {
    const hit = group?.[ch];
    if (!hit?.path) throw new Error(`library-links: terms.json 缺 ${name}.${ch} 的 path(词条与术语表键失配,禁止页面另起译名/路径)`);
    return hit.path;
  };
}

/** 按 en 译名反查 path;同 en 异址(译名撞车)= 数据漂移,构建期抛错。 */
function byEnKey(group, name) {
  const map = new Map();
  for (const [key, v] of Object.entries(group ?? {})) {
    const prev = map.get(v.en);
    if (prev && prev !== v.path) {
      throw new Error(`library-links: terms.json ${name} 组 en 译名 ${v.en} 重名不同址(${prev} vs ${v.path},${key}),无法按 en 反查`);
    }
    map.set(v.en, v.path);
  }
  return (en) => {
    const hit = map.get(en);
    if (!hit) throw new Error(`library-links: terms.json ${name} 组无 en=${en} 的条目(词条与术语表失配,禁止页面另起译名/路径)`);
    return hit;
  };
}

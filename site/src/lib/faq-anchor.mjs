// FAQ 锚点(TASK-39):页内锚点 `faq-{id}` 与答案框锚点 `in-short` 的唯一实现。
//
// id 有两个来源、一条校验规则:
//   - 内容页 frontmatter 的 faq[].id:content.config.ts 的 faqId 校验(构建期);
//   - 页面代码里的问答(首页 / 排盘器页 / 支持页的 faq 数组):没有 schema,由各渲染点
//     (FaqList / FaqBlock / 首页)在渲染前调 assertFaqItems 校验——格式错 / 同页重复 /
//     缺 q、a 一律构建期抛错,不静默。
// 正则与上限在 content.config.ts(faqId)、tools/check_site_content.py(FAQ_ID_RE /
// FAQ_ID_MAX)、tools/add_faq_ids.py(MAX_LEN)与本文件各有一份同口径实现(组件不能
// import content.config.ts 的 zod schema,只能各写一份),site/tests/test_faq_ids.py 锁
// 四份相等;这里只做渲染前的最后一道。
//
// 锚点带 faq- 前缀,加上 ArticleLayout 的保留锚点检查(isReservedAnchor:章节锚点不得为
// faq / in-short、不得以 faq- 开头),问答锚点与章节锚点、答案框互不冲突;整页 id 是否
// 重复由 tools/check_site_seo.py 按构建产物兜底。

/** faq id:小写 ASCII 词用连字符连接 */
export const FAQ_ID_RE = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
export const FAQ_ID_MAX = 48;
/** 问答锚点前缀:`<details id="faq-{id}">`,结构化数据 Question.url 的 fragment 同此 */
export const FAQ_ANCHOR_PREFIX = "faq-";
/** In short 答案框的锚点(ArticleLayout → AnswerBox) */
export const IN_SHORT_ID = "in-short";
/** FAQ 区标题的锚点(FaqList 的 `<h2 id>`,整个问答区的链接地址) */
export const FAQ_SECTION_ID = "faq";

/** id 是否合法:小写 ASCII 词用连字符连接,≤ FAQ_ID_MAX 字符。 */
function isValidFaqId(id) {
  return typeof id === "string" && id.length <= FAQ_ID_MAX && FAQ_ID_RE.test(id);
}

/**
 * 问答条目 → 页内锚点 id(`<details id>`)。id 不合法直接抛错:DOM 与结构化数据的
 * Question.url 走的都是这一个函数,`"faq-" + undefined` 两边照样一致、产物 checker 也
 * 查不出来——不能用拼接默认值把「缺 id」带过去。
 */
export function faqAnchor(id) {
  if (!isValidFaqId(id)) {
    throw new Error(
      `faqAnchor: 问答 id ${JSON.stringify(id)} 不合法(小写字母数字加连字符,≤${FAQ_ID_MAX} 字符)`);
  }
  return FAQ_ANCHOR_PREFIX + id;
}

/** 章节锚点是否撞上保留锚点(FAQ 区标题 faq / 问答条目 faq-… / 答案框 in-short)。 */
export function isReservedAnchor(id) {
  return id === FAQ_SECTION_ID || id === IN_SHORT_ID || id.startsWith(FAQ_ANCHOR_PREFIX);
}

/**
 * 问答条目校验(构建期抛错):id 格式合法、同页唯一、q 与 a 非空。
 * @template T
 * @param {T} items
 * @param {string} where 报错前缀(页面 / 组件名)
 * @returns {T} 同一个数组,便于内联使用
 */
export function assertFaqItems(items, where) {
  if (!Array.isArray(items)) {
    throw new Error(`${where}: 问答条目不是数组(得到 ${items === null ? "null" : typeof items})`);
  }
  const seen = new Set();
  items.forEach((it, i) => {
    const id = it && typeof it === "object" ? it.id : undefined;
    if (!isValidFaqId(id)) {
      throw new Error(
        `${where}: 第 ${i + 1} 条问答 id ${JSON.stringify(id)} 不合法(小写字母数字加连字符,≤${FAQ_ID_MAX} 字符)`);
    }
    if (seen.has(id)) throw new Error(`${where}: 问答 id "${id}" 同页重复`);
    seen.add(id);
    if (!it.q || !it.a) throw new Error(`${where}: 第 ${i + 1} 条问答缺 q 或 a`);
  });
  return items;
}

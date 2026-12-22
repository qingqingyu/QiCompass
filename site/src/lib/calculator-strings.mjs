// 排盘器 / 日主查询的界面文案(en / zh-hant),TASK-45.3 / 45.4。页面(生辰帖、空态、方法论、
// 问答)与浏览器脚本(结果区、错误态、城市列表)共用这一份——文案在 .mjs 而不是 .astro 里,
// 是因为结果区由脚本在浏览器里拼(site/src/lib/calculator-view.mjs 是纯函数,node 测试直接跑)。
// 浏览器脚本**不直接 import 这张表**:构建期由 lib/calculator-data.mjs 把当前语言的那一份放进
// 页面数据岛(strings),脚本从数据岛读。为什么放 HTML 而不是打进 JS:字体链按产物取字——TC 腿扫
// zh-hant 页面 HTML 与页面直接 <script src> 引用的脚本,SC 腿只扫 en 页 HTML;这张表若打进 JS,
// 会落在两个入口 chunk 共享的传递依赖 chunk 里,哪条腿都不扫描,页面缺字检查(check_site_glyphs
// 规则 3 / 6)对它失明。注意(TASK-48 拆片后):这些文案在页面上由系统无衬线渲染(结果区 / 错误态 /
// 城市列表都不设 TC 字体),查表数据岛又是 vendor 类型、不进第 0 片——所以它们只落尾片、访客从不
// 为它们下载字体;真正走 TC 字体的运行时整句另见 calculator-data.mjs 的 buildSurfaceIsland。
//
// 用字口径:繁中用台湾教育部标准字形(伙伴 → 夥伴那类,见 CONTENT_GUIDE.md);术语译名
// (十神 / 纳音 / 长生 / 神煞 / 五行)不在这里——取 site/src/data/terms.json 经页面数据岛传入
// (后端 term_translations.py 单一事实源)。这里只有界面话术。
// 占位符统一 {name} 形态,由 fill() 替换(不拼 HTML,调用方负责转义)。

export const CALC_STRINGS = {
  en: {
    form: {
      dateLabel: "Date of birth",
      timeLabel: "Time of birth",
      unknownTime: "I don't know my birth time",
      lateNightQ: "Were you born late at night (after about 11 p.m.)?",
      lateNightNo: "No",
      lateNightYes: "Yes",
      lateNightUnsure: "Not sure",
      lateNightHint: "Near midnight the day pillar can fall on the next day. This one answer settles it.",
      placeLabel: "Birthplace",
      placePlaceholder: "City — start typing to search",
      placeLoading: "Loading cities…",
      placeNoResult: "No city found — try the English name",
      placePick: "Pick a city from the list",
      placeLoadFail: "The city list failed to load. Check your connection and try again.",
      sexLabel: "Sex at birth",
      sexHint: "only sets the direction of the luck pillars",
      female: "Female",
      male: "Male",
      submit: "Cast chart",
      casting: "Casting…",
      rule: "Day changes at 23:00 (子初换日). Month pillar follows the solar terms.",
      ruleLink: "How we calculate",
      dateRequired: "Enter a birth date.",
      timeRequired: "Enter a birth time, or tick “I don't know my birth time”.",
      placeRequired: "Pick your birthplace from the list.",
      lateNightRequired: "Please answer the late-night question.",
      sexRequired: "Select sex at birth.",
      privacy: "Sent to our server for the calculation only — not saved, not logged.",
    },
    result: {
      yourChart: "Your chart",
      empty: "Your chart appears here: four pillars, Five Elements balance, Day Master strength, luck pillars and symbolic stars.",
      hourUnknownShort: "hour unknown",
      trueSolar: "True Solar Time ≈ {time} ({offset})",
      offsetMinutes: "{sign}{n} min",
      hourStill: "still {zhi}时",
      hourMoves: "hour pillar moves from {from}时 to {to}时",
      chipDayMaster: "Day Master: {name}",
      chipDayPillar: "Day pillar",
      chipZodiac: "Year of the {animal}",
      lunarNewYearNote: "By the lunar-new-year reckoning this is {gz} ({animal}); BaZi switches the year at Lichun instead.",
      fourPillars: "Four Pillars",
      columns: { year: "Year", month: "Month", day: "Day", hour: "Hour" },
      rows: { tenGod: "Ten God", stem: "Stem", branch: "Branch", hidden: "Hidden stems", nayin: "Na Yin", stage: "Life stage" },
      dayMaster: "Day Master",
      stemSub: "{pinyin} · {polarity} {element}",
      branchSub: "{pinyin} · {animal}",
      yang: "Yang",
      yin: "Yin",
      hourUnknown: "Hour unknown",
      pillarUnsettled: "Can't be settled without the hour",
      dayUnsettled: "Born around midnight — the day could fall on either side",
      boundaryNote: "Born on a solar-term boundary with the hour unknown: the {pillars} can't be settled. Cast again with a time.",
      fiveElements: "Five Elements",
      strength: "Day Master strength",
      strengthLabel: "Strength",
      favLabel: "Favourable",
      unfavLabel: "Unfavourable",
      strengthValue: {
        strong: "Strong", weak: "Weak", balanced: "Balanced",
        special_pattern: "Special pattern", unknown_hour: "Not judged — hour unknown",
      },
      leftOpen: "left open",
      specialNote: "Special pattern — the rule engine doesn't guess preferences here.",
      unknownHourNote: "Preferences need all eight characters; the hour is unknown.",
      tiaoshouNote: "Season adjustment (调候) applied.",
      luck: "Luck pillars",
      luckNote: "Ten-year cycles · start age {age}",
      luckNone: "Luck pillars need the month pillar, which can't be settled without the hour.",
      luckNow: "now",
      stars: "Symbolic stars",
      starsIncomplete: "Hour-based stars are missing — the hour is unknown.",
      starsNone: "None in this chart.",
      positions: { 年柱: "Year", 月柱: "Month", 日柱: "Day", 时柱: "Hour" },
      dstNote: {
        dst_nonexistent: "This clock time didn't exist on that date (daylight-saving change); the chart uses the time the server resolved it to.",
        dst_ambiguous: "This clock time happened twice on that date (daylight-saving change); the server used the first occurrence.",
        dst_transition: "Daylight-saving time changed that day; the time zone offset is the one in force at that moment.",
      },
      disclaimer: "Deterministic rules, for self-reflection — not prediction.",
    },
    errors: {
      rateLimited: "Too many charts in a minute — try again in {s} s.",
      serverError: "The chart service hit an error. Nothing was stored — please try again.",
      networkError: "Can't reach the chart service. Check your connection and try again.",
      timeout: "The chart service took too long to answer — please try again.",
      badRequest: "Something in the birth details isn't valid. Check the date, time and city, then try again.",
      badResponse: "The chart service sent an unexpected answer — please try again.",
      retry: "Try again",
    },
    noscript: {
      title: "This calculator needs JavaScript",
      body: "The chart is computed on our server from the birth details you type, and drawn here by the page script. Enable JavaScript and reload — nothing is installed and nothing is stored.",
    },
    // 日主查询(TASK-45.4):独立页与日主页右栏小工具共用
    finder: {
      kicker: "Your Day Master",
      dateLabel: "Date of birth",
      placeLabel: "Birthplace",
      lateNightQ: "Were you born late at night (after about 11 p.m.)?",
      hint: "Near midnight the day pillar can fall on the next day. This one answer settles it.",
      submit: "Find my Day Master",
      searching: "Finding…",
      dayPillar: "Day pillar",
      readPage: "What {name} means",
      fullChart: "See the full chart",
      unsettled: "The day pillar can't be settled — you were born around midnight or on a solar-term boundary. A birth time settles it.",
      midnightNote: "Born between 23:00 and 24:00? Your day pillar belongs to the next day — confirm it with the full calculator.",
      noscriptTitle: "The Day Master finder needs JavaScript",
      noscriptBody: "The Day Master is looked up on our server from the birth date you type and shown here by the page script. Enable JavaScript and reload — nothing is installed and nothing is stored.",
    },
  },
  "zh-hant": {
    form: {
      dateLabel: "出生日期",
      timeLabel: "出生時間",
      unknownTime: "不知道出生時辰",
      lateNightQ: "你是否在半夜(約 11 點之後)出生?",
      lateNightNo: "否",
      lateNightYes: "是",
      lateNightUnsure: "不確定",
      lateNightHint: "半夜出生的人日柱可能落在次日;這一問只為確認日柱。",
      placeLabel: "出生地",
      placePlaceholder: "城市——輸入開始搜尋",
      placeLoading: "城市資料載入中…",
      placeNoResult: "找不到城市——試試英文地名",
      placePick: "請從列表中選擇城市",
      placeLoadFail: "城市資料載入失敗。請檢查網路連線後再試。",
      sexLabel: "出生性別",
      sexHint: "只決定大運順逆",
      female: "女",
      male: "男",
      submit: "排盤",
      casting: "排盤中…",
      rule: "23:00 換日(子初換日),月柱以節氣換月。",
      ruleLink: "排盤法度",
      dateRequired: "請輸入出生日期。",
      timeRequired: "請輸入出生時間,或勾選「不知道出生時辰」。",
      placeRequired: "請從列表中選擇出生地。",
      lateNightRequired: "請回答是否半夜出生。",
      sexRequired: "請選擇出生性別。",
      privacy: "出生資料只傳到我們的伺服器計算,不保存、不記錄。",
    },
    result: {
      yourChart: "你的命盤",
      empty: "命盤顯示在這裡:四柱、五行強弱、日主旺衰、大運與神煞。",
      hourUnknownShort: "時辰未知",
      trueSolar: "真太陽時 ≈ {time}({offset})",
      offsetMinutes: "{sign}{n} 分鐘",
      hourStill: "仍是{zhi}時",
      hourMoves: "時柱由{from}時改為{to}時",
      chipDayMaster: "日主:{name}",
      chipDayPillar: "日柱",
      chipZodiac: "{animal}年",
      lunarNewYearNote: "按春節換年是{gz}({animal})年;八字以立春換年。",
      fourPillars: "四柱",
      columns: { year: "年柱", month: "月柱", day: "日柱", hour: "時柱" },
      rows: { tenGod: "十神", stem: "天干", branch: "地支", hidden: "藏干", nayin: "納音", stage: "十二長生" },
      dayMaster: "日主",
      stemSub: "{pinyin} · {polarity}{element}",
      branchSub: "{pinyin} · {animal}",
      yang: "陽",
      yin: "陰",
      hourUnknown: "時辰未知",
      pillarUnsettled: "時辰未知,無法確定",
      dayUnsettled: "半夜出生,日柱可能落在前後兩日",
      boundaryNote: "出生在節氣交界當天且時辰未知,{pillars}無法確定;知道時辰再排一次即可。",
      fiveElements: "五行",
      strength: "日主旺衰 · 喜忌",
      strengthLabel: "旺衰",
      favLabel: "喜",
      unfavLabel: "忌",
      strengthValue: {
        strong: "旺", weak: "弱", balanced: "中和",
        special_pattern: "從格 · 專旺(特殊格局)", unknown_hour: "時辰未知,未判定",
      },
      leftOpen: "留空不猜",
      specialNote: "特殊格局:規則引擎在這裡不猜喜忌。",
      unknownHourNote: "喜忌要看齊八個字;時辰未知,暫不判定。",
      tiaoshouNote: "已計入調候。",
      luck: "大運",
      luckNote: "十年一步 · {age} 歲起運",
      luckNone: "月柱無法確定,大運排不出來。",
      luckNow: "現在",
      stars: "神煞",
      starsIncomplete: "時辰未知,按時柱查的神煞從缺。",
      starsNone: "此盤無神煞。",
      positions: { 年柱: "年柱", 月柱: "月柱", 日柱: "日柱", 时柱: "時柱" },
      dstNote: {
        dst_nonexistent: "這個鐘錶時刻在當天並不存在(夏令時間切換);命盤以伺服器解析到的時刻為準。",
        dst_ambiguous: "這個鐘錶時刻在當天出現兩次(夏令時間切換);伺服器採用第一次。",
        dst_transition: "當天有夏令時間切換;時區偏移按出生當時的有效值。",
      },
      disclaimer: "確定性規則,供自我省思,不作預測。",
    },
    errors: {
      rateLimited: "一分鐘內排盤次數太多,請 {s} 秒後再試。",
      serverError: "排盤服務出錯,沒有存下任何資料,請再試一次。",
      networkError: "連不上排盤服務,請檢查網路連線後再試。",
      timeout: "排盤服務回應逾時,請再試一次。",
      badRequest: "出生資料有誤,請檢查日期、時間與城市後再試。",
      badResponse: "排盤服務回了預期外的內容,請再試一次。",
      retry: "再試一次",
    },
    noscript: {
      title: "排盤器需要 JavaScript",
      body: "命盤由我們的伺服器按你輸入的出生資料計算,再由頁面腳本畫在這裡。請開啟 JavaScript 後重新載入——不安裝任何東西,也不保存任何資料。",
    },
    finder: {
      kicker: "你的日主",
      dateLabel: "出生日期",
      placeLabel: "出生地",
      lateNightQ: "你是否在半夜(約 11 點之後)出生?",
      hint: "半夜出生的人日柱可能落在次日;這一問只為確認日柱。",
      submit: "查我的日主",
      searching: "查詢中…",
      dayPillar: "日柱",
      readPage: "{name}是什麼意思",
      fullChart: "看完整命盤",
      unsettled: "日柱無法確定——半夜出生或出生在節氣交界當天。知道時辰就能確定。",
      midnightNote: "23:00 到 24:00 之間出生?你的日柱屬於次日,請用完整排盤器確認。",
      noscriptTitle: "日主查詢需要 JavaScript",
      noscriptBody: "日主由我們的伺服器按你輸入的出生日期查出,再由頁面腳本顯示在這裡。請開啟 JavaScript 後重新載入——不安裝任何東西,也不保存任何資料。",
    },
  },
};

/** 某一语言的文案表(CALC_STRINGS[lang],页面数据岛下发的 strings);语言未登记直接抛错点名。 */
export function stringsFor(lang) {
  const table = CALC_STRINGS[lang];
  if (!table) throw new Error(`calculator-strings: language not registered: ${lang}`);
  return table;
}

/** 文案表里取一条;路径不存在直接抛错点名(文案键写错不该静默成 undefined 进页面)。 */
export function pickStrings(table, ...path) {
  if (!table || typeof table !== "object") {
    throw new Error("calculator-strings: copy table missing (data island did not include strings?)");
  }
  let node = table;
  for (const key of path) {
    if (node === null || typeof node !== "object" || !Object.hasOwn(node, key)) {
      throw new Error(`calculator-strings: missing copy key ${path.join(".")}`);
    }
    node = node[key];
  }
  return node;
}

/** 占位符替换:模板里的 {name} 换成 params[name](缺参直接抛错,不留下花括号进页面)。 */
export function fill(template, params = {}) {
  return template.replace(/\{(\w+)\}/g, (whole, key) => {
    if (!Object.hasOwn(params, key)) throw new Error(`fill: template ${JSON.stringify(template)} is missing param ${key}`);
    return String(params[key]);
  });
}

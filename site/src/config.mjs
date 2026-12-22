// 全站功能/转化开关单一事实源(S03 建骨架,S05 接 NotifyOrAppStore 与站务页)。
// 两期之间只改这里的值,模板与 CTA 组件不分叉(规格 README §12:prelaunch ↔ live 只换配置)。
// 为什么是 .mjs 而不是 .ts:astro.config.mjs(Node 侧)与 .astro 组件(Vite 侧)
// 都要 import 它;纯 JS 两边零转换直接可用。

export const CONFIG = {
  /** 排盘器:'on' = 知识页的文中 / 文末 / 吸底 CTA 直指 /bazi-calculator 并用 live 态文案
   *  (2026-12-21 TASK-45.3 / 45.5 起);'off' 只把这些 CTA 目标改回 Library、用 prelaunch 文案——
   *  排盘器页本身(TASK-45.3 起是完整工具)与首页 hero 的速填表单(QuickBirthForm)不受这个开关控制。 */
  features: { calculator: "on" }, // 'off' | 'on'
  /** 转化两态:'prelaunch' = 上架前;'live' = App Store / 排盘 CTA。
   *  notifyForm 只管 prelaunch 态:true = Buttondown 邮箱表单(CtaPanel / NotifyOrAppStore 位;
   *  首页的表单位在 App 区,TASK-45.5 起 hero 是排盘表单、页头按钮锚到 #app);false = 表单位置
   *  渲染「即将上线」静态文案,页头按钮改指 /app(2026-12-17 拍板:Buttondown 列表
   *  未建、提交端点 404,公开站不带坏表单上线;列表建好后翻回 true)。live 态忽略。 */
  cta: { state: "prelaunch", notifyForm: false }, // state: 'prelaunch' | 'live';notifyForm: boolean
  /** cta.state = 'live' 时必填(运营提供正式 App Store 链接);prelaunch 下留空。 */
  appStoreUrl: "",
  /** Buttondown 邮件列表名(HITL,S05:用户注册后替换成真实 list 名)。 */
  buttondownList: "qicompass",
  /**
   * TelemetryDeck Web SDK 的 App ID(S06 HITL:用户在 telemetrydeck.com 注册
   * Web App 后填入)。空 = BaseHead 不输出 <script> 标签,页面零第三方外联。
   */
  telemetry: { appId: "" },
  /** 排盘器 / 日主查询调用的公开排盘端点基址(TASK-45.3):fetch 只打
   *  `${baseUrl}/api/public/chart`,出生信息只在 JSON 请求体里。生产默认 https://api.knowfate.app;
   *  构建期可用 PUBLIC_API_BASE_URL 覆盖(本地走查指向本地后端,如 http://127.0.0.1:8000),
   *  覆盖后的产物不要部署——部署前重跑默认构建。只接受「协议 + 主机[:端口]」,带路径 / 查询串 /
   *  尾斜杠直接构建失败(拼出来的端点网址就是错的,不该带病上线)。 */
  api: { baseUrl: process.env.PUBLIC_API_BASE_URL || "https://api.knowfate.app" },
};

// Buttondown 嵌入订阅端点(S05):两处邮箱表单(CtaPanel / NotifyOrAppStore)
// 共用这一个常量——换服务商或改路径只动这里,不复制第二份 URL。
export const BUTTONDOWN_ACTION = `https://buttondown.com/api/emails/embed-subscribe/${CONFIG.buttondownList}`;

// 错误显式传播:翻到 live 却没配 App Store 链接 = 全站 CTA 指向空地址,宁可构建期炸
if (CONFIG.cta.state === "live" && !CONFIG.appStoreUrl) {
  throw new Error(
    "config.mjs: cta.state='live' 需要 appStoreUrl(运营提供);不配置就保持 'prelaunch'"
  );
}
if (!["off", "on"].includes(CONFIG.features.calculator)) {
  throw new Error(`config.mjs: features.calculator 取值非法 ${CONFIG.features.calculator}`);
}
if (!["prelaunch", "live"].includes(CONFIG.cta.state)) {
  throw new Error(`config.mjs: cta.state 取值非法 ${CONFIG.cta.state}`);
}
if (typeof CONFIG.cta.notifyForm !== "boolean") {
  throw new Error(`config.mjs: cta.notifyForm 须为布尔值,当前 ${JSON.stringify(CONFIG.cta.notifyForm)}`);
}
if (!/^https?:\/\/[^\s/?#]+$/.test(CONFIG.api.baseUrl)) {
  throw new Error(
    `config.mjs: api.baseUrl 须是「协议 + 主机[:端口]」的绝对网址(不带路径 / 查询串 / 尾斜杠),当前 ${JSON.stringify(CONFIG.api.baseUrl)}`
  );
}

// 站点是否渲染邮箱表单(prelaunch ∧ notifyForm;live 态恒 false——live 不看 notifyForm)。
// 组件只读这一个派生值(NotifyOrAppStore / CtaPanel / Header / KitchenSink),不各自再写一遍判断。
export const NOTIFY_FORM = CONFIG.cta.state !== "live" && CONFIG.cta.notifyForm;

// 知识页 CTA 是否按「排盘器已上线」出(live 态,或 prelaunch 且 features.calculator=on;TASK-45.5):
// 目标 /bazi-calculator、用 live 态文案。与 NOTIFY_FORM 同一口径——派生值只在这里算一次,
// DayMasterPage / TenGods* / CtaInline / CtaPanel 不各写一遍 `live || features.calculator === "on"`。
// 合盘页的 CTA 说的是 App,由各页传 calculatorCta=false 决定看不看这个值(CtaInline / CtaPanel)。
export const CALCULATOR_CTA = CONFIG.cta.state === "live" || CONFIG.features.calculator === "on";

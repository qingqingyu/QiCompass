// 公开排盘端点的浏览器侧(TASK-45.3 / 45.4),排盘器页与日主查询(独立页 + 日主页右栏小工具)共用。
//
// 红线:浏览器端零历法计算(排盘一律 POST /api/public/chart)、出生信息只在 JSON 请求体里——绝不拼进
// URL 去调接口(uvicorn access log 记查询串;这正是规格 GET 改 POST 的原因)、不带 Authorization。

export type Lang = "en" | "zh-hant";

/** 某一语言的界面文案表(页面数据岛下发的 strings;表在 lib/calculator-strings.mjs,脚本不直接 import 它) */
export type CalcStrings = typeof import("../lib/calculator-strings.mjs").CALC_STRINGS[Lang];

export type ChartFailure =
  | { ok: false; kind: "rateLimited"; retryAfter: number }
  | { ok: false; kind: "serverError"; status: number }
  | { ok: false; kind: "networkError" }
  | { ok: false; kind: "timeout" }
  | { ok: false; kind: "badRequest"; message: string }
  | { ok: false; kind: "badResponse" };

export type ChartResult = { ok: true; res: unknown } | ChartFailure;

const FETCH_TIMEOUT_MS = 25_000;
/** 响应没带可用 Retry-After 时的兜底等待(秒):公开桶按 30 次 / 分钟回填(45.1 默认值),等 30 秒必有名额 */
const RETRY_AFTER_FALLBACK_SECONDS = 30;

/**
 * POST {apiBaseUrl}/api/public/chart。只发 JSON 请求体,不带 Authorization;任何失败都映射成
 * 显式的 failure(kind 交给 renderError 出文案),不抛到调用方之外——底层原因留一条 console.warn。
 * badRequest.message 是后端校验原文,只供控制台 / 排错,不进页面文案。
 */
export async function fetchPublicChart(apiBaseUrl: string, body: Record<string, unknown>): Promise<ChartResult> {
  const ctrl = new AbortController();
  const timer = window.setTimeout(() => ctrl.abort(), FETCH_TIMEOUT_MS);
  let res: Response;
  try {
    res = await fetch(`${apiBaseUrl}/api/public/chart`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: ctrl.signal,
    });
  } catch (e) {
    // 用户态有显式提示(页面上的错误态);底层异常留控制台一条,排查时才有线索——不静默丢弃
    const kind = e instanceof DOMException && e.name === "AbortError" ? "timeout" : "networkError";
    console.warn(`[public-chart] fetch failed (${kind})`, e);
    return { ok: false, kind };
  } finally {
    window.clearTimeout(timer);
  }
  if (res.status === 429) {
    const h = Number(res.headers.get("Retry-After"));
    return { ok: false, kind: "rateLimited", retryAfter: Number.isFinite(h) && h > 0 ? h : RETRY_AFTER_FALLBACK_SECONDS };
  }
  if (res.status === 422) {
    // 后端的校验原文(pydantic 英文 + 中文校验句)只进控制台,不进页面——页面文案说人话
    let message = "HTTP 422";
    try {
      const data = (await res.json()) as { error?: { message?: string } };
      if (typeof data.error?.message === "string") message = data.error.message;
    } catch (e) {
      console.warn("[public-chart] 422 with a non-JSON body", e);
    }
    console.warn("[public-chart] request rejected (422)", message);
    return { ok: false, kind: "badRequest", message };
  }
  if (!res.ok) return { ok: false, kind: "serverError", status: res.status };
  try {
    return { ok: true, res: await res.json() };
  } catch (e) {
    console.warn("[public-chart] response is not JSON", e);
    return { ok: false, kind: "badResponse" };
  }
}

/** 带参网址(出生数据)不得被收录:与 BaseHead 的内联脚本同一枚 meta;replaceState 换成带参网址后补上。 */
export function ensureNoindexFollow(): void {
  if (document.querySelector('meta[name="robots"]')) return;
  const m = document.createElement("meta");
  m.name = "robots";
  m.setAttribute("content", "noindex, follow");
  document.head.appendChild(m);
}

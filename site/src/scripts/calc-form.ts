// 排盘器页(scripts/calculator.ts)与日主查询(scripts/day-master-finder.ts)共用的小件:模板取节点 /
// 表单读写 / 字段错误 / 错误态 + 重试 + 429 倒计时 / 带参网址回填出生地。两处表单 DOM 同构
// (name = d / ln / c,错误槽位 data-err),文案与端点相同——此前两份各写一遍,已经漂移过一次
// (提交按钮的 .seal-dot 一边保留一边被 textContent 抹掉)。这里只有 ASCII:字体子集会把脚本里的
// 中文字面当正文用字收进去。
import { renderError } from "../lib/calculator-view.mjs";
import { splitPlaceText } from "../lib/city-search.mjs";
import type { Autocomplete } from "./city-autocomplete";
import type { CalcStrings, ChartFailure, Lang } from "./public-chart";

/** 半夜问题的答案:yes → true / no → false / unsure → null(不确定)/ 没答 → undefined */
export type LateNight = true | false | null | undefined;

/** 模板里必须存在的节点:缺了直接点名抛错(模板改坏不该静默成 null、之后在别处 TypeError)。 */
export function must<T extends Element>(root: ParentNode, selector: string, page: string): T {
  const el = root.querySelector<T>(selector);
  if (!el) throw new Error(`${page}: element ${selector} missing from the template`);
  return el;
}

export function lateNightValue(form: HTMLFormElement): LateNight {
  const checked = form.querySelector<HTMLInputElement>('input[name="ln"]:checked');
  if (!checked) return undefined;
  return checked.value === "yes" ? true : checked.value === "no" ? false : null;
}

/** 单选组按值选中(带参网址回填用);模板里没有这个值就不动。 */
export function checkRadio(form: HTMLFormElement, name: string, value: string): void {
  const radio = form.querySelector<HTMLInputElement>(`input[name="${name}"][value="${value}"]`);
  if (radio) radio.checked = true;
}

/**
 * 出生日期只接受过去(type=date 的原生校验;用访客本地日期,不是构建日)——排盘器 / 日主查询独立页 /
 * 日主页右栏小工具三种实例同一口径。
 */
export function limitDateToToday(input: HTMLInputElement): void {
  const today = new Date();
  input.max = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
}

/**
 * 提交按钮的忙碌态:禁用 + 换文案,末尾的朱印小点 .seal-dot 保留。走 DOM API 不拼 innerHTML——
 * 文案来自页面数据岛,不必转义,更不该拿它拼 HTML(textContent 会把 .seal-dot 抹掉,所以两页曾各写一遍)。
 */
export function setSubmitBusy(button: HTMLButtonElement, busy: boolean, label: string): void {
  button.disabled = busy;
  button.textContent = label;
  const dot = document.createElement("span");
  dot.className = "seal-dot";
  dot.setAttribute("aria-hidden", "true");
  button.appendChild(dot);
}

/** 清掉全部字段错误文案与 aria-invalid。 */
export function clearFieldErrors(form: HTMLFormElement): void {
  form.querySelectorAll<HTMLElement>("[data-err]").forEach((el) => {
    el.textContent = "";
  });
  form.querySelectorAll<HTMLElement>("[aria-invalid]").forEach((el) => el.removeAttribute("aria-invalid"));
}

/** 写一条字段错误:文案进 [data-err=field] 槽位(aria-live 会播报),控件标 aria-invalid。 */
export function showFieldError(
  form: HTMLFormElement, field: string, message: string, control: HTMLElement, page: string,
): void {
  must<HTMLElement>(form, `[data-err="${field}"]`, page).textContent = message;
  control.setAttribute("aria-invalid", "true");
}

/**
 * 结果区的错误态:failure → 原地错误卡 + 重试;429 时重试按钮倒计时到等待期结束才可点。
 * clear() 在重新发起请求时调(别让上一次的倒计时在已摘除的按钮上空跑)。
 */
export function mountErrorOutput(
  output: HTMLElement, lang: Lang, errors: CalcStrings["errors"], onRetry: () => void,
): { show: (failure: ChartFailure) => void; clear: () => void } {
  let countdown: number | undefined;
  function clear(): void {
    window.clearInterval(countdown);
    countdown = undefined;
  }
  function show(failure: ChartFailure): void {
    clear();
    const params: Record<string, string | number> = {};
    if (failure.kind === "rateLimited") params.s = failure.retryAfter;
    // badRequest 的后端原文只在控制台(fetchPublicChart 已记),页面文案不含技术细节
    output.innerHTML = renderError(failure.kind, { lang, strings: { errors } }, params);
    const retry = output.querySelector<HTMLButtonElement>(".retry");
    if (!retry) return;
    if (failure.kind === "rateLimited") {
      // 等待期过去之前按钮不可点(点了也是 429),倒计时写进按钮文案
      let wait = failure.retryAfter;
      retry.disabled = true;
      retry.textContent = `${errors.retry} (${wait})`;
      countdown = window.setInterval(() => {
        wait -= 1;
        if (wait <= 0) {
          clear();
          retry.disabled = false;
          retry.textContent = errors.retry;
        } else {
          retry.textContent = `${errors.retry} (${wait})`;
        }
      }, 1000);
    }
    retry.addEventListener("click", () => onRetry());
  }
  return { show, clear };
}

/**
 * 带参网址的出生地文本(「城市, 一级行政区, 国家」)→ 选中城市。解析成功且精确命中才调 onResolved
 * (调用方据此决定是否直接排);解析不到就把原文放回输入框、点名出生地;城市数据没拉到时输入框
 * 保留原文(错误态已在列表里说明),表单照常可提交(提交时会再校验)。
 */
export function restorePlace(
  autocomplete: Autocomplete, placeText: string, form: HTMLFormElement,
  placePick: string, page: string, onResolved: () => void,
): void {
  autocomplete.resolveText(placeText).then((hit) => {
    if (hit && hit.exact) {
      onResolved();
      return;
    }
    // 有结果但不止一座(London 英 / 加)或只是前缀命中:原文放回输入框,列表按其中的城市名搜出来供用户挑
    // (错误句说「从列表里选」,列表就得已经开着的;整串原文归一化后对不上搜索键,不能拿它搜)
    autocomplete.input.value = placeText;
    autocomplete.setPlace(null);
    clearFieldErrors(form);
    showFieldError(form, "place", placePick, autocomplete.input, page);
    autocomplete.open(splitPlaceText(placeText)?.query);
  }, () => {
    autocomplete.input.value = placeText;
  });
}

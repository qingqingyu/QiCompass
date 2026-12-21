// 排盘器页(TASK-45.3)的浏览器侧:生辰帖 → POST /api/public/chart → 结果区原地渲染。
//
// 渐进增强:表单是原生 GET(action = 本页),有 JS 时拦截提交、fetch 接口、原地渲染、
// history.replaceState 成带参网址(带参网址 noindex,follow + canonical 指干净网址——出生数据不是
// 内容);无 JS 时提交只是带着参数重载本页,结果区留 <noscript> 说明,不显示任何假数据。
// 从首页原生表单(或分享的带参网址)进来:按参数回填表单,能解析出城市且表单齐全时直接排盘。
//
// 红线:浏览器端零历法计算(渲染只用接口字段,见 lib/calculator-view.mjs);出生数据只在表单内存
// 与网址参数里,不写 localStorage / cookie;fetch 只打 POST /api/public/chart,出生信息只在 JSON 体里。
import { CALC_STRINGS, fill } from "../lib/calculator-strings.mjs";
import {
  birthQueryString, buildChartRequest, parseBirthParams, renderChart, renderError,
} from "../lib/calculator-view.mjs";
import {
  ensureNoindexFollow, fetchPublicChart, mountCityAutocomplete, type ChartFailure, type Lang, type Place,
} from "./city-autocomplete";

type Island = {
  lang: Lang;
  apiBaseUrl: string;
  glossary: Record<string, unknown>;
  links: Record<string, boolean>;
  countryNames: Record<string, string>;
};

type FormState = {
  date: string;
  time: string;
  hourKnown: boolean;
  lateNight: true | false | null | undefined;
  gender: "male" | "female" | null;
  place: Place | null;
};

function must<T extends Element>(root: ParentNode, selector: string): T {
  const el = root.querySelector<T>(selector);
  if (!el) throw new Error(`calculator: element ${selector} missing from the template`);
  return el;
}

function mount(root: HTMLElement): void {
  const islandScript = must<HTMLScriptElement>(root, "script[data-calc-data]");
  const island = JSON.parse(islandScript.textContent || "null") as Island | null;
  if (!island || typeof island !== "object" || !island.glossary) {
    throw new Error("calculator: data island data-calc-data is missing or malformed (template did not render it?)");
  }
  const lang = island.lang;
  const S = CALC_STRINGS[lang];
  const form = must<HTMLFormElement>(root, "form[data-calc-form]");
  const dateInput = must<HTMLInputElement>(form, 'input[name="d"]');
  const timeInput = must<HTMLInputElement>(form, 'input[name="t"]');
  const unknownBox = must<HTMLInputElement>(form, 'input[name="nt"]');
  const lateNightBox = must<HTMLElement>(form, "[data-late-night]");
  const timeField = must<HTMLElement>(form, "[data-time-field]");
  const submitBtn = must<HTMLButtonElement>(form, 'button[type="submit"]');
  const result = must<HTMLElement>(root, "[data-calc-result]"); // 整个结果区(滚动目标)
  const output = must<HTMLElement>(root, "[data-calc-output]"); // 结果 / 错误 HTML 落在这里
  const reading = must<HTMLElement>(root, "[data-calc-reading]");
  const emptyState = must<HTMLElement>(root, "[data-calc-empty]");
  const cityInput = must<HTMLInputElement>(form, 'input[name="c"]');
  const cityList = must<HTMLElement>(form, "[data-city-list]");

  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const sexGroup = must<HTMLElement>(form, "[data-sex]");

  // ---------- 表单状态 ----------
  const lateNightValue = (): FormState["lateNight"] => {
    const checked = form.querySelector<HTMLInputElement>('input[name="ln"]:checked');
    if (!checked) return undefined;
    return checked.value === "yes" ? true : checked.value === "no" ? false : null;
  };
  // 单选值 f / m 同时是原生 GET 表单的网址参数值(与首页表单、分享网址同一套)
  const genderValue = (): FormState["gender"] => {
    const checked = form.querySelector<HTMLInputElement>('input[name="g"]:checked');
    return checked?.value === "f" ? "female" : checked?.value === "m" ? "male" : null;
  };
  const state = (): FormState => ({
    date: dateInput.value,
    time: timeInput.value,
    hourKnown: !unknownBox.checked,
    lateNight: lateNightValue(),
    gender: genderValue(),
    place: autocomplete.getPlace(),
  });

  // ---------- 字段错误 ----------
  function clearFieldErrors(): void {
    form.querySelectorAll<HTMLElement>("[data-err]").forEach((el) => {
      el.textContent = "";
    });
    form.querySelectorAll<HTMLElement>('[aria-invalid]').forEach((el) => el.removeAttribute("aria-invalid"));
  }
  function showFieldError(field: string, message: string): void {
    const slot = form.querySelector<HTMLElement>(`[data-err="${field}"]`);
    if (!slot) throw new Error(`calculator: element [data-err="${field}"] missing from the template`);
    slot.textContent = message;
    const control: HTMLElement | null = field === "lateNight" ? lateNightBox
      : field === "gender" ? sexGroup
      : field === "place" ? cityInput
      : field === "time" ? timeInput : dateInput;
    control.setAttribute("aria-invalid", "true");
    if (field === "lateNight") lateNightBox.hidden = false;
  }

  // ---------- 城市自动补全 ----------
  const autocomplete = mountCityAutocomplete(cityInput, cityList, {
    lang,
    strings: S.form,
    countryNames: island.countryNames,
    onChange: (place) => {
      // 选中城市 → 清掉出生地那一条的字段错误(其余字段的错误不动)
      if (place) {
        const slot = form.querySelector<HTMLElement>('[data-err="place"]');
        if (slot) slot.textContent = "";
        cityInput.removeAttribute("aria-invalid");
      }
    },
  });

  // ---------- 时辰未知 ↔ 半夜问题 ----------
  function syncUnknown(): void {
    timeField.hidden = unknownBox.checked;
    lateNightBox.hidden = !unknownBox.checked;
    timeInput.disabled = unknownBox.checked;
  }
  unknownBox.addEventListener("change", () => {
    syncUnknown();
    clearFieldErrors();
  });
  syncUnknown();

  // ---------- 排盘 ----------
  function setLoading(on: boolean): void {
    submitBtn.disabled = on;
    submitBtn.textContent = on ? S.form.casting : S.form.submit;
    output.setAttribute("aria-busy", on ? "true" : "false");
  }

  function ctx() {
    const s = state();
    return {
      lang,
      glossary: island.glossary,
      links: island.links,
      now: new Date(),
      form: { date: s.date, time: s.time, hourKnown: s.hourKnown },
      placeLabel: s.place ? s.place.label : cityInput.value,
    };
  }

  function showError(failure: ChartFailure): void {
    const params: Record<string, string | number> = {};
    if (failure.kind === "rateLimited") params.s = failure.retryAfter;
    if (failure.kind === "badRequest") params.msg = failure.message;
    output.innerHTML = renderError(failure.kind, { lang }, params);
    const retry = output.querySelector<HTMLButtonElement>(".retry");
    if (!retry) return;
    if (failure.kind === "rateLimited") {
      // 等待期过去之前按钮不可点(点了也是 429),倒计时写进按钮文案
      let wait = failure.retryAfter;
      const base = CALC_STRINGS[lang].errors.retry;
      retry.disabled = true;
      retry.textContent = `${base} (${wait})`;
      const timer = window.setInterval(() => {
        wait -= 1;
        if (wait <= 0) {
          window.clearInterval(timer);
          retry.disabled = false;
          retry.textContent = base;
        } else {
          retry.textContent = `${base} (${wait})`;
        }
      }, 1000);
    }
    retry.addEventListener("click", () => cast());
  }

  function cast(): void {
    const s = state();
    const built = buildChartRequest(s, S.form);
    clearFieldErrors();
    if (!built.ok) {
      showFieldError(built.field, built.message);
      return;
    }
    setLoading(true);
    emptyState.hidden = true;
    output.innerHTML = "";
    fetchPublicChart(island.apiBaseUrl, built.body).then((r) => {
      setLoading(false);
      if (!r.ok) {
        showError(r);
        return;
      }
      let html: string;
      try {
        html = renderChart(r.res, ctx());
      } catch (e) {
        // 接口字段与术语表对不上 / 形状不符:按「预期外的内容」显式报错,把原因留在控制台
        console.error("[calculator] renderChart failed", e);
        showError({ ok: false, kind: "badResponse" });
        return;
      }
      output.innerHTML = html;
      // 晕墨:列延迟 0 / .3 / .6 / .9s;下一帧再加 .cast,首帧才看得到 blur 起态(减少动态效果时 CSS 同时显示)
      const pillars = output.querySelector<HTMLElement>(".pillars");
      window.requestAnimationFrame(() => pillars?.classList.add("cast"));
      reading.hidden = false;
      const qs = birthQueryString({ date: s.date, time: s.time, hourKnown: s.hourKnown, lateNight: s.lateNight ?? null, gender: s.gender }, s.place ?? undefined);
      window.history.replaceState(null, "", `${window.location.pathname}?${qs}`);
      ensureNoindexFollow();
      if (window.innerWidth <= 1000) {
        result.scrollIntoView({ block: "start", behavior: reducedMotion ? "auto" : "smooth" });
      }
    });
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    cast();
  });

  // 出生日期只接受过去(type=date 的原生校验;用访客本地日期,不是构建日)
  const today = new Date();
  dateInput.max = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;

  // ---------- 带参网址:回填,齐全则直接排 ----------
  const params = parseBirthParams(window.location.search);
  if (params) {
    dateInput.value = params.date;
    timeInput.value = params.time;
    unknownBox.checked = !params.hourKnown;
    syncUnknown();
    if (params.lateNight !== undefined) {
      const radio = form.querySelector<HTMLInputElement>(`input[name="ln"][value="${params.lateNight === true ? "yes" : params.lateNight === false ? "no" : "unsure"}"]`);
      if (radio) radio.checked = true;
    }
    if (params.gender) {
      const radio = form.querySelector<HTMLInputElement>(`input[name="g"][value="${params.gender === "female" ? "f" : "m"}"]`);
      if (radio) radio.checked = true;
    }
    const tryAutoCast = (): void => {
      const built = buildChartRequest(state(), S.form);
      if (built.ok) {
        cast();
        return;
      }
      // 首页原生表单不带性别:回填后把缺的那一项点出来,不自动排
      clearFieldErrors();
      showFieldError(built.field, built.message);
      if (built.field === "gender") sexGroup.querySelector<HTMLInputElement>("input")?.focus();
    };
    if (params.placeText) {
      autocomplete.resolveText(params.placeText).then((hit) => {
        if (hit && hit.exact) tryAutoCast();
        else {
          cityInput.value = params.placeText;
          autocomplete.setPlace(null);
          clearFieldErrors();
          showFieldError("place", S.form.placePick);
        }
      }, () => {
        // 城市数据没拉到:输入框保留原文,错误态已在列表里说明;表单照常可提交(提交时会再校验)
        cityInput.value = params.placeText;
      });
    } else {
      tryAutoCast();
    }
  }
}

document.querySelectorAll<HTMLElement>("[data-calc]").forEach(mount);

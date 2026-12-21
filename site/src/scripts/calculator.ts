// 排盘器页(TASK-45.3)的浏览器侧:生辰帖 → POST /api/public/chart → 结果区原地渲染。
//
// 渐进增强:表单是原生 GET(action = 本页),有 JS 时拦截提交、fetch 接口、原地渲染、
// history.replaceState 成带参网址(带参网址 noindex,follow + canonical 指干净网址——出生数据不是
// 内容);无 JS 时提交只是带着参数重载本页,结果区留 <noscript> 说明,不显示任何假数据。
// 从首页原生表单(或分享的带参网址)进来:按参数回填表单,能解析出城市且表单齐全时直接排盘。
//
// 红线:浏览器端零历法计算(渲染只用接口字段,见 lib/calculator-view.mjs);出生数据只在表单内存
// 与网址参数里,不写 localStorage / cookie;fetch 只打 POST /api/public/chart,出生信息只在 JSON 体里
// (scripts/public-chart.ts)。两页共用的小件(字段错误 / 错误态 / 回填)在 scripts/calc-form.ts。
import {
  birthQueryString, buildChartRequest, parseBirthParams, renderChart,
} from "../lib/calculator-view.mjs";
import { mountCityAutocomplete, type Place } from "./city-autocomplete";
import type { CalcStrings, Lang } from "./public-chart";
import { ensureNoindexFollow, fetchPublicChart } from "./public-chart";
import {
  checkRadio, clearFieldErrors, lateNightValue, mountErrorOutput, must, restorePlace, showFieldError,
} from "./calc-form";

type Island = {
  lang: Lang;
  apiBaseUrl: string;
  glossary: Record<string, unknown>;
  links: Record<string, boolean>;
  countryNames: Record<string, string>;
  /** 该语言的界面文案(构建期由 calculator-data.mjs 放进数据岛;字体链按 HTML 取字——见 calculator-strings.mjs) */
  strings: CalcStrings;
};

type FormState = {
  date: string;
  time: string;
  hourKnown: boolean;
  lateNight: true | false | null | undefined;
  gender: "male" | "female" | null;
  place: Place | null;
};

/** 窄于这个宽度排盘器是单列(= calculator.css 里 .calc 的断点),结果区在表单下方 → 排完要滚过去 */
const SINGLE_COLUMN_MAX_WIDTH = 1000;

function mount(root: HTMLElement): void {
  /** 模板节点统一经 must(缺了点名抛错);错误信息都带 "calculator:" 前缀 */
  const q = <T extends Element>(selector: string): T => must<T>(root, selector, "calculator");
  const islandScript = q<HTMLScriptElement>("script[data-calc-data]");
  const island = JSON.parse(islandScript.textContent || "null") as Island | null;
  if (!island || typeof island !== "object" || !island.glossary || !island.strings) {
    throw new Error("calculator: data island data-calc-data is missing or malformed (template did not render it?)");
  }
  const lang = island.lang;
  const S = island.strings;
  const form = q<HTMLFormElement>("form[data-calc-form]");
  const dateInput = q<HTMLInputElement>('input[name="d"]');
  const timeInput = q<HTMLInputElement>('input[name="t"]');
  const unknownBox = q<HTMLInputElement>('input[name="nt"]');
  const lateNightBox = q<HTMLElement>("[data-late-night]");
  const timeField = q<HTMLElement>("[data-time-field]");
  const submitBtn = q<HTMLButtonElement>('button[type="submit"]');
  const result = q<HTMLElement>("[data-calc-result]"); // 整个结果区(滚动目标)
  const output = q<HTMLElement>("[data-calc-output]"); // 结果 / 错误 HTML 落在这里
  const reading = q<HTMLElement>("[data-calc-reading]");
  const emptyState = q<HTMLElement>("[data-calc-empty]");
  const cityInput = q<HTMLInputElement>('input[name="c"]');
  const cityList = q<HTMLElement>("[data-city-list]");
  const sexGroup = q<HTMLElement>("[data-sex]");

  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  // 字段错误落在哪个控件上(aria-invalid);表单校验点名的字段都在表里,查不到按日期处理
  const errorControls: Record<string, HTMLElement> = {
    date: dateInput, time: timeInput, lateNight: lateNightBox, place: cityInput, gender: sexGroup,
  };

  // ---------- 表单状态 ----------
  // 单选值 f / m 同时是原生 GET 表单的网址参数值(与首页表单、分享网址同一套)
  const genderValue = (): FormState["gender"] => {
    const checked = form.querySelector<HTMLInputElement>('input[name="g"]:checked');
    return checked?.value === "f" ? "female" : checked?.value === "m" ? "male" : null;
  };
  const state = (): FormState => ({
    date: dateInput.value,
    time: timeInput.value,
    hourKnown: !unknownBox.checked,
    lateNight: lateNightValue(form),
    gender: genderValue(),
    place: autocomplete.getPlace(),
  });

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
    clearFieldErrors(form);
  });
  syncUnknown();

  // ---------- 排盘 ----------
  // 换按钮文案走 innerHTML(与 day-master-finder 同一做法):按钮里的朱印小点 .seal-dot 要保留,textContent 会把它抹掉
  function setLoading(on: boolean): void {
    submitBtn.disabled = on;
    submitBtn.innerHTML = `${on ? S.form.casting : S.form.submit}<span class="seal-dot" aria-hidden="true"></span>`;
    output.setAttribute("aria-busy", on ? "true" : "false");
  }

  const errors = mountErrorOutput(output, lang, S.errors, () => cast());

  function ctx() {
    const s = state();
    return {
      lang,
      glossary: island.glossary,
      links: island.links,
      strings: S,
      now: new Date(),
      form: { date: s.date, time: s.time, hourKnown: s.hourKnown },
      placeLabel: s.place ? s.place.label : cityInput.value,
    };
  }

  function fieldError(field: string, message: string): void {
    const control = Object.hasOwn(errorControls, field) ? errorControls[field] : dateInput;
    showFieldError(form, field, message, control, "calculator");
    if (field === "lateNight") lateNightBox.hidden = false;
  }

  function cast(): void {
    const s = state();
    const built = buildChartRequest(s, S.form);
    clearFieldErrors(form);
    if (!built.ok) {
      fieldError(built.field, built.message);
      return;
    }
    setLoading(true);
    errors.clear();
    emptyState.hidden = true;
    output.innerHTML = "";
    fetchPublicChart(island.apiBaseUrl, built.body).then((r) => {
      setLoading(false);
      if (!r.ok) {
        errors.show(r);
        return;
      }
      let html: string;
      try {
        html = renderChart(r.res, ctx());
      } catch (e) {
        // 接口字段与术语表对不上 / 形状不符:按「预期外的内容」显式报错,把原因留在控制台
        console.error("[calculator] renderChart failed", e);
        errors.show({ ok: false, kind: "badResponse" });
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
      if (window.innerWidth <= SINGLE_COLUMN_MAX_WIDTH) {
        result.scrollIntoView({ block: "start", behavior: reducedMotion ? "auto" : "smooth" });
      }
    }).catch((e: unknown) => {
      // 成功路径里渲染之后的任何异常(网址 / 滚动):结果已在页面上,只复位按钮状态并留痕,不吞
      setLoading(false);
      console.error("[calculator] unexpected failure after the chart request", e);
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
      checkRadio(form, "ln", params.lateNight === true ? "yes" : params.lateNight === false ? "no" : "unsure");
    }
    if (params.gender) checkRadio(form, "g", params.gender === "female" ? "f" : "m");
    const tryAutoCast = (): void => {
      const built = buildChartRequest(state(), S.form);
      if (built.ok) {
        cast();
        return;
      }
      // 首页原生表单不带性别:回填后把缺的那一项点出来,不自动排
      clearFieldErrors(form);
      fieldError(built.field, built.message);
      if (built.field === "gender") sexGroup.querySelector<HTMLInputElement>("input")?.focus();
    };
    if (params.placeText) restorePlace(autocomplete, params.placeText, form, S.form.placePick, "calculator", tryAutoCast);
    else tryAutoCast();
  }
}

document.querySelectorAll<HTMLElement>("[data-calc]").forEach(mount);

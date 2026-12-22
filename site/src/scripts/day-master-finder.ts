// 日主查询小工具的浏览器侧(TASK-45.4):独立页 /day-master-calculator 的主体与日主页右栏小工具
// (DayMasterPage 的 rail 槽)共用——页面上每个 [data-dm-finder] 都是一个实例,读同一份数据岛
// data-dm-data(日主表 / 术语 / 可达集 / 国家名 / 文案 / 端点基址),各自有自己的表单与输出容器。
//
// 红线同排盘器:浏览器端零历法计算(日柱来自 POST /api/public/chart,hour_known=false)、出生数据只在
// 表单内存与网址参数里、fetch 只打公开端点且出生信息只在 JSON 体里(scripts/public-chart.ts)。
// 独立页排完 replaceState 成带参网址并补 noindex,follow;右栏小工具不改所在页的网址(那是日主页的
// 规范网址)。两页共用的小件(字段错误 / 错误态 / 回填)在 scripts/calc-form.ts。
import {
  birthQueryString, buildDayMasterRequest, dateLabel, parseBirthParams, renderDayMasterResult,
} from "../lib/calculator-view.mjs";
import { mountCityAutocomplete, type Place } from "./city-autocomplete";
import type { CalcStrings, Lang } from "./public-chart";
import { ensureNoindexFollow, fetchPublicChart } from "./public-chart";
import {
  checkRadio, clearFieldErrors, lateNightValue, limitDateToToday, mountErrorOutput, must, restorePlace,
  setSubmitBusy, showFieldError, type LateNight,
} from "./calc-form";

type Island = {
  lang: Lang;
  apiBaseUrl: string;
  /** 该语言的表单 / 结果 / 错误三组文案(构建期放进数据岛;字体链按 HTML 取字——见 calculator-strings.mjs) */
  strings: Pick<CalcStrings, "form" | "finder" | "errors">;
  glossary: Record<string, unknown>;
  dayMasters: Record<string, { name: string; path: string; inShort: string; reachable: boolean }>;
  links: Record<string, boolean>;
  countryNames: Record<string, string>;
};

type FinderState = { date: string; lateNight: LateNight; place: Place | null };

// 端点的 gender 是必填,但它只决定大运顺逆,与日柱无关;日主查询不看大运,固定送一个占位值
// (响应里的 luck_pillars 不读)。不做成可选项是为了不改 45.1 的请求契约。
const GENDER_PLACEHOLDER = "female";

function mount(root: HTMLElement, island: Island) {
  /** 模板节点统一经 must(缺了点名抛错);错误信息都带 "day-master-finder:" 前缀 */
  const q = <T extends Element>(scope: ParentNode, selector: string): T =>
    must<T>(scope, selector, "day-master-finder");
  const lang = island.lang;
  const S = island.strings;
  const F = S.form;
  const isPage = root.getAttribute("data-dm-finder") !== "rail";
  const form = q<HTMLFormElement>(root, "[data-dm-form]");
  const dateInput = q<HTMLInputElement>(form, 'input[name="d"]');
  const lateNightBox = q<HTMLElement>(form, "[data-late-night]");
  const cityInput = q<HTMLInputElement>(form, 'input[name="c"]');
  const cityList = q<HTMLElement>(form, "[data-city-list]");
  const output = q<HTMLElement>(root, "[data-dm-output]");
  const submitBtn = q<HTMLButtonElement>(form, 'button[type="submit"]');
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // 右栏实例的提交按钮在模板里是 disabled(无 JS 时表单提交不了——提交只会带参重载日主页、什么也不出),
  // 有 JS 才启用;两种实例的出生日期都只接受过去(用访客本地日期,不是构建日)
  submitBtn.disabled = false;
  limitDateToToday(dateInput);

  // 字段错误落在哪个控件上(aria-invalid);校验点名的字段都在表里,查不到按日期处理
  const errorControls: Record<string, HTMLElement> = {
    date: dateInput, lateNight: lateNightBox, place: cityInput,
  };

  const state = (): FinderState => ({ date: dateInput.value, lateNight: lateNightValue(form), place: autocomplete.getPlace() });

  const autocomplete = mountCityAutocomplete(cityInput, cityList, {
    lang, strings: F, countryNames: island.countryNames,
    onChange: (place) => {
      if (place) {
        const slot = form.querySelector<HTMLElement>('[data-err="place"]');
        if (slot) slot.textContent = "";
        cityInput.removeAttribute("aria-invalid");
      }
    },
  });

  function fieldError(field: string, message: string): void {
    const control = Object.hasOwn(errorControls, field) ? errorControls[field] : dateInput;
    showFieldError(form, field, message, control, "day-master-finder");
    if (field === "lateNight") lateNightBox.hidden = false;
  }

  function setLoading(on: boolean): void {
    setSubmitBusy(submitBtn, on, on ? S.finder.searching : S.finder.submit);
    output.setAttribute("aria-busy", on ? "true" : "false");
  }

  const errors = mountErrorOutput(output, lang, S.errors, () => run());

  /** 去完整排盘器时把已填的带过去(时辰未知 + 半夜答案 + 出生地);排盘器只差一个性别。 */
  function carryQuery(s: FinderState): string {
    return birthQueryString(
      { date: s.date, time: "", hourKnown: false, lateNight: s.lateNight ?? null, gender: null }, s.place ?? undefined);
  }

  function validated(s: FinderState) {
    return buildDayMasterRequest({ ...s, gender: GENDER_PLACEHOLDER }, F);
  }

  function run(): void {
    const s = state();
    const built = validated(s);
    clearFieldErrors(form);
    if (!built.ok) {
      fieldError(built.field, built.message);
      return;
    }
    setLoading(true);
    errors.clear();
    output.innerHTML = "";
    fetchPublicChart(island.apiBaseUrl, built.body).then((r) => {
      setLoading(false);
      if (!r.ok) {
        errors.show(r);
        return;
      }
      let html: string;
      try {
        html = renderDayMasterResult(r.res, {
          lang, glossary: island.glossary, dayMasters: island.dayMasters, links: island.links, strings: S,
          dateLabel: dateLabel(s.date, lang), placeLabel: s.place ? s.place.label : cityInput.value,
        }, carryQuery(s));
      } catch (e) {
        // 接口字段与日主表对不上 / 形状不符:按「预期外的内容」显式报错,原因留在控制台
        console.error("[day-master-finder] renderDayMasterResult failed", e);
        errors.show({ ok: false, kind: "badResponse" });
        return;
      }
      output.innerHTML = html;
      if (isPage) {
        window.history.replaceState(null, "", `${window.location.pathname}?${carryQuery(s)}`);
        ensureNoindexFollow();
        // 结果在生辰帖下方:桌面端多半还在首屏之外,滚到可见(页头有 scroll-padding-top,不会被盖住)
        output.scrollIntoView({ block: "nearest", behavior: reducedMotion ? "auto" : "smooth" });
      }
    }).catch((e: unknown) => {
      // 成功路径里渲染之后的任何异常(网址 / 滚动):结果已在页面上,只复位按钮状态并留痕,不吞
      setLoading(false);
      console.error("[day-master-finder] unexpected failure after the chart request", e);
    });
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    run();
  });

  if (!isPage) return;

  // 独立页:带参网址(自己 replaceState 的,或分享链接带来的)→ 回填,齐全则直接查
  const params = parseBirthParams(window.location.search);
  if (params) {
    dateInput.value = params.date;
    if (params.lateNight !== undefined) {
      checkRadio(form, "ln", params.lateNight === true ? "yes" : params.lateNight === false ? "no" : "unsure");
    }
    // 参数不齐(多半是没答半夜那一问):与排盘器同一路径——点名字段,不静默什么都不发生
    const tryRun = (): void => {
      const built = validated(state());
      if (built.ok) {
        run();
        return;
      }
      clearFieldErrors(form);
      fieldError(built.field, built.message);
      if (built.field === "lateNight") lateNightBox.querySelector<HTMLInputElement>("input")?.focus();
    };
    if (params.placeText) restorePlace(autocomplete, params.placeText, form, F.placePick, "day-master-finder", tryRun);
    else tryRun();
  }
}

const islandScript = document.querySelector<HTMLScriptElement>("script[data-dm-data]");
if (islandScript) {
  const island = JSON.parse(islandScript.textContent || "null") as Island | null;
  if (!island || typeof island !== "object" || !island.dayMasters || !island.glossary || !island.strings) {
    throw new Error("day-master-finder: data island data-dm-data is missing or malformed");
  }
  const roots = document.querySelectorAll<HTMLElement>("[data-dm-finder]");
  if (roots.length === 0) throw new Error("day-master-finder: data island present but no [data-dm-finder] on the page");
  roots.forEach((root) => mount(root, island));
}

// 日主查询小工具的浏览器侧(TASK-45.4):独立页 /day-master-calculator 的主体与日主页右栏小工具
// (DayMasterPage 的 rail 槽)共用——页面上每个 [data-dm-finder] 都是一个实例,读同一份数据岛
// data-dm-data(日主表 / 术语 / 可达集 / 国家名 / 端点基址),各自有自己的表单与输出容器。
//
// 红线同排盘器:浏览器端零历法计算(日柱来自 POST /api/public/chart,hour_known=false)、出生数据只在
// 表单内存与网址参数里、fetch 只打公开端点且出生信息只在 JSON 体里。独立页排完 replaceState 成
// 带参网址并补 noindex,follow;右栏小工具不改所在页的网址(那是日主页的规范网址)。
import { CALC_STRINGS } from "../lib/calculator-strings.mjs";
import {
  birthQueryString, buildDayMasterRequest, dateLabel, parseBirthParams, renderDayMasterResult, renderError,
} from "../lib/calculator-view.mjs";
import {
  ensureNoindexFollow, fetchPublicChart, mountCityAutocomplete, type ChartFailure, type Lang, type Place,
} from "./city-autocomplete";

type Island = {
  lang: Lang;
  apiBaseUrl: string;
  glossary: Record<string, unknown>;
  dayMasters: Record<string, { name: string; path: string; inShort: string; reachable: boolean }>;
  links: Record<string, boolean>;
  countryNames: Record<string, string>;
};

type FinderState = { date: string; lateNight: true | false | null | undefined; place: Place | null };

// 端点的 gender 是必填,但它只决定大运顺逆,与日柱无关;日主查询不看大运,固定送一个占位值
// (响应里的 luck_pillars 不读)。不做成可选项是为了不改 45.1 的请求契约。
const GENDER_PLACEHOLDER = "female";

function must<T extends Element>(root: ParentNode, selector: string): T {
  const el = root.querySelector<T>(selector);
  if (!el) throw new Error(`day-master-finder: element ${selector} missing from the template`);
  return el;
}

function mount(root: HTMLElement, island: Island) {
  const lang = island.lang;
  const S = CALC_STRINGS[lang];
  const F = S.form;
  const isPage = root.getAttribute("data-dm-finder") !== "rail";
  const form = must<HTMLFormElement>(root, "[data-dm-form]");
  const dateInput = must<HTMLInputElement>(form, 'input[name="d"]');
  const lateNightBox = must<HTMLElement>(form, "[data-late-night]");
  const cityInput = must<HTMLInputElement>(form, 'input[name="c"]');
  const cityList = must<HTMLElement>(form, "[data-city-list]");
  const output = must<HTMLElement>(root, "[data-dm-output]");
  const submitBtn = must<HTMLButtonElement>(form, 'button[type="submit"]');
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const lateNightValue = (): FinderState["lateNight"] => {
    const checked = form.querySelector<HTMLInputElement>('input[name="ln"]:checked');
    return checked ? (checked.value === "yes" ? true : checked.value === "no" ? false : null) : undefined;
  };
  const state = (): FinderState => ({ date: dateInput.value, lateNight: lateNightValue(), place: autocomplete.getPlace() });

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

  function clearErrors(): void {
    form.querySelectorAll<HTMLElement>("[data-err]").forEach((el) => { el.textContent = ""; });
    form.querySelectorAll<HTMLElement>("[aria-invalid]").forEach((el) => el.removeAttribute("aria-invalid"));
  }
  function showFieldError(field: string, message: string): void {
    must<HTMLElement>(form, `[data-err="${field}"]`).textContent = message;
    const control = field === "lateNight" ? lateNightBox : field === "place" ? cityInput : dateInput;
    control.setAttribute("aria-invalid", "true");
  }

  function setLoading(on: boolean): void {
    submitBtn.disabled = on;
    submitBtn.innerHTML = `${on ? S.finder.searching : S.finder.submit}<span class="seal-dot" aria-hidden="true"></span>`;
    output.setAttribute("aria-busy", on ? "true" : "false");
  }

  function showError(failure: ChartFailure): void {
    const params: Record<string, string | number> = {};
    if (failure.kind === "rateLimited") params.s = failure.retryAfter;
    if (failure.kind === "badRequest") params.msg = failure.message;
    output.innerHTML = renderError(failure.kind, { lang }, params);
    const retry = output.querySelector<HTMLButtonElement>(".retry");
    if (!retry) return;
    if (failure.kind === "rateLimited") {
      // 等待期过去之前按钮不可点(点了也是 429),倒计时写进按钮文案(与排盘器同一做法)
      let wait = failure.retryAfter;
      retry.disabled = true;
      retry.textContent = `${S.errors.retry} (${wait})`;
      const timer = window.setInterval(() => {
        wait -= 1;
        if (wait <= 0) {
          window.clearInterval(timer);
          retry.disabled = false;
          retry.textContent = S.errors.retry;
        } else {
          retry.textContent = `${S.errors.retry} (${wait})`;
        }
      }, 1000);
    }
    retry.addEventListener("click", () => run());
  }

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
    clearErrors();
    if (!built.ok) {
      showFieldError(built.field, built.message);
      return;
    }
    setLoading(true);
    output.innerHTML = "";
    fetchPublicChart(island.apiBaseUrl, built.body).then((r) => {
      setLoading(false);
      if (!r.ok) {
        showError(r);
        return;
      }
      let html: string;
      try {
        html = renderDayMasterResult(r.res, {
          lang, glossary: island.glossary, dayMasters: island.dayMasters, links: island.links,
          dateLabel: dateLabel(s.date, lang), placeLabel: s.place ? s.place.label : cityInput.value,
        }, carryQuery(s));
      } catch (e) {
        // 接口字段与日主表对不上 / 形状不符:按「预期外的内容」显式报错,原因留在控制台
        console.error("[day-master-finder] renderDayMasterResult failed", e);
        showError({ ok: false, kind: "badResponse" });
        return;
      }
      output.innerHTML = html;
      if (isPage) {
        window.history.replaceState(null, "", `${window.location.pathname}?${carryQuery(s)}`);
        ensureNoindexFollow();
        // 结果在生辰帖下方:桌面端多半还在首屏之外,滚到可见(页头有 scroll-padding-top,不会被盖住)
        output.scrollIntoView({ block: "nearest", behavior: reducedMotion ? "auto" : "smooth" });
      }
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
      const value = params.lateNight === true ? "yes" : params.lateNight === false ? "no" : "unsure";
      const radio = form.querySelector<HTMLInputElement>(`input[name="ln"][value="${value}"]`);
      if (radio) radio.checked = true;
    }
    const tryRun = (): void => {
      if (validated(state()).ok) run();
    };
    if (params.placeText) {
      autocomplete.resolveText(params.placeText).then((hit) => {
        if (hit && hit.exact) tryRun();
        else {
          cityInput.value = params.placeText;
          clearErrors();
          showFieldError("place", F.placePick);
        }
      }, () => {
        cityInput.value = params.placeText; // 城市数据没拉到:错误态已在列表里说明
      });
    } else {
      tryRun();
    }
  }
  const today = new Date();
  dateInput.max = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
}

const islandScript = document.querySelector<HTMLScriptElement>("script[data-dm-data]");
if (islandScript) {
  const island = JSON.parse(islandScript.textContent || "null") as Island | null;
  if (!island || typeof island !== "object" || !island.dayMasters || !island.glossary) {
    throw new Error("day-master-finder: data island data-dm-data is missing or malformed");
  }
  const roots = document.querySelectorAll<HTMLElement>("[data-dm-finder]");
  if (roots.length === 0) throw new Error("day-master-finder: data island present but no [data-dm-finder] on the page");
  roots.forEach((root) => mount(root, island));
}

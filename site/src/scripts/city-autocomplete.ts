// 城市自动补全 + 公开排盘端点的浏览器侧(TASK-45.3 / 45.4),排盘器页与日主查询页共用。
//
// 红线:浏览器端零历法计算(排盘一律 POST /api/public/chart)、出生数据不写 localStorage / cookie
// (只在这两个页面的表单内存与网址参数里)、出生信息只在 JSON 请求体里——绝不拼进 URL 去调接口
// (uvicorn access log 记查询串;这正是规格 GET 改 POST 的原因)。
//
// 城市数据 site/src/data/cities.json(人口 ≥ 15 万 ∪ 全部首都,约 550 KB 原始 / 200 KB gzip)
// 首屏不加载:第一次点开城市框(focus)或从带参网址解析城市时才 fetch,进程内缓存一份;
// 加载失败允许重试(清掉缓存的 promise,不让一次断网把这一页永久钉死在「载入失败」)。
import citiesUrl from "../data/cities.json?url";
import {
  createCityIndex, placeLabels, resolvePlaceText, searchCities,
} from "../lib/city-search.mjs";

export type Lang = "en" | "zh-hant";

export type CityRecord = {
  id: number;
  name: string;
  nameZh: string | null;
  cc: string;
  admin1: string | null;
  lat: number;
  lon: number;
  tz: string;
  pop: number;
  keys: string[];
};

export type CityIndex = { cities: CityRecord[]; tz: string[]; countries: Record<string, [string, string]> };

/** 自动补全选中后交给表单的出生地(请求体的物理真值 + 回显文案)。 */
export type Place = {
  id: number;
  name: string;
  latitude: number;
  longitude: number;
  timezone: string;
  countryEn: string;
  label: string;
};

let indexPromise: Promise<CityIndex> | null = null;

/** 懒加载城市索引(首屏不加载;失败后下一次调用重新拉)。 */
export function loadCityIndex(): Promise<CityIndex> {
  if (!indexPromise) {
    const p: Promise<CityIndex> = fetch(citiesUrl).then((r) => {
      if (!r.ok) throw new Error(`cities.json HTTP ${r.status}`);
      return r.json();
    }).then((data) => createCityIndex(data));
    // 失败时清缓存以便重试;这里挂 catch 只为清缓存,调用方仍拿到原始 rejection
    p.catch(() => {
      if (indexPromise === p) indexPromise = null;
    });
    indexPromise = p;
  }
  return indexPromise;
}

function toPlace(index: CityIndex, city: CityRecord, lang: Lang, countryNames: Record<string, string>): Place {
  return {
    id: city.id,
    name: city.name,
    latitude: city.lat,
    longitude: city.lon,
    timezone: city.tz,
    countryEn: index.countries[city.cc][0],
    label: placeLabels(index, city, lang, countryNames).value,
  };
}

export type AutocompleteStrings = {
  placeLoading: string;
  placeNoResult: string;
  placeLoadFail: string;
};

export type Autocomplete = {
  /** 当前选中的城市(没选 / 输入框被改得对不上 → null) */
  getPlace: () => Place | null;
  /** 程序化选中(从网址参数解析出城市时用):回显 + 通知表单 */
  setPlace: (place: Place | null) => void;
  /** 把一段自由文本("Beijing, China")解析成城市:命中则选中并返回 exact 标记,否则 null */
  resolveText: (text: string) => Promise<{ exact: boolean } | null>;
  /** 输入框节点 */
  input: HTMLInputElement;
};

const LIST_LIMIT = 8;
const DEBOUNCE_MS = 120;

/**
 * 把 <input role="combobox"> + <ul role="listbox"> 接成 combobox:
 *   - focus 第一次触发时才加载城市数据(列表里显示「载入中」)
 *   - 输入 120ms 防抖后搜索,结果最多 8 条;每条左边「城市 + 一级行政区, 国家」右边「UTC+8 · 116.4°E」
 *   - ↑/↓ 移动 aria-activedescendant,Enter 选中(阻止表单提交),Esc 收起,点击 / mousedown 选中
 *   - blur:输入正好等于某个城市的搜索键 → 当作选中(输完就 Tab 的路径);否则清空选中
 */
export function mountCityAutocomplete(
  input: HTMLInputElement,
  list: HTMLElement,
  opts: {
    lang: Lang;
    strings: AutocompleteStrings;
    countryNames: Record<string, string>;
    onChange: (place: Place | null) => void;
  },
): Autocomplete {
  const { lang, strings, countryNames, onChange } = opts;
  let index: CityIndex | null = null;
  let place: Place | null = null;
  let results: CityRecord[] = [];
  let active = -1;
  let debounce: number | undefined;

  const optionId = (i: number) => `${list.id}-opt-${i}`;

  function close(): void {
    list.hidden = true;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
    active = -1;
  }

  function showStatus(text: string, cls: "status" | "error"): void {
    list.innerHTML = "";
    const li = document.createElement("li");
    li.className = cls;
    li.setAttribute("role", "presentation");
    li.textContent = text;
    list.appendChild(li);
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
    input.removeAttribute("aria-activedescendant");
  }

  function reportLoadFailure(): void {
    showStatus(strings.placeLoadFail, "error");
  }

  function select(city: CityRecord): void {
    if (!index) return; // 只在列表已渲染(index 已就绪)时可达
    place = toPlace(index, city, lang, countryNames);
    input.value = place.label;
    input.removeAttribute("aria-invalid");
    close();
    onChange(place);
  }

  function render(): void {
    if (!index) return;
    list.innerHTML = "";
    if (results.length === 0) {
      showStatus(strings.placeNoResult, "status");
      return;
    }
    results.forEach((city, i) => {
      const labels = placeLabels(index as CityIndex, city, lang, countryNames);
      const li = document.createElement("li");
      li.id = optionId(i);
      li.setAttribute("role", "option");
      li.setAttribute("aria-selected", i === active ? "true" : "false");
      const left = document.createElement("span");
      left.className = "n";
      left.textContent = labels.name;
      const small = document.createElement("small");
      small.textContent = labels.region;
      left.appendChild(small);
      const right = document.createElement("span");
      right.className = "h";
      right.textContent = labels.hint;
      li.append(left, right);
      // mousedown 抢在 blur 之前:blur 会收起列表,click 就点不到了
      li.addEventListener("mousedown", (e) => {
        e.preventDefault();
        select(city);
      });
      list.appendChild(li);
    });
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
    if (active >= 0) input.setAttribute("aria-activedescendant", optionId(active));
    else input.removeAttribute("aria-activedescendant");
  }

  function runSearch(): void {
    if (!index) return;
    if (input.value.trim() === "") {
      results = [];
      close();
      return;
    }
    results = searchCities(index, input.value, LIST_LIMIT);
    active = results.length ? 0 : -1;
    render();
  }

  /** 第一次点开城市框:先显示「载入中」,拉到数据后按当前输入搜一次。 */
  function ensureLoaded(): void {
    if (index) return;
    showStatus(strings.placeLoading, "status");
    loadCityIndex().then((loaded) => {
      index = loaded;
      if (document.activeElement === input) runSearch();
      else close();
    }, reportLoadFailure);
  }

  input.addEventListener("focus", ensureLoaded);
  input.addEventListener("input", () => {
    place = null;
    onChange(null);
    window.clearTimeout(debounce);
    debounce = window.setTimeout(() => {
      if (!index) {
        ensureLoaded();
        return;
      }
      runSearch();
    }, DEBOUNCE_MS);
  });
  input.addEventListener("keydown", (e) => {
    if (list.hidden || results.length === 0) {
      if (e.key === "Escape") close();
      return;
    }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      active = (active + (e.key === "ArrowDown" ? 1 : -1) + results.length) % results.length;
      render();
    } else if (e.key === "Enter") {
      e.preventDefault(); // 否则提交表单
      select(results[active]);
    } else if (e.key === "Escape") {
      close();
    }
  });
  input.addEventListener("blur", () => {
    // mousedown 已先选中;这里收列表,并把「输完就离开」的精确命中当作选中
    window.setTimeout(() => {
      close();
      if (place && input.value === place.label) return;
      const text = input.value.trim();
      if (text === "" || !index) {
        if (place) {
          place = null;
          onChange(null);
        }
        return;
      }
      const hit = resolvePlaceText(index, text);
      if (hit && hit.exact) {
        place = toPlace(index, hit.city, lang, countryNames);
        input.value = place.label;
        onChange(place);
      } else if (place) {
        place = null;
        onChange(null);
      }
    }, 0);
  });

  return {
    input,
    getPlace: () => place,
    setPlace(p) {
      place = p;
      if (p) input.value = p.label;
      onChange(p);
    },
    resolveText(text) {
      return loadCityIndex().then((loaded) => {
        index = loaded;
        const hit = resolvePlaceText(loaded, text);
        if (!hit) return null;
        place = toPlace(loaded, hit.city, lang, countryNames);
        input.value = place.label;
        onChange(place);
        return { exact: hit.exact };
      }, (e: unknown) => {
        reportLoadFailure();
        throw e;
      });
    },
  };
}

// ---------- 公开排盘端点 ----------

export type ChartFailure =
  | { ok: false; kind: "rateLimited"; retryAfter: number }
  | { ok: false; kind: "serverError"; status: number }
  | { ok: false; kind: "networkError" }
  | { ok: false; kind: "timeout" }
  | { ok: false; kind: "badRequest"; message: string }
  | { ok: false; kind: "badResponse" };

export type ChartResult = { ok: true; res: unknown } | ChartFailure;

const FETCH_TIMEOUT_MS = 25_000;

/**
 * POST {apiBaseUrl}/api/public/chart。只发 JSON 请求体,不带 Authorization;任何失败都映射成
 * 显式的 failure(kind 交给 renderError 出文案),不抛到调用方之外。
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
    return { ok: false, kind: e instanceof DOMException && e.name === "AbortError" ? "timeout" : "networkError" };
  } finally {
    window.clearTimeout(timer);
  }
  if (res.status === 429) {
    const h = Number(res.headers.get("Retry-After"));
    return { ok: false, kind: "rateLimited", retryAfter: Number.isFinite(h) && h > 0 ? h : 30 };
  }
  if (res.status === 422) {
    let message = "";
    try {
      const data = (await res.json()) as { error?: { message?: string } };
      message = typeof data.error?.message === "string" ? data.error.message : "";
    } catch {
      message = ""; // 响应体不是 JSON:下面用状态码兜底文案(错误本身已经由 422 表达)
    }
    return { ok: false, kind: "badRequest", message: message || "HTTP 422" };
  }
  if (!res.ok) return { ok: false, kind: "serverError", status: res.status };
  try {
    return { ok: true, res: await res.json() };
  } catch {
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

// 城市自动补全的浏览器侧(TASK-45.3 / 45.4),排盘器页与日主查询页共用;公开排盘端点的 fetch 在
// scripts/public-chart.ts,两页共用的表单 / 错误态小件在 scripts/calc-form.ts。
//
// 红线:浏览器端零历法计算、出生数据不写 localStorage / cookie(只在这两个页面的表单内存与网址参数里)。
//
// 城市数据 site/src/data/cities.json(人口 ≥ 15 万 ∪ 全部首都,约 550 KB 原始 / 200 KB gzip)
// 首屏不加载:第一次点开城市框(focus)或从带参网址解析城市时才 fetch,进程内缓存一份;
// 加载失败允许重试(清掉缓存的 promise,不让一次断网把这一页永久钉死在「载入失败」)。
import citiesUrl from "../data/cities.json?url";
import {
  countryOf, createCityIndex, placeLabels, resolvePlaceText, searchCities,
} from "../lib/city-search.mjs";
import type { Lang } from "./public-chart";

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
  /** 一级行政区英文名(城市国家 / GeoNames .00 伪码为 null):带去排盘器的网址参数靠它分开同名同国的城市 */
  admin1En: string | null;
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
    countryEn: countryOf(index, city).en, // 缺表项显式报错(两种语言同一条路;繁中路径不经 countryDisplayName 的 en 分支)
    admin1En: city.admin1,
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
  /** 打开列表(没加载过就先加载):默认按输入框当前内容搜;传 query 时按它搜——带参网址解析不出唯一城市
   *  (如 "Springfield, Missouri, United States")时原文留在输入框、列表按其中的城市名搜出来供用户挑
   *  (整串原文归一化后对不上任何搜索键,按它搜只会得到「找不到城市」) */
  open: (query?: string) => void;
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

  function runSearch(rawQuery: string = input.value): void {
    if (!index) return;
    if (rawQuery.trim() === "") {
      results = [];
      close();
      return;
    }
    results = searchCities(index, rawQuery, LIST_LIMIT);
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
    // 输入一变,上一轮的结果立刻作废(results 清空 → 防抖的 120ms 里回车选不中上一轮查询的第一项、
    // 不会覆盖刚输入的文本),但列表不收起——每个键都收起重开会闪;防抖后按新输入重画。旧列表项此时
    // 仍可用鼠标点(点的是看得见的那一项,不算误选)
    results = [];
    active = -1;
    input.removeAttribute("aria-activedescendant");
    list.querySelectorAll('[role="option"]').forEach((li) => li.setAttribute("aria-selected", "false")); // 旧选项不再有选中态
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
    // 输入法组合期(打中文城市名)的按键不是给列表的:Safari 上确认候选的那次 Enter 是 key "Enter" 且
    // isComposing=true,当成「选中第一项」会吞掉候选提交还选了个没点过的城市;Chrome / Firefox 组合期
    // key 是 "Process" 本就不进分支。keyCode 229 兜旧 Safari(不设 isComposing 的那几版)
    if (e.isComposing || e.keyCode === 229) return;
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
      // 与 resolveText 同一口径:国家提示认页面数据岛的繁体国家名(手打「London, 英國」再 Tab 也能选中)
      const hit = resolvePlaceText(index, text, countryNames);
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
      // 发起时输入框是否为空:带参网址进页时城市数据还在路上,用户若已开始打字,数据到了就不该
      // 把人家刚输入的换成解析出的回显(非空且已不是原文 → 不覆盖,按「没解析出」处理)
      const startedEmpty = input.value === "";
      return loadCityIndex().then((loaded) => {
        index = loaded;
        if (!startedEmpty && input.value !== text) return null;
        const hit = resolvePlaceText(loaded, text, countryNames);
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
    open(query) {
      if (!index) {
        ensureLoaded();
        return;
      }
      const q = query ?? input.value;
      if (q.trim() !== "") runSearch(q);
    },
  };
}

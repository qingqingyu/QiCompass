// 渐进增强(全部可关):内容在静态 HTML 里,这里只做 header 滚动线 / 移动菜单 / 滚动揭示 / 落印 /
// 目录 scrollspy / 问答锚点展开与地址栏同步 / 术语释义卡 / 转化事件 / 移动端吸底条。
// `.js` 类由 BaseHead 里的 inline 一行尽早加上,保证 reveal 初始隐藏不会闪烁。
// 无 JS 时:菜单按钮不可用(移动端导航待后续 slice 增强)、内容全部可见。

import { FAQ_ANCHOR_PREFIX } from "../lib/faq-anchor.mjs";

(function () {
  "use strict";

  /* ---- header hairline on scroll + mobile menu ---- */
  const header = document.querySelector(".site-header");
  function onScroll(): void {
    if (header) header.classList.toggle("scrolled", window.scrollY > 8);
  }
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  const menuBtn = document.querySelector<HTMLButtonElement>(".menu-btn");
  const nav = document.querySelector(".nav");
  if (menuBtn && nav) {
    menuBtn.addEventListener("click", function () {
      const open = nav.classList.toggle("open");
      menuBtn.setAttribute("aria-expanded", String(open));
    });
  }

  /* ---- scroll reveal: ink-in once ---- */
  const reveals = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window) {
    const io = new IntersectionObserver(
      function (es) {
        es.forEach(function (e) {
          if (e.isIntersecting) {
            e.target.classList.add("in");
            io.unobserve(e.target);
          }
        });
      },
      { rootMargin: "0px 0px -8% 0px" }
    );
    reveals.forEach(function (el) {
      io.observe(el);
    });
  } else {
    reveals.forEach(function (el) {
      el.classList.add("in");
    });
  }

  /* ---- seals stamp when they enter view ---- */
  const seals = document.querySelectorAll<HTMLElement>(".seal[data-stamp]");
  if ("IntersectionObserver" in window) {
    const so = new IntersectionObserver(
      function (es) {
        es.forEach(function (e) {
          if (e.isIntersecting) {
            e.target.classList.add("is-stamping");
            so.unobserve(e.target);
          }
        });
      },
      { threshold: 0.6 }
    );
    seals.forEach(function (s) {
      so.observe(s);
    });
  }

  /* ---- article TOC: scrollspy + reading progress line (S03) ---- */
  const toc = document.querySelector(".toc");
  const article = document.querySelector<HTMLElement>("[data-article]");
  if (toc && article) {
    const links = Array.from(toc.querySelectorAll<HTMLAnchorElement>("a[href^='#']"));
    const targets = links
      .map(function (a) {
        return document.getElementById(a.hash.slice(1));
      })
      .filter(function (el): el is HTMLElement {
        return el !== null;
      });
    const fill = toc.querySelector<HTMLElement>("[data-progress]");
    function onTocScroll(): void {
      let current: HTMLElement | null = null;
      targets.forEach(function (t) {
        if (t.offsetTop <= window.scrollY + 140) current = t;
      });
      links.forEach(function (a) {
        if (current !== null && a.hash === "#" + current.id) {
          a.setAttribute("aria-current", "true");
        } else {
          a.removeAttribute("aria-current");
        }
      });
      if (fill) {
        const span = article.offsetHeight - window.innerHeight;
        const p = span > 0 ? (window.scrollY - article.offsetTop) / span : 0;
        fill.style.transform = "scaleY(" + Math.min(1, Math.max(0, p)) + ")";
      }
    }
    window.addEventListener("scroll", onTocScroll, { passive: true });
    onTocScroll();
  }

  /* ---- FAQ anchors (TASK-39): open the targeted <details>, keep the address bar in sync ----
     页面加载 / hashchange 时,地址里的锚点指向某个 <details>(或其内部元素)→ 展开并滚到
     可见位置。滚动自己来而不全靠浏览器原生行为:目标是内部元素时原生滚动发生在展开之前
     (当时没有盒子);页面刚载入、原生平滑滚动还在进行时又改锚点,Chromium 会略过这次
     滚动(2026-12-17 实测)。已在位时 scrollIntoView 不动页面(html 有 scroll-padding-top,
     不会被吸顶页头盖住);系统开「减少动态效果」时瞬时滚动。
     用户点开某条问答 → replaceState 把地址栏改成 #faq-{id}:页面不跳动、不新增历史记录,
     复制地址栏就能分享这条问答;收起时不改地址。
     无 JS 时浏览器照常滚到该问答(保持折叠),是可接受的退化。 */
  const instantScroll = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  function openFaqFromHash(): void {
    if (window.location.hash.length < 2) return;
    const target = document.getElementById(window.location.hash.slice(1));
    if (!target) return;
    const details = target instanceof HTMLDetailsElement
      ? target
      : target.closest<HTMLDetailsElement>("details");
    if (!details) return;
    details.open = true; // 已展开时再赋 true 不触发 toggle
    details.scrollIntoView({ block: "start", behavior: instantScroll ? "auto" : "smooth" });
  }
  window.addEventListener("hashchange", openFaqFromHash);
  openFaqFromHash();
  // 前缀取 faq-anchor.mjs 的常量(锚点 id 的唯一实现),渲染处改前缀时这里跟着走,
  // 不会悄悄对不上而让地址栏同步静默失效
  document.querySelectorAll<HTMLDetailsElement>(`details[id^='${FAQ_ANCHOR_PREFIX}']`).forEach((d) => {
    // toggle 不冒泡,逐个挂;只认带 faq- 锚点的问答(组件演示页的 <details> 不算)。
    // 解析器给 <details open>(首页默认展开的第一条)置属性时同样会排一个 toggle:通常在
    // 本脚本执行前就已派发,但先后由任务队列决定、规范不保证——落在之后的话,首页无锚点
    // 打开也会被「同步」出 #faq-…。所以只认相对初始状态的真变化。
    let wasOpen = d.open;
    d.addEventListener("toggle", function () {
      const isOpen = d.open;
      const changed = isOpen !== wasOpen;
      wasOpen = isOpen;
      if (isOpen && changed) window.history.replaceState(null, "", "#" + d.id);
    });
  });

  /* ---- glossary term popovers, hover devices only (S03) ----
     无 JS 时 .term 仍是真实链接(有 href)或纯下划线词(无 href),正确退化。 */
  if (window.matchMedia("(hover: hover)").matches) {
    const pop = document.createElement("div");
    pop.className = "pop";
    pop.setAttribute("role", "tooltip");
    pop.id = "term-pop";
    const docLang = document.documentElement.lang || "en";
    const readLabel = docLang.toLowerCase().startsWith("zh") ? "閱讀完整條目" : "Read the full entry";
    let hideTimer: number | undefined;
    // 当前卡对应的术语(委托版用它跳过同一术语的重复 mouseover);声明在 showPop 之前,两个闭包共用
    let currentTerm: HTMLElement | null = null;
    function hidePop(): void {
      hideTimer = window.setTimeout(function () {
        pop.classList.remove("show");
        currentTerm = null;
      }, 180);
    }
    function showPop(term: HTMLElement): void {
      window.clearTimeout(hideTimer);
      const def = term.getAttribute("data-def");
      if (!def) {
        pop.classList.remove("show"); // 防御:无释义时收回上一张已显示的卡
        currentTerm = null;
        return;
      }
      currentTerm = term;
      pop.innerHTML = "";
      const h = document.createElement("p"); // .pt(非标题:避免文章大纲层级跳跃)
      h.className = "pt";
      const zh = term.getAttribute("data-zh");
      if (zh) {
        const z = document.createElement("span");
        z.className = "zh";
        z.textContent = zh;
        h.appendChild(z);
      }
      // 卡头只显示一次:data-title 缺省(zh-hant 卡,字头即标题)或与 data-zh
      // 相同(手写属性重复)时不渲染标题 span,避免「日主 日主」两遍(TASK-26)
      const title = term.getAttribute("data-title");
      if (title && title !== zh) {
        const t = document.createElement("span");
        t.textContent = title;
        h.appendChild(t);
      }
      pop.appendChild(h);
      const d = document.createElement("p");
      d.textContent = def;
      pop.appendChild(d);
      const href = term.getAttribute("href");
      if (href) {
        const a = document.createElement("a");
        a.className = "link-arrow"; // 箭头由 ::after 提供(hover 位移),勿手写 →
        a.href = href;
        a.textContent = readLabel;
        pop.appendChild(a);
      }
      const r = term.getBoundingClientRect();
      pop.style.left = Math.max(8, Math.min(r.left, window.innerWidth - 296)) + "px";
      pop.style.top = window.scrollY + r.bottom + 10 + "px";
      // 读屏聚焦/悬停术语时播报释义卡(卡隐藏时 visibility:hidden 不在无障碍树,无噪音)
      term.setAttribute("aria-describedby", "term-pop");
      pop.classList.add("show");
    }
    // 事件委托(TASK-45.3:排盘器结果区的 .term 由脚本在运行时插入,逐个绑会漏):mouseover / mouseout /
    // focusin / focusout 都冒泡。术语内部子节点之间移动不算离开(relatedTarget 仍在术语内);
    // 同一术语重复的 mouseover 不重绘卡。键盘:焦点落进术语显示、离开隐藏(规格 §10,与设计稿一致)
    function termOf(target: EventTarget | null): HTMLElement | null {
      const el = target instanceof Element ? target.closest<HTMLElement>(".term[data-def]") : null;
      return el && document.documentElement.contains(el) ? el : null;
    }
    function showFor(target: EventTarget | null): void {
      const term = termOf(target);
      if (!term) return;
      if (term === currentTerm) {
        window.clearTimeout(hideTimer); // 隐藏计时器在走时又回到同一术语:只取消隐藏,不重绘
        return;
      }
      showPop(term);
    }
    document.addEventListener("mouseover", function (e) {
      showFor(e.target);
    });
    document.addEventListener("mouseout", function (e) {
      const term = termOf(e.target);
      if (term && !(e.relatedTarget instanceof Node && term.contains(e.relatedTarget))) hidePop();
    });
    document.addEventListener("focusin", function (e) {
      showFor(e.target);
    });
    document.addEventListener("focusout", function (e) {
      if (termOf(e.target)) hidePop();
    });
    pop.addEventListener("mouseenter", function () {
      window.clearTimeout(hideTimer);
    });
    pop.addEventListener("mouseleave", hidePop);
    // 键盘对称:focus 进卡内链接同样保卡,focus 离卡才收
    pop.addEventListener("focusin", function () {
      window.clearTimeout(hideTimer);
    });
    pop.addEventListener("focusout", hidePop);
    document.body.appendChild(pop);
  }

  /* ---- TelemetryDeck 轻量事件(S06)----
     SDK 由 BaseHead 按 config.mjs telemetry.appId 条件加载;页面浏览信号 SDK
     自动上报,这里只补两类转化事件:CTA 点击(带槽位)与邮箱提交(带 source)。
     appId 为空 / SDK 未加载 / 被拦截器拦下时 tdSignal 静默不发——统计是增强,
     不是页面功能,关掉不该有任何感知。全局名以 TelemetryDeck 官方 websdk 为准,
     注册 appId 后真机核验一次 signal 是否真的到达(HITL,见 slice doc)。 */
  function tdSignal(name: string, data?: Record<string, string>): void {
    type TdGlobal = { signal?: (name: string, data?: Record<string, string>) => void };
    const td = (window as unknown as { TelemetryDeck?: TdGlobal; td?: TdGlobal });
    const signal = td.TelemetryDeck?.signal ?? td.td?.signal;
    if (typeof signal === "function") signal(name, data ?? {});
  }

  function ctaSlot(el: Element | null): string {
    if (!el) return "other";
    if (el.closest(".cta-inline")) return "inline";
    if (el.closest(".cta-panel")) return "panel";
    if (el.closest(".sticky-cta")) return "sticky";
    return "other"; // 首页 hero 2026-12-21 起是排盘速填表单(按钮不是 <a.btn>),没有 "hero" 槽位了
  }

  document.addEventListener("click", function (e) {
    const target = e.target as Element | null;
    const cta = target?.closest("a.btn, .sticky-cta .go, a.appstore");
    if (!cta) return;
    const href = cta.getAttribute("href") ?? "";
    tdSignal("ctaClick", {
      slot: ctaSlot(cta),
      // 目标页路径(href 去 query;ct 归因参数是 live 态二期排盘器落点的事,见 S06 遗留)
      to: href.split("?")[0],
    });
  });

  document.addEventListener("submit", function (e) {
    const form = e.target as Element | null;
    if (!form?.matches("form.notify")) return;
    const source = form.querySelector<HTMLInputElement>('input[name="source"]')?.value ?? "";
    tdSignal("notifySubmit", { source });
  });

  /* ---- mobile sticky CTA (S03 规格四条) ----
     sessionStorage 是全局规则里唯一认可的 try/catch 例外:隐私模式会抛,
     关不掉吸底条不是错误路径,吞掉并按「未关闭」处理。 */
  const sticky = document.querySelector(".sticky-cta");
  const trigger = document.querySelector("[data-sticky-trigger]");
  const footer = document.querySelector(".site-footer");
  if (sticky && trigger) {
    let dismissed = false;
    try {
      dismissed = window.sessionStorage.getItem("qc-sticky-off") === "1";
    } catch {
      dismissed = false;
    }
    const x = sticky.querySelector<HTMLButtonElement>(".x");
    x?.addEventListener("click", function () {
      dismissed = true;
      sticky.classList.remove("show");
      try {
        window.sessionStorage.setItem("qc-sticky-off", "1");
      } catch {
        /* 同上:隐私模式写不进,本次会话内已关闭即可 */
      }
    });
    function onStickyScroll(): void {
      if (dismissed) return;
      const past = trigger.getBoundingClientRect().bottom < 0;
      const footerNear = footer
        ? footer.getBoundingClientRect().top < window.innerHeight
        : false;
      sticky.classList.toggle("show", past && !footerNear);
    }
    window.addEventListener("scroll", onStickyScroll, { passive: true });
    onStickyScroll();
  }
})();

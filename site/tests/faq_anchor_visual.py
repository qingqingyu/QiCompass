#!/usr/bin/env python3
"""FAQ 锚点走查(TASK-39.3,Playwright;手动验收,不进 tools/check.py——依赖环境预装的
playwright 包与 ms-playwright 缓存,同 visual_check.py)。

对构建产物起本地静态服务,用 Chromium(deviceScaleFactor 1)逐条断言 enhance.ts 的
「打开锚点即展开 / 点开同步地址栏」,任一不过 exit 1:
  1 打开 /en/ten-gods/seven-killings#faq-{id} → 该条展开且贴顶在视口内,其余条折叠
  2 同一页载入后立刻改锚点(hashchange)→ 新的那条展开并贴顶
  3 点开一条问答 → 地址栏锚点变成该条;收起 → 地址不变;历史记录长度不变
  4 繁中双胞胎页用同一锚点同样有效
  5 内容页带 #in-short 打开 → 答案框贴顶(非 <details> 的锚点照常走浏览器原生滚动)
  6 关 JS 带锚点打开 → 问答保持折叠但滚到位置(可接受的退化)
  7 首页(第一条 <details open> 写死在 HTML 里):无锚点打开、刷新后地址栏都不出现 #faq-…;
    补发一条「与初始状态相同」的 toggle(解析器给 <details open> 排的那种,派发先后不保证)
    也不改地址;用户点开另一条 → 地址栏同步;收起 → 不变
  8 「减少动态效果」:scrollIntoView 拿到的是瞬时(auto)滚动;未开时是 smooth(记下实际
    传入的 behavior,不靠滚动时长猜);两种设置下都贴顶
  9 锚点指向 <details> 内部元素(答案区里临时放一个 id)→ 同样展开并滚到该条

用法(仓库根;先 cd site && npm run build):
    python3 site/tests/faq_anchor_visual.py [--dist site/dist] [--port 8933] [--executable <chromium>]
"""
from __future__ import annotations

import argparse
import http.server
import mimetypes
import re
import socketserver
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parent.parent.parent

PAGE = "/en/ten-gods/seven-killings"
PAGE_HANT = "/zh-hant/ten-gods/seven-killings"
HOME = "/en"

VIEWPORT = {"width": 1440, "height": 900}
# ink-in 入场动画(最长 delay .75s + 1.4s)走完再量位置,避免动画期间的位移误判
ANIMATION_SETTLE_MS = 2400

STATE = """
(id) => {
  const el = document.getElementById(id);
  if (!el) return null;
  const r = el.getBoundingClientRect();
  return {
    open: el.open,
    // 「在视口内」:顶边在页头之下、底边不超过视口底太多;「贴顶」:顶边落在页头
    // 占位(scroll-padding-top 88px)附近——滚动到可见位置的口径,不只「看得见」
    inView: r.top >= 0 && r.top < window.innerHeight && r.bottom <= window.innerHeight + 400,
    aligned: r.top >= 80 && r.top <= 100,
    top: Math.round(r.top),
  };
}
"""

# 在页面脚本之前包一层 scrollIntoView,记下每次调用拿到的 behavior(判「瞬时 / 平滑」不靠时长猜)。
# 注意 add_init_script 把字符串当语句执行(不像 page.evaluate 会调用函数),所以要写成自执行
SCROLL_SPY = """
(() => {
  const orig = Element.prototype.scrollIntoView;
  window.__scrollBehaviors = [];
  Element.prototype.scrollIntoView = function (...args) {
    window.__scrollBehaviors.push(args[0] && args[0].behavior);
    return orig.apply(this, args);
  };
})();
"""


class _RouteHandler(http.server.BaseHTTPRequestHandler):
    """format:'file' 产物路由:无扩展名路径映射到同名 .html(对齐 Cloudflare Pages)。"""

    dist: Path | None = None

    def do_GET(self) -> None:  # noqa: N802 — http.server 的 API 命名
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        rel = path.lstrip("/")
        if "." not in rel.rsplit("/", 1)[-1]:
            rel += ".html"
        fs = self.dist / rel if self.dist else None
        if fs is None or not fs.resolve().is_relative_to(self.dist) or not fs.is_file():
            self.send_error(404)
            return
        body = fs.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(str(fs))[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:  # 静默访问日志
        pass


def serve(dist: Path, port: int) -> socketserver.TCPServer:
    _RouteHandler.dist = dist
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", port), _RouteHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def find_executable(explicit: str | None) -> str:
    if explicit:
        return explicit
    cache = Path.home() / "Library" / "Caches" / "ms-playwright"
    candidates = sorted(cache.glob("chromium-*/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"))
    if candidates:
        return str(candidates[-1])
    chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    if chrome.exists():
        return str(chrome)
    raise SystemExit("FAIL: 找不到可用的 Chromium(用 --executable 指定)")


def faq_ids_of(dist: Path, page_path: str) -> list[str]:
    """页面产物的问答锚点 id 列表(按出现顺序;读产物而不是写死,页面改 id 后测试自动跟随)。
    id 不一定是第一个属性(首页第一条是 <details open id=…>),按属性名取。"""
    html = (dist / (page_path.lstrip("/") + ".html")).read_text(encoding="utf-8")
    return re.findall(r'<details\b[^>]*\bid="(faq-[^"]+)"', html)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dist", default=str(REPO / "site" / "dist"))
    parser.add_argument("--port", type=int, default=8933)
    parser.add_argument("--executable", default=None)
    args = parser.parse_args()

    dist = Path(args.dist).resolve()
    ids = faq_ids_of(dist, PAGE)
    ids_hant = faq_ids_of(dist, PAGE_HANT)
    if len(ids) < 3 or ids != ids_hant:
        raise SystemExit(f"FAIL: {PAGE} 的问答锚点不足 3 条或与繁中双胞胎页不一致:{ids} vs {ids_hant}")
    first, second = ids[0], ids[1]
    base = f"http://127.0.0.1:{args.port}"
    httpd = serve(dist, args.port)
    problems: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(("PASS: " if ok else "FAIL: ") + name + (f" — {detail}" if detail else ""))
        if not ok:
            problems.append(name)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=find_executable(args.executable))

            def new_page(**ctx_kwargs):
                ctx = browser.new_context(viewport=VIEWPORT, device_scale_factor=1, **ctx_kwargs)
                page = ctx.new_page()
                return ctx, page

            # 1 直接带锚点打开 → 该条展开且在视口内,其余条折叠
            ctx, page = new_page()
            page.goto(f"{base}{PAGE}#{first}", wait_until="networkidle")
            page.wait_for_timeout(ANIMATION_SETTLE_MS)
            states = page.evaluate("(ids) => ids.map((id) => document.getElementById(id).open)", ids)
            st = page.evaluate(STATE, first)
            check("1 带 #faq-… 打开 → 该条展开且贴顶在视口内,其余折叠",
                  states == [True] + [False] * (len(ids) - 1) and st is not None and st["inView"] and st["aligned"],
                  f"open={states} top={st and st['top']}")
            ctx.close()

            # 2 同一页改锚点 → 新的那条展开(旧的那条保持展开,不替用户收起)
            ctx, page = new_page()
            page.goto(f"{base}{PAGE}#{first}", wait_until="networkidle")
            page.evaluate("(id) => { location.hash = id; }", second)
            page.wait_for_timeout(1200)  # hashchange 事件 + 平滑滚动
            opened = page.evaluate("(ids) => ids.filter((id) => document.getElementById(id).open)", ids)
            st = page.evaluate(STATE, second)
            # 载入后立刻改锚点(networkidle 后不等):原生平滑滚动进行中再改锚点,Chromium 会
            # 略过那次滚动(2026-12-17 实测),所以滚动由 enhance.ts 自己做
            check("2 同页改锚点 → 新的那条展开并贴顶", opened == [first, second] and st["inView"] and st["aligned"],
                  f"open={opened} top={st and st['top']}")
            ctx.close()

            # 3 点开一条 → 地址栏变成该条;收起 → 地址不变;历史记录不增长
            ctx, page = new_page()
            page.goto(f"{base}{PAGE}", wait_until="networkidle")
            page.evaluate("(id) => { location.hash = id; }", first)
            page.wait_for_timeout(1200)
            history_len = page.evaluate("() => history.length")
            target = ids[2]
            page.click(f"#{target} > summary")
            page.wait_for_timeout(400)
            hash_now = page.evaluate("() => location.hash")
            check("3a 点开一条问答 → 地址栏锚点变成该条", hash_now == f"#{target}", f"hash={hash_now!r}")
            page.click(f"#{target} > summary")  # 收起
            page.wait_for_timeout(400)
            hash_after = page.evaluate("() => location.hash")
            history_after = page.evaluate("() => history.length")
            check("3b 收起 → 地址不变,历史记录不增长",
                  hash_after == f"#{target}" and history_after == history_len,
                  f"hash={hash_after!r} history {history_len}→{history_after}")
            ctx.close()

            # 4 繁中双胞胎页同一锚点
            ctx, page = new_page()
            page.goto(f"{base}{PAGE_HANT}#{first}", wait_until="networkidle")
            page.wait_for_timeout(ANIMATION_SETTLE_MS)
            opened = page.evaluate("(ids) => ids.filter((id) => document.getElementById(id).open)", ids_hant)
            st = page.evaluate(STATE, first)
            check("4 繁中双胞胎页同一锚点 → 展开且贴顶", opened == [first] and st["inView"] and st["aligned"],
                  f"open={opened} top={st and st['top']}")
            ctx.close()

            # 5 非 <details> 的锚点不受影响:内容页 #in-short 打开 → 答案框贴顶
            ctx, page = new_page()
            page.goto(f"{base}{PAGE}#in-short", wait_until="networkidle")
            page.wait_for_timeout(ANIMATION_SETTLE_MS)
            st = page.evaluate(STATE, "in-short")
            check("5 #in-short 打开 → 答案框贴顶(非 details 锚点照常)", st is not None and st["inView"] and st["aligned"],
                  f"top={st and st['top']}")
            ctx.close()

            # 6 关 JS:带锚点打开 → 折叠但滚到位置(可接受的退化)
            ctx, page = new_page(java_script_enabled=False)
            page.goto(f"{base}{PAGE}#{first}", wait_until="load")
            page.wait_for_timeout(ANIMATION_SETTLE_MS)
            st = page.evaluate(STATE, first)
            check("6 无 JS → 问答保持折叠但滚到位置", st is not None and st["open"] is False and st["inView"] and st["aligned"],
                  f"open={st and st['open']} top={st and st['top']}")
            ctx.close()

            # 7 首页:第一条 <details open> 写死在 HTML 里。解析器置 open 时会排一个 toggle,
            #   通常先于 enhance.ts 派发,但先后由任务队列决定——落在之后的话,无锚点打开也会被
            #   「同步」出 #faq-…。冷载入 / 刷新各量一次地址栏,再用同状态的 toggle 确定性地
            #   模拟「派发在 enhance.ts 之后」那个窗口;用户真点开另一条仍要同步。
            home_ids = faq_ids_of(dist, HOME)
            if len(home_ids) < 3:
                raise SystemExit(f"FAIL: {HOME} 的问答锚点不足 3 条:{home_ids}")
            ctx, page = new_page()
            page.goto(f"{base}{HOME}", wait_until="networkidle")
            page.wait_for_timeout(ANIMATION_SETTLE_MS)
            hash_cold = page.evaluate("() => location.hash")
            page.reload(wait_until="networkidle")
            page.wait_for_timeout(ANIMATION_SETTLE_MS)
            hash_reload = page.evaluate("() => location.hash")
            check("7a 首页无锚点打开 / 刷新 → 地址栏不出现 #faq-…",
                  hash_cold == "" and hash_reload == "", f"cold={hash_cold!r} reload={hash_reload!r}")
            open_first = page.evaluate(
                "() => { const d = document.querySelector(\"details[id^='faq-'][open]\");"
                " if (!d) return null; d.dispatchEvent(new Event('toggle')); return d.id; }")
            hash_late = page.evaluate("() => location.hash")
            check("7b 首页补发一条与初始状态相同的 toggle → 地址不变",
                  open_first == home_ids[0] and hash_late == "", f"toggled={open_first!r} hash={hash_late!r}")
            home_second = home_ids[1]
            page.click(f"#{home_second} > summary")
            page.wait_for_timeout(400)
            hash_open = page.evaluate("() => location.hash")
            page.click(f"#{home_second} > summary")  # 收起
            page.wait_for_timeout(400)
            hash_close = page.evaluate("() => location.hash")
            check("7c 首页点开另一条 → 地址栏同步;收起 → 不变",
                  hash_open == f"#{home_second}" and hash_close == f"#{home_second}",
                  f"open={hash_open!r} close={hash_close!r}")
            ctx.close()

            # 8 「减少动态效果」→ 瞬时滚动;未开 → smooth。behavior 取自 scrollIntoView 的实参
            for label, ctx_kwargs, want in (("a", {"reduced_motion": "reduce"}, "auto"), ("b", {}, "smooth")):
                ctx, page = new_page(**ctx_kwargs)
                page.add_init_script(SCROLL_SPY)
                page.goto(f"{base}{PAGE}#{second}", wait_until="networkidle")
                page.wait_for_timeout(ANIMATION_SETTLE_MS)
                behaviors = page.evaluate("() => window.__scrollBehaviors")
                st = page.evaluate(STATE, second)
                check(f"8{label} 「减少动态效果」{'开' if want == 'auto' else '未开'} → behavior={want},且贴顶",
                      behaviors == [want] and st["inView"] and st["aligned"],
                      f"behavior={behaviors} top={st and st['top']}")
                ctx.close()

            # 9 锚点指向 <details> 内部元素:答案区里临时放一个 id(正式产物里答案区没有 id),
            #   hashchange 后同样展开并滚到所在的那条
            ctx, page = new_page()
            page.goto(f"{base}{PAGE}", wait_until="networkidle")
            page.evaluate("(id) => { document.querySelector(`#${id} .ans`).id = 'probe-inner'; }", first)
            page.evaluate("() => { location.hash = 'probe-inner'; }")
            page.wait_for_timeout(1200)
            opened = page.evaluate("(ids) => ids.filter((id) => document.getElementById(id).open)", ids)
            st = page.evaluate(STATE, first)
            check("9 锚点指向问答内部元素 → 该条展开并贴顶", opened == [first] and st["inView"] and st["aligned"],
                  f"open={opened} top={st and st['top']}")
            ctx.close()

            browser.close()
    finally:
        httpd.shutdown()

    if problems:
        print(f"\nfaq_anchor_visual: {len(problems)} 项失败", file=sys.stderr)
        return 1
    print("\nfaq_anchor_visual: 全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())

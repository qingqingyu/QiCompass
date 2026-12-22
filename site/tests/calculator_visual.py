#!/usr/bin/env python3
"""排盘器 / 日主查询走查(TASK-45.3 / 45.4;Playwright,手动验收,不进 tools/check.py——依赖环境预装的
playwright 包与 ms-playwright 缓存或系统 Chrome,同 faq_anchor_visual.py)。

对构建产物起本地静态服务,用 Chromium(deviceScaleFactor 1)把两种语言的排盘器页与日主查询页
各走一遍,任一断言不过 exit 1:
  1 空态:首屏不加载城市数据(没有 cities.*.json 请求);结果区只有空态文案;排盘器脚本只挂在
    排盘器页与日主查询页(dist 里引用该 chunk 的 HTML 只有这四页)
  2 排盘(1992-04-18 09:30 北京 男):四柱 壬申 甲辰 甲子 己巳、首步大运乙巳、日主 chip 链到日主页;
    地址栏换成带参网址且注入 noindex,follow;The reading 锁框出现;四柱按列晕墨(.cast)
  3 时辰未知 + 半夜答「否」:时间那一块**真的**藏起来(量 computed display,不是只看 hidden 属性——
    .field { display: grid } 会压过浏览器默认的 [hidden],2026-12-22 review 实测)、半夜问题出现;
    时柱整列虚线圆位 + 「时辰未知」;无字段错误
  4 从格(1961-11-07 10:00 北京 女):旺衰显示 Special pattern / 從格,喜忌留空
  5 429:先连打接口把公开桶打满,再提交 → 原地 rateLimited 错误态 + 倒计时的重试按钮,不显示假数据
  6 500:拦截接口回 500 → serverError;解除拦截点重试 → 成功
  7 断网:context.set_offline → networkError;恢复 → 重试成功
  8 坏响应:接口回非 JSON → badResponse
  9 无 JS:新上下文关 JS → <noscript> 说明可见;提交原生表单后地址带参、仍无结果、无假数据
 10 带参网址直达(首页原生表单的落点):回填并自动排盘;城市名含逗号的回显(Mianzhu, Deyang, Sichuan)
    从末尾拆回原城市;解析不出唯一城市时列表按城市名搜出候选(不是按整串原文搜到「找不到」)
 11 城市列表首次 focus 才拉 cities.json;Network 面板口径——除排盘端点与同站静态文件外没有别的请求
 12 术语释义卡:结果区里运行时插入的 .term 悬停能弹卡(enhance.ts 事件委托)
 13 减少动态效果:四柱不播晕墨,直接可见
 14 日主查询页:出生日期 + 出生地 + 半夜答「否」→ 日主甲、链到日主页 + 该页 In short 那句;
    23:00–24:00 的说明一行在页面上
 15 首页速填表单 → 排盘器回填(45.5;两语)
 16 日主页右栏小工具(rail 变体):有 JS 时查出日主且**不改所在页网址**;无 JS 时提交按钮 disabled + 说明
    繁中双胞胎页同样排一次(2 / 3 / 4 / 14 / 15 / 16 的 zh-hant 版)
 17 繁中结果区的字体面(TASK-48 拆片):排完盘 / 查完日主(含释义卡悬停)后,实际由 "QiSongti Web TC"
    渲染的字全在 coverage.json 第 0 片里,且全程没有取尾片——静态分析看不见运行时 DOM,
    渲染面小岛(lib/calculator-data.mjs buildSurfaceIsland)漏一句只能在这里发现
 18 城市框边角:输入法组合期的 Enter(模拟 Safari:isComposing=true)不选中任何城市;繁中页手打
    「London, 英國」后离开城市框,国家提示(繁体国名)认出来并精确选中

用法(仓库根;先起本地后端并按本地端点构建——部署前须重跑默认构建):
    cd backend && JWT_SECRET_KEY=dev-local-only \\
      PUBLIC_CORS_ALLOWED_ORIGINS=https://knowfate.app,http://localhost:4321,http://127.0.0.1:8936 \\
      python3 ../tools/backend_python.py -- -m uvicorn app.main:app --port 8000 &
    cd site && PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run build
    python3 site/tests/calculator_visual.py [--dist site/dist] [--port 8936] [--executable <chromium>] [--screens <dir>]
端点基址从页面数据岛读(构建期 PUBLIC_API_BASE_URL 烘进产物);走查开始前先探活,不通就报怎么起。
"""
from __future__ import annotations

import argparse
import http.server
import json
import mimetypes
import re
import socketserver
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from faq_anchor_visual import find_executable, serve  # noqa: E402  同一套产物路由与浏览器定位
from tc_font_surface_browser import tc_rendered_chars  # noqa: E402  CDP 取实际由 TC 渲染的字(第 17 组)

PORT = 8936
VIEWPORT = {"width": 1280, "height": 900}
MOBILE = {"width": 390, "height": 844}
GOLDEN = {"year": "壬申", "month": "甲辰", "day": "甲子", "hour": "己巳", "luck_first": "乙巳"}
SPECIAL = {"date": "1961-11-07", "time": "10:00"}
PUBLIC_PATH = "/api/public/chart"
FONTS_DIR = REPO / "site" / "public" / "fonts"


def read_island(dist: Path, page_path: str) -> dict:
    html = (dist / (page_path.lstrip("/") + ".html")).read_text(encoding="utf-8")
    # 查表数据岛是 vendor 类型(application/json 会被 TASK-48 的分片工具当成渲染面整包放进第 0 片)
    m = re.search(r'<script type="application/vnd\.knowfate\.data\+json" data-calc-data>(.*?)</script>', html, re.S)
    if not m:
        raise SystemExit(f"FAIL: {page_path} 没有数据岛 data-calc-data(模板没渲染?)")
    return json.loads(m.group(1))


def probe_backend(base: str) -> None:
    try:
        urllib.request.urlopen(f"{base}/api/health", timeout=5).read()
    except (urllib.error.URLError, OSError) as e:
        raise SystemExit(
            f"FAIL: 本地后端不可达({base}/api/health:{e})。按本文件 docstring 起后端,并用 "
            "PUBLIC_API_BASE_URL=<同一基址> 重新 npm run build(走查产物不要部署)")


def fill_birth(page, *, date: str, time: str | None, city: str, gender: str,
               late: str | None = None, pick: int = 0) -> None:
    """填生辰帖(不提交)。time=None 表示时辰未知(late = no / yes / unsure 必答)。"""
    page.fill('input[name="d"]', date)
    if time is None:
        page.check('input[name="nt"]', force=True)
        page.wait_for_timeout(100)
        page.click(f'input[name="ln"][value="{late}"]', force=True)
    else:
        page.fill('input[name="t"]', time)
    page.click('input[name="c"]')
    page.wait_for_timeout(400)
    page.type('input[name="c"]', city, delay=25)
    page.wait_for_selector('[data-city-list] li[role="option"]', timeout=10000)
    for _ in range(pick):
        page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    page.wait_for_timeout(200)
    page.click(f'input[name="g"][value="{gender}"]', force=True)


def submit_and_wait(page) -> None:
    page.click('button[type="submit"]')
    page.wait_for_selector(".pillars, .calc-error", timeout=20000)
    page.wait_for_timeout(1500)  # 晕墨走完再截图 / 量终态


def fill_and_cast(page, lang: str, **kw) -> None:
    fill_birth(page, **kw)
    submit_and_wait(page)


def burst_until_429(ctx, api_base: str) -> int:
    """把公开限流桶打满(同 IP;走 Playwright 的请求上下文,不经页面),返回最后一次的状态码。"""
    last = None
    for _ in range(45):
        last = ctx.request.post(f"{api_base}{PUBLIC_PATH}", data=json.dumps(
            {"birth_datetime": "1992-04-18T09:30:00", "timezone": "Asia/Shanghai", "gender": "male", "longitude": 116.4074}),
            headers={"Content-Type": "application/json"})
        if last.status == 429:
            break
    return last.status if last else 0


def wait_for_bucket(ctx, api_base: str, max_s: float = 25.0) -> bool:
    """限流桶按 30 次 / 分钟回填:探到一次 200 说明又开始放行——但那一探本身用掉了刚回填的名额,
    所以再等 2.5 秒让下一个名额回来,随后的真实排盘才不会又撞 429。"""
    deadline = time.monotonic() + max_s
    while time.monotonic() < deadline:
        r = ctx.request.post(f"{api_base}{PUBLIC_PATH}", data=json.dumps(
            {"birth_datetime": "1992-04-18T09:30:00", "timezone": "Asia/Shanghai", "gender": "male", "longitude": 116.4074}),
            headers={"Content-Type": "application/json"})
        if r.status == 200:
            time.sleep(2.6)
            return True
        time.sleep(1.0)
    return False


def pillar_ganzhi(page) -> list[str]:
    return page.evaluate(
        "() => [...document.querySelectorAll('.pillars .gz:not(.unset-cell) .gz-ch')].map((e) => e.textContent.trim())")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dist", default=str(REPO / "site" / "dist"))
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--executable", default=None)
    parser.add_argument("--screens", default=str(Path(tempfile.gettempdir()) / "knowfate-calculator-screens"))  # 系统临时目录;要留图就显式传 --screens
    args = parser.parse_args()
    dist = Path(args.dist).resolve()
    screens = Path(args.screens)
    screens.mkdir(parents=True, exist_ok=True)
    base = f"http://127.0.0.1:{args.port}"
    api_base = read_island(dist, "/en/bazi-calculator")["apiBaseUrl"]
    probe_backend(api_base)
    httpd = serve(dist, args.port)
    problems: list[str] = []
    # 繁体字体分片(TASK-48):第 0 片 = 繁中页唯一预载的片,运行时结果区由 TC 渲染的字必须都在里面
    coverage = json.loads((FONTS_DIR / "coverage.json").read_text(encoding="utf-8"))
    tc_slices = {f["slice"]: set(f["codepoints"]) for f in coverage["fonts"] if isinstance(f, dict) and "slice" in f}
    if 0 not in tc_slices:
        raise SystemExit(f"FAIL: {FONTS_DIR / 'coverage.json'} 没有繁体第 0 片(slice 0)")
    slice0 = tc_slices[0]
    all_tc = set().union(*tc_slices.values())
    tail_re = re.compile(r"/knowfate-tc-([1-9]\d*)\.woff2$")

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(("PASS: " if ok else "FAIL: ") + name + (f" — {detail}" if detail else ""))
        if not ok:
            problems.append(name)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=find_executable(args.executable))

            def new_page(viewport=VIEWPORT, **ctx_kwargs):
                ctx = browser.new_context(viewport=viewport, device_scale_factor=1, **ctx_kwargs)
                page = ctx.new_page()
                reqs: list[str] = []
                errors: list[str] = []
                page.on("request", lambda r: reqs.append(r.url))
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                page.reqs = reqs  # type: ignore[attr-defined]
                page.errors = errors  # type: ignore[attr-defined]
                return ctx, page

            def shot(page, name: str, selector: str | None = None, full: bool = False) -> None:
                path = screens / f"{name}.png"
                if selector:
                    page.locator(selector).first.screenshot(path=str(path))
                else:
                    page.screenshot(path=str(path), full_page=full)
                print(f"  截图 {path}")

            def no_foreign_requests(page, origin: str) -> list[str]:
                return sorted({u.split("?")[0] for u in page.reqs
                               if not u.startswith(origin) and not u.startswith(api_base)})

            def tc_surface_ok(ctx, page, label: str) -> None:
                """繁中页运行时结果区:实际由 TC 字体渲染的字全在第 0 片,且没有取任何尾片(第 17 组)。"""
                page.evaluate("() => document.fonts.ready")
                cdp = ctx.new_cdp_session(page)
                rendered = {ch for ch in tc_rendered_chars(page, cdp) if ord(ch) in all_tc}
                missing = sorted(ch for ch in rendered if ord(ch) not in slice0)
                tails = sorted({tail_re.search(u).group(1) for u in page.reqs if tail_re.search(u)})
                check(f"{label} 结果区实际由 TC 字体渲染的字全在第 0 片,全程无尾片请求",
                      not missing and not tails, f"missing={''.join(missing)} tails={tails}")

            # ---------- 1 空态 + 脚本只在两页加载 ----------
            def scripts_of(rel: str) -> set[str]:
                return set(re.findall(r'src="(/_astro/[^"]+\.js)"', (dist / rel).read_text(encoding="utf-8")))

            calc_scripts = scripts_of("en/bazi-calculator.html") - scripts_of("en.html")  # 排盘器页比首页多出的脚本
            calc_only = {s for s in calc_scripts if "CalculatorPage" in s}
            check("1a-0 排盘器页确实加载了页面脚本", bool(calc_only), f"{sorted(calc_scripts)}")
            has_finder = (dist / "en" / "day-master-calculator.html").exists()
            finder_scripts = scripts_of("en/day-master-calculator.html") - scripts_of("en.html") if has_finder else set()
            dm_scripts = scripts_of("en/day-master/jia-wood.html") - scripts_of("en/ten-gods/companion.html")
            union = calc_scripts | finder_scripts | dm_scripts
            referencing = sorted(str(f.relative_to(dist)) for f in dist.rglob("*.html")
                                 if union & set(re.findall(r'src="(/_astro/[^"]+\.js)"', f.read_text(encoding="utf-8"))))
            dm_pages = sorted(str(f.relative_to(dist)) for f in (dist / "en" / "day-master").glob("*.html")) + \
                       sorted(str(f.relative_to(dist)) for f in (dist / "zh-hant" / "day-master").glob("*.html"))
            expected = ["en/bazi-calculator.html", "zh-hant/bazi-calculator.html"] + dm_pages + (
                ["en/day-master-calculator.html", "zh-hant/day-master-calculator.html"] if has_finder else [])
            check("1a 排盘器 / 日主查询脚本只被排盘器页、日主查询页与日主页(右栏小工具)引用,首页 / 知识页不加载",
                  sorted(expected) == referencing, f"引用页 {referencing}")
            check("1a-1 完整排盘器脚本(CalculatorPage chunk)只挂在排盘器页",
                  not any(calc_only & set(re.findall(r'src="(/_astro/[^"]+\.js)"', (dist / rel).read_text(encoding="utf-8")))
                          for rel in referencing if rel not in ("en/bazi-calculator.html", "zh-hant/bazi-calculator.html")))
            ctx, page = new_page()
            page.goto(f"{base}/en/bazi-calculator", wait_until="networkidle")
            check("1b 首屏不加载城市数据", not any("cities" in u for u in page.reqs))
            check("1c 空态:无四柱、无错误、空态文案可见",
                  page.evaluate("() => document.querySelector('[data-calc-output]').innerHTML === '' "
                                "&& !document.querySelector('[data-calc-empty]').hidden "
                                "&& document.querySelector('noscript') !== null "
                                "&& !document.querySelector('.calc-error')"))
            check("1d 干净网址无 noindex", page.evaluate("() => !document.querySelector('meta[name=robots]')"))
            shot(page, "en-calculator-empty-top")
            shot(page, "en-calculator-empty-calc", selector=".calc")
            ctx.close()
            ctx, page = new_page()
            page.goto(f"{base}/zh-hant/bazi-calculator", wait_until="networkidle")
            shot(page, "zh-hant-calculator-empty-top")
            shot(page, "zh-hant-calculator-empty-calc", selector=".calc")
            ctx.close()

            # ---------- 2 排盘 1992-04-18 09:30 北京 男 ----------
            for lang, labels in (("en", {"weak": "Weak", "dm": "Day Master: Jia Wood", "hour_unknown": "Hour unknown"}),
                                 ("zh-hant", {"weak": "弱", "dm": "日主:甲木", "hour_unknown": "時辰未知"})):
                ctx, page = new_page()
                page.goto(f"{base}/{lang}/bazi-calculator", wait_until="networkidle")
                page.click('input[name="c"]')
                page.wait_for_timeout(600)
                check(f"2a[{lang}] 第一次点开城市框才拉 cities.json", any("cities" in u for u in page.reqs))
                page.reload(wait_until="networkidle")
                fill_and_cast(page, lang, date="1992-04-18", time="09:30", city="Beijing", gender="m")
                gz = pillar_ganzhi(page)  # 文档序:先整行天干,再整行地支
                check(f"2b[{lang}] 1992-04-18 09:30 北京 男 → 天干 壬甲甲己 / 地支 申辰子巳",
                      gz == ["壬", "甲", "甲", "己", "申", "辰", "子", "巳"], f"got {gz}")
                cell = lambda sel: page.evaluate(f"() => document.querySelector('{sel}')?.textContent.trim() || ''")  # noqa: E731
                check(f"2c[{lang}] 日柱整列高亮、日柱藏干「癸 正印」、首步大运乙巳 / 起运 7 岁",
                      page.evaluate("() => document.querySelector('.pillars [data-col=\"day\"]').classList.contains('dm')")
                      and page.evaluate("() => document.querySelector('.pillars [data-col=\"day\"].hide').textContent")
                      .count("癸") >= 1 and (("Direct Resource" in page.evaluate("() => document.querySelector('.pillars [data-col=\"day\"].hide').textContent")) if lang == "en" else ("正印" in page.evaluate("() => document.querySelector('.pillars [data-col=\"day\"].hide').textContent")))
                      and page.evaluate("() => document.querySelector('.luck-item .g').textContent.trim()") == GOLDEN["luck_first"]
                      and page.evaluate("() => document.querySelector('.luck-item .age').textContent.trim()") == "7")
                check(f"2d[{lang}] 旺衰 / 日主 chip / 锁框 / 晕墨",
                      labels["weak"] in cell(".strength") and labels["dm"] in cell(".res-chips")
                      and not page.evaluate("() => document.querySelector('[data-calc-reading]').hidden")
                      and page.evaluate("() => document.querySelector('.pillars').classList.contains('cast')"))
                cond = page.evaluate(f"""() => [
                  document.querySelector('.res-chips a.chip')?.getAttribute('href'),
                  !!document.querySelector('.pillars a.god-link[href="/{lang}/ten-gods/indirect-resource"]'),
                  !!document.querySelector('.res-chips .chip.not-launched'),
                  !!document.querySelector('[aria-labelledby="res-stars"] .chip.not-launched'),
                  document.querySelector('.res-chips a.chip')?.getAttribute('href') === '/{lang}/day-master/jia-wood',
                ]""")
                check(f"2e[{lang}] 日主 chip 链到日主页,十神链到十神页,神煞 / 生肖灰显",
                      cond[0] == f"/{lang}/day-master/jia-wood" and cond[1] and cond[2] and cond[3], f"cond={cond}")
                q = {k: v[0] for k, v in parse_qs(urlsplit(page.url).query).items()}
                check(f"2f[{lang}] 地址栏换成带参网址 + noindex,follow",
                      q.get("d") == "1992-04-18" and q.get("t") == "09:30" and q.get("g") == "m"
                      and q.get("c", "").startswith("Beijing,")
                      and page.evaluate("() => document.querySelector('meta[name=robots]')?.content") == "noindex, follow",
                      f"url={page.url}")
                check(f"2g[{lang}] 排盘只打了 1 次公开端点,且无第三方请求",
                      sum(1 for u in page.reqs if u.endswith(PUBLIC_PATH)) == 1 and not no_foreign_requests(page, base),
                      f"foreign={no_foreign_requests(page, base)}")
                check(f"2h[{lang}] 无控制台错误", page.errors == [], str(page.errors))
                shot(page, f"{lang}-calculator-result", selector=".calc")
                # 12 术语释义卡(运行时插入的 .term);繁中页顺带把释义卡头的十神字(.pop .zh,TC 字体)也渲染出来再量字体面
                page.hover('.pillars a.term')
                page.wait_for_timeout(500)
                check(f"12[{lang}] 结果区的 .term 悬停弹释义卡(事件委托)",
                      page.evaluate("() => document.querySelector('.pop')?.classList.contains('show') "
                                    "&& document.querySelector('.pop .pt').textContent.length > 0"))
                if lang == "zh-hant":
                    tc_surface_ok(ctx, page, "17a[zh-hant] 排盘结果区 + 释义卡")  # 第 17 组
                ctx.close()

            # ---------- 3 时辰未知 ----------
            for lang, label in (("en", "Hour unknown"), ("zh-hant", "時辰未知")):
                ctx, page = new_page()
                page.goto(f"{base}/{lang}/bazi-calculator", wait_until="networkidle")
                page.check('input[name="nt"]', force=True)
                check(f"3a[{lang}] 勾选不知道时辰 → 半夜问题出现、时间那一块真的藏起来(computed display)",
                      page.evaluate("() => getComputedStyle(document.querySelector('[data-late-night]')).display !== 'none' "
                                    "&& getComputedStyle(document.querySelector('[data-time-field]')).display === 'none' "
                                    "&& document.querySelector('[data-time-field]').getBoundingClientRect().height === 0 "
                                    "&& document.querySelector('input[name=\"t\"]').disabled"))
                fill_and_cast(page, lang, date="1990-03-15", time=None, city="Beijing", gender="f", late="no")
                check(f"3b[{lang}] 时柱整列虚线圆位 + {label},年月日三柱照常",
                      page.evaluate("() => document.querySelectorAll('.pillars .unset-cell').length === 6 "
                                    f"&& document.querySelector('.pillars').textContent.includes('{label}')")
                      and len(pillar_ganzhi(page)) == 6 and not page.query_selector(".calc-error"))
                check(f"3c[{lang}] 时辰未知 → 喜忌未判定,不猜",
                      ("Not judged" in page.evaluate("() => document.querySelector('.strength').textContent"))
                      if lang == "en" else ("未判定" in page.evaluate("() => document.querySelector('.strength').textContent")))
                shot(page, f"{lang}-calculator-hour-unknown", selector=".calc")
                ctx.close()

            # ---------- 4 从格 ----------
            for lang, label in (("en", "Special pattern"), ("zh-hant", "從格")):
                ctx, page = new_page()
                page.goto(f"{base}/{lang}/bazi-calculator", wait_until="networkidle")
                fill_and_cast(page, lang, date=SPECIAL["date"], time=SPECIAL["time"], city="Beijing", gender="f")
                strength = page.evaluate("() => document.querySelector('.strength').textContent")
                check(f"4[{lang}] 1961-11-07 10:00 北京 女 → 从格:{label},喜忌留空不猜",
                      label in strength and (("left open" in strength) if lang == "en" else ("留空不猜" in strength)),
                      strength[:120])
                shot(page, f"{lang}-calculator-special-pattern", selector=".calc")
                ctx.close()

            # ---------- 5 429(把公开桶打满后再提交)----------
            for lang in ("en", "zh-hant"):
                ctx, page = new_page()
                page.goto(f"{base}/{lang}/bazi-calculator", wait_until="networkidle")
                # 先把表单填好,再把桶打满、立刻提交——桶按 30 次 / 分钟回填,先打满再填表会缓过来
                fill_birth(page, date="1992-04-18", time="09:30", city="Beijing", gender="m")
                status = burst_until_429(ctx, api_base)
                if lang == "en":
                    check("5a 公开桶能被打到 429(真实限流路径)", status == 429, f"last={status}")
                submit_and_wait(page)
                err = page.evaluate("() => document.querySelector('.calc-error')?.dataset.error || ''")
                check(f"5b[{lang}] 提交 → 原地 rateLimited 错误态,重试按钮倒计时且不可点,无假数据",
                      err == "rateLimited" and page.evaluate(
                          "() => { const b = document.querySelector('.calc-error .retry'); return b && b.disabled && /\\(\\d+\\)/.test(b.textContent); }")
                      and page.evaluate("() => !document.querySelector('.pillars')"),
                      f"error={err}")
                shot(page, f"{lang}-calculator-429", selector=".calc")
                ctx.close()

            # ---------- 6 / 7 / 8 接口失败三态 ----------
            def fail_case(name: str, route_handler, expect: str, lang: str = "en") -> None:
                c, pg = new_page()
                pg.goto(f"{base}/{lang}/bazi-calculator", wait_until="networkidle")
                pg.route(f"**{PUBLIC_PATH}", route_handler)
                fill_and_cast(pg, lang, date="1992-04-18", time="09:30", city="Beijing", gender="m")
                got = pg.evaluate("() => document.querySelector('.calc-error')?.dataset.error || ''")
                check(f"{name} → 原地 {expect} 错误态,无假数据",
                      got == expect and pg.evaluate("() => !document.querySelector('.pillars')"), f"got={got}")
                return c, pg

            ctx, page = fail_case("6a 500", lambda r: r.fulfill(status=500, body="{}"), "serverError")
            page.unroute(f"**{PUBLIC_PATH}")
            wait_for_bucket(ctx, api_base)  # 5 刚把桶打满:等它回填出一个名额再重试
            page.click(".calc-error .retry")
            page.wait_for_selector(".pillars", timeout=20000)
            check("6b 解除拦截后点重试 → 成功排盘", pillar_ganzhi(page) == ["壬", "甲", "甲", "己", "申", "辰", "子", "巳"])
            shot(page, "en-calculator-server-error-retried", selector=".calc")
            ctx.close()

            ctx, page = new_page()
            page.goto(f"{base}/en/bazi-calculator", wait_until="networkidle")
            fill_birth(page, date="1992-04-18", time="09:30", city="Beijing", gender="m")
            ctx.set_offline(True)  # 城市数据已拉到;只让排盘请求断网
            submit_and_wait(page)
            got = page.evaluate("() => document.querySelector('.calc-error')?.dataset.error || ''")
            check("7a 断网 → networkError 错误态", got == "networkError", f"got={got}")
            shot(page, "en-calculator-offline", selector=".calc")
            ctx.set_offline(False)
            wait_for_bucket(ctx, api_base)
            page.click(".calc-error .retry")
            page.wait_for_selector(".pillars", timeout=20000)
            check("7b 恢复联网后重试 → 成功", len(pillar_ganzhi(page)) == 8)
            ctx.close()

            ctx, page = fail_case("8 坏响应(非 JSON)", lambda r: r.fulfill(status=200, content_type="text/html", body="<html>oops</html>"), "badResponse")
            ctx.close()
            ctx, page = fail_case("8b 坏响应(缺字段)", lambda r: r.fulfill(status=200, content_type="application/json", body='{"pillars":{}}'), "badResponse")
            ctx.close()

            # ---------- 9 无 JS ----------
            for lang in ("en", "zh-hant"):
                ctx, page = new_page(java_script_enabled=False)
                page.goto(f"{base}/{lang}/bazi-calculator", wait_until="networkidle")
                check(f"9a[{lang}] 无 JS:<noscript> 说明可见(引擎把它解析成真实节点),结果区为空",
                      page.locator("noscript .noscript-box").count() == 1
                      and page.locator("[data-calc-empty]").is_visible() and page.locator(".pillars").count() == 0)
                shot(page, f"{lang}-calculator-nojs", full=False)
                page.fill('input[name="d"]', "1992-04-18")
                page.fill('input[name="t"]', "09:30")
                page.fill('input[name="c"]', "Beijing, China")
                page.check('input[name="g"][value="m"]', force=True)  # 单选带 required,不选原生校验不放行
                page.click('button[type="submit"]')
                page.wait_for_load_state("networkidle")
                check(f"9b[{lang}] 无 JS 提交原生表单 → 带参重载,仍只有 <noscript> 说明、没有任何结果",
                      "d=1992-04-18" in page.url and page.locator(".pillars").count() == 0
                      and page.locator("noscript .noscript-box").count() == 1
                      and page.locator(".calc-error").count() == 0)
                ctx.close()

            # ---------- 10 带参网址直达 ----------
            ctx, page = new_page()
            page.goto(f"{base}/en/bazi-calculator?d=1992-04-18&t=09:30&c=Beijing%2C%20China&g=m", wait_until="networkidle")
            page.wait_for_selector(".pillars", timeout=20000)
            check("10 带参网址直达 → 回填 + 自动排盘(壬申 甲辰)",
                  pillar_ganzhi(page) == ["壬", "甲", "甲", "己", "申", "辰", "子", "巳"]
                  and page.input_value('input[name="c"]').startswith("Beijing,")
                  and page.evaluate("() => document.querySelector('meta[name=robots]')?.content") == "noindex, follow")
            ctx.close()
            ctx, page = new_page()
            # 城市名本身含逗号(库里 "Mianzhu, Deyang, Sichuan"):排完盘地址栏里的 c= 是它的四段回显,
            # 刷新 / 分享链接回来要能原样解析(splitPlaceText 从末尾拆,不把城市名劈坏)
            page.goto(f"{base}/en/bazi-calculator?d=1992-04-18&t=10:00&c=Mianzhu%2C%20Deyang%2C%20Sichuan%2C%20Sichuan%2C%20China&g=m",
                      wait_until="networkidle")
            page.wait_for_selector(".pillars", timeout=20000)
            check("10b 城市名含逗号的带参网址(Mianzhu, Deyang, Sichuan)→ 解析回原城市并自动排盘,回显四段原样",
                  page.input_value('input[name="c"]') == "Mianzhu, Deyang, Sichuan, Sichuan, China"
                  and pillar_ganzhi(page)[:3] == ["壬", "甲", "甲"]  # 同一天:年月日三柱的天干不变(时柱随地点 / 时刻变,不在此断言)
                  and not page.query_selector(".calc-error"),
                  f"c={page.input_value('input[name=c]')!r} err={page.evaluate('() => document.querySelector(".calc-error")?.dataset.error')!r}")
            ctx.close()
            ctx, page = new_page()
            # 不精确的多段出生地(一级行政区对不上任何同名城市):不自动排,但列表要按其中的城市名搜出来
            # 供用户挑——整串原文归一化后对不上任何搜索键,拿它搜只会得到「找不到城市」
            page.goto(f"{base}/en/bazi-calculator?d=1992-04-18&t=09:30&c=Springfield%2C%20Atlantis%2C%20United%20States&g=m",
                      wait_until="networkidle")
            page.wait_for_timeout(600)
            check("10c 多段出生地解析不出唯一城市 → 不自动排、点名出生地、列表按城市名搜出候选(不是「找不到」)",
                  page.evaluate("() => !document.querySelector('.pillars') "
                                "&& document.querySelector('[data-err=place]').textContent === 'Pick a city from the list' "
                                "&& !document.querySelector('[data-city-list]').hidden "
                                "&& document.querySelectorAll('[data-city-list] li[role=option]').length >= 2 "
                                "&& document.querySelector('input[name=c]').value === 'Springfield, Atlantis, United States'"))
            shot(page, "en-calculator-place-ambiguous-list", selector=".calc")
            ctx.close()

            # ---------- 18 城市框边角:输入法组合期的 Enter 不选 / 繁中国名提示在「输完就离开」路径也认 ----------
            ctx, page = new_page()
            page.goto(f"{base}/en/bazi-calculator", wait_until="networkidle")
            page.click('input[name="c"]')
            page.wait_for_timeout(500)
            page.type('input[name="c"]', "beij", delay=25)
            page.wait_for_selector('[data-city-list] li[role="option"]', timeout=10000)
            page.evaluate("""() => document.querySelector('input[name="c"]').dispatchEvent(
              new KeyboardEvent('keydown', { key: 'Enter', isComposing: true, bubbles: true, cancelable: true }))""")
            page.wait_for_timeout(200)
            check("18a 输入法组合期的 Enter(模拟 Safari:isComposing=true)不选中任何城市、列表照旧开着",
                  page.evaluate("() => document.querySelector('input[name=c]').value") == "beij"
                  and page.evaluate("() => !document.querySelector('[data-city-list]').hidden"))
            page.keyboard.press("Escape")
            ctx.close()
            ctx, page = new_page()
            page.goto(f"{base}/zh-hant/bazi-calculator", wait_until="networkidle")
            page.click('input[name="c"]')
            page.wait_for_timeout(500)
            page.type('input[name="c"]', "London, 英國", delay=25)
            page.wait_for_timeout(600)
            page.click('input[name="d"]')  # 焦点离开城市框 → blur 路径
            page.wait_for_timeout(300)
            check("18b 繁中页手打「London, 英國」后 Tab/离开:国家提示(繁体国名)认出来,精确选中伦敦(英国)",
                  page.evaluate("() => document.querySelector('input[name=c]').value") == "London, England, 英國",
                  "value=" + repr(page.evaluate("() => document.querySelector('input[name=c]').value")))
            ctx.close()

            # ---------- 13 减少动态效果 ----------
            ctx, page = new_page(reduced_motion="reduce")
            page.goto(f"{base}/en/bazi-calculator", wait_until="networkidle")
            fill_and_cast(page, "en", date="1992-04-18", time="09:30", city="Beijing", gender="m")
            page.wait_for_timeout(100)
            ops = page.evaluate("() => [...document.querySelectorAll('.pillars .reveal-col')].map((e) => getComputedStyle(e).opacity)")
            check("13 减少动态效果:四柱不播晕墨,直接可见", len(ops) == 8 and set(ops) == {"1"}, f"opacity={set(ops)}")
            ctx.close()

            # ---------- 手机宽度截图(结果态)----------
            for lang in ("en", "zh-hant"):
                ctx, page = new_page(viewport=MOBILE, is_mobile=True, has_touch=True)
                page.goto(f"{base}/{lang}/bazi-calculator", wait_until="networkidle")
                shot(page, f"{lang}-calculator-mobile-empty", full=True)
                fill_and_cast(page, lang, date="1992-04-18", time="09:30", city="Beijing", gender="m")
                overflow = page.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
                check(f"M[{lang}] 手机宽度排盘成功且无横向溢出(布局视口没有被内容撑宽)", overflow[0] <= MOBILE["width"] + 1 and overflow[1] == MOBILE["width"],
                      f"scrollWidth={overflow[0]} innerWidth={overflow[1]}")
                shot(page, f"{lang}-calculator-mobile-result", full=True)
                ctx.close()

            # ---------- 15 首页速填表单 → 排盘器(45.5;hero 是原生 GET,首页零 JS)----------
            for lang, gender_err in (("en", "Select sex at birth."), ("zh-hant", "請選擇出生性別。")):
                ctx, page = new_page()
                page.goto(f"{base}/{lang}", wait_until="networkidle")
                check(f"15a[{lang}] 首页 hero 是排盘速填表单(原生 GET 到排盘器),不再有邮箱表单",
                      page.evaluate("() => { const f = document.querySelector('form.quick'); return !!f "
                                    f"&& f.getAttribute('action') === '/{lang}/bazi-calculator' && f.method === 'get' "
                                    "&& !document.querySelector('form.notify'); }")
                      and not any("cities" in u for u in page.reqs))
                page.fill("form.quick input[name=d]", "1992-04-18")
                page.fill("form.quick input[name=t]", "09:30")
                page.fill("form.quick input[name=c]", "Beijing, China")
                page.click("form.quick button[type=submit]")
                page.wait_for_load_state("networkidle")
                page.wait_for_timeout(1200)
                q = dict(re.findall(r"[?&]([a-z]+)=([^&]*)", page.url))
                check(f"15b[{lang}] 提交 → 落到排盘器带参网址,表单回填,城市解析成功,性别未选被点名(不自动排)",
                      page.url.startswith(f"{base}/{lang}/bazi-calculator?") and q.get("d") == "1992-04-18"
                      and page.evaluate("() => document.querySelector('input[name=\"c\"]').value.startsWith('Beijing,')")
                      and page.evaluate(f"() => document.querySelector('[data-err=\"gender\"]').textContent") == gender_err
                      and page.evaluate("() => !document.querySelector('.pillars')"),
                      f"url={page.url}")
                page.click('input[name="g"][value="m"]', force=True)
                submit_and_wait(page)
                check(f"15c[{lang}] 选性别后排盘成功(壬申 甲辰)", pillar_ganzhi(page)[:4] == ["壬", "甲", "甲", "己"])
                ctx.close()
            ctx, page = new_page()
            page.goto(f"{base}/en", wait_until="networkidle")
            page.fill("form.quick input[name=d]", "1992-04-18")
            page.fill("form.quick input[name=t]", "09:30")
            page.fill("form.quick input[name=c]", "London")  # 同名城市(英 / 加拿大)只写城市名:不替人猜
            page.click("form.quick button[type=submit]")
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(1200)
            check("15e 首页填了有歧义的城市名(London)→ 排盘器点名出生地、列表按原文搜出来供用户挑,不自动排",
                  page.evaluate("() => document.querySelector('[data-err=\"place\"]').textContent") == "Pick a city from the list"  # 文案表 placePick(句末无句点)
                  and page.evaluate("() => !document.querySelector('[data-city-list]').hidden "
                                    "&& document.querySelectorAll('[data-city-list] li[role=option]').length >= 2")
                  and page.evaluate("() => document.querySelector('input[name=\"c\"]').value") == "London"
                  and page.evaluate("() => !document.querySelector('.pillars')"),
                  f"err={page.evaluate('() => document.querySelector(\"[data-err=place]\").textContent')!r} "
                  f"hidden={page.evaluate('() => document.querySelector(\"[data-city-list]\").hidden')} "
                  f"options={page.evaluate('() => document.querySelectorAll(\"[data-city-list] li[role=option]\").length')} "
                  f"c={page.input_value('input[name=\"c\"]')!r}")
            ctx.close()
            ctx, page = new_page()
            page.goto(f"{base}/en", wait_until="networkidle")
            page.fill("form.quick input[name=d]", "1990-03-15")
            page.check("form.quick input[name=nt]", force=True)
            page.fill("form.quick input[name=c]", "Beijing, China")
            page.click("form.quick button[type=submit]")
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(1200)
            check("15d 首页勾「不知道时辰」→ 排盘器切到时辰未知态并追问半夜问题",
                  "nt=1" in page.url and page.evaluate("() => document.querySelector('input[name=\"nt\"]').checked "
                  "&& !document.querySelector('[data-late-night]').hidden"))
            ctx.close()

            # ---------- 14 日主查询页(45.4;页面存在才跑)----------
            if (dist / "en" / "day-master-calculator.html").exists():
                for lang, expect in (("en", ("Jia Wood", "jia-wood", "Your day pillar's stem")),
                                     ("zh-hant", ("甲木", "jia-wood", "日柱天干為甲"))):
                    ctx, page = new_page()
                    page.goto(f"{base}/{lang}/day-master-calculator", wait_until="networkidle")
                    shot(page, f"{lang}-day-master-empty-top")
                    shot(page, f"{lang}-day-master-empty-calc", selector=".calc")
                    check(f"14a[{lang}] 日主查询页:只填日期 + 出生地 + 半夜问题(没有时间输入)",
                          page.locator('input[name="t"]').count() == 0 and page.locator('input[name="d"]').count() == 1)
                    page.fill('input[name="d"]', "1992-04-18")
                    page.click(f'input[name="ln"][value="no"]', force=True)
                    page.click('input[name="c"]')
                    page.wait_for_timeout(400)
                    page.type('input[name="c"]', "Beijing", delay=25)
                    page.wait_for_selector('[data-city-list] li[role="option"]', timeout=10000)
                    page.keyboard.press("Enter")
                    page.click('[data-dm-finder] button[type="submit"]')
                    page.wait_for_selector(".dm-result", timeout=20000)
                    page.wait_for_timeout(800)
                    txt = page.evaluate("() => document.querySelector('.dm-result').textContent")
                    href = page.evaluate("() => document.querySelector('.dm-result a[href*=\"/day-master/\"]')?.getAttribute('href')")
                    check(f"14b[{lang}] 1992-04-18 → 日主 {expect[0]},链到日主页,带该页 In short",
                          expect[0] in txt and expect[2] in txt and href == f"/{lang}/day-master/{expect[1]}", f"href={href} text={txt[:120]}")
                    body = page.evaluate("() => document.body.textContent")
                    check(f"14c[{lang}] 页面有 23:00–24:00 日柱属次日的说明一行",
                          ("23:00" in body and ("next day" in body)) if lang == "en" else ("23:00" in body and "次日" in body))
                    shot(page, f"{lang}-day-master-result", selector=".calc")
                    if lang == "zh-hant":
                        tc_surface_ok(ctx, page, "17b[zh-hant] 日主查询结果")  # 第 17 组
                    ctx.close()
            else:
                print("SKIP: 14 日主查询页尚未构建(45.4 未做)")

            # ---------- 16 日主页右栏小工具(rail 变体;45.4)----------
            for lang, expect in (("en", ("Jia Wood", "/en/day-master/jia-wood")), ("zh-hant", ("甲木", "/zh-hant/day-master/jia-wood"))):
                ctx, page = new_page()
                page.goto(f"{base}/{lang}/day-master/jia-wood", wait_until="networkidle")
                rail = '[data-dm-finder="rail"]'
                check(f"16a[{lang}] 日主页右栏有且只有一个小工具,提交按钮已启用(有 JS),出生地未填时无结果、不拉城市数据",
                      page.locator(rail).count() == 1
                      and page.evaluate("() => !document.querySelector('[data-dm-finder=rail] button[type=submit]').disabled")
                      and page.locator(f"{rail} .dm-result").count() == 0
                      and not any("cities" in u for u in page.reqs))
                page.fill(f'{rail} input[name="d"]', "1992-04-18")
                page.click(f'{rail} input[name="ln"][value="no"]', force=True)
                page.click(f'{rail} input[name="c"]')
                page.wait_for_timeout(400)
                page.type(f'{rail} input[name="c"]', "Beijing", delay=25)
                page.wait_for_selector(f'{rail} [data-city-list] li[role="option"]', timeout=10000)
                page.keyboard.press("Enter")
                page.click(f'{rail} button[type="submit"]')
                page.wait_for_selector(f"{rail} .dm-result", timeout=20000)
                txt = page.evaluate("() => document.querySelector('[data-dm-finder=rail] .dm-result').textContent")
                href = page.evaluate("() => document.querySelector('[data-dm-finder=rail] .dm-result a[href*=\"/day-master/\"]')?.getAttribute('href')")
                check(f"16b[{lang}] 右栏小工具查出日主 {expect[0]},链到日主页,所在页网址不变(不带参、不 noindex)",
                      expect[0] in txt and href == expect[1]
                      and page.url == f"{base}/{lang}/day-master/jia-wood"
                      and not page.evaluate("() => document.querySelector('meta[name=robots]')"),
                      f"url={page.url} href={href} text={txt[:80]}")
                full = page.evaluate("() => document.querySelector('[data-dm-finder=rail] .dm-result a.full-link')?.getAttribute('href')")
                check(f"16c[{lang}] 「看完整命盘」带出生地三段(城市, 一级行政区, 国家)去排盘器",
                      bool(full) and full.startswith(f"/{lang}/bazi-calculator?")
                      and parse_qs(urlsplit(full).query).get("c", [""])[0].startswith("Beijing, Beijing,"), f"href={full}")
                check(f"16d[{lang}] 右栏小工具排盘无控制台错误", page.errors == [], str(page.errors))
                shot(page, f"{lang}-day-master-rail-result", selector="aside.rail-r")
                if lang == "zh-hant":
                    tc_surface_ok(ctx, page, "17c[zh-hant] 日主页右栏小工具结果")  # 第 17 组
                ctx.close()
            ctx, page = new_page(java_script_enabled=False)
            page.goto(f"{base}/en/day-master/jia-wood", wait_until="networkidle")
            # 关 JS 的上下文里不跑 page.evaluate(同 9 组,只用定位器):<noscript> 的子节点是真实节点
            check("16e[en] 无 JS:右栏小工具的提交按钮 disabled,说明一行可见(表单提交不了)",
                  page.locator('[data-dm-finder="rail"] button[type="submit"]').is_disabled()
                  and page.locator('[data-dm-finder="rail"] noscript p').filter(has_text="needs JavaScript").is_visible())
            shot(page, "en-day-master-rail-nojs", selector="aside.rail-r")
            ctx.close()

            browser.close()
    finally:
        httpd.shutdown()

    if problems:
        print(f"\ncalculator_visual: {len(problems)} 项失败", file=sys.stderr)
        return 1
    print("\ncalculator_visual: 全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())

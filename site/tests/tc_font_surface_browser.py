#!/usr/bin/env python3
"""繁体字体第 0 片「实际渲染面」的浏览器复核(TASK-48,2026-12-21;Playwright 手动脚本)。

tools/tc_font_slices.py 按 dist 的 CSS + DOM **静态**推出 TC 字体的实际渲染面,build_site_fonts
把它放进第 0 片(繁中页唯一预载的片)。静态分析宁多勿漏,但「漏」只能靠真实浏览器验证:
本脚本对每个繁中页(移动端 412 与桌面端 1280 两种视口——竖排题签等点缀元素只在宽屏出现)
用 Chrome DevTools 协议 CSS.getPlatformFontsForNode 取**实际由 "QiSongti Web TC" 渲染**的
字符,断言全部落在 coverage.json 第 0 片的码位里;同时记录字体网络请求,断言没有任何页
取了尾片(knowfate-tc-1 及之后)。

不是单元测试:依赖环境预装的 playwright 包 + ms-playwright 缓存里的 Chrome(同
site/tests/visual_check.py),要真实 dist 与本地静态服务,不进 tools/check.py;改了样式 /
点缀组件 / 字体分片规则后手动跑一次。静态度量漏了一个字的后果是那个字去拉一片尾片
(字形仍然正确,只是多一个请求 + 晚一点换上),所以这条复核是性能护栏,不是正确性护栏。

用法(仓库根):python3 site/tests/tc_font_surface_browser.py [--dist site/dist] [--port 8791]
跑之前先 cd site && npm run build(读的是构建产物;开始时拷一份快照,中途有人重建也不受影响)。
"""
from __future__ import annotations

import argparse
import http.server
import json
import shutil
import socketserver
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parent.parent.parent
DIST_DEFAULT = REPO / "site" / "dist"
FONTS_DEFAULT = REPO / "site" / "public" / "fonts"
TC_FAMILY = "QiSongti Web TC"
VIEWPORTS = {"mobile": {"width": 412, "height": 823}, "desktop": {"width": 1280, "height": 900}}


CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                  ".js": "text/javascript; charset=utf-8", ".json": "application/json",
                  ".woff2": "font/woff2", ".svg": "image/svg+xml", ".png": "image/png",
                  ".webp": "image/webp", ".xml": "application/xml", ".txt": "text/plain; charset=utf-8"}


class _RouteHandler(http.server.BaseHTTPRequestHandler):
    routes: dict[str, str] = {}
    dist: Path | None = None

    def log_message(self, *_args) -> None:  # 访问日志静默
        pass

    def do_GET(self) -> None:  # noqa: N802(http.server 的约定名)
        from urllib.parse import unquote, urlparse
        assert self.dist is not None
        path = unquote(urlparse(self.path).path).rstrip("/") or "/"
        rel = self.routes.get(path)
        if rel is None:
            rel = path.lstrip("/")
        target = self.dist / rel
        if not target.is_file():
            self.send_response(404)
            self.end_headers()
            return
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPES.get(target.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def find_executable(explicit: str | None) -> str:
    """与 visual_check.py 同口径:不执行 playwright install,用缓存里已有的 Chrome for Testing;
    缓存没有再用系统 Chrome(都不在就让 playwright 报它自己的缺浏览器错误)。"""
    if explicit:
        return explicit
    cache = Path.home() / "Library" / "Caches" / "ms-playwright"
    candidates = sorted(cache.glob("chromium-*/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"))
    if candidates:
        return str(candidates[-1])
    chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    if chrome.exists():
        return str(chrome)
    raise SystemExit("找不到可用的 Chromium:ms-playwright 缓存为空且 /Applications/Google Chrome.app 不存在")


def serve(dist: Path, port: int) -> socketserver.TCPServer:
    routes: dict[str, str] = {}
    for html in dist.rglob("*.html"):
        rel = html.relative_to(dist).as_posix()
        routes["/" if rel == "index.html" else "/" + rel.removesuffix(".html")] = rel
    _RouteHandler.routes = routes
    _RouteHandler.dist = dist
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", port), _RouteHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def tc_rendered_chars(page, cdp) -> set[str]:
    """页面上实际由 TC 字体渲染的字符(CDP CSS.getPlatformFontsForNode,isCustomFont ∧ family)。"""
    cdp.send("DOM.enable")
    cdp.send("CSS.enable")
    doc = cdp.send("DOM.getDocument", {"depth": -1})
    out: set[str] = set()

    def walk(node) -> None:
        if node.get("nodeType") == 3 and node.get("nodeValue", "").strip():
            fonts = cdp.send("CSS.getPlatformFontsForNode", {"nodeId": node["nodeId"]})["fonts"]
            if any(f["isCustomFont"] and f["familyName"] == TC_FAMILY for f in fonts):
                out.update(node["nodeValue"])
        for child in node.get("children") or []:
            walk(child)

    walk(doc["root"])
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dist", type=Path, default=DIST_DEFAULT)
    ap.add_argument("--fonts", type=Path, default=FONTS_DEFAULT)
    ap.add_argument("--port", type=int, default=8791)
    ap.add_argument("--executable", default=None, help="Chromium 可执行文件(默认取 ms-playwright 缓存里最新的)")
    args = ap.parse_args()
    # dist 先拷到临时目录再服务:跑的过程中有人 npm run build 会先删掉 dist,页面读到一半 404
    # (2026-12-21 实测:与另一次构建并行时 net::ERR_HTTP_RESPONSE_CODE_FAILURE)
    snapshot = tempfile.TemporaryDirectory(prefix="tc-surface-")
    dist = Path(snapshot.name) / "dist"
    shutil.copytree(args.dist.resolve(), dist)

    coverage = json.loads((args.fonts / "coverage.json").read_text(encoding="utf-8"))
    slices = {e["slice"]: set(e["codepoints"]) for e in coverage["fonts"] if isinstance(e, dict) and "slice" in e}
    if 0 not in slices:
        print(f"FAIL: coverage.json 没有第 0 片({args.fonts})")
        return 1
    slice0 = slices[0]
    all_tc = set().union(*slices.values())  # 只看落在 TC 字体码位里的字符(拉丁 / 数字由系统字体渲染)
    pages = [p for p in [dist / "zh-hant.html", *sorted((dist / "zh-hant").rglob("*.html"))] if p.is_file()]
    if not pages:
        print(f"FAIL: {dist} 下没有繁中页(先 cd site && npm run build)")
        return 1

    httpd = serve(dist, args.port)
    problems: list[str] = []
    checked = 0
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=find_executable(args.executable), headless=True)
            for label, viewport in VIEWPORTS.items():
                ctx = browser.new_context(viewport=viewport)
                for page_path in pages:
                    rel = "/" + page_path.relative_to(dist).as_posix().removesuffix(".html")
                    page = ctx.new_page()
                    font_requests: list[str] = []
                    page.on("request", lambda r: font_requests.append(r.url.rsplit("/", 1)[-1])
                            if r.url.endswith(".woff2") else None)
                    page.goto(f"http://127.0.0.1:{args.port}{rel}", wait_until="networkidle")
                    page.evaluate("() => document.fonts.ready")
                    page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
                    page.wait_for_timeout(250)
                    cdp = ctx.new_cdp_session(page)
                    rendered = {ch for ch in tc_rendered_chars(page, cdp) if ord(ch) in all_tc}
                    missing = sorted(ch for ch in rendered if ord(ch) not in slice0)
                    if missing:
                        problems.append(f"[{label}] {rel}: 实际用 TC 渲染但不在第 0 片的字 {''.join(missing)}"
                                        f"(共 {len(missing)} 个;页面会去拉尾片——静态渲染面漏判,看 tools/tc_font_slices.py)")
                    tails = sorted(set(font_requests) & {f"knowfate-tc-{i}.woff2" for i in slices if i > 0})
                    if tails:
                        problems.append(f"[{label}] {rel}: 页面取了尾片 {tails}(第 0 片应覆盖全部实际渲染面)")
                    page.close()
                    checked += 1
                ctx.close()
            browser.close()
    finally:
        httpd.shutdown()
        snapshot.cleanup()

    if problems:
        print("FAIL:")
        for line in problems:
            print(" -", line)
        return 1
    print(f"tc_font_surface_browser: PASS({checked} 页 × 视口 全部只渲染第 0 片;"
          f"第 0 片 {len(slice0)} 码位,尾片 {len(slices) - 1} 片 0 请求)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""用法：python3 render.py [board.html ...]。不传参数渲 board.html；每份产出同名 .png（2x 全页）。

依赖环境已装的 Python Playwright + 本机 Google Chrome（channel="chrome"），不新增依赖。
字体走各 board 里的相对路径；任何一款字体没加载成功就报错退出，不出缺字的图。
"""
import pathlib
import sys

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent


def render(browser, name: str) -> pathlib.Path:
    page = browser.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=2)
    page.goto((HERE / name).as_uri())
    page.evaluate("document.fonts.ready")
    unloaded = page.evaluate(
        "[...document.fonts].filter(f => f.status !== 'loaded').map(f => f.family + ':' + f.status)")
    if unloaded:
        sys.exit(f"font failed to load: {unloaded}")
    page.wait_for_timeout(300)
    out = HERE / (pathlib.Path(name).stem + ".png")
    page.screenshot(path=str(out), full_page=True)
    page.close()
    return out


def main() -> None:
    names = sys.argv[1:] or ["board.html"]
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        for name in names:
            print("wrote", render(browser, name))
        browser.close()


if __name__ == "__main__":
    main()

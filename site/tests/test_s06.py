#!/usr/bin/env python3
"""S06 SEO 基础设施负向/行为测试(site/tests/,test_s02.py 同款直跑风格)。

覆盖 2026-11-28 review 修复面:
  1  checker 正向:对真实 dist PASS
  2  checker 负向:重复 title / hreflang 语言映射错位(子页 + 根级首页) /
     _redirects 幽灵目标 / og:image 语言腿错挂 —— 注入后必须 FAIL 且 exit 1(拒绝而非静默通过)
  3  gen-pair-redirects:正序页必须产出反序别名规则(Codex P1——旧实现只有
     反序文件存在才出规则,用户访问 b-and-a 直接 404)
  4  gen-pair-redirects:未知天干(terms.json 有、STEM_ORDER 没有)→ 抛错退出
  4e–4h(TASK-47)gen-pair-redirects 生肖配对段:正序页产出反序别名规则 / 自配对不出规则 /
     未知生肖抛错 / 反序文件归一(66 对 × 2 语言 = 132 条,页面是草稿时目录不在 dist、空跑)
  5  OG 枚举双源:site.ts OG_TYPES 塞假类型 → checker 必须报漂移
  6  FAQ 锚点(TASK-39.2,规则 14 / 15):重复 id / details 缺 faq- 锚点 / Question.url
     指向不存在的锚点 / 可见问答与 FAQPage 不一一对应 / 文章页缺 in-short / 两个
     in-short —— 注入后必须 FAIL 并点名(拒绝而非静默通过);规则 14 的范围含 noindex
     页与 404;一段坏 JSON-LD 只点名那一段,不许把 checker 带崩(「列出全部问题」);
     注释掉的标记不是 DOM,两条规则都不误报(反向对照:注入后仍 PASS)
  7  规则 14 / 15 的解析函数直调(不依赖 dist,2026-12-17 双 review 轮 1 补):
     data-xxx-id="…" 不算 id;HTML 注释里的标记不算;FAQPage / Article 的 @type 数组
     形态、mainEntity 单对象形态(schema.org 合法写法)照常检查;mainEntity 为空而
     页面有可见问答 → 须报
  8  llms(TASK-39.4,规则 16 + gen-llms.mjs):llms.txt 死链 / 漏列可收录页 / 列了 noindex 页 /
     非规范(http://)网址、llms-full.txt 锚点不存在 → FAIL;gen-llms 在 dist 副本上连跑两次,
     与真实 dist 的两个文件逐字节相同(确定性);产物里问答缺锚点 / 文章页缺 In short /
     未登记的命名实体 / 非法数值实体 / 缺 canonical / 页面缺 <title> / 未登记的分区 / 撞原型链的
     语言段 → gen-llms 非零退出并点名页面;一个分区都没有可收录页时简介那句不残缺、构建照常通过;
     条目顺序(TASK-42.2):日主甲→癸、十神按 terms.json 条目顺序、配对按两个天干,llms.txt 与
     llms-full.txt 同一套,总览页 / 站务页仍按网址;有名次规则的分区(三个术语分区 + 生肖分区的
     生肖页 / 年份页 / 配对页)里认不出的 slug → gen-llms 非零退出并点名页面;生肖分区内小节
     (TASK-46 × TASK-47 集成,2026-12-22):夹具页验三类页混排顺序、llms.txt 的小节标题(en ### /
     zh-hant ####,落在生肖段内)、配对总览归 Overviews、没有配对页不写空小节——用夹具而不是真实 dist,
     因为默认构建里没有可收录的生肖页、8l' 的整表比对整段跳过,集成的 classify / sectionBlocks
     小节分支就没有任何用例走到;取段函数的切分规则另做直测(不依赖 dist)

源文件变更(terms.json / site.ts)均 finally 原文回写;dist 变更全部在临时
副本上做(真实 dist 只读)。gen-pair-redirects 的用例(3 / 4 / 4b / 4c / 4d / 4e–4h)
用 copy_dist_without_pairs:副本里先去掉真实 dist 的配对页(日主配对与 TASK-47 生肖配对)
与归一规则段,测试在预览构建(SITE_PREVIEW_DRAFTS=1)与默认构建的 dist 上结果一致(TASK-38.3)。
用法(仓库根):python3 -I site/tests/test_s06.py
"""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
SITE = REPO / "site"
DIST = SITE / "dist"
CHECKER = REPO / "tools" / "check_site_seo.py"
GEN_PAIR = SITE / "scripts" / "gen-pair-redirects.mjs"
GEN_LLMS = SITE / "scripts" / "gen-llms.mjs"

passed: list[str] = []
failed: list[str] = []


def record(name: str, ok: bool, detail: str = "") -> None:
    (passed if ok else failed).append(name)
    mark = "PASS" if ok else "FAIL"
    print(f"{mark}: {name}" + (f" — {detail}" if detail else ""))


def run(cmd: list[str], cwd: Path = REPO) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def copy_dist(tmp: Path) -> Path:
    d = tmp / "dist"
    shutil.copytree(DIST, d)
    return d


def pair_redirects_marker() -> str:
    """从 gen-pair-redirects.mjs 源码读 MARKER 行的文本(`const MARKER = "…"`),
    不在测试里另写一份——生成器改了标记文本,这里自动跟随。"""
    m = re.search(r'^const MARKER = "(.+)";$', read(GEN_PAIR), re.M)
    if not m:
        raise SystemExit(f"test_s06: 在 {GEN_PAIR} 里找不到 `const MARKER = \"…\"` 行——"
                         "生成器的段标记写法变了,请同步本函数的正则")
    return m.group(1)


def copy_dist_without_pairs(tmp: Path) -> Path:
    """复制真实 dist 后去掉真实的配对页产物,让用例 3 / 4 / 4b / 4c / 4d / 4e–4h 不受
    「配对页是否已发布」影响(TASK-38.3):配对页一发布,真实 dist 里就有 110 个
    配对页与 90 条归一规则,断言「没有规则」的用例必然失败、「有规则」的用例
    则空转通过。做法:删 en/compatibility/ 与 zh-hant/compatibility/ 两个目录
    (只删目录;总览页 en/compatibility.html 在语言根下,留着),TASK-47 起同样删
    {lang}/zodiac/compatibility/ 两个目录(生肖配对草稿在预览构建的 dist 里;总览页
    {lang}/zodiac/compatibility.html 在上一级,留着),并把 _redirects 截到 MARKER
    那一行之前(与生成器自己的 kept 逻辑同口径)。"""
    d = copy_dist(tmp)
    for lang in ("en", "zh-hant"):
        for rel in ("compatibility", "zodiac/compatibility"):
            comp = d / lang / rel
            if comp.is_dir():
                shutil.rmtree(comp)
    redirects = d / "_redirects"
    if redirects.is_file():
        base = read(redirects)
        idx = base.find(pair_redirects_marker())
        if idx != -1:
            write(redirects, base[:idx])
    return d


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def write(p: Path, text: str) -> None:
    p.write_text(text, encoding="utf-8")


def _block_after(text: str, heading: str, level_re: str) -> str | None:
    """llms.txt 里 `heading` 那一行之后、下一个标题(或文末)之前的原文;哪些标题算「下一个」由 level_re
    给(如 `#{2,3}` = H2 / H3,`#{1,2}` = H1 / H2)。小节不在 = None。量词与空格的次序:`#{1,2} `
    是「1–2 个 # 再一个空格」,写成 `#{1,2 }` 会被整段当成字面量、恒匹配不上。"""
    m = re.search(re.escape(heading) + r"\n(.*?)(?=\n" + level_re + r" |\Z)", text, re.S)
    return None if m is None else m.group(1)


def block_urls(block: str | None) -> list[str] | None:
    """一段 llms.txt 原文里的条目网址(路径形态);block 为 None(小节不在)→ None。"""
    return None if block is None else re.findall(r"\]\(https://knowfate\.app(/[^)#]+)\)", block)


def llms_urls(text: str, heading: str) -> list[str] | None:
    """llms.txt 里 heading 那一行之后、下一个 H2 / H3 之前的条目网址(路径形态);小节不在 = None。"""
    return block_urls(_block_after(text, heading, r"#{2,3}"))


def llms_section_text(text: str, heading: str, level: int) -> str | None:
    """llms.txt 里 heading(等级 level)那一行之后、下一个「同等级或更高级」标题之前的原文;更深的小节
    标题(如生肖配对的 ### / ####)不打断本段。小节不在 = None。"""
    return _block_after(text, heading, r"#{1," + str(level) + "}")


def llms_section_urls(text: str, heading: str, level: int) -> list[str] | None:
    """同 llms_section_text,直接给条目网址(路径形态);小节不在 = None。"""
    return block_urls(llms_section_text(text, heading, level))


def full_urls(text: str, prefix: str) -> list[str]:
    """llms-full.txt 里某分区页面自己的网址行(不带锚点的那些),按出现顺序。"""
    found = re.findall(r"^URL: (https://knowfate\.app" + re.escape(prefix) + r"[^#\s]*)$", text, re.M)
    return [u[len("https://knowfate.app"):] for u in found]


def checker(dist: Path | None = None) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(CHECKER)] + (["--dist", str(dist)] if dist else [])
    return run(cmd)


def load_seo():
    """进程内导入 checker(规则 14 / 15 的解析函数直调;test_faq_ids.py 的 load_checker 同款)。"""
    spec = importlib.util.spec_from_file_location("check_site_seo", CHECKER)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def rule14_15_unit_cases() -> None:
    # 7 解析函数直调:三种形态在真实 dist 里都不出现(模板写法固定),注入 dist 的夹具
    #   造不出来,只能直调——此前 @type 数组 / mainEntity 单对象整段静默不查(2026-12-17
    #   双 review 轮 1 实测:去掉全部 Question.url 照样 PASS)
    seo = load_seo()
    can = "https://knowfate.app/en/x"
    page = '<details id="faq-a"><summary>q</summary><div class="ans">a</div></details>'

    def graph(*nodes: object) -> list:
        return [{"@context": "https://schema.org", "@graph": list(nodes)}]

    def question(**extra):
        return {"@type": "Question", "name": "q", **extra}

    def errs(html: str, *nodes: object) -> list[str]:
        return seo.faq_anchor_errors("en/x.html", html, can, graph(*nodes))

    record("unit_page_ids_ignores_data_suffix_id",
           seo.page_ids('<span data-term-id="a"></span><p id="a" data-x-id="a"></p>') == ["a"])
    record("unit_details_ids_reads_own_id",
           seo.details_ids('<details data-q-id="zz" id="faq-a"><details open>') == ["faq-a", None])
    record("unit_rule15_ok_when_well_formed",
           errs(page, {"@type": "FAQPage", "mainEntity": [question(url=can + "#faq-a")]}) == [])
    record("unit_rule15_type_array_url_missing_named",
           any("Question.url None" in e for e in
               errs(page, {"@type": ["WebPage", "FAQPage"], "mainEntity": [question()]})))
    record("unit_rule15_main_entity_single_object_checked",
           any("指向不存在的锚点 #faq-nope" in e for e in
               errs(page, {"@type": "FAQPage", "mainEntity": question(url=can + "#faq-nope")})))
    record("unit_rule15_empty_main_entity_with_visible_faq_named",
           any("不一一对应" in e for e in errs(page, {"@type": "FAQPage", "mainEntity": []})))
    record("unit_rule15_no_faqpage_no_set_compare",
           errs(page, {"@type": "WebPage"}) == [])
    record("unit_rule15_article_type_array_missing_in_short_named",
           any("缺答案框锚点" in e for e in errs(page, {"@type": ["WebPage", "Article"]})))
    record("unit_rule15_article_with_single_in_short_ok",
           errs('<div id="in-short"></div>' + page,
                {"@type": "Article"}, {"@type": "FAQPage", "mainEntity": [question(url=can + "#faq-a")]}) == [])
    # HTML 注释不是 DOM:注释掉的重复 id / 无锚点 details 不算(注释原样进 dist,见 6h)
    commented = page + '<!-- <span id="faq-a"></span><details></details> --><div id="in-short"></div>'
    record("unit_html_comment_is_not_dom",
           seo.live_markup('<div id="a"></div><!-- <p id="a"></p> -->') == '<div id="a"></div>'
           and seo.page_ids(seo.live_markup(commented)) == ["faq-a", "in-short"]
           and seo.details_ids(seo.live_markup(commented)) == ["faq-a"]
           and errs(seo.live_markup(commented),
                    {"@type": "Article"}, {"@type": "FAQPage", "mainEntity": [question(url=can + "#faq-a")]}) == [])


def main() -> int:
    if not DIST.is_dir():
        print(f"SKIP: dist 不存在({DIST})——先 cd site && npm run build")
        return 0

    # 1 checker 正向
    r = checker()
    record("checker_pass_real_dist", r.returncode == 0, (r.stdout + r.stderr).strip().splitlines()[-1] if (r.stdout + r.stderr).strip() else "")

    # 7 规则 14 / 15 解析函数直调(只读 checker 源码,不碰 dist)
    rule14_15_unit_cases()

    with tempfile.TemporaryDirectory(prefix="kf-s06-") as td:
        tmp = Path(td)

        # 2a 重复 title → FAIL(rc=1 + 点名)
        d = copy_dist(tmp / "a")
        about = read(d / "en" / "about.html")
        m = re.search(r"<title>(.*?)</title>", about, re.S)
        assert m, "fixture: about.html 无 title"
        sup = d / "en" / "support.html"
        write(sup, re.sub(r"<title>.*?</title>", lambda _: f"<title>{m.group(1)}</title>", read(sup), count=1, flags=re.S))
        r = checker(d)
        record("checker_duplicate_title_fail", r.returncode == 1 and "title 与 en/about.html 重复" in r.stdout,
               f"rc={r.returncode}")

        # 2b hreflang 语言映射错位:en 页的 hreflang en 改指 zh-hant 腿(闭合仍过,映射必须抓)
        d = copy_dist(tmp / "b")
        p = d / "en" / "about.html"
        write(p, re.sub(r'(hreflang="en" href="https://knowfate\.app)/en/about', r"\1/zh-hant/about", read(p)))
        r = checker(d)
        record("checker_hreflang_mapping_fail", r.returncode == 1 and "语言映射错位" in r.stdout,
               f"rc={r.returncode}")

        # 2c _redirects 幽灵目标 → FAIL
        d = copy_dist(tmp / "c")
        rd = d / "_redirects"
        write(rd, read(rd) + f"\n/en/about /en/ghost-{td[-6:]} 301\n")
        r = checker(d)
        record("checker_redirect_target_missing_fail", r.returncode == 1 and "目标不存在" in r.stdout,
               f"rc={r.returncode}")

        # 2d og:image 语言腿错挂(en 页引 zh-hant 图,文件存在,尺寸合法——只有语言腿检查能抓)
        d = copy_dist(tmp / "d")
        p = d / "en" / "about.html"
        write(p, re.sub(r'(property="og:image" content="https://knowfate\.app/og/)page-en\.png',
                        r"\1page-zh-hant.png", read(p)))
        r = checker(d)
        record("checker_og_lang_leg_fail", r.returncode == 1 and "语言腿" in r.stdout,
               f"rc={r.returncode}")

        # 2e 首页语言腿错挂(en.html 的 hreflang en 改指 /zh-hant;根级文件无 "en/"
        #    前缀,闭合检查照过——4b 映射检查必须覆盖 en.html/zh-hant.html)
        d = copy_dist(tmp / "d2")
        p = d / "en.html"
        write(p, re.sub(r'(hreflang="en" href="https://knowfate\.app)/en"', r'\1/zh-hant"', read(p)))
        r = checker(d)
        record("checker_home_leg_mapping_fail", r.returncode == 1 and "语言映射错位" in r.stdout,
               f"rc={r.returncode}")

        # 2f 孤页检查(TASK-22):剥掉指向 en/day-master/jia-wood 的全部站内
        #    入链(<a href>,语言兄弟页来源由 checker 排除、fixture 不碰它;
        #    canonical/hreflang 是绝对 URL,替换模式天然不命中)→ checker 必须
        #    FAIL 并点名该页。PASS 侧由用例 1(真实 dist 全绿)覆盖。
        d = copy_dist(tmp / "f")
        stripped = 0
        for page in d.rglob("*.html"):
            if page.relative_to(d).as_posix() == "zh-hant/day-master/jia-wood.html":
                continue  # 语言兄弟页:排除语义由 checker 保证,fixture 保留原样
            text = read(page)
            new = text.replace('href="/en/day-master/jia-wood"', 'href="#"')
            if new != text:
                stripped += 1
                write(page, new)
        assert stripped >= 1, "fixture: dist 里没有可剥离的 jia-wood 入链(检查目标选错,换一个已发布页)"
        r = checker(d)
        record("checker_orphan_page_fail", r.returncode == 1 and "en/day-master/jia-wood.html: 孤页" in r.stdout,
               f"rc={r.returncode} stripped_pages={stripped}")

        # 2b 孤页入链来源排除 nofollow 页(TASK-28,2026-11-30):让 /en/about
        # 只剩一条来自 kitchen-sink(noindex,nofollow 组件演示页)的入链 →
        # 必须按孤页 FAIL 并点名;nofollow = 爬虫不跟随本页出链,撑不住发现途径
        d = copy_dist(tmp / "nofollow-src")
        stripped = 0
        for page in d.rglob("*.html"):
            text = read(page)
            new = text.replace('href="/en/about"', 'href="#"')
            if new != text:
                stripped += 1
                write(page, new)
        ks = d / "en" / "kitchen-sink.html"
        assert ks.is_file(), "fixture: kitchen-sink.html 不在 dist(检查前提失效)"
        assert 'robots" content="noindex, nofollow' in read(ks) or "nofollow" in read(ks), \
            "fixture: kitchen-sink 不再是 nofollow,本用例前提失效"
        write(ks, read(ks).replace("</body>", '<a href="/en/about">about</a></body>', 1))
        r = checker(d)
        record("checker_orphan_nofollow_source_fail",
               r.returncode == 1 and "en/about.html: 孤页" in r.stdout,
               f"rc={r.returncode} stripped_pages={stripped}")

        # 6a 重复 id(规则 14):about 页尾部塞一个与 <main id="main"> 同 id 的元素
        d = copy_dist(tmp / "faq-dup")
        p = d / "en" / "about.html"
        write(p, read(p).replace("</body>", '<div id="main"></div></body>', 1))
        r = checker(d)
        record("checker_duplicate_id_fail", r.returncode == 1 and 'en/about.html: id "main" 重复出现 2 次' in r.stdout,
               f"rc={r.returncode}")

        # 6b <details> 缺 faq- 锚点(规则 15):support 页去掉一条问答的 id
        d = copy_dist(tmp / "faq-noid")
        p = d / "en" / "support.html"
        assert 'id="faq-refund"' in read(p), "fixture: support.html 没有 id=faq-refund 的问答(页面代码变了?)"
        write(p, read(p).replace('<details id="faq-refund">', "<details>", 1))
        r = checker(d)
        record("checker_details_without_faq_anchor_fail",
               r.returncode == 1 and "en/support.html: <details> 缺 id=\"faq-…\" 锚点" in r.stdout, f"rc={r.returncode}")

        # 6c Question.url 指向不存在的锚点 + 6d 可见问答与 FAQPage 不一一对应(规则 15):
        #    排盘器页把一条 Question.url 改成不存在的锚点,再删掉另一条可见问答
        d = copy_dist(tmp / "faq-url")
        p = d / "en" / "bazi-calculator.html"
        src = read(p)
        # TASK-45.3 起排盘器页第一条问答的 id 是 calculator-free(原 calculator-open 随「即将开放」文案退役)
        assert '#faq-calculator-free"' in src and 'id="faq-calculator-show"' in src, \
            "fixture: bazi-calculator.html 的问答 id 变了(页面代码改了?)"
        src = src.replace('#faq-calculator-free"', '#faq-nope"', 1)
        src = re.sub(r'<details id="faq-calculator-show">.*?</details>', "", src, count=1, flags=re.S)
        write(p, src)
        r = checker(d)
        record("checker_question_url_anchor_missing_fail",
               r.returncode == 1 and "Question.url 指向不存在的锚点 #faq-nope" in r.stdout, f"rc={r.returncode}")
        record("checker_visible_faq_vs_jsonld_mismatch_fail",
               r.returncode == 1 and "可见问答锚点与 FAQPage 不一一对应" in r.stdout
               and "'faq-calculator-show'" in r.stdout, f"rc={r.returncode}")

        # 6e 文章页缺答案框锚点 in-short(规则 15)
        d = copy_dist(tmp / "faq-inshort")
        p = d / "en" / "day-master" / "jia-wood.html"
        assert ' id="in-short"' in read(p), "fixture: jia-wood.html 没有答案框 id=in-short"
        write(p, read(p).replace(' id="in-short"', "", 1))
        r = checker(d)
        record("checker_article_missing_in_short_fail",
               r.returncode == 1 and '文章页缺答案框锚点 id="in-short"' in r.stdout, f"rc={r.returncode}")

        # 6f 两个 in-short(规则 15;同时被规则 14 的重复 id 兜住)
        d = copy_dist(tmp / "faq-inshort2")
        p = d / "en" / "day-master" / "yi-wood.html"
        write(p, read(p).replace(' id="in-short" data-sticky-trigger>',
                                 ' id="in-short" data-sticky-trigger><span id="in-short"></span>', 1))
        r = checker(d)
        record("checker_two_in_short_fail",
               r.returncode == 1 and 'id="in-short" 出现 2 次' in r.stdout, f"rc={r.returncode}")

        # 6g 规则 14 的范围含 noindex 页与 404(规格原文);且一段坏 JSON-LD 只点名那一段,
        #    不许把 checker 带崩(2026-12-17 双 review 轮 1 实测:规则 15 对每段再 json.loads
        #    一遍,坏段直接 traceback 退出,「列出全部问题」失效)。同一副本注入四处,跑一次:
        #    404(noindex, nofollow)与 kitchen-sink(noindex)各一对重复 id;about 的 JSON-LD
        #    段尾截掉 → 解析失败;support(在逐页循环里排在 about 之后)去掉一条问答的 id
        d = copy_dist(tmp / "faq-scope")
        for rel in ("404.html", "en/kitchen-sink.html"):
            p = d / rel
            assert "</body>" in read(p), f"fixture: {rel} 没有 </body>(页面变了?)"
            write(p, read(p).replace("</body>", '<i id="zz-dup"></i><i id="zz-dup"></i></body>', 1))
        p = d / "en" / "about.html"
        src = read(p)
        m = re.search(r'(<script type="application/ld\+json"[^>]*>)(.*?)(</script>)', src, re.S)
        assert m is not None, "fixture: about.html 没有 JSON-LD 段(页面变了?)"
        blob = m.group(2).rstrip()
        assert len(blob) > 12, "fixture: about.html 的 JSON-LD 段太短,截尾夹具不成立"
        write(p, src[:m.start(2)] + blob[:-12] + src[m.end(2):])  # 段尾截掉 12 个非空白字符 → JSON 不完整
        p = d / "en" / "support.html"
        assert 'id="faq-refund">' in read(p), "fixture: support.html 没有 id=faq-refund 的问答(页面代码变了?)"
        write(p, read(p).replace('<details id="faq-refund">', "<details>", 1))
        r = checker(d)
        record("checker_duplicate_id_covers_noindex_and_404",
               r.returncode == 1 and all(f'{rel}: id "zz-dup" 重复出现 2 次' in r.stdout
                                         for rel in ("404.html", "en/kitchen-sink.html")),
               f"rc={r.returncode}")
        record("checker_broken_jsonld_named_not_crash",
               r.returncode == 1 and "en/about.html: JSON-LD #1 解析失败" in r.stdout
               and "Traceback" not in r.stderr, f"rc={r.returncode} {r.stderr[-200:]}")
        record("checker_broken_jsonld_still_lists_later_pages",
               r.returncode == 1 and 'en/support.html: <details> 缺 id="faq-…" 锚点' in r.stdout,
               f"rc={r.returncode}")

        # 6h 注释掉的标记不是 DOM(规则 14 / 15 不误报):about 页塞一段 HTML 注释,里面是
        #    重复的 <main id="main"> 与一个无锚点的 <details> —— 不剥注释两条规则都会误报
        d = copy_dist(tmp / "faq-comment")
        p = d / "en" / "about.html"
        assert "</body>" in read(p), "fixture: about.html 没有 </body>(页面变了?)"
        write(p, read(p).replace("</body>", '<!-- <div id="main"></div><details></details> --></body>', 1))
        r = checker(d)
        record("checker_commented_out_markup_not_counted", r.returncode == 0, f"rc={r.returncode}")

        # 3 正序 pair 页产出反序别名规则(slug 取 terms.json 真实值,不自带第二份表)
        dm = read(SITE / "src" / "lib" / "daymaster.mjs")
        stems = re.findall(r'"([^"]+)"', re.search(r"STEM_ORDER\s*=\s*\[([^\]]*)\]", dm).group(1))
        terms = json.loads(read(SITE / "src" / "data" / "terms.json"))
        s0 = terms["groups"]["heavenlyStems"][stems[0]]["path"].split("/")[-1]
        s1 = terms["groups"]["heavenlyStems"][stems[1]]["path"].split("/")[-1]
        # 用例 3 / 4 / 4b / 4c / 4d 都在「去掉真实配对页产物」的副本上做(TASK-38.3,
        # copy_dist_without_pairs):夹具文件是副本里唯一的配对页,断言才只反映
        # 生成器分支本身。用例 4 沿用本用例的副本 d。
        d = copy_dist_without_pairs(tmp / "e")
        comp = d / "en" / "compatibility"
        comp.mkdir(parents=True, exist_ok=True)
        write(comp / f"{s0}-and-{s1}.html", "<html><body>fixture straight pair page</body></html>")
        r = run(["node", str(GEN_PAIR), "--dist", str(d)], cwd=SITE)
        body = read(d / "_redirects")
        want = f"/en/compatibility/{s1}-and-{s0} /en/compatibility/{s0}-and-{s1} 301"
        record("pair_redirects_reverse_alias_rule", r.returncode == 0 and want in body,
               f"rc={r.returncode} want={want}")

        # 4 未知天干(terms.json 收录、STEM_ORDER 没有)→ 抛错退出,不静默排 -1
        terms_path = SITE / "src" / "data" / "terms.json"
        orig_terms = read(terms_path)
        try:
            mutated = json.loads(orig_terms)
            mutated["groups"]["heavenlyStems"]["虸"] = {"path": "/library/fake-zi-stem"}
            write(terms_path, json.dumps(mutated, ensure_ascii=False, indent=2))
            r = run(["node", str(GEN_PAIR), "--dist", str(d)], cwd=SITE)
            record("pair_redirects_unknown_stem_throw",
                   r.returncode != 0 and "不在 STEM_ORDER" in r.stderr + r.stdout,
                   f"rc={r.returncode}")
        finally:
            write(terms_path, orig_terms)

        # 4b 自配对页(TASK-27:55 对含 10 个 x-and-x)→ 不抛错、不产出任何
        # 规则(规范网址就是自己,自己跳自己 = 死循环);此前实现直接抛错,
        # 二期一生成自配对页整个构建就失败
        d = copy_dist_without_pairs(tmp / "selfpair")
        comp = d / "en" / "compatibility"
        comp.mkdir(parents=True, exist_ok=True)
        write(comp / f"{s0}-and-{s0}.html", "<html><body>fixture self pair page</body></html>")
        r = run(["node", str(GEN_PAIR), "--dist", str(d)], cwd=SITE)
        body = read(d / "_redirects")
        self_rule = f"/en/compatibility/{s0}-and-{s0} /en/compatibility/{s0}-and-{s0} 301"
        record("pair_redirects_selfpair_no_rule",
               r.returncode == 0 and self_rule not in body and "generated: pair canonicalization" not in body,
               f"rc={r.returncode} 自循环规则存在={self_rule in body}")

        # 4c 反序文件(只有 b-and-a.html,无正序文件)→ 归一规则仍产出(TASK-27
        # 回归锚:parsePair 放开自配对后,未知/反序两条旧语义都不得回退)
        d = copy_dist_without_pairs(tmp / "reverse")
        comp = d / "en" / "compatibility"
        comp.mkdir(parents=True, exist_ok=True)
        write(comp / f"{s1}-and-{s0}.html", "<html><body>fixture reversed pair page</body></html>")
        r = run(["node", str(GEN_PAIR), "--dist", str(d)], cwd=SITE)
        body = read(d / "_redirects")
        want = f"/en/compatibility/{s1}-and-{s0} /en/compatibility/{s0}-and-{s1} 301"
        record("pair_redirects_reversed_file_normalized", r.returncode == 0 and want in body,
               f"rc={r.returncode} want={want}")

        # 4d 分区总览页 index.html(→ /{lang}/compatibility)→ 不抛错、不产出
        # 规则(TASK-27 复核:S11/S12 合盘分区总览页与配对页同目录,显式点名
        # 跳过;其余解析不出已知天干的文件仍须抛错,见用例 4 未知天干)
        d = copy_dist_without_pairs(tmp / "compindex")
        comp = d / "en" / "compatibility"
        comp.mkdir(parents=True, exist_ok=True)
        write(comp / "index.html", "<html><body>fixture compatibility overview</body></html>")
        r = run(["node", str(GEN_PAIR), "--dist", str(d)], cwd=SITE)
        body = read(d / "_redirects")
        record("pair_redirects_compat_index_skipped",
               r.returncode == 0 and "generated: pair canonicalization" not in body,
               f"rc={r.returncode} stderr={r.stderr.strip()[:120]}")

        # 4e(TASK-47)生肖配对正序页 → 反序别名规则(生肖顺序取 zodiac-pairs.json 的 animals:
        # rat → 0、ox → 1;生成器读同一份文件,这里不自带生肖表)
        zodiac = json.loads(read(SITE / "src" / "data" / "zodiac-pairs.json"))
        z0, z1 = zodiac["animals"][0]["slug"], zodiac["animals"][1]["slug"]
        d = copy_dist_without_pairs(tmp / "zpair")
        zc = d / "en" / "zodiac" / "compatibility"
        zc.mkdir(parents=True, exist_ok=True)
        write(zc / f"{z0}-and-{z1}.html", "<html><body>fixture straight zodiac pair page</body></html>")
        r = run(["node", str(GEN_PAIR), "--dist", str(d)], cwd=SITE)
        body = read(d / "_redirects")
        want = f"/en/zodiac/compatibility/{z1}-and-{z0} /en/zodiac/compatibility/{z0}-and-{z1} 301"
        record("pair_redirects_zodiac_reverse_alias_rule", r.returncode == 0 and want in body,
               f"rc={r.returncode} want={want}")
        # 4f 生肖自配对 → 不抛错、不产出规则(自己跳自己 = 死循环,TASK-27 同款)
        d = copy_dist_without_pairs(tmp / "zselfpair")
        zc = d / "en" / "zodiac" / "compatibility"
        zc.mkdir(parents=True, exist_ok=True)
        write(zc / f"{z0}-and-{z0}.html", "<html><body>fixture zodiac self pair page</body></html>")
        r = run(["node", str(GEN_PAIR), "--dist", str(d)], cwd=SITE)
        body = read(d / "_redirects")
        record("pair_redirects_zodiac_selfpair_no_rule",
               r.returncode == 0 and "generated: pair canonicalization" not in body,
               f"rc={r.returncode} stderr={r.stderr.strip()[:120]}")
        # 4g 生肖配对目录里认不出的文件 → 抛错点名(不放宽成「认不出就跳过」)
        d = copy_dist_without_pairs(tmp / "zunknown")
        zc = d / "en" / "zodiac" / "compatibility"
        zc.mkdir(parents=True, exist_ok=True)
        write(zc / f"{z0}-and-zz-fake.html", "<html><body>fixture</body></html>")
        r = run(["node", str(GEN_PAIR), "--dist", str(d)], cwd=SITE)
        record("pair_redirects_zodiac_unknown_animal_throw",
               r.returncode != 0 and "解析不出两个已知生肖" in r.stderr + r.stdout
               and "en/zodiac/compatibility/" + z0 + "-and-zz-fake.html" in r.stderr + r.stdout,
               f"rc={r.returncode} stderr={r.stderr.strip()[-160:]}")
        # 4h 生肖反序文件(只有 b-and-a.html)→ 归一到正序
        d = copy_dist_without_pairs(tmp / "zreverse")
        zc = d / "en" / "zodiac" / "compatibility"
        zc.mkdir(parents=True, exist_ok=True)
        write(zc / f"{z1}-and-{z0}.html", "<html><body>fixture reversed zodiac pair page</body></html>")
        r = run(["node", str(GEN_PAIR), "--dist", str(d)], cwd=SITE)
        body = read(d / "_redirects")
        record("pair_redirects_zodiac_reversed_file_normalized", r.returncode == 0 and want in body,
               f"rc={r.returncode} want={want}")

    # 8a llms.txt 死链(规则 16):一个内容页网址改成不存在的路径
    with tempfile.TemporaryDirectory(prefix="kf-s06-llms-") as td:
        tmp = Path(td)
        d = copy_dist(tmp / "dead")
        p = d / "llms.txt"
        assert "https://knowfate.app/en/day-master/jia-wood)" in read(p), "fixture: llms.txt 没列 jia-wood"
        write(p, read(p).replace("https://knowfate.app/en/day-master/jia-wood)",
                                 "https://knowfate.app/en/day-master/zz-dead)", 1))
        r = checker(d)
        record("llms_dead_link_fail",
               r.returncode == 1 and "llms.txt: 网址 https://knowfate.app/en/day-master/zz-dead 不是 dist 里的可收录页" in r.stdout,
               f"rc={r.returncode}")

        # 8b 漏列可收录页(规则 16):删掉 yi-wood 那一行
        d = copy_dist(tmp / "missing")
        p = d / "llms.txt"
        lines = read(p).split("\n")
        kept = [ln for ln in lines if "https://knowfate.app/en/day-master/yi-wood)" not in ln]
        assert len(kept) != len(lines), "fixture: llms.txt 没列 yi-wood"
        write(p, "\n".join(kept))
        r = checker(d)
        record("llms_missing_page_fail",
               r.returncode == 1 and "llms.txt: 可收录页 https://knowfate.app/en/day-master/yi-wood 未列出" in r.stdout,
               f"rc={r.returncode}")

        # 8c 列了 noindex 页(规则 16):追加一行指向组件演示页
        d = copy_dist(tmp / "noindex")
        p = d / "llms.txt"
        write(p, read(p) + "\n- [demo](https://knowfate.app/en/kitchen-sink): noindex\n")
        r = checker(d)
        record("llms_noindex_listed_fail",
               r.returncode == 1 and "llms.txt: 网址 https://knowfate.app/en/kitchen-sink 不是 dist 里的可收录页" in r.stdout,
               f"rc={r.returncode}")

        # 8d llms-full.txt 锚点不存在(规则 16)
        d = copy_dist(tmp / "anchor")
        p = d / "llms-full.txt"
        assert "#faq-find-seven-killings" in read(p), "fixture: llms-full.txt 没有 #faq-find-seven-killings"
        write(p, read(p).replace("#faq-find-seven-killings", "#faq-nope", 1))
        r = checker(d)
        record("llms_anchor_missing_fail",
               r.returncode == 1 and "#faq-nope 的锚点 #faq-nope 在 en/ten-gods/seven-killings.html 不存在" in r.stdout,
               f"rc={r.returncode}")

        # 8e gen-llms 确定性:dist 副本上连跑两次,两个文件逐字节相同,且与真实 dist 的一致
        d = copy_dist(tmp / "determinism")
        r1 = run(["node", str(GEN_LLMS), "--dist", str(d)], cwd=SITE)
        first = {n: read(d / n) for n in ("llms.txt", "llms-full.txt")}
        r2 = run(["node", str(GEN_LLMS), "--dist", str(d)], cwd=SITE)
        same = (r1.returncode == 0 and r2.returncode == 0
                and all(read(d / n) == t for n, t in first.items())
                and all(read(DIST / n) == t for n, t in first.items()))
        # 失败时点名是哪个文件、与谁不一致(两次运行之间 / 与真实 dist 之间);只报 rc 的话
        # rc=0/0 的失败无从判断(gen-llms 改了没重建 dist 也会落到这里)
        drift = [f"{n}(第二次运行)" for n, t in first.items() if read(d / n) != t] + \
                [f"{n}(与真实 dist)" for n, t in first.items() if read(DIST / n) != t]
        record("gen_llms_deterministic_matches_dist", same,
               f"rc={r1.returncode}/{r2.returncode}" + (f" 逐字节不一致:{', '.join(drift)}" if drift else ""))

        # 8f gen-llms 报错退出(不静默跳过):问答缺锚点 / 文章页缺 In short / 未登记的命名实体 /
        #    撞原型链的实体名 / 非法数值实体 / 缺 canonical(都是「数据形态变了就终止构建」的契约,报错须点名页面)
        for label, slug, rel, old, new, needle in (
            ("问答缺锚点", "err-details", "en/support.html", '<details id="faq-refund">', "<details>", "缺 id="),
            ("文章页缺 In short", "err-inshort", "en/day-master/jia-wood.html", ' id="in-short"', "", "缺 In short"),
            ("未登记的 HTML 实体", "err-entity", "en/support.html", 'class="ans">', 'class="ans">&mdash;',
             "未登记的 HTML 实体 &mdash;"),
            # 实体名撞上原型链(constructor):普通对象下标查找会绕过 undefined 判断,
            # 把函数源码当解码结果写进文件——须与未登记实体同样报错
            ("撞原型链的实体名", "err-entity-proto", "en/support.html", 'class="ans">', 'class="ans">&constructor;',
             "未登记的 HTML 实体 &constructor;"),
            ("非法数值实体", "err-numentity", "en/support.html", 'class="ans">', 'class="ans">&#99999999;',
             "非法数值实体 &#99999999;"),
            ("缺 canonical", "err-canonical", "en/about.html",
             '<link rel="canonical" href="https://knowfate.app/en/about">', "", "无 canonical"),
        ):
            d = copy_dist(tmp / slug)
            p = d / rel
            assert old in read(p), f"fixture: {rel} 里找不到 {old!r}"
            write(p, read(p).replace(old, new, 1))
            r = run(["node", str(GEN_LLMS), "--dist", str(d)], cwd=SITE)
            record(f"gen_llms_{label}_throws",
                   r.returncode != 0 and needle in r.stderr and rel in r.stderr,
                   f"rc={r.returncode} stderr={r.stderr.strip()[-160:]}")

        # 8g gen-llms 报错退出:页面缺 <title> → 抛错,不静默写出 `- [](网址)`
        #    (此前只报缺 canonical / In short / 问答 id,缺标题照样落盘坏行;2026-12-17 双 review 轮 1)
        d = copy_dist(tmp / "err-title")
        p = d / "en" / "about.html"
        src = read(p)
        assert re.search(r"<title>.*?</title>", src, re.S), "fixture: about.html 无 <title>"
        write(p, re.sub(r"<title>.*?</title>", "", src, count=1, flags=re.S))
        r = run(["node", str(GEN_LLMS), "--dist", str(d)], cwd=SITE)
        record("gen_llms_missing_title_throws",
               r.returncode != 0 and "<title> 为空" in r.stderr and "en/about.html" in r.stderr,
               f"rc={r.returncode} stderr={r.stderr.strip()[-160:]}")

        # 8h 非规范网址形态(规则 16):llms.txt 里一个网址改成 http:// ——只认 https 前缀的
        #    正则看不见它(列错页 / 列 noindex 页都发现不了);须报「不是规范绝对网址」,
        #    且该页随之算「未列出」
        d = copy_dist(tmp / "scheme")
        p = d / "llms.txt"
        assert "https://knowfate.app/en/about)" in read(p), "fixture: llms.txt 没列 about"
        write(p, read(p).replace("https://knowfate.app/en/about)", "http://knowfate.app/en/about)", 1))
        r = checker(d)
        record("llms_non_canonical_scheme_fail",
               r.returncode == 1
               and "llms.txt: 网址 http://knowfate.app/en/about 不是规范绝对网址" in r.stdout
               and "llms.txt: 可收录页 https://knowfate.app/en/about 未列出" in r.stdout,
               f"rc={r.returncode}")

        # 8i 未登记的分区页 → gen-llms 抛错(新分区有页却没在 src/lib/sections.mjs 登记:
        #    没有分区名,目录与简介那句都无从生成;不许静默漏列)
        d = copy_dist(tmp / "err-section")
        (d / "en" / "guides").mkdir(parents=True)
        write(d / "en" / "guides" / "x.html",
              '<html><head><title>Guide x | KnowFate</title>'
              '<link rel="canonical" href="https://knowfate.app/en/guides/x">'
              '<meta name="description" content="d"></head><body></body></html>')
        r = run(["node", str(GEN_LLMS), "--dist", str(d)], cwd=SITE)
        record("gen_llms_unregistered_section_throws",
               r.returncode != 0 and "未登记的内容分区 /en/guides/x" in r.stderr and "en/guides/x.html" in r.stderr,
               f"rc={r.returncode} stderr={r.stderr.strip()[-160:]}")

        # 8j 语言段撞原型链:canonical 的语言段是 constructor 时,`lang in BRAND_SUFFIX` 会放行
        #    (in 走原型链),须按「语言段未登记」报错,而不是带着 Object 函数往下走到 TypeError
        d = copy_dist(tmp / "err-lang-proto")
        (d / "constructor").mkdir(parents=True)
        write(d / "constructor" / "x.html",
              '<html><head><title>x | KnowFate</title>'
              '<link rel="canonical" href="https://knowfate.app/constructor/x">'
              '<meta name="description" content="d"></head><body></body></html>')
        r = run(["node", str(GEN_LLMS), "--dist", str(d)], cwd=SITE)
        record("gen_llms_lang_on_prototype_chain_throws",
               r.returncode != 0 and "语言段 constructor 未登记" in r.stderr and "constructor/x.html" in r.stderr,
               f"rc={r.returncode} stderr={r.stderr.strip()[-160:]}")

        # 8k 一个分区都没有可收录页:简介那句「of …」整个不写(joinEn([]) 的空串直接拼进去
        #    会得到「knowledge library of .」),构建照常通过。分区清单从 src/lib/sections.mjs 读
        #    (不在测试里另写一份):此前写死三个分区,生肖分区一有可收录页(发布态)本用例就红
        d = copy_dist(tmp / "no-section")
        section_keys = re.findall(r'^\s*key:\s*"([^"]+)"', read(SITE / "src" / "lib" / "sections.mjs"), re.M)
        if {"day-master", "ten-gods", "compatibility", "zodiac"} - set(section_keys):
            raise SystemExit(f"test_s06: sections.mjs 的分区 key 解析不出 {section_keys}(写法变了,请同步 8k 的正则)")
        for lang in ("en", "zh-hant"):
            for sec in section_keys:
                shutil.rmtree(d / lang / sec, ignore_errors=True)
                (d / lang / f"{sec}.html").unlink(missing_ok=True)
        r = run(["node", str(GEN_LLMS), "--dist", str(d)], cwd=SITE)
        short = read(d / "llms.txt") if r.returncode == 0 else ""
        # 只看简介那一行:站务页的 meta description 里本来就有「plain-English library of …」
        intro = next((ln for ln in short.split("\n") if ln.startswith("> ")), "")
        record("gen_llms_no_live_section_intro_stays_grammatical",
               r.returncode == 0 and "plus a plain-language knowledge library. No predictions" in intro
               and "library of " not in intro,
               f"rc={r.returncode}")

        # 8m 有名次规则的分区里认不出的 slug → gen-llms 非零退出并点名页面(TASK-42.2:不静默排到末尾)。
        #    期望值不在这里算——夹具页的 slug 对不上 terms.json / zodiac-pairs.json 就是「认不出」。
        #    生肖分区的三类页各一条(TASK-46 × TASK-47 集成:配对页经 classify 的小节分支进同一个 ranker)
        def fixture_page(dist: Path, rel: str, title: str = "Fixture") -> None:
            """写一页可收录的最小 HTML(非文章页:无 JSON-LD,摘要取 meta description);rel 带 .html。"""
            canonical = "https://knowfate.app/" + rel[:-len(".html")]
            p = dist / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            write(p, f'<html><head><title>{title}</title>'
                     f'<link rel="canonical" href="{canonical}">'
                     f'<meta name="description" content="fixture"></head><body></body></html>')

        for label, tag, rel in (
            ("日主", "day-master", "en/day-master/zz-fake.html"),
            ("十神", "ten-gods", "en/ten-gods/zz-fake.html"),
            ("合盘配对", "compatibility", "en/compatibility/jia-wood-and-zz-fake.html"),
            ("生肖页", "zodiac-animal", "en/zodiac/zz-fake.html"),
            ("年份页", "zodiac-year", "en/zodiac/year-of-zz-2026.html"),
            ("生肖配对", "zodiac-pair", "en/zodiac/compatibility/rat-and-zz-fake.html"),
        ):
            d = copy_dist(tmp / f"order-{tag}")
            fixture_page(d, rel)
            r = run(["node", str(GEN_LLMS), "--dist", str(d)], cwd=SITE)
            record(f"gen_llms_unknown_slug_in_{tag}_throws",
                   r.returncode != 0 and "认不出" in r.stderr and rel in r.stderr,
                   f"{label} rc={r.returncode} stderr={r.stderr.strip()[-160:]}")

        # 8n 生肖分区内小节(TASK-46 × TASK-47 集成,2026-12-22):用夹具页验,不依赖发布态——真实 dist 在
        #    默认构建里没有可收录的生肖页(8l' 整段跳过),在发布态里全有;两个起点都先清掉生肖分区的
        #    全部页再写夹具。夹具只取少数几页,网址序与名次序处处相反:配对页(compatibility/…)网址序
        #    排最前、名次序排最后;生肖页 dog 网址序在 rat 前、名次序在后;年份页网址序在生肖页后、
        #    名次序夹在中间,2027 写在 2026 前。双语各一份:2 生肖页 + 2 年份页 + 配对总览 + 3 配对页。期望:
        #      llms.txt 生肖段 = 生肖页(子→亥)→ 年份页(按年)→ 空行 + 小节标题 + 空行 + 配对页
        #      (先第一生肖再第二生肖);en 小节 ###、zh-hant 小节 ####,都落在生肖段内;
        #      配对总览 /{lang}/zodiac/compatibility 归 Overviews 段(不在生肖段里);llms-full.txt 整表
        #      同一套顺序(总览页留在它的网址位:配对页之前);没有配对页时不写小节标题(不写空小节);
        #      只有配对页、没有正文页时小节标题直接跟在分区标题后(不先垫一个空行)
        Z_OWN = ("rat", "dog", "year-of-the-horse-2026", "year-of-the-goat-2027")
        Z_PAIRS = ("rat-and-ox", "rat-and-horse", "pig-and-pig")

        def zodiac_fixture(name: str, own: bool = True, pairs: bool = True) -> Path:
            d = copy_dist_without_pairs(tmp / name)
            for lang in ("en", "zh-hant"):
                shutil.rmtree(d / lang / "zodiac", ignore_errors=True)
                (d / lang / "zodiac.html").unlink(missing_ok=True)
                fixture_page(d, f"{lang}/zodiac.html", "zodiac overview")
                fixture_page(d, f"{lang}/zodiac/compatibility.html", "zodiac pairs overview")
                for slug in ("year-of-the-goat-2027", "rat-and-horse", "dog", "pig-and-pig", "rat-and-ox",
                             "year-of-the-horse-2026", "rat"):
                    if (slug in Z_PAIRS and not pairs) or (slug not in Z_PAIRS and not own):
                        continue
                    # 配对页的网址在 compatibility/ 子目录下(内容集合 zodiac-compatibility 的路由特例)
                    where = f"{lang}/zodiac/compatibility/{slug}.html" if slug in Z_PAIRS else f"{lang}/zodiac/{slug}.html"
                    fixture_page(d, where, slug)
            return d

        zodiac_heads = (("en", "## Chinese Zodiac", 2, "### Chinese Zodiac Compatibility", "## Overviews"),
                        ("zh-hant", "### 生肖", 3, "#### 生肖配對", "### 總覽"))
        for own, pairs, name in ((True, True, "zsub"), (False, True, "zsub-onlypairs"), (True, False, "zsub-nopairs")):
            d = zodiac_fixture(name, own=own, pairs=pairs)
            r = run(["node", str(GEN_LLMS), "--dist", str(d)], cwd=SITE)
            short = read(d / "llms.txt") if r.returncode == 0 else ""
            full = read(d / "llms-full.txt") if r.returncode == 0 else ""
            for lang, head, level, sub_head, over_head in zodiac_heads:
                own_want = [f"/{lang}/zodiac/{s}" for s in Z_OWN] if own else []
                pairs_want = [f"/{lang}/zodiac/compatibility/{s}" for s in Z_PAIRS] if pairs else []
                want = own_want + pairs_want
                block = llms_section_text(short, head, level)
                got = llms_section_urls(short, head, level)
                if pairs:
                    # 整表:配对总览留在网址位(配对页之前),剔掉后与 llms.txt 同一套顺序
                    got_full = [u for u in full_urls(full, f"/{lang}/zodiac/") if u != f"/{lang}/zodiac/compatibility"]
                    record(f"gen_llms_zodiac_fixture_order_{lang}_{name}",
                           r.returncode == 0 and got == want and got_full == want,
                           f"rc={r.returncode} llms.txt={got} llms-full={got_full} stderr={r.stderr.strip()[-160:]}")
                    # 小节标题:全文件恰好一行,在生肖段内,夹在最后一条正文页(没有正文页 = 段首,不垫空行)
                    # 与第一条配对页之间
                    text = block or ""
                    pos_own = text.find(f"](https://knowfate.app{own_want[-1]})") if own else 0
                    pos_sub = text.find(f"\n{sub_head}\n")
                    pos_pair = text.find(f"](https://knowfate.app{pairs_want[0]})")
                    sub_ok = (short.count(f"\n{sub_head}\n") == 1 and 0 <= pos_own <= pos_sub < pos_pair
                              and (own or text.startswith(f"\n{sub_head}\n")))
                    record(f"gen_llms_zodiac_fixture_subsection_heading_{lang}_{name}", sub_ok,
                           f"rc={r.returncode} 标题行数={short.count(sub_head)} 正文页@{pos_own} 小节@{pos_sub} 配对页@{pos_pair}"
                           f" 段首={text[:40]!r}")
                    # 配对总览归 Overviews:不在生肖段,在 Overviews 段里且按网址序排在 /{lang}/zodiac 之后
                    over = llms_urls(short, over_head) or []
                    record(f"gen_llms_zodiac_fixture_pair_overview_in_overviews_{lang}_{name}",
                           f"/{lang}/zodiac/compatibility" in over and over == sorted(over)
                           and f"/{lang}/zodiac/compatibility" not in (got or []),
                           f"Overviews={over}")
                else:
                    record(f"gen_llms_zodiac_fixture_no_empty_subsection_{lang}",
                           r.returncode == 0 and got == want and f"\n{sub_head}\n" not in short,
                           f"rc={r.returncode} got={got} 小节标题仍在={sub_head in short}")

    # 8o 取段函数的切分规则直测(纯函数,不依赖 dist):同等级或更高级的标题切断本段,更深的小节标题
    #    不打断;小节不在 → None;段后没有别的标题时切到文末。此前量词后的空格写在了花括号里(`#{1,2 }`),
    #    整段被当成字面量、函数恒返回 None——8l' 只在发布态(有可收录生肖页)才跑,所以没暴露
    sample = ("# KnowFate\n\n## Z\n\n- [a](https://knowfate.app/en/zodiac/a)\n\n"
              "### Sub\n\n- [b](https://knowfate.app/en/zodiac/compatibility/b)\n\n## Next\n\n- [c](https://knowfate.app/en/c)\n")
    sample_h = ("# KnowFate\n\n### 生肖\n\n- [a](https://knowfate.app/zh-hant/zodiac/a)\n\n"
                "#### 生肖配對\n\n- [b](https://knowfate.app/zh-hant/zodiac/compatibility/b)\n\n### 總覽\n\n- [c](https://knowfate.app/zh-hant/c)\n")
    en_urls = llms_section_urls(sample, "## Z", 2)
    hant_urls = llms_section_urls(sample_h, "### 生肖", 3)
    record("llms_section_text_deeper_heading_does_not_cut",
           en_urls == ["/en/zodiac/a", "/en/zodiac/compatibility/b"]
           and hant_urls == ["/zh-hant/zodiac/a", "/zh-hant/zodiac/compatibility/b"],
           f"en={en_urls} zh-hant={hant_urls}")
    record("llms_section_text_same_or_higher_heading_cuts",
           llms_section_urls(sample, "## Z", 3) == ["/en/zodiac/a"]
           and llms_section_urls(sample, "## Next", 2) == ["/en/c"]
           # llms_urls 切到 H2 / H3:对 H2 分区段,### 小节标题会切断它——所以 8l' 的生肖段必须用
           # llms_section_text(…, level=2),不能退回 llms_urls
           and llms_urls(sample, "## Z") == ["/en/zodiac/a"],
           f"level3={llms_section_urls(sample, '## Z', 3)} next={llms_section_urls(sample, '## Next', 2)} h2h3={llms_urls(sample, '## Z')}")
    record("llms_section_text_missing_heading_is_none",
           llms_section_text(sample, "## Nope", 2) is None and block_urls(None) is None
           and llms_section_urls(sample, "## Nope", 2) is None)

    # 8l 条目顺序(TASK-42.2,真实 dist):期望值按 terms.json + STEM_ORDER 在这里另算一遍(Python 侧
    #    的独立实现,不 import 生成器)——日主甲→癸、十神按 tenGods 条目顺序(别名同路径只算一个)、
    #    合盘配对按「第一个天干、第二个天干」;llms.txt 各语言小节与 llms-full.txt 整表同一套;
    #    总览页 / 站务页仍是网址顺序。分区下线(整表里没有它的页)时跳过该分区的断言;有页而
    #    llms.txt 小节标题对不上(SECTIONS 改名、这里没同步)→ FAIL 点名,不许因找不到小节静默跳过
    stem_slug = [terms["groups"]["heavenlyStems"][st]["path"].split("/")[-1] for st in stems]
    god_slug: list[str] = []
    for t in terms["groups"]["tenGods"].values():
        g = t["path"].split("/")[-1]
        if g not in god_slug:
            god_slug.append(g)
    # 55 个正序配对(a ≤ b,含 10 个自配对),反序网址是 301 规则、没有页面
    pair_slug = [f"{a}-and-{b}" for i, a in enumerate(stem_slug) for b in stem_slug[i:]]
    llms = read(DIST / "llms.txt")
    full = read(DIST / "llms-full.txt")
    # 42.3:Method 一句不提未上线的术语表(措辞经用户过目,改句同步这里;全站没有 glossary 分区的页,
    # 两个文件里都不该出现这个词)
    record("llms_method_line_no_unlaunched_glossary",
           "shared with the app and every page on this site." in llms
           and "glossary" not in llms.lower() and "glossary" not in full.lower())

    # 取段 / 取条目的实现是模块级 llms_urls(切到下一个 H2 / H3)/ llms_section_text(切到下一个同等级或
    # 更高级的标题,更深的小节不打断)+ block_urls / llms_section_urls / full_urls;8n 的夹具用例与这里的
    # 真实 dist 比对共用
    for lang, heads in (("en", ("## Day Masters", "## Ten Gods", "## Compatibility Pairs")),
                        ("zh-hant", ("### 日主", "### 十神", "### 合盤配對"))):
        for section, slug_list, head in (("day-master", stem_slug, heads[0]), ("ten-gods", god_slug, heads[1]),
                                         ("compatibility", pair_slug, heads[2])):
            want_all = [f"/{lang}/{section}/{g}" for g in slug_list]
            got_full = full_urls(full, f"/{lang}/{section}/")
            if got_full:  # 整表里有这个分区的页 = 分区有可收录页 → 两处都要有、同一套顺序
                got = llms_urls(llms, head)
                # 期望 = 领域顺序里仍在 dist 的那几页:本用例只管顺序,单页暂时下线(改稿)不该在这里
                # 误报;「llms 是否列全」是 checker 规则 16(用例 8a–8d)的职责
                present = set(got_full)
                want = [p for p in want_all if p in present]
                record(f"llms_txt_order_{lang}_{section}",
                       got is not None and got == want,
                       f"llms.txt 找不到小节「{head}」(SECTIONS 改名后同步这里?)" if got is None
                       else f"{len(got)} 条;期望前 3 {want[:3]} 实际前 3 {got[:3]}")
                record(f"llms_full_order_{lang}_{section}", got_full == want,
                       f"{len(got_full)} 条;期望前 3 {want[:3]} 实际前 3 {got_full[:3]}")
    # 8l' 生肖分区(TASK-46.3;TASK-47 2026-12-22 补期望):有可收录页时,llms.txt 小节与 llms-full
    #     整表按「12 生肖子→亥(动物名网址段取 terms.json earthlyBranches 的 path 末段)→ 年份页按年
    #     (zodiac.json yearPages)→ 生肖配对页(子→亥,先第一生肖再第二生肖,取 zodiac-pairs.json 的
    #     animals;llms.txt 里它们另起一行小节标题)」排。生肖配对页在 llms.txt 里另有小节
    #     (en「### Chinese Zodiac Compatibility」/ zh-hant「#### 生肖配對」):小节标题行本身不进条目比对,
    #     本用例只比条目网址顺序,另查小节标题落在生肖段内(没有可收录配对页时不得留空小节标题)。
    #     默认构建里没有可收录的生肖页,本段整段跳过——不依赖发布态的同一套断言在 8n(夹具)。
    animal_slug = [terms["groups"]["earthlyBranches"][b]["path"].split("/")[-1] for b in "子丑寅卯辰巳午未申酉戌亥"]
    year_pages = json.loads((SITE / "src" / "data" / "zodiac.json").read_text(encoding="utf-8"))["yearPages"]
    year_slug = [p["slug"] for p in sorted(year_pages, key=lambda p: p["year"])]
    pair_animals = [a["slug"] for a in json.loads((SITE / "src" / "data" / "zodiac-pairs.json").read_text(encoding="utf-8"))["animals"]]
    pair_slug = [f"{a}-and-{b}" for i, a in enumerate(pair_animals) for b in pair_animals[i:]]
    for lang, head, level, sub_head in (("en", "## Chinese Zodiac", 2, "### Chinese Zodiac Compatibility"),
                                        ("zh-hant", "### 生肖", 3, "#### 生肖配對")):
        # 分区内总览页 /{lang}/zodiac/compatibility 在 llms.txt 里归 Overviews 组,但 llms-full.txt 的整表
        # 按网址排、它落在配对页之前——full_urls 按前缀取会把它带进来,比对前剔掉(它不是分区详情页)
        got_full = [u for u in full_urls(full, f"/{lang}/zodiac/") if u != f"/{lang}/zodiac/compatibility"]
        if got_full:
            want_all = ([f"/{lang}/zodiac/{g}" for g in animal_slug] + [f"/{lang}/zodiac/{g}" for g in year_slug]
                        + [f"/{lang}/zodiac/compatibility/{g}" for g in pair_slug])
            present = set(got_full)
            want = [p for p in want_all if p in present]
            block = llms_section_text(llms, head, level)
            got = llms_section_urls(llms, head, level)
            has_pairs = any(p.startswith(f"/{lang}/zodiac/compatibility/") for p in got_full)
            sub_ok = ((block is not None and f"\n{sub_head}\n" in block) if has_pairs
                      else (f"\n{sub_head}\n" not in llms))
            record(f"llms_txt_pairs_subsection_{lang}_zodiac", sub_ok,
                   (f"有可收录的生肖配对页,{len(got_full)} 条" if has_pairs else f"没有可收录的生肖配对页,{len(got_full)} 条")
                   + ("" if sub_ok else ("→ 生肖段里没有小节标题行「" + sub_head + "」" if has_pairs
                                         else "→ 却留着小节标题行「" + sub_head + "」(空小节)")))
            record(f"llms_txt_order_{lang}_zodiac",
                   got is not None and got == want,
                   f"llms.txt 找不到小节「{head}」(SECTIONS 改名后同步这里?)" if got is None
                   else f"{len(got)} 条;期望前 3 {want[:3]} 实际前 3 {got[:3]}")
            record(f"llms_full_order_{lang}_zodiac", got_full == want,
                   f"{len(got_full)} 条;期望前 3 {want[:3]} 实际前 3 {got_full[:3]}")
    for lang, heads in (("en", ("## Overviews", "## Site pages")), ("zh-hant", ("### 總覽", "### 站務頁"))):
        for head in heads:
            got = llms_urls(llms, head)
            record(f"llms_txt_url_order_{lang}_{head.strip('# ')}",
                   got is not None and got == sorted(got), f"{got}")

    # 5 OG 枚举双源漂移(site.ts 塞假类型 → checker 报漂移;真实 dist,源级检查)
    ts = SITE / "src" / "data" / "site.ts"
    orig_ts = read(ts)
    try:
        write(ts, re.sub(r"(OG_TYPES\s*=\s*\[)", r"\1'zzz-fake', ", orig_ts))
        r = checker()
        record("checker_og_types_drift_fail", r.returncode == 1 and "OG 枚举双源漂移" in r.stdout,
               f"rc={r.returncode}")
    finally:
        write(ts, orig_ts)

    # 复原自检:源回写后 checker 对真实 dist 回绿
    r = checker()
    record("checker_restored_green", r.returncode == 0, f"rc={r.returncode}")

    print(f"\ns06: {len(passed)} passed, {len(failed)} failed")
    if failed:
        for f in failed:
            print(f"  FAILED: {f}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

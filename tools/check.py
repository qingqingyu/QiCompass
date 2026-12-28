#!/usr/bin/env python3
"""统一检查入口:按改动文件自动跑该跑的检查(映射表源自 CLAUDE.md 各守护栏)。

用法:
  python3 tools/check.py                 # 对比 origin/main 的 merge-base,外加暂存/未暂存/未跟踪
  python3 tools/check.py --base <ref>    # 指定对比基准(默认 origin/main)
  python3 tools/check.py --all           # 不看改动,能自动跑的检查全部跑
  python3 tools/check.py --list          # 只打印「改动路径 → 检查」映射,不执行

每项状态:
  PASS     检查通过
  FAIL     检查失败(失败输出末 40 行附在汇总前)
  NOT-RUN  环境缺东西(注明缺什么、怎么补):不是检查失败,但也不算通过——计入退出码 1
         (缺 backend venv / site/node_modules / site/dist / fontTools 都是这一类;TASK-31.5 起
         site/dist 与「要 import 后端代码的脚本检查」也先做前置判断,不放任脚本因环境缺失
         非零退出而记成 FAIL)
  MANUAL   只能人工做或只能在 macOS 做(打印具体步骤;不影响退出码)

退出码:0 = 无 FAIL / NOT-RUN;1 = 有 FAIL 或 NOT-RUN;2 = 脚本自身错误。
映射表与 CLAUDE.md「项目特定约束」各守护栏一一对应;改守护栏规则须同步改本表
(两条纯流程规则不映射:构建只用 npm run build —— 已内嵌在 site-build 的执行方式里;
动 UI 前必读 DESIGN.md —— 无法自动判定,见 ONBOARDING)。
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

PASS, FAIL, NOT_RUN, MANUAL = "PASS", "FAIL", "NOT-RUN", "MANUAL"


# ---------- 结果与检查定义 ----------

@dataclass
class Result:
    status: str
    detail: str = ""
    output: str = ""  # 失败时保留末 40 行


@dataclass(frozen=True)
class Check:
    check_id: str
    triggers: tuple[str, ...] = ()
    excludes: tuple[str, ...] = ()
    always: bool = False          # 每次都跑(不看触发)
    source: str = ""              # CLAUDE.md 出处(注释用)


# ---------- 纯函数(被 tools/tests/test_check.py 覆盖) ----------

def path_matches(path: str, patterns: tuple[str, ...], excludes: tuple[str, ...] = ()) -> bool:
    """fnmatch 匹配(* 跨 / );exclude 命中即不匹配。"""
    if any(fnmatch.fnmatch(path, e) for e in excludes):
        return False
    return any(fnmatch.fnmatch(path, p) for p in patterns)


def select_check_ids(changed: list[str], checks: tuple[Check, ...]) -> list[str]:
    """改动文件 → 命中的检查 ID(保持注册顺序,去重)。"""
    hit: list[str] = []
    for c in checks:
        if c.always or any(path_matches(p, c.triggers, c.excludes) for p in changed):
            hit.append(c.check_id)
    return hit


# 兼容可选类型注解(真实形态:COMPATIBILITY_RULE_VERSION = 3 / static let … = 3)
_COMPAT_RULE_RE = re.compile(r"COMPATIBILITY_RULE_VERSION\s*(?::[^=\n]+)?=\s*([0-9]+)")
_IOS_RULE_RE = re.compile(r"expectedEngineRuleVersion\s*(?::[^=\n]+)?=\s*([0-9]+)")
_PROMPT_VER_RE = re.compile(r'"([a-z0-9_]+)"\s*:\s*([0-9]+)')


def parse_compat_rule_version(py_text: str) -> int | None:
    m = _COMPAT_RULE_RE.search(py_text)
    return int(m.group(1)) if m else None


def parse_ios_expected_rule_version(swift_text: str) -> int | None:
    m = _IOS_RULE_RE.search(swift_text)
    return int(m.group(1)) if m else None


def parse_prompt_versions(py_text: str) -> dict[str, int]:
    """静态解析 PROMPT_VERSIONS 字面量(只取模块名: 数字 形态的项)。"""
    return {name: int(ver) for name, ver in _PROMPT_VER_RE.findall(py_text)}


def check_rule_version(
    compat_text_now: str, compat_text_base: str,
    swift_text: str, prompts_text: str, prompts_text_base: str,
    tpl_exists=None,
) -> list[str]:
    """引擎规则版本联动(CLAUDE.md「引擎规则版本 × 合盘 prompt 版本联动守护栏」)。
    返回违规清单(空 = 通过)。"""
    problems: list[str] = []
    now = parse_compat_rule_version(compat_text_now)
    base = parse_compat_rule_version(compat_text_base)
    ios = parse_ios_expected_rule_version(swift_text)
    if now is None:
        problems.append("backend/app/models/compatibility.py 解析不到 COMPATIBILITY_RULE_VERSION")
        return problems
    if ios is None:
        problems.append("CompatibilitySnapshotStore.swift 解析不到 expectedEngineRuleVersion")
        return problems
    if now != ios:
        problems.append(f"COMPATIBILITY_RULE_VERSION={now} ≠ iOS expectedEngineRuleVersion={ios}(必须同步 bump)")
    if base is not None and now != base:
        ver_now = parse_prompt_versions(prompts_text)
        ver_base = parse_prompt_versions(prompts_text_base)
        for mod in ("compatibility_free", "compatibility_paid"):
            if ver_now.get(mod, -1) <= ver_base.get(mod, -1):
                problems.append(
                    f"规则版本 bump({base}→{now})但 PROMPT_VERSIONS[{mod!r}] 未比 base 大"
                    f"(base={ver_base.get(mod)} now={ver_now.get(mod)})"
                )
            if tpl_exists is not None:
                for lang in ("zh", "zh-hant", "en"):
                    if ver_now.get(mod, -1) > 0 and not tpl_exists(f"{lang}/{mod}_v{ver_now.get(mod)}.md"):
                        problems.append(f"缺三语模板:backend/app/ai/prompts/{lang}/{mod}_v{ver_now.get(mod)}.md")
    return problems


def check_pbxproj_registrations(new_swift_files: list[str], pbxproj_text: str) -> list[str]:
    """新增 .swift 文件须在 project.pbxproj 出现 ≥4 次(BuildFile/FileReference/Group/Sources)。"""
    problems = []
    for f in new_swift_files:
        name = Path(f).name
        if pbxproj_text.count(name) < 4:
            problems.append(
                f"{f}: 文件名在 ios/QiCompass/QiCompass.xcodeproj/project.pbxproj 只出现 "
                f"{pbxproj_text.count(name)} 次(< 4,漏登记 = 静默不编译)"
            )
    return problems


def check_pbxproj_object_ids(pbxproj_text: str) -> list[str]:
    """对象定义的十六进制 ID(约定 24 位)不得重复:两个分支各自登记新 .swift、登记脚本又
    从同一个号段起算时,合并后两个不同对象会共用一个 ID——文件名出现次数照旧 ≥4,构建却
    静默丢文件(2026-12-15 TASK-35 × TASK-36 合并实测)。长度按 20–32 位抓:仓库里 Xcode
    早期生成的对象有 20 / 23 位的,手工重编号也会少写一位,只认 24 位会漏掉这些对象的撞号。
    大小写:ID 按原字符串比较,不统一大小写——Xcode 把 ID 当普通字符串,…010a 与 …010A
    是两个对象,不算撞号;所以正则收 [0-9A-Fa-f](TASK-38.4:工程里有 16 个带小写字母的
    对象 ID,只认大写时它们之间的撞号查不到)。同一个 ID 出现两次定义,不管注释名是否相同
    都报——同名通常是合并冲突时一段定义留了两份,报「被定义了两次」。"""
    seen: dict[str, str] = {}
    problems = []
    for object_id, name in re.findall(r"^\s*([0-9A-Fa-f]{20,32}) /\* (.*?) \*/ = \{", pbxproj_text, flags=re.M):
        if object_id not in seen:
            seen[object_id] = name
        elif seen[object_id] == name:
            problems.append(f"project.pbxproj 对象 ID {object_id}(「{name}」)被定义了两次")
        else:
            problems.append(
                f"project.pbxproj 对象 ID {object_id} 被「{seen[object_id]}」与「{name}」共用")
    return problems


def check_commit_bodies(commits: list[tuple[str, str]]) -> list[str]:
    """非 merge commit 的 body 必须有 Why: / What: / Impact: 行(半角或全角冒号)。"""
    problems = []
    for sha, body in commits:
        missing = [
            label for label in ("Why", "What", "Impact")
            if not re.search(rf"^{label}[:：]", body, flags=re.MULTILINE)
        ]
        if missing:
            problems.append(f"{sha[:12]}: body 缺 {' / '.join(missing)}:")
    return problems


# ---------- 命令执行 ----------

def run_cmd(cmd: list[str], cwd: Path | None = None, env_extra: dict[str, str] | None = None,
            timeout: int = 3600) -> Result:
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    try:
        proc = subprocess.run(cmd, cwd=str(cwd or ROOT), capture_output=True, text=True,
                              timeout=timeout, env=env)
    except FileNotFoundError as e:
        return Result(NOT_RUN, f"命令不存在:{cmd[0]}({e})")
    except OSError as e:  # 权限 / 目录不存在等:同样是环境缺东西,不是检查结论
        return Result(NOT_RUN, f"命令无法执行:{cmd[0]}({e})")
    except subprocess.TimeoutExpired:
        return Result(FAIL, f"超时({timeout}s):{' '.join(cmd)}")
    out = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode == 0:
        return Result(PASS, detail=out.strip().splitlines()[-1] if out.strip() else "")
    return Result(FAIL, f"exit={proc.returncode}: {' '.join(cmd)}", output=out)


def venv_cmd_or_notrun() -> tuple[list[str] | None, Result | None]:
    """backend venv 命令;缺失时返回 (None, NOT-RUN 结果),在则 (命令, None)。"""
    from backend_python import backend_python_cmd
    try:
        return backend_python_cmd(), None
    except ValueError as e:
        return None, Result(
            NOT_RUN, f"backend venv 不可用({e});补法:cd backend && python3 -m venv .venv && "
                     ".venv/bin/pip install -r requirements.txt")


TAIL = 40


def _tail(text: str, n: int = TAIL) -> str:
    lines = text.splitlines()
    return "\n".join(lines[-n:])


# ---------- 各检查实现(返回 Result) ----------

def site_node_modules_missing() -> bool:
    """site/node_modules 不存在,或目录在但一个包都没装。

    空壳是真实会出现的:`npm run build` 的 prebuild 钩子(site/scripts/
    invalidate-render-cache.mjs)在 node_modules/.astro/ 下写渲染缓存指纹,依赖没装
    时跑一次 build 就会留下只含 .astro 的 node_modules(TASK-31.5 实测)。只判目录
    存在会把这种状态放行成「astro: command not found」的 FAIL。
    """
    node_modules = ROOT / "site" / "node_modules"
    if not node_modules.is_dir():
        return True
    # 一个非隐藏条目都没有 = 一个包都没装(包目录不以 . 开头;隐藏项只有 .bin / 缓存壳)
    return all(entry.name.startswith(".") for entry in node_modules.iterdir())


def site_node_modules_or_notrun() -> Result | None:
    """site/node_modules 不可用 → NOT-RUN 结果;可用则 None(build / launch / node 测试共用)。"""
    if site_node_modules_missing():
        return Result(
            NOT_RUN, "site/node_modules 缺失或没有装任何包;补法:cd site && npm ci")
    return None


def site_dist_or_notrun() -> Result | None:
    """site/dist 缺失 → NOT-RUN 结果;在则 None(seo 测试 / OG 字体校验读构建产物)。"""
    if not (ROOT / "site" / "dist").is_dir():
        return Result(NOT_RUN, "site/dist 缺失;补法:cd site && npm run build(或与 site-build 同批跑)")
    return None


def backend_venv_or_notrun() -> Result | None:
    """backend venv 缺失 → NOT-RUN 结果;在则 None。

    要 import 后端代码的检查脚本(check_prompt_sync / check_term_sync / check_sku_sync /
    gen_swift_contracts --check)在 venv 缺失时各自非零退出;它们由 tools/backend_python.py
    定位 venv,这里用同一个入口先判,环境缺失报 NOT-RUN 而不是 FAIL。
    """
    return venv_cmd_or_notrun()[1]


def run_backend_tests() -> Result:
    venv, notrun = venv_cmd_or_notrun()
    if notrun is not None:
        return notrun
    return run_cmd([*venv, "-m", "pytest", "-q"], cwd=ROOT / "backend", timeout=3600)


def run_template_parity() -> Result:
    venv, notrun = venv_cmd_or_notrun()
    if notrun is not None:
        return notrun
    return run_cmd(
        [*venv, "-m", "pytest", "-q", "tests/test_i18n.py::TestZhHantTemplateFileParity"],
        cwd=ROOT / "backend", timeout=600,
    )


def current_template_names(prompts_py_text: str) -> set[str]:
    """从 prompts.py 的 PROMPT_VERSIONS 字面量解出「现役模板文件名」全集(三语共用)。

    用 ast 取模块级的 `PROMPT_VERSIONS: dict[str, int] = {...}` 注解赋值并 literal_eval
    (纯 stdlib;不 import backend——无 venv 也能跑,注释里的花括号 / 行尾逗号也不怕)。
    daily_fortune_image 无 .md(插画 prompt 由 image_prompt.py 拼装);
    daily_fortune_unknown_hour 是 daily_fortune 的降级变体,共用其版本号。
    解析不出来显式抛 ValueError(字面量形状变了须同步本函数),不猜。
    """
    for node in ast.parse(prompts_py_text).body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) \
                and node.target.id == "PROMPT_VERSIONS":
            versions = ast.literal_eval(node.value)
            break
    else:
        raise ValueError("prompts.py 里找不到模块级 `PROMPT_VERSIONS: dict[str, int] = {...}`(字面量形状变了?须同步 current_template_names)")
    if (not isinstance(versions, dict) or not versions or "daily_fortune" not in versions
            or not all(isinstance(v, int) for v in versions.values())):
        raise ValueError(f"PROMPT_VERSIONS 形状异常(须是非空 {{模块名: int}} 且含 daily_fortune):{versions!r}")
    names = {f"{m}_v{v}.md" for m, v in versions.items() if m != "daily_fortune_image"}
    names.add(f"daily_fortune_unknown_hour_v{versions['daily_fortune']}.md")
    return names


def stale_template_files(prompts_root: Path, current: set[str], languages=("zh", "zh-hant", "en")) -> list[str]:
    """返回目录里「不是现役版本」的模板文件(相对 prompts_root);现役文件三语缺一也算进去。"""
    stale: list[str] = []
    for lang in languages:
        for f in sorted((prompts_root / lang).glob("*.md")):
            if f.name not in current:
                stale.append(f"{lang}/{f.name}")
        for name in sorted(current):
            if not (prompts_root / lang / name).exists():
                stale.append(f"{lang}/{name} (现役文件缺失)")
    return stale


def run_template_current() -> Result:
    """D2(2026-12-04 拍板):模板目录只允许现役版本。"""
    prompts_root = ROOT / "backend" / "app" / "ai" / "prompts"
    try:
        current = current_template_names(
            (ROOT / "backend" / "app" / "ai" / "prompts.py").read_text(encoding="utf-8"))
        stale = stale_template_files(prompts_root, current)
    except (OSError, ValueError, SyntaxError) as e:  # SyntaxError:prompts.py 语法坏(ast.parse)
        return Result(FAIL, f"模板目录检查自身失败:{e}")
    if stale:
        return Result(FAIL, "非现役 / 缺失的模板文件(改模板请 git mv 到新版本号,旧文件不留目录):\n  "
                      + "\n  ".join(stale))
    return Result(PASS, f"模板目录只含现役版本({len(current)} × 3 语)")


def run_prompt_sync() -> Result:
    notrun = backend_venv_or_notrun()
    if notrun is not None:
        return notrun
    return run_cmd([sys.executable, "tools/check_prompt_sync.py"])


def run_evalkit_dry() -> Result:
    venv, notrun = venv_cmd_or_notrun()
    if notrun is not None:
        return notrun
    with tempfile.TemporaryDirectory(prefix="check-evalkit-") as td:
        return run_cmd(
            [*venv, "-m", "evalkit.runner", "--dry-run", "--output-dir", td],
            cwd=ROOT / "backend", env_extra={"JWT_SECRET_KEY": "check-py-dry-run"},
            timeout=1200,
        )


def run_term_sync(changed: list[str]) -> Result:
    notrun = backend_venv_or_notrun()
    if notrun is not None:
        return notrun
    r = run_cmd([sys.executable, "tools/check_term_sync.py"])
    if r.status == FAIL:
        return r
    if any(fnmatch.fnmatch(p, "site/src/data/terms.json") for p in changed):
        r2 = run_cmd([sys.executable, "tools/export_site_terms.py"])
        if r2.status == FAIL:
            return Result(FAIL, "export_site_terms 重导出失败", output=r2.output)
        diff = run_cmd(["git", "diff", "--exit-code", "--", "site/src/data/terms.json"])
        if diff.status == FAIL:
            return Result(FAIL, "terms.json 与 backend 术语表不一致(export 后有 diff)", output=diff.output)
    return r


def run_sku_sync() -> Result:
    notrun = backend_venv_or_notrun()
    if notrun is not None:
        return notrun
    return run_cmd([sys.executable, "tools/check_sku_sync.py"])


def run_swift_contracts() -> Result:
    # iOS 生成区(BaziTerms / EntitlementDTOs / ModuleDefinitions)与后端单一来源一致:
    # 重跑生成无 diff;venv 缺失由 check.py 报 NOT-RUN(脚本自身仍退出 2,不静默 PASS)
    notrun = backend_venv_or_notrun()
    if notrun is not None:
        return notrun
    return run_cmd([sys.executable, "tools/gen_swift_contracts.py", "--check"])


def run_context_assembly() -> Result:
    venv, notrun = venv_cmd_or_notrun()
    if notrun is not None:
        return notrun
    # 组装器 prompt 快照 parity(D6 起唯一字节锚)+ D4 B1 birth 路径安全面
    # + 链翻译真实流程 + 线上=评测机 parity(章节 prompt 唯一实现,32.1)
    return run_cmd([*venv, "-m", "pytest", "-q",
                    "tests/test_context_assembler.py",
                    "tests/test_interpret_server_context.py",
                    "tests/test_translate_birth_chain.py",
                    "tests/test_prompt_parity_online_evalkit.py"],
                   cwd=ROOT / "backend", timeout=900)


def run_rule_version(base: str) -> tuple[Result, bool]:
    """返回 (结果, 是否需要 MANUAL 提醒跑 evalkit 真实 run)。"""
    compat_path = ROOT / "backend" / "app" / "models" / "compatibility.py"
    swift_hits = list((ROOT / "ios").rglob("CompatibilitySnapshotStore.swift"))
    prompts_path = ROOT / "backend" / "app" / "ai" / "prompts.py"
    if not swift_hits:
        return Result(FAIL, "找不到 CompatibilitySnapshotStore.swift"), False
    try:
        compat_now = compat_path.read_text(encoding="utf-8")
        swift_now = swift_hits[0].read_text(encoding="utf-8")
        prompts_now = prompts_path.read_text(encoding="utf-8")
        compat_base = git_show(f"{base}:backend/app/models/compatibility.py")
        prompts_base = git_show(f"{base}:backend/app/ai/prompts.py")
    except (OSError, subprocess.CalledProcessError) as e:
        return Result(FAIL, f"读取规则版本源失败:{e}"), False
    tpl_dir = ROOT / "backend" / "app" / "ai" / "prompts"
    problems = check_rule_version(
        compat_now, compat_base, swift_now, prompts_now, prompts_base,
        tpl_exists=lambda rel: (tpl_dir / rel).exists(),
    )
    bumped = parse_compat_rule_version(compat_now) != parse_compat_rule_version(compat_base)
    if problems:
        return Result(FAIL, "; ".join(problems)), bumped
    return Result(PASS, "规则版本联动一致" + ("(检测到 bump)" if bumped else "")), bumped


def run_city_db(changed: list[str]) -> Result:
    cache = ROOT / "tools" / "city-data" / "cache"
    if not cache.is_dir() or not any(cache.iterdir()):
        return Result(
            NOT_RUN,
            "GeoNames 原始 dump 缺失(tools/city-data/cache/ 为空,gitignore 不入库);"
            "补法:手动跑一次 python3 tools/build_city_db.py 让它下载,或从主仓拷 cache/",
        )
    rebuild_inputs = ("tools/build_city_db.py", "tools/city-data/**", "**/cities.sqlite")
    if any(fnmatch.fnmatch(p, pat) for p in changed for pat in rebuild_inputs):
        r = run_cmd([sys.executable, "tools/build_city_db.py"])
        if r.status == FAIL:
            return Result(FAIL, "build_city_db 重建失败", output=r.output)
        diff = run_cmd(["git", "diff", "--exit-code", "--", "ios/QiCompass/QiCompass/Resources/cities.sqlite",
                        "tools/city-data/manifest.json"])
        if diff.status == FAIL:
            return Result(FAIL, "重建产物与入库版本不一致(数据或脚本变更未走全管线)", output=diff.output)
    r1 = run_cmd([sys.executable, "tools/check_city_db.py"])
    if r1.status == FAIL:
        return r1
    return run_cmd([sys.executable, "tools/check_golden_queries.py"])


def run_site_build() -> Result:
    notrun = site_node_modules_or_notrun()
    if notrun is not None:
        return notrun
    r = run_cmd(["npm", "run", "build"], cwd=ROOT / "site", timeout=1800)
    if r.status == FAIL:
        return Result(FAIL, "cd site && npm run build 失败", output=r.output)
    # npm 不在 PATH 等:run_cmd 报 NOT-RUN,原样返回。不能接着跑 check_site_content——
    # 它读的是构建产物,build 没跑时读到的是旧 dist(假 PASS)或没有 dist(假 FAIL)
    if r.status != PASS:
        return r
    # check_site_content 读构建产物,必须在 build 之后(官网内容守护栏)
    return run_cmd([sys.executable, "tools/check_site_content.py"])


def run_site_launch() -> Result:
    # test_launch.py 里有用例要跑 astro 构建,test_*.test.mjs 依赖 node_modules 里的包
    notrun = site_node_modules_or_notrun()
    if notrun is not None:
        return notrun
    r1 = run_cmd(["node", "--test", "site/tests/launch.test.mjs"])
    if r1.status == FAIL:
        return Result(FAIL, "node --test launch.test.mjs 失败", output=r1.output)
    if r1.status != PASS:  # node 不在 PATH:环境缺失,不落成后面 test_launch.py 的 FAIL
        return r1
    return run_cmd([sys.executable, "-I", "site/tests/test_launch.py"])


def run_site_future() -> Result:
    return run_cmd([sys.executable, "-I", "site/tests/test_content_future.py"])


def run_site_compat_unique() -> Result:
    # 独有正文 / 配对 slug 两条检查的负向夹具(纯 stdlib,不需要 node_modules 与 dist)
    return run_cmd([sys.executable, "-I", "site/tests/test_compat_unique.py"])


def run_site_zodiac_pages() -> Result:
    # 生肖类检查的负向夹具(TASK-46.2 地支链接口径 / 46.4 年份页事实对照 + 生肖页独有正文;
    # 纯 stdlib,不需要 node_modules 与 dist)
    return run_cmd([sys.executable, "-I", "site/tests/test_zodiac_pages.py"])


def run_site_zodiac_pair_unique() -> Result:
    # 生肖配对页(TASK-47)的独有正文 / 链接正序 / frontmatter 正序三条检查的负向夹具
    # (纯 stdlib,不需要 node_modules 与 dist)
    return run_cmd([sys.executable, "-I", "site/tests/test_zodiac_pair_pages.py"])


def run_site_programmatic_data() -> Result:
    # site/src/data/{compat-pairs,zodiac,zodiac-pairs}.json 与 backend 重算结果逐字节一致(export_site_
    # programmatic.py --check,逐类;TASK-37.1 挂进来,TASK-46.1 改成通用项名并加 zodiac
    # 类,TASK-47 加 zodiac-pairs 类——不挂进来的话手改 JSON / 改 backend 表后统一入口照样全绿)。脚本经
    # backend_python.py 定位 venv,缺失时自身非零退出——这里先判,环境缺失报 NOT-RUN 而不是 FAIL
    notrun = backend_venv_or_notrun()
    if notrun is not None:
        return notrun
    return run_cmd([sys.executable, "tools/export_site_programmatic.py", "--check"])


def run_site_cities_data() -> Result:
    # 官网城市子集 site/src/data/{cities,site-countries}.json 与 cities.sqlite + 四张静态表
    # (capitals / admin1_en / countries_zh_hant / countries_zh)重算一致(export_site_cities.py
    # --check;TASK-45.2 挂进来——不挂的话手改 JSON / 重建城市库后统一入口照样全绿)。
    # 纯标准库脚本,不需要 backend venv;-I 下脚本自己把 tools/ 垫进 sys.path
    return run_cmd([sys.executable, "-I", "tools/export_site_cities.py", "--check"])


def run_site_faq_ids() -> Result:
    # faq 固定 id(TASK-39.1):checker 规则 2b 的负向夹具 + 生成脚本的幂等 / 报错用例
    # (纯 stdlib,不需要 node_modules 与 dist)
    return run_cmd([sys.executable, "-I", "site/tests/test_faq_ids.py"])


def run_site_seo_tests() -> Result:
    # test_s06.py 在 dist 不存在时打印 SKIP 后以 0 退出(它也会被单独调用,该行为保留);
    # 这里什么都没跑,不能算通过
    notrun = site_dist_or_notrun()
    if notrun is not None:
        return notrun
    return run_cmd([sys.executable, "-I", "site/tests/test_s06.py"])


def run_site_glyph_tests() -> Result:
    # check_site_glyphs 规则 5–9 的负向夹具(site/tests/test_glyphs_*.py)+ 繁体分片工具的单元测试
    # (test_tc_font_slices.py,TASK-48):多数用例读真实 dist 与字体产物,dist 不存在时那些脚本
    # 打印 SKIP 以 0 退出——不能算通过
    notrun = site_dist_or_notrun()
    if notrun is not None:
        return notrun
    tests = sorted((ROOT / "site" / "tests").glob("test_glyphs_*.py"))
    tests.append(ROOT / "site" / "tests" / "test_tc_font_slices.py")
    missing = [t for t in tests if not t.is_file()]
    if missing:
        return Result(FAIL, "缺测试文件:" + ", ".join(str(t.relative_to(ROOT)) for t in missing))
    failed: list[str] = []
    output: list[str] = []
    for t in tests:
        r = run_cmd([sys.executable, "-I", str(t.relative_to(ROOT))], timeout=600)
        if r.status != PASS:
            failed.append(f"{t.relative_to(ROOT)}: {r.status} {r.detail}")
            output.append(f"--- {t.relative_to(ROOT)} ---\n{r.output}")
    if failed:
        return Result(FAIL, "; ".join(failed), output="\n".join(output))
    return Result(PASS, f"{len(tests)} 个测试脚本全绿({', '.join(t.name for t in tests)})")


def run_site_og_fonts() -> Result:
    probe = subprocess.run([sys.executable, "-c", "import fontTools"], capture_output=True)
    if probe.returncode != 0:
        return Result(NOT_RUN, "缺 fontTools;补法:pip install fonttools(或用 backend venv 跑本检查)")
    # build_site_fonts --verify 按构建产物取字,dist 不存在时脚本自身报错
    notrun = site_dist_or_notrun()
    if notrun is not None:
        return notrun
    r1 = run_cmd([sys.executable, "tools/build_site_fonts.py", "--verify"])
    if r1.status == FAIL:
        return Result(FAIL, "build_site_fonts --verify 失败", output=r1.output)
    return run_cmd([sys.executable, "tools/build_site_og.py", "--check"])


def run_site_node_tests() -> Result:
    notrun = site_node_modules_or_notrun()
    if notrun is not None:
        return notrun
    # 显式展开文件列表:node --test 的目录参数在 Node 23 会按模块解析而报
    # MODULE_NOT_FOUND,不依赖各版本 glob 支持
    tests = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "site" / "tests").glob("*.test.mjs"))
    if not tests:
        return Result(FAIL, "site/tests/ 下没有 *.test.mjs")
    return run_cmd(["node", "--test", *tests], timeout=600)


def run_songti() -> Result:
    probe = subprocess.run([sys.executable, "-c", "import fontTools"], capture_output=True)
    if probe.returncode != 0:
        return Result(NOT_RUN, "缺 fontTools;补法:pip install fonttools")
    return run_cmd([sys.executable, "tools/build_songti_fonts.py", "--verify"])


def run_ios_solar_terms() -> Result:
    # iOS 节气表(引导日期弹层「实时读出三柱」的查表数据,2026-12-28):SolarTermTable.swift 与
    # lunar_python 重算结果逐字节一致(export_ios_solar_terms.py --check,自带 749 个抽样日与
    # lunar_python 直排比对的自检)。不挂进来的话手改生成物 / 改了范围后统一入口照样全绿。
    # 脚本经 backend_python.py 定位 venv,缺失时自身非零退出——这里先判,环境缺失报 NOT-RUN
    notrun = backend_venv_or_notrun()
    if notrun is not None:
        return notrun
    return run_cmd([sys.executable, "tools/export_ios_solar_terms.py", "--check"])


def run_zodiac_chip_icons() -> Result:
    # 生肖 chip 小图标 = 512px 原图加粗后缩小的导出产物:重算比对,拦手改小图与换了原图忘记重跑
    # (2026-12-25)。纯标准库脚本,不需要 backend venv
    return run_cmd([sys.executable, "-I", "tools/build_zodiac_chip_icons.py", "--check"])


def run_pbxproj(base: str, changed: list[str]) -> Result:
    new_files = new_swift_files(base, changed)
    pbx = ROOT / "ios" / "QiCompass" / "QiCompass.xcodeproj" / "project.pbxproj"
    if not pbx.exists():
        if not new_files:
            return Result(PASS, "无新增 .swift 文件")
        return Result(FAIL, f"找不到 {pbx.relative_to(ROOT)}")
    pbx_text = pbx.read_text(encoding="utf-8")
    # 撞号与「有没有新增文件」无关(合并后的基准下可能一个新文件都算不出),恒查
    problems = check_pbxproj_object_ids(pbx_text)
    if not new_files:
        if problems:
            return Result(FAIL, "; ".join(problems))
        return Result(PASS, "无新增 .swift 文件;对象 ID 无重复")
    problems += check_pbxproj_registrations(new_files, pbx_text)
    if problems:
        return Result(FAIL, "; ".join(problems))
    return Result(PASS, f"{len(new_files)} 个新 .swift 文件登记齐全;对象 ID 无重复")


def parse_commit_log(stdout: str) -> list[tuple[str, str]]:
    """`git log --format=%H%x00%B%x01` 的输出 → [(sha, body)]。

    每条 commit 以 \x01 结尾;sha 与正文(标题 + body)以 \x00 分隔。
    """
    commits: list[tuple[str, str]] = []
    for chunk in stdout.split("\x01"):
        chunk = chunk.lstrip("\n")
        if not chunk.strip():
            continue
        sha, _, body = chunk.partition("\x00")
        commits.append((sha, body))
    return commits


def run_commit_format(base: str, cwd: Path | None = None) -> Result:
    """base..HEAD 的非 merge commit,body 必须三段式。

    直接 subprocess.run 取完整 stdout:run_cmd 成功时只保留输出的最后一行
    (detail),拿不到 commit 列表——此前本检查因此恒报「无新 commit」(TASK-31.5)。
    cwd 参数给单测指向临时 git 仓库;默认是仓库根。
    git 命令不存在是环境缺失(NOT-RUN,与 run_cmd 同口径);git log 非零退出仍是 FAIL。
    """
    cmd = ["git", "log", "--no-merges", "--format=%H%x00%B%x01", f"{base}..HEAD"]
    try:
        proc = subprocess.run(cmd, cwd=str(cwd or ROOT), capture_output=True, text=True)
    except FileNotFoundError as e:
        return Result(NOT_RUN, f"git 命令不存在,提交格式未检查({e})")
    except OSError as e:
        return Result(FAIL, f"git log {base}..HEAD 无法执行({e})")
    if proc.returncode != 0:
        return Result(FAIL, f"git log {base}..HEAD 失败(基准不可用?)",
                      output=(proc.stdout or "") + (proc.stderr or ""))
    commits = parse_commit_log(proc.stdout or "")
    if not commits:
        return Result(PASS, "无新 commit")
    problems = check_commit_bodies(commits)
    if problems:
        return Result(FAIL, "; ".join(problems))
    return Result(PASS, f"{len(commits)} 个 commit 三段式齐全")


def run_check_self() -> Result:
    # cwd=tools:test_check.py 顶层 `import check` 才能解析(文件本身在 tools/)
    return run_cmd([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                   cwd=ROOT / "tools", timeout=600)


# ---------- git 辅助 ----------

def git_show(ref_path: str) -> str:
    proc = subprocess.run(["git", "show", ref_path], capture_output=True, text=True, check=True)
    return proc.stdout


def default_base() -> str:
    proc = subprocess.run(["git", "rev-parse", "--verify", "origin/main"], capture_output=True, text=True)
    if proc.returncode != 0:
        print("FAIL(脚本自身错误):origin/main 不存在(未 fetch?);用 --base <ref> 指定基准",
              file=sys.stderr)
        sys.exit(2)
    merge = subprocess.run(["git", "merge-base", "HEAD", "origin/main"], capture_output=True, text=True, check=True)
    return merge.stdout.strip()


def _git_lines(args: list[str]) -> set[str]:
    proc = subprocess.run(args, capture_output=True, text=True, check=True)
    return {line.strip() for line in proc.stdout.splitlines() if line.strip()}


def collect_changed(base: str) -> list[str]:
    """base..HEAD 的改动 + 工作区(暂存/未暂存/未跟踪)。"""
    files: set[str] = set()
    for args in (
        ["git", "diff", "--name-only", f"{base}..HEAD"],
        ["git", "diff", "--name-only", "HEAD"],            # 未暂存 + 已暂存(vs HEAD)
        ["git", "ls-files", "--others", "--exclude-standard"],  # 未跟踪
    ):
        files.update(_git_lines(args))
    return sorted(files)


def filter_new_swift_files(changed: list[str], added: set[str]) -> list[str]:
    """changed ∩ added 中 的 ios/**/*.swift(纯函数,供单测)。"""
    return [p for p in changed if p in added and fnmatch.fnmatch(p, "ios/**/*.swift")]


def new_swift_files(base: str, changed: list[str]) -> list[str]:
    """相对 base 新增(而非修改)的 ios/**/*.swift。

    新增有三种形态,都要算:已提交(base..HEAD 的 A)、已暂存(--cached 的 A)、
    未跟踪(ls-files --others)。只看已提交 = 提交前跑检查永远看不到刚新建的文件,
    pbxproj 检查在最需要它的时刻恒 PASS。"""
    added: set[str] = set()
    for args in (
        ["git", "diff", "--name-only", "--diff-filter=A", f"{base}..HEAD"],
        ["git", "diff", "--name-only", "--diff-filter=A", "--cached"],
        ["git", "ls-files", "--others", "--exclude-standard"],
    ):
        added.update(_git_lines(args))
    return filter_new_swift_files(changed, added)


# ---------- 检查注册表(映射表;顺序即执行顺序) ----------

CHECKS: tuple[Check, ...] = (
    # tools/regen_prompt_snapshots.py:合盘快照重生成脚本,它的唯一回归(脚本产出 = 仓库快照逐字节)
    # 是 backend 用例 tests/test_prompt_snapshot_regen.py——改脚本本身也要跑到它
    Check("backend-tests", ("backend/**", "tools/regen_prompt_snapshots.py"),
          ("backend/evalkit/runs/**",), source="全局"),
    Check("prompt-sync", (
        "backend/app/ai/prompts.py", "backend/app/ai/prompts/**", "backend/app/module_registry.py",
        "backend/app/context_assembler.py",  # 服务端组装器输出键须覆盖 REQUIRED_FIELDS(规则 1)
        "ios/**/ModuleDefinitions.swift",
        "tmp/promo-site/context_builder.py", "tmp/promo-site/v1_chain.py",
        "tools/check_prompt_sync.py",  # 改检查脚本本身也要跑它(覆盖面回归在 tools/tests)
    ), source="prompt 一致性(组装器 / promo / iOS 模块清单)"),
    Check("template-parity", ("backend/app/ai/prompts.py", "backend/app/ai/prompts/**"),
          source="三语模板同步"),
    Check("template-current", ("backend/app/ai/prompts.py", "backend/app/ai/prompts/**"),
          source="模板目录只留现役版本(D2)"),
    Check("evalkit-dry", ("backend/app/ai/prompts.py", "backend/app/ai/prompts/**", "backend/evalkit/**"),
          source="Prompt 回归(冒烟)"),
    Check("evalkit-real", ("backend/app/ai/prompts/*/m[0-7]_*.md", "backend/app/ai/prompts.py"),
          source="Prompt 回归(真实 run)"),
    # 去 AI 味风格采样(2026-12-21):合盘 / 问事模板改动要看文风指标的前后对比 + 用户盲评,
    # 真实 API 花钱,只能人工跑;检测器只是信号不是门禁(plan D4),不进自动检查
    Check("style-sample-manual",
          ("backend/app/ai/prompts/*/compatibility_*.md", "backend/app/ai/prompts/*/daily_ask_*.md"),
          source="去 AI 味风格采样(真实 API,人工)"),
    Check("term-sync", (
        "backend/app/engine/term_translations.py", "ios/**/BaziTerms.swift", "site/src/data/terms.json",
        "tools/check_term_sync.py", "tools/export_site_terms.py",  # 检查 / 导出脚本本身
    ), source="三语术语同步 + 官网内容(术语条目)"),
    Check("sku-sync", (
        "backend/app/models/entitlement.py", "ios/**/PurchaseManager.swift",
        "ios/**/EntitlementDTOs.swift", "ios/**/PaywallViewModel.swift",
        "tools/check_sku_sync.py",  # 检查脚本本身
    ), source="SKU→module 映射"),
    Check("swift-contracts", (
        "tools/gen_swift_contracts.py",
        "ios/**/BaziTerms.swift", "ios/**/EntitlementDTOs.swift", "ios/**/ModuleDefinitions.swift",
        # 后端单一来源:术语表 / SKU→module / 章节模块清单与链式字段
        "backend/app/engine/term_translations.py", "backend/app/models/entitlement.py",
        "backend/app/module_registry.py", "backend/app/ai/prompts.py",
    ), source="iOS 常量生成区与后端一致(D6)"),
    Check("context-assembly", (
        "backend/app/context_assembler.py", "backend/app/api/interpret/**",
        "backend/app/api/bazi.py", "backend/app/api/compatibility.py", "backend/app/api/daily_fortune.py",
        "backend/app/api/daily_ask.py",  # 问事窗同走 birth 重算组装
        "backend/app/api/public_chart.py",  # 官网公开排盘同走 compute_chart(TASK-45.1)
        "backend/app/module_registry.py",  # 模块族归属(family)从注册表派生
        "backend/app/models/interpret.py",  # birth_shape_check
        "backend/tests/fixtures/prompt_snapshots/**",  # 合盘 / 每日 prompt 字节锚(D6)
    ), source="D4 B1 服务端组装(hash 即绑定)"),
    Check("rule-version", always=True, source="引擎规则版本联动"),
    Check("city-db", (
        "tools/build_city_db.py", "tools/city-data/**", "**/cities.sqlite", "ios/**/CitySearchEngine.swift",
    ), source="城市数据库"),
    Check("site-build", (
        "site/**", "tools/check_site_*.py", "tools/build_site_*.py", "tools/export_site_*.py",
    ), source="官网内容 + 官网 SEO"),
    Check("site-launch", (
        "site/src/data/launch.mjs", "site/src/data/launch.json",
        "site/tests/fixtures/launch-cases.json", "tools/check_site_content.py",
        # reachability.mjs = isReachable 单一数据层(出链 / 灰显的判定源);test_launch.py
        # 经 astro build 断言出链结果,改它不跑 = 灰显逻辑没人验(TASK-38 总 review)
        "site/src/data/reachability.mjs",
        "site/tests/test_launch.py",  # 改测试本身也跑它(与「改检查脚本跑该检查」同口径)
    ), source="官网内容(上线开关)"),
    Check("site-future", ("site/src/content/**", "tools/check_site_content.py",
                          "site/tests/test_content_future.py"),
          source="官网内容(规划路由)"),
    Check("site-faq-ids", ("tools/add_faq_ids.py", "site/tests/test_faq_ids.py",
                           "tools/check_site_content.py",
                           # faq id 的正则 / 上限在 content.config.ts / checker / 生成脚本 /
                           # 渲染前校验 lib/faq-anchor.mjs 各有一份,test_faq_ids.py 锁四份相等
                           # + 页面代码里手写 id 的双胞胎一致(首页 / 支持页的 faq 数组在
                           # pages/*.astro;排盘器页 / 日主查询页的在 TASK-45.3 / 45.4 起搬进
                           # components/{CalculatorPage,DayMasterCalculatorPage}.astro 的 PAGE 表,
                           # 测试 L' 组读的就是这两个文件——只登记 pages/*.astro 时改它们不触发)
                           "site/src/content.config.ts", "site/src/lib/faq-anchor.mjs",
                           "site/src/pages/*.astro",
                           "site/src/components/CalculatorPage.astro",
                           "site/src/components/DayMasterCalculatorPage.astro",
                           # 锚点前缀 faq- / 答案框 in-short 在 check_site_seo.py 是镜像字面量
                           # (stdlib 脚本 import 不了 mjs),同一测试锁它等于 faq-anchor.mjs;
                           # A–F / I 各组用例全读 fixtures/content,改夹具也要跑
                           "tools/check_site_seo.py", "site/tests/fixtures/content/**"),
          source="官网内容(faq 固定 id:规则 2b 负向夹具 + 生成脚本 + TS/Python/MJS 口径锁)"),
    Check("site-compat-unique", (
        "tools/check_site_content.py", "site/src/content/compatibility/**",
        "site/tests/test_compat_unique.py",
    ), source="官网内容(合盘配对页:独有正文 + 配对 slug)"),
    Check("site-zodiac-pages", (
        "tools/check_site_content.py",  # 规则 11(地支链接口径)与 46.4 两条检查都在 checker 里
        "site/tests/test_zodiac_pages.py",
        # 46.4:生肖页独有正文(UNIQUE_BODY_COLLECTIONS 含 zodiac)/ 年份页 yearPillar·startsAt·
        # endsAt 对照 zodiac.json yearPages——改内容或改数据都要跑负向夹具
        "site/src/content/zodiac/**", "site/src/content/zodiac-year/**", "site/src/data/zodiac.json",
        # 拼音表由 terms.json earthlyBranches 的 en 译名推导,改了要跑
        "site/src/data/terms.json",
        # TASK-46 × TASK-47 集成:夹具走 checker --dir 的完整 main(),同一次会加载 zodiac-pairs.json
        # (生肖配对的正序表 / 规划路由;结构不对 → exit 2,全部用例连带红),改它也要跑
        "site/src/data/zodiac-pairs.json",
    ), source="官网内容(生肖页:地支链接口径 + 年份页事实对照 + 独有正文)"),
    Check("site-zodiac-pair-unique", (
        "tools/check_site_content.py", "site/src/content/zodiac-compatibility/**",
        "site/tests/test_zodiac_pair_pages.py",
        # 夹具用的生肖网址段(rat / ox / horse / goat / pig)与正序规则取自真实的 zodiac-pairs.json:
        # 重导出换了网址段,夹具本身还成不成立要靠这组负向夹具验(site-build 只验正文)
        "site/src/data/zodiac-pairs.json",
        # TASK-46 × TASK-47 集成:独有正文的生肖名遮盖统一取 zodiac.json animals[](case B 三页只换
        # 生肖名 → 遮盖后全同),夹具走 main() 也加载它;只改 zodiac.json(改生肖名)同样要跑
        "site/src/data/zodiac.json",
    ), source="官网内容(生肖配对页:独有正文 + 链接正序 + frontmatter 正序)"),
    Check("site-programmatic-data", (
        "tools/export_site_programmatic.py",
        "site/src/data/compat-pairs.json", "site/src/data/zodiac.json", "site/src/data/zodiac-pairs.json",
        # compat-pairs.json 的输入:backend 十神 / 五行表与日主关系、天干顺序、天干 slug
        # zodiac.json 的输入:生肖名表与年柱干支(pillars.py)、两支关系(branch_relations.py)、
        # 好朋友 / 需磨合与纳音译名键(terms.json)、lunar_python 节气表与纳音表(库版本锁在 requirements)
        # zodiac-pairs.json(TASK-47)的输入:同上的 pillars.py / branch_relations.py / terms.json
        "backend/app/engine/pillars.py", "backend/app/engine/compatibility.py",
        "backend/app/engine/branch_relations.py",
        "site/src/lib/daymaster.mjs", "site/src/data/terms.json",
    ), source="官网数据(compat-pairs.json / zodiac.json / zodiac-pairs.json 与 backend 重算一致)"),
    Check("site-cities-data", (
        "tools/export_site_cities.py",
        "site/src/data/cities.json", "site/src/data/site-countries.json",
        # 输入:城市库(ios bundle 内产物)+ 四张静态表(首都 / 一级行政区英文名 / 国家繁体名 /
        # 国家简英文名)——任一改了都要重算比对;网页搜索逻辑(city-search.mjs)不在这里,
        # 由 site-node-tests 的金标准测试兜
        "**/cities.sqlite", "tools/city-data/capitals.tsv", "tools/city-data/admin1_en.tsv",
        "tools/city-data/countries_zh_hant.tsv", "tools/city-data/countries_zh.tsv",
    ), source="官网数据(城市子集 cities.json / site-countries.json 与城市库重算一致)"),

    Check("site-seo-tests", (
        "tools/check_site_seo.py", "site/scripts/gen-sitemap.mjs", "site/scripts/gen-pair-redirects.mjs",
        "site/scripts/gen-llms.mjs", "site/src/lib/sections.mjs",  # llms.txt / llms-full.txt 构建时生成(TASK-39.4)
        # 两个生成脚本共用的 slug ↔ 天干表(daymaster.mjs stemSlugRanks)与 llms 条目顺序规则
        # (section-order.mjs,TASK-42.2):改了不跑 test_s06 = 排序 / 认不出 slug 的报错没人验
        "site/src/lib/daymaster.mjs", "site/src/lib/section-order.mjs",
        "site/public/robots.txt", "site/src/data/site.ts",
        # 官网 SEO 守护栏:动了上述任一须 test_s06.py 全绿;只改 test_s06.py 自己
        # 也要跑它(此前只被 site-build 兜底,而 site-build 并不跑它;TASK-38 总 review)
        "site/tests/test_s06.py",
    ), source="官网 SEO"),
    Check("site-glyph-tests", (
        "tools/check_site_glyphs.py", "tools/tc_font_slices.py", "tools/build_site_fonts.py",
        # 缺字检查规则 5–9 的负向夹具读真实 dist 与字体;分片 / 渲染面分析的单元测试(TASK-48)
        "site/public/fonts/**", "site/src/styles/tc-font-faces.generated.css",
        "site/tests/test_glyphs_*.py", "site/tests/test_tc_font_slices.py",
    ), source="官网 SEO(缺字检查与繁体分片:负向夹具 + 单元测试)"),
    Check("site-og-fonts", ("tools/build_site_og.py", "tools/build_site_fonts.py",
                            "site/public/fonts/**", "site/public/og/**",
                            # 生成的繁体 @font-face(--verify 校验它与清单同步);分片决策模块
                            "site/src/styles/tc-font-faces.generated.css", "tools/tc_font_slices.py",
                            # 站点 TC 腿硬性集收录 term_translations.py 的**全部** CJK(含注释),
                            # 多一个字 --verify 即 FAIL(TASK-30.10 实测)
                            "backend/app/engine/term_translations.py"),
          source="官网 SEO(OG 与字体)"),
    Check("site-node-tests", ("site/src/**", "site/tests/*.test.mjs"), source="官网(node 测试)"),
    Check("songti", (
        "tools/build_songti_fonts.py", "ios/**/QiSongti*.otf",
        "ios/**/Localizable.xcstrings", "backend/app/engine/term_translations.py",
    ), source="Design System(字体)"),
    Check("ios-solar-terms", ("tools/export_ios_solar_terms.py", "ios/**/SolarTermTable.swift"),
          source="iOS 节气表(引导日期弹层实时读数)"),
    Check("songti-manual", ("ios/**/*.swift",), source="Design System(字体·Swift 字面量)"),
    Check("zodiac-chip-icons", ("tools/build_zodiac_chip_icons.py", "ios/**/Assets.xcassets/Zodiac*"),
          source="Design System(生肖 chip 小图标与原图重算一致)"),
    # project.pbxproj 自身也触发:撞号检查与「有没有新增文件」无关,只改 pbxproj 的提交
    # (解冲突 / 重编号)同样要过
    Check("pbxproj", ("ios/**/*.swift", "ios/QiCompass/QiCompass.xcodeproj/project.pbxproj"),
          source="Design System 段末(4 处登记)"),
    Check("commit-format", always=True, source="全局约束(三段式)"),
    Check("ios-tests", ("ios/**",), source="iOS 测试"),
    Check("check-self", ("tools/check.py", "tools/backend_python.py", "tools/check_prompt_sync.py",
                         "tools/gen_swift_contracts.py", "tools/tests/**", ".gitignore"),  # .gitignore:tmp 白名单规则有回归测试
          source="自检"),
)

MANUAL_NOTES: dict[str, str] = {
    "evalkit-real": "有 AI key 的环境:cd backend && python -m evalkit.runner,要求无 regression;"
                    "动模板之前也跑一轮的话,python -m evalkit.chapter_style <旧 run> <新 run> 可比文风",
    "style-sample-manual": "去 AI 味风格采样(真实 API,人工):基线要在动模板之前用现行模板跑"
                           "(目录只留现役版本,改完生成不出旧版 prompt),改后再跑一轮 "
                           "cd backend && python -m evalkit.style_sample --languages zh;"
                           "再 --compare <基线> <新> 看指标、--blind <基线> <新> 出盲评表;"
                           "见 docs/去AI味-合盘与问事-plan.md(S2 / S7)",
    "ios-tests": "在 Xcode 跑 QiCompassTests(需 macOS + Xcode);参考 ios 测试要领(UDID + xcodebuild test)",
    "songti-manual": "ios/**/*.swift 有改动:新增中文界面字面量须重跑 python3 tools/build_songti_fonts.py"
                     "(--verify 查不到 Swift 字面量,见该脚本注释)",
}


# ---------- 主流程 ----------

@dataclass
class Ctx:
    base: str
    changed: list[str] = field(default_factory=list)


def execute(cid: str, ctx: Ctx) -> Result:
    if cid in MANUAL_NOTES:
        return Result(MANUAL, MANUAL_NOTES[cid])
    dispatch = {
        "backend-tests": lambda: run_backend_tests(),
        "prompt-sync": lambda: run_prompt_sync(),
        "template-parity": lambda: run_template_parity(),
        "template-current": lambda: run_template_current(),
        "evalkit-dry": lambda: run_evalkit_dry(),
        "term-sync": lambda: run_term_sync(ctx.changed),
        "sku-sync": lambda: run_sku_sync(),
        "swift-contracts": lambda: run_swift_contracts(),
        "context-assembly": lambda: run_context_assembly(),
        # rule-version 不在 dispatch:主流程单独调用以同时拿到「是否 bump」(提醒 evalkit 真实 run)
        "city-db": lambda: run_city_db(ctx.changed),
        "site-build": lambda: run_site_build(),
        "site-launch": lambda: run_site_launch(),
        "site-future": lambda: run_site_future(),
        "site-faq-ids": lambda: run_site_faq_ids(),
        "site-compat-unique": lambda: run_site_compat_unique(),
        "site-zodiac-pages": lambda: run_site_zodiac_pages(),
        "site-zodiac-pair-unique": lambda: run_site_zodiac_pair_unique(),
        "site-programmatic-data": lambda: run_site_programmatic_data(),
        "site-cities-data": lambda: run_site_cities_data(),
        "site-seo-tests": lambda: run_site_seo_tests(),
        "site-glyph-tests": lambda: run_site_glyph_tests(),
        "site-og-fonts": lambda: run_site_og_fonts(),
        "site-node-tests": lambda: run_site_node_tests(),
        "songti": lambda: run_songti(),
        "ios-solar-terms": lambda: run_ios_solar_terms(),
        "zodiac-chip-icons": lambda: run_zodiac_chip_icons(),
        "pbxproj": lambda: run_pbxproj(ctx.base, ctx.changed),
        "commit-format": lambda: run_commit_format(ctx.base),
        "check-self": lambda: run_check_self(),
    }
    if cid not in dispatch:
        return Result(FAIL, f"未知检查 ID:{cid}(注册表与 dispatch 不一致)")
    return dispatch[cid]()


def print_list() -> None:
    print("改动路径模式 → 检查 ID(注册顺序):")
    for c in CHECKS:
        trig = "(每次都跑)" if c.always else " | ".join(c.triggers) or "(无触发)"
        print(f"  {c.check_id:18s} {trig}")
        if c.excludes:
            print(f"  {'':18s} 排除:{' | '.join(c.excludes)}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", default=None, help="对比基准(默认 origin/main 的 merge-base)")
    ap.add_argument("--all", action="store_true", help="不看改动,能自动跑的检查全部跑")
    ap.add_argument("--list", action="store_true", help="只打印映射,不执行")
    args = ap.parse_args()

    if args.list:
        print_list()
        return 0

    try:
        base = args.base or default_base()
        changed = [] if args.all else collect_changed(base)
    except subprocess.CalledProcessError as e:
        print(f"FAIL(脚本自身错误):git 失败:{e}", file=sys.stderr)
        return 2

    ids = [c.check_id for c in CHECKS] if args.all else select_check_ids(changed, CHECKS)
    ctx = Ctx(base=base, changed=changed)

    results: list[tuple[str, Result]] = []
    rule_bumped = False
    print(f"基准:{base};改动文件 {len(changed)} 个;命中检查 {len(ids)} 项\n")
    for cid in ids:
        print(f"── {cid} …", flush=True)
        if cid == "rule-version":
            r, rule_bumped = run_rule_version(base)
        else:
            r = execute(cid, ctx)
        results.append((cid, r))
        mark = {"PASS": "✓", "FAIL": "✗", "NOT-RUN": "⊘", "MANUAL": "☞"}[r.status]
        print(f"  {mark} {cid}: {r.status} {r.detail}".rstrip())

    extra_manual: list[str] = []
    if rule_bumped:
        extra_manual.append("rule-version: 检测到 COMPATIBILITY_RULE_VERSION bump——须跑 evalkit 真实 run"
                            "(cd backend && python -m evalkit.runner)无 regression")

    print("\n==== 汇总 ====")
    for cid, r in results:
        print(f"  {r.status:8s} {cid}" + (f" — {r.detail}" if r.detail else ""))
    fails = [(cid, r) for cid, r in results if r.status == FAIL]
    notruns = [(cid, r) for cid, r in results if r.status == NOT_RUN]
    manuals = [cid for cid, r in results if r.status == MANUAL] + [m.split(":")[0] for m in extra_manual]
    if extra_manual:
        print("\n==== MANUAL(不计入退出码)====")
        for m in extra_manual:
            print(f"  {m}")
    if fails:
        print("\n==== 失败输出(末 40 行)====")
        for cid, r in fails:
            print(f"--- {cid} ---\n{_tail(r.output)}")
    if notruns:
        print("\n==== 未执行(环境缺失)====")
        for cid, r in notruns:
            print(f"  {cid}: {r.detail}")
    if manuals:
        print("\n==== 人工步骤 ====")
        for cid in manuals:
            if cid in MANUAL_NOTES:
                print(f"  {cid}: {MANUAL_NOTES[cid]}")

    return 1 if (fails or notruns) else 0


if __name__ == "__main__":
    sys.exit(main())

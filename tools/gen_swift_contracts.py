#!/usr/bin/env python3
"""iOS 常量由后端生成(D6 / TASK-30.12,2026-12-04 拍板):把后端单一来源写进 Swift 文件的
`// BEGIN GENERATED (tools/gen_swift_contracts.py): <区名>` … `// END GENERATED` 区。

三份契约(区外一个字节不动;区内的注释按「锚定的条目」保留,见下):

1. `L10n/BaziTerms.swift` 的术语表 —— 来源 `app/engine/term_translations.py`:
   五行 / 十神 / 日主 / 纳音 / 十二长生 / 神煞 / 合盘枚举(键 + zh-hant + en 全取后端);
   天干 / 地支(后端只提供键集合;iOS 按展示矩阵用汉字主标,故 zhHant = en = 键);
   旺衰标签(后端 ⊆ iOS:生成区只放后端注册的 chart 词汇,iOS 专属 UI 词条留在
   `// END GENERATED` 之后的手写区)。**不生成**:`pillarPositions`(后端只有键,译名在 iOS,
   由 check_term_sync 比键集合)、`xijiMethods`(值域在 `engine/xiji.py` 代码字面量,后端无表)、
   `romanization`(iOS 独有,由 check_term_sync 比键集合)。
2. `Networking/DTOs/EntitlementDTOs.swift` 的 `AppleProductID` / `EntitlementModule` 常量 ——
   来源 `app/models/entitlement.py` 的 `PRODUCT_MODULE_MAP`(键序即常量序)。常量名由值机械
   派生:`com.qicompass.deep_analysis.single` → `deepAnalysisSingle`,`bazi_deep` → `baziDeep`。
3. `Models/ModuleDefinitions.swift` 的 `ModuleID` case 列表与 `requiredChainFields` ——
   来源 `app/module_registry.py`(family == "chapter")与 `app/ai/prompts.py` 的 `REQUIRED_FIELDS`
   (减去 chart / structure_fingerprint / M4-M5 用户输入,口径同 check_prompt_sync ③)。
   **不生成** `dependencies`(iOS 依赖图与后端 chain_upstream 不等——M5 在 iOS 不依赖 M2,
   是 iOS 链一致守卫自己的口径)。

注释保留:写回时读旧生成区,把「条目上方的连续 `//`、`///` 行」与「条目行尾的 `// …`」记到该
条目(按条目键匹配),重新生成时原样放回。生成区里出现后端表没有的条目(后端删了词,或有人往
生成区手写了条目)→ 显式报错不写回:删词就手删 Swift 那一行,手写条目挪到 `// END GENERATED`
之后;条目带着注释一起消失同样报错(不静默丢注释)。

用法(仓库根执行;非 venv 解释器会自动切换 backend venv):
    python3 tools/gen_swift_contracts.py           # 写回三个 Swift 文件
    python3 tools/gen_swift_contracts.py --check   # 重新生成后有 diff → 打印 diff,退出 1
模块结构:生成区机制(`render` / `_extent` / `_collect` 等)是纯 stdlib、import 本模块不触发 venv
切换——`tools/tests/test_gen_swift_contracts.py` 无 venv 也能测;后端单一来源在 `main()` 里才
经 `ensure_backend_python()` 切到 backend venv 后 import(各契约的 `*_zones()` 内部按需 import)。

退出码:0 = 写回成功 / 无 diff;1 = --check 发现 diff;2 = 脚本自身错误(venv 缺失 / 后端 import
失败 / Swift 文件读不了 / 锚点找不到 / 注释锚点失效)。
幂等:连跑两次,第二次无改动。
"""

from __future__ import annotations

import argparse
import difflib
import os
import re
import subprocess
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(ROOT / "tools"))

BEGIN = "// BEGIN GENERATED (tools/gen_swift_contracts.py)"
END = "// END GENERATED"

BAZI_TERMS = ROOT / "ios/QiCompass/QiCompass/L10n/BaziTerms.swift"
ENTITLEMENT_DTOS = ROOT / "ios/QiCompass/QiCompass/Networking/DTOs/EntitlementDTOs.swift"
MODULE_DEFS = ROOT / "ios/QiCompass/QiCompass/Models/ModuleDefinitions.swift"

# 链式字段 = REQUIRED_FIELDS 减去这三类(由请求 / 用户输入直接提供,不是上游输出)。
# 公开:check_prompt_sync ③ 打印每模块链式字段时用同一份(两处各写一份会漂)
CHAIN_FIXED = frozenset({"chart", "structure_fingerprint", "age", "current_concern",
                         "assets_summary", "preference"})


def swift_str(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


# ---------- 生成区机制 ----------

@dataclass(frozen=True)
class Zone:
    path: Path
    name: str
    anchor: str            # 唯一锚行(区首之前)
    stop_pattern: str      # 区尾之后第一行须匹配的正则(从 anchor 起找)
    key_pattern: str       # 条目行正则,group(1) = 条目键(注释按它锚定)
    indent: str            # 条目 / 标记行缩进
    generated_keys: frozenset[str] | None = None  # 首次建区:既有条目里哪些属于本区(None = 全部)
    commas: bool = False  # 数组字面量条目:除数组最后一条外行尾带逗号


@dataclass
class _OldComments:
    pre: dict[str, list[str]] = field(default_factory=dict)      # 条目上方注释
    trailing: dict[str, str] = field(default_factory=dict)       # 条目行尾注释(含前导空白)
    dangling: list[str] = field(default_factory=list)            # 区尾悬空注释
    displaced: list[str] = field(default_factory=list)            # 首次建区:夹在生成条目之间的手写条目(连同其注释),挪到 END 之后
    keys: list[str] = field(default_factory=list)                  # 旧区里出现过的生成条目键(按出现序)


@dataclass
class _Extent:
    first: int   # 区体首行(条目或其上方注释)
    last: int    # 区体末行(含)
    after: int   # 区之后的第一行(已有区:END 的下一行;首次建区:区体末行的下一行)
    begin: int   # 整区替换范围 [begin, end](已有区含 BEGIN/END 标记行;首次建区 = 区体)
    end: int
    creating: bool  # 首次建区(文件里还没有 BEGIN 标记)


def _key_of(zone: Zone, line: str) -> str | None:
    m = re.match(zone.key_pattern, line)
    return m.group(1) if m else None


def _extent(lines: list[str], zone: Zone) -> _Extent:
    begins = [i for i, line in enumerate(lines) if line.strip() == f"{BEGIN}: {zone.name}"]
    if begins:
        if len(begins) > 1:
            raise ValueError(f"{zone.path.name}: 生成区 {zone.name} 的 BEGIN 不唯一")
        b = begins[0]
        ends = [i for i in range(b + 1, len(lines)) if lines[i].strip() == END]
        if not ends:
            raise ValueError(f"{zone.path.name}: 生成区 {zone.name} 有 BEGIN 无 END")
        e = ends[0]
        nested = [i for i in range(b + 1, e) if lines[i].strip().startswith(BEGIN)]
        if nested:
            # END 标记不带区名:本区的 END 被删时,首个 END 其实是下一区的——若照常替换,
            # 下一区的 BEGIN 行会被当成本区注释吞掉(静默毁标记)。显式报错。
            raise ValueError(
                f"{zone.path.name}: 生成区 {zone.name} 的 END 缺失(区内出现了下一区的标记 "
                f"{lines[nested[0]].strip()!r})")
        return _Extent(b + 1, e - 1, e + 1, b, e, False)
    anchors = [i for i, line in enumerate(lines) if line == zone.anchor]
    if len(anchors) != 1:
        raise ValueError(f"{zone.path.name}: 锚行 {zone.anchor!r} 命中 {len(anchors)} 处(应唯一)")
    a = anchors[0]
    stop_re = re.compile(zone.stop_pattern)
    stop = next((i for i in range(a + 1, len(lines)) if stop_re.match(lines[i])), None)
    if stop is None:
        raise ValueError(f"{zone.path.name}: 锚行之后找不到区尾 {zone.stop_pattern!r}")
    first = last = None
    for i in range(a + 1, stop):
        key = _key_of(zone, lines[i])
        if key is None or (zone.generated_keys is not None and key not in zone.generated_keys):
            continue
        if first is None:
            first = i
            while first - 1 > a and lines[first - 1].lstrip().startswith("//"):
                first -= 1
        last = i
    if first is None:
        raise ValueError(f"{zone.path.name}: 锚行之后找不到生成区 {zone.name} 的条目")
    return _Extent(first, last, last + 1, first, last, True)


def _split_trailing(line: str) -> tuple[str, str | None]:
    """拆出条目行尾注释:返回 (代码部分, 注释部分含前导空白 / 无则 None)。

    只认**字符串字面量之外**、且前面有空白的 `//`:条目值(en 译名等)里的 `//` 不算注释。
    """
    in_str = False
    i = 0
    while i < len(line):
        c = line[i]
        if in_str:
            if c == "\\":
                i += 2
                continue
            if c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif line.startswith("//", i):
            j = i
            while j > 0 and line[j - 1] in " \t":
                j -= 1
            if j < i:
                return line[:j], line[j:]
        i += 1
    return line, None


def _collect(lines: list[str], ext: _Extent, zone: Zone) -> _OldComments:
    old = _OldComments()
    pending: list[str] = []
    anchored_to_last = False
    for raw in lines[ext.first:ext.last + 1]:
        key = _key_of(zone, raw)
        if key is not None and ext.creating and zone.generated_keys is not None \
                and key not in zone.generated_keys:
            old.displaced.extend(pending)  # 手写条目(不在后端):连同其上方注释挪出区
            pending = []
            old.displaced.append(raw)
            continue
        if key is not None:
            if pending:
                old.pre[key] = pending
                pending = []
            old.keys.append(key)
            _, trailing = _split_trailing(raw)
            if trailing:
                old.trailing[key] = trailing
            anchored_to_last = True
        elif raw.lstrip().startswith("//"):
            pending.append(raw)
        elif raw.strip() == "":
            continue  # 旧区里的空行不保留(排版由生成器决定)
        else:
            raise ValueError(f"{zone.path.name}: 生成区 {zone.name} 内有不认识的行: {raw!r}")
    old.dangling = pending if anchored_to_last else []
    if pending and not anchored_to_last:
        raise ValueError(f"{zone.path.name}: 生成区 {zone.name} 内注释悬空(上方无条目可锚定): {pending[0]!r}")
    return old


def render(text: str, zone: Zone, entries: list[tuple[str, str]]) -> str:
    """entries: [(key, 行正文不含缩进 / 行尾逗号)];返回写入 zone 后的整文件文本。"""
    lines = text.split("\n")
    ext = _extent(lines, zone)
    old = _collect(lines, ext, zone)
    keys = [k for k, _ in entries]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        raise ValueError(f"{zone.name}: 生成条目键重复 {dup}")
    gone = sorted(set(old.keys) - set(keys))
    if gone:
        # 条目在后端被删 / 有人在生成区里手写了后端没有的条目:写回会把这行(连同锚在它上面的
        # 注释)静默抹掉。生成区的归属是后端——显式报错,由人先确认(删词就手删 Swift 行;
        # 手写条目挪到 END 之后)。
        raise ValueError(
            f"{zone.name}: 生成区里有后端表已不存在的条目(写回会抹掉这些行及其注释,须人工处理): {gone}")
    body: list[str] = []
    for key, code in entries:
        body.extend(old.pre.get(key, []))
        body.append(zone.indent + code + (old.trailing.get(key) or ""))
    body.extend(old.dangling)
    # 行尾逗号:区是数组字面量的尾(区后一行即 `]`)时最后一条目不带逗号,其余都带。
    # 首次建区被挤出去的手写条目会接在 END 之后 → 区不是数组尾,生成条目都要带逗号
    tail = (bool(body) and not old.displaced and ext.after < len(lines)
            and lines[ext.after].strip() == "]")
    entry_idx = [i for i, line in enumerate(body) if _key_of(zone, line) is not None] if zone.commas else []
    for n, i in enumerate(entry_idx):
        code, trailing = _split_trailing(body[i])
        code = code.rstrip().rstrip(",")
        if not (tail and n == len(entry_idx) - 1):
            code += ","
        body[i] = code + (trailing or "")
    block = [zone.indent + f"{BEGIN}: {zone.name}", *body, zone.indent + END]
    # 首次建区被挤出去的手写条目放在 END 之后(区外,仍由人维护)
    trailing_hand = old.displaced
    lines[ext.begin:ext.end + 1] = block[: len(block) - 1] + [block[-1], *trailing_hand]
    return "\n".join(lines)


# ---------- 契约 1:术语表 ----------

_TERM_KEY = r'\s*\.init\(zh:\s*"((?:[^"\\]|\\.)*)"'
_TERM_STOP = r"    \]"
_TERM_INDENT = "        "


def _terms(path: Path, name: str, en: dict[str, str], hant: dict[str, str] | None,
           *, generated_keys: frozenset[str] | None = None) -> tuple[Zone, list[tuple[str, str]]]:
    zone = Zone(path, name, anchor=f"    static let {name}: [Term] = [", stop_pattern=_TERM_STOP,
                key_pattern=_TERM_KEY, indent=_TERM_INDENT, generated_keys=generated_keys, commas=True)
    if hant is None:
        entries = [(k, f".init(zh: {swift_str(k)}, zhHant: {swift_str(k)}, en: {swift_str(k)})")
                   for k in en]
    else:
        missing = [k for k in en if k not in hant]
        if missing:
            raise ValueError(f"后端 zh-hant 表缺 en 表已有的键(两表须同步): {missing}")
        entries = [(k, f".init(zh: {swift_str(k)}, zhHant: {swift_str(hant[k])}, en: {swift_str(en[k])})")
                   for k in en]
    return zone, entries


def term_zones() -> list[tuple[Zone, list[tuple[str, str]]]]:
    from app.engine.term_translations import (  # 后端单一来源(main 里已切到 venv)
        COMPAT_TERMS_EN, COMPAT_TERMS_ZH_HANT,
        EARTHLY_BRANCHES_EN, FIVE_ELEMENTS_EN, FIVE_ELEMENTS_ZH_HANT,
        HEAVENLY_STEMS_EN, MISC_TERMS_EN, MISC_TERMS_ZH_HANT,
        NAYIN_EN, NAYIN_ZH_HANT,
        SHENSHA_EN, SHENSHA_ZH_HANT,
        STRENGTH_LABEL_ZH_EN, STRENGTH_LABEL_ZH_ZH_HANT,
        TEN_GODS_EN, TEN_GODS_ZH_HANT,
        TWELVE_STAGES_EN, TWELVE_STAGES_ZH_HANT,
    )

    out = [
        _terms(BAZI_TERMS, "heavenlyStems", HEAVENLY_STEMS_EN, None),
        _terms(BAZI_TERMS, "earthlyBranches", EARTHLY_BRANCHES_EN, None),
        _terms(BAZI_TERMS, "fiveElements", FIVE_ELEMENTS_EN, FIVE_ELEMENTS_ZH_HANT),
        _terms(BAZI_TERMS, "tenGods", TEN_GODS_EN, TEN_GODS_ZH_HANT),
        _terms(BAZI_TERMS, "misc", MISC_TERMS_EN, MISC_TERMS_ZH_HANT),
        _terms(BAZI_TERMS, "shensha", SHENSHA_EN, SHENSHA_ZH_HANT),
        _terms(BAZI_TERMS, "nayin", NAYIN_EN, NAYIN_ZH_HANT),
        _terms(BAZI_TERMS, "twelveStages", TWELVE_STAGES_EN, TWELVE_STAGES_ZH_HANT),
        # iOS 超集:身强 / 身弱 / 从格 / 专旺 是 UI 词汇(后端无),留在手写区;中和 后端有,进生成区
        _terms(BAZI_TERMS, "strengthLabels", STRENGTH_LABEL_ZH_EN, STRENGTH_LABEL_ZH_ZH_HANT,
               generated_keys=frozenset(STRENGTH_LABEL_ZH_EN)),
        _terms(BAZI_TERMS, "compatTerms", COMPAT_TERMS_EN, COMPAT_TERMS_ZH_HANT),
    ]
    return out


# ---------- 契约 2:SKU → module ----------

_CONST_KEY = r"\s*static let (\w+) ="
_CONST_INDENT = "    "


_CAMEL_SOURCE = re.compile(r"[a-z][a-z0-9]*(?:[_.][a-z][a-z0-9]*)*")


def _camel(snake_or_dotted: str) -> str:
    """`deep_analysis.single` → `deepAnalysisSingle`;`bazi_deep` → `baziDeep`。

    只认「小写字母开头的字母数字段,以 _ 或 . 相连」——大写 / 连续分隔符 / 数字开头的段
    派生出的 Swift 常量名不可预测(可能不合法),显式拒绝而不是猜。
    """
    if not _CAMEL_SOURCE.fullmatch(snake_or_dotted):
        raise ValueError(
            f"常量名无法机械派生(只认小写字母开头的段,以 _ 或 . 相连): {snake_or_dotted!r}")
    parts = re.split(r"[_.]", snake_or_dotted)
    return parts[0] + "".join(p[:1].upper() + p[1:] for p in parts[1:])


def _product_const_name(product_id: str) -> str:
    prefix = "com.qicompass."
    if not product_id.startswith(prefix):
        raise ValueError(f"product_id 不以 {prefix!r} 开头,无法派生常量名: {product_id!r}")
    return _camel(product_id[len(prefix):])


def sku_zones() -> list[tuple[Zone, list[tuple[str, str]]]]:
    from app.models.entitlement import PRODUCT_MODULE_MAP

    products = list(PRODUCT_MODULE_MAP)
    modules = list(dict.fromkeys(PRODUCT_MODULE_MAP.values()))
    p_names = [_product_const_name(p) for p in products]
    m_names = [_camel(m) for m in modules]
    for label, names in (("AppleProductID", p_names), ("EntitlementModule", m_names)):
        if len(set(names)) != len(names):
            raise ValueError(f"{label}: 派生常量名冲突 {names}")
    return [
        (Zone(ENTITLEMENT_DTOS, "AppleProductID", anchor="enum AppleProductID {", stop_pattern=r"\}",
              key_pattern=_CONST_KEY, indent=_CONST_INDENT),
         [(n, f"static let {n} = {swift_str(p)}") for n, p in zip(p_names, products)]),
        (Zone(ENTITLEMENT_DTOS, "EntitlementModule", anchor="enum EntitlementModule {", stop_pattern=r"\}",
              key_pattern=_CONST_KEY, indent=_CONST_INDENT),
         [(n, f"static let {n} = {swift_str(m)}") for n, m in zip(m_names, modules)]),
    ]


# ---------- 契约 3:章节模块清单 ----------

_CASE_KEY = r"\s*case (m\d) ="


def _short(module_id: str) -> str:
    m = re.match(r"^(m\d)_", module_id)
    if not m:
        raise ValueError(f"章节模块 id 不符 mN_ 形状: {module_id!r}")
    return m.group(1)


def chapter_zones() -> list[tuple[Zone, list[tuple[str, str]]]]:
    from app.ai.prompts import REQUIRED_FIELDS
    from app.module_registry import MODULES

    chapters = [spec.name for spec in MODULES if spec.family == "chapter"]
    cases = [(_short(m), f'case {_short(m)} = "{m}"') for m in chapters]
    chain = []
    for m in chapters:
        if m not in REQUIRED_FIELDS:
            raise ValueError(f"章节模块 {m!r} 在 REQUIRED_FIELDS 未登记(backend 自身不一致)")
        fields = [f for f in REQUIRED_FIELDS[m] if f not in CHAIN_FIXED]
        chain.append((_short(m), "case .%s: return [%s]" % (_short(m), ", ".join(swift_str(f) for f in fields))))
    return [
        (Zone(MODULE_DEFS, "ModuleID", anchor="enum ModuleID: String, CaseIterable, Codable, Sendable {",
              stop_pattern=r"\s*///", key_pattern=_CASE_KEY, indent="    "), cases),
        (Zone(MODULE_DEFS, "requiredChainFields", anchor="    var requiredChainFields: [String] {",
              stop_pattern=r"        \}", key_pattern=r"\s*case \.(m\d):", indent="        "), chain),
    ]


def all_zones() -> list[tuple[Zone, list[tuple[str, str]]]]:
    return [*term_zones(), *sku_zones(), *chapter_zones()]


# ---------- 主流程 ----------

def check_via_subprocess() -> tuple[bool, str]:
    """供 check_* 脚本调用:子进程跑本脚本 `--check`。返回 (通过, stdout+stderr 详情)。

    退出码非 0(有 diff = 1 / 脚本自身错误 = 2)一律算不通过——无 venv 等环境问题不得静默 PASS。
    """
    # 超时即抛 TimeoutExpired(不吞):本地脚本只 import backend,正常几秒内结束
    proc = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--check"],
        capture_output=True, text=True, timeout=600)
    return proc.returncode == 0, (proc.stdout or "").strip() + (proc.stderr or "").strip()


def ensure_backend_loaded() -> None:
    """切到 backend venv(非 venv 解释器自动重新执行本脚本);venv 缺失显式退出 2。

    只在 `main()` 里调用:生成区机制本身是纯 stdlib,import 本模块不做切换。
    """
    # 与 check_prompt_sync.py 同款:prompts 的 import 链上有 config(JWT 必填校验)
    os.environ.setdefault("JWT_SECRET_KEY", "swift-contracts-not-used")
    try:
        from backend_python import ensure_backend_python
        ensure_backend_python()
    except ValueError as e:
        print(f"FAIL(脚本自身错误):{e}——本脚本必须 import backend,无 venv 不能生成 / 校验",
              file=sys.stderr)
        sys.exit(2)


def read_swift_source(path: Path) -> str:
    """读 Swift 源文件;含 CR 直接拒绝(read_text 的通用换行会把 CRLF 归一成 LF,
    写回时就会改动生成区之外的字节——与「区外一个字节不动」冲突,宁可显式失败)。"""
    # newline="" 保留原始换行:通用换行模式会把 CRLF 悄悄归一成 LF,CR 就查不出来了
    with path.open(encoding="utf-8", newline="") as f:
        text = f.read()
    if "\r" in text:
        raise ValueError(f"{path.name}: 文件含 CR 字符(CRLF 换行?)——生成器按 LF 逐行处理,拒绝写回")
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description="iOS 常量由后端生成(写回 / 校验生成区)")
    parser.add_argument("--check", action="store_true", help="不写回;重新生成后有 diff 则打印并退出 1")
    args = parser.parse_args()
    ensure_backend_loaded()
    try:
        on_disk = {path: read_swift_source(path)
                   for path in (BAZI_TERMS, ENTITLEMENT_DTOS, MODULE_DEFS)}
        current = dict(on_disk)
        for zone, entries in all_zones():
            current[zone.path] = render(current[zone.path], zone, entries)
    except (OSError, ValueError, ImportError) as e:
        # OSError:Swift 文件读不了;ValueError:锚点 / 注释锚点 / 派生名;ImportError:后端 import 失败
        print(f"FAIL(脚本自身错误):{type(e).__name__}: {e}", file=sys.stderr)
        return 2
    except Exception:  # noqa: BLE001 —— 其余未预期错误:完整 traceback 照打,只是退出码不与「有 diff」的 1 混淆
        traceback.print_exc()
        print("FAIL(脚本自身错误):未预期异常,见上方 traceback", file=sys.stderr)
        return 2
    changed = [path for path in current if current[path] != on_disk[path]]
    for path in changed:
        diff = difflib.unified_diff(
            on_disk[path].split("\n"), current[path].split("\n"),
            fromfile=str(path.relative_to(ROOT)), tofile="<generated>", lineterm="")
        print("\n".join(diff))
    if changed and args.check:
        print(f"结果: FAIL({len(changed)} 个文件与后端单一来源不一致;"
              f"跑 python3 tools/gen_swift_contracts.py 写回后再提交)")
        return 1
    if not args.check:
        try:
            for path in changed:
                # 生成期间文件被别处改过(Xcode / 另一个会话)→ 不写,避免盖掉区外改动
                if read_swift_source(path) != on_disk[path]:
                    raise ValueError(
                        f"{path.name}: 生成期间文件被改动,未写回(重跑 python3 tools/gen_swift_contracts.py)")
                path.write_text(current[path], encoding="utf-8")
        except (OSError, ValueError) as e:
            print(f"FAIL(脚本自身错误,写回中断——已写入的文件保留,重跑即可):{type(e).__name__}: {e}",
                  file=sys.stderr)
            return 2
    for path in current:
        state = "已写回" if (path in changed and not args.check) else ("需写回" if path in changed else "OK")
        print(f"  {path.name:<24} {state}")
    if args.check:
        print("结果: PASS(生成区与后端单一来源一致)")
    else:
        print(f"结果: PASS({len(changed)} 个文件已写回)" if changed else "结果: PASS(无改动)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

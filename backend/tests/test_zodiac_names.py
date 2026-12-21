"""生肖名表三处一致(TASK-46.1,2026-12-21)。

backend `pillars.ZODIAC_NAME / ZODIAC_NAME_ZH / ZODIAC_NAME_ZH_HANT` 是简繁生肖名的
单一来源(官网 zodiac.json 经 export_site_programmatic.py 自这里导出);iOS
`ZodiacHelper.swift` 的三张同形表(zodiacToChar / zodiacToCharHant / zhiToZodiac)本次
不改成生成,用纯文本解析锁一致——iOS 文件缺失或解析不出 12 项一律测试失败,不 skip
(两边各改一边 = App 与官网对同一个生肖显示不同的字)。
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.engine.pillars import ZODIAC_NAME, ZODIAC_NAME_ZH, ZODIAC_NAME_ZH_HANT
from app.engine.branch_relations import ZHI_ORDER
from lunar_python.util.LunarUtil import LunarUtil

REPO = Path(__file__).resolve().parents[2]
ZODIAC_HELPER = REPO / "ios" / "QiCompass" / "QiCompass" / "Shared" / "ZodiacHelper.swift"

ZHI_IN_ORDER = [z for z, _ in sorted(ZHI_ORDER.items(), key=lambda kv: kv[1])]


def _swift_dict(table: str) -> dict[str, str]:
    """解析 Swift 的 `table: [String: String] = [ "k": "v", … ]` 字面量(纯文本,不编译)。

    文件读不到(检出里没有 ios/)直接抛;表找不到 / 项数不是 12 / 值不是单个汉字,
    都断言失败并点名——任何一种都不是「跳过」的理由。
    """
    src = ZODIAC_HELPER.read_text(encoding="utf-8")
    # 先剥 // 注释再匹配:字面量 [ … ] 只取到第一个 ] 为止,表内注释里若出现 ] 会把表截短
    # (截短后项数不足同样报错,但报的是「解析出 N 项」而不是真实原因)
    src = "\n".join(line.split("//", 1)[0] for line in src.splitlines())
    m = re.search(rf"\b{table}\s*:\s*\[\s*String\s*:\s*String\s*\]\s*=\s*\[(.*?)\]", src, flags=re.S)
    assert m, f"ZodiacHelper.swift 里找不到 `{table}: [String: String] = [`(表改名或写法变了?同步本测试)"
    pairs = re.findall(r'"([^"]+)"\s*:\s*"([^"]+)"', m.group(1))
    assert len(pairs) == 12, f"ZodiacHelper.swift 的 {table} 解析出 {len(pairs)} 项(应 12)"
    parsed = dict(pairs)
    assert len(parsed) == 12, f"{table} 有重复 key:{pairs}"
    return parsed


def test_three_backend_tables_share_branch_keys_in_zhi_order():
    assert list(ZODIAC_NAME) == ZHI_IN_ORDER
    assert list(ZODIAC_NAME_ZH) == ZHI_IN_ORDER
    assert list(ZODIAC_NAME_ZH_HANT) == ZHI_IN_ORDER
    assert len(set(ZODIAC_NAME.values())) == 12, "英文名重复"


@pytest.mark.parametrize("table, backend_by_en", [
    ("zodiacToChar", {ZODIAC_NAME[z]: ZODIAC_NAME_ZH[z] for z in ZODIAC_NAME}),
    ("zodiacToCharHant", {ZODIAC_NAME[z]: ZODIAC_NAME_ZH_HANT[z] for z in ZODIAC_NAME}),
    ("zhiToZodiac", dict(ZODIAC_NAME)),
])
def test_ios_zodiac_helper_tables_match_backend(table: str, backend_by_en: dict[str, str]):
    """iOS ZodiacHelper 三张表与 backend 逐项一致(两边各改一边即失败)。"""
    ios = _swift_dict(table)
    assert ios == backend_by_en, (
        f"ZodiacHelper.{table} 与 backend pillars 生肖表不一致:"
        f"仅 iOS 有 { {k: v for k, v in ios.items() if backend_by_en.get(k) != v} } / "
        f"仅 backend 有 { {k: v for k, v in backend_by_en.items() if ios.get(k) != v} }"
    )


def test_backend_simplified_names_match_lunar_python_shengxiao():
    """简体表与 lunar_python 自带的生肖表(LunarUtil.SHENGXIAO,按地支序号)逐项相同。"""
    library = {LunarUtil.ZHI[i]: LunarUtil.SHENGXIAO[i] for i in range(1, 13)}
    assert library == ZODIAC_NAME_ZH


def test_traditional_names_are_single_chars_and_differ_only_where_expected():
    for zhi in ZHI_IN_ORDER:
        assert len(ZODIAC_NAME_ZH_HANT[zhi]) == 1, zhi
    changed = {zhi for zhi in ZHI_IN_ORDER if ZODIAC_NAME_ZH[zhi] != ZODIAC_NAME_ZH_HANT[zhi]}
    assert changed == {"辰", "午", "酉", "亥"}, f"繁简异形的地支变了:{changed}(iOS 注释写的是 4 个)"

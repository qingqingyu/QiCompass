"""branch_relations.compute_friends_and_clash 单元测试。

2026-08-13 onboarding 三屏重构:反馈屏「好朋友(六合1+三合2)/ 需磨合(六冲1)」。
覆盖:
- 12 地支全量:好朋友 = [六合, 三合×2(按地支顺序)],需磨合 = 六冲
- 展示序稳定:六合排第一,三合按子→亥顺序
- 未知地支 → ValueError(错误显式传播)
"""

from __future__ import annotations

import pytest

from app.engine.branch_relations import (
    PAIR_RELATION_ORDER,
    compute_friends_and_clash,
    relations_between,
)


# 12 地支 → (好朋友地支 [六合, 三合按序], 需磨合地支)
# 关系表事实源:branch_relations.py LIUHE / SANHE / LIUCHONG
CASES: dict[str, tuple[list[str], str]] = {
    "子": (["丑", "辰", "申"], "午"),
    "丑": (["子", "巳", "酉"], "未"),
    "寅": (["亥", "午", "戌"], "申"),
    "卯": (["戌", "未", "亥"], "酉"),
    "辰": (["酉", "子", "申"], "戌"),
    "巳": (["申", "丑", "酉"], "亥"),
    "午": (["未", "寅", "戌"], "子"),
    "未": (["午", "卯", "亥"], "丑"),
    "申": (["巳", "子", "辰"], "寅"),
    "酉": (["辰", "丑", "巳"], "卯"),
    "戌": (["卯", "寅", "午"], "辰"),
    "亥": (["寅", "卯", "未"], "巳"),
}


@pytest.mark.parametrize("zhi", list(CASES))
def test_friends_and_clash_all_12(zhi: str):
    friends_zhi, clash_zhi = compute_friends_and_clash(zhi)
    expected_friends, expected_clash = CASES[zhi]
    assert friends_zhi == expected_friends, (
        f"{zhi} 好朋友应为 {expected_friends},实得 {friends_zhi}"
    )
    assert clash_zhi == expected_clash, (
        f"{zhi} 需磨合应为 {expected_clash},实得 {clash_zhi}"
    )


def test_friends_and_clash_structure():
    """结构约束:好朋友恒 3 支且不含自身,六合排第一。"""
    for zhi in CASES:
        friends, clash = compute_friends_and_clash(zhi)
        assert len(friends) == 3
        assert zhi not in friends, "好朋友不应包含自身"
        assert clash != zhi, "需磨合不应是自身"
        # 六合在第一位(展示序:六合最强排最前)
        liuhe_pairs = [("子", "丑"), ("寅", "亥"), ("卯", "戌"),
                       ("辰", "酉"), ("巳", "申"), ("午", "未")]
        for a, b in liuhe_pairs:
            if zhi in (a, b):
                assert friends[0] == (b if zhi == a else a), (
                    f"{zhi} 的六合应排第一位"
                )
                break


def test_unknown_zhi_raises():
    """未知地支 → ValueError(错误显式传播,不静默吞)。"""
    with pytest.raises(ValueError):
        compute_friends_and_clash("猫")


# ===== relations_between(TASK-46.1,官网生肖年份页「12 个生肖与该年的关系」导出)=====

def test_relations_between_known_pairs():
    """既有的表直接查:六合 / 三合 / 六冲 / 相害 / 相刑 / 多标签并存 / 无关系。"""
    cases = {
        ("子", "丑"): ["六合"],          # 六合
        ("子", "辰"): ["三合"],          # 申子辰(成对口径)
        ("子", "午"): ["六冲"],
        ("子", "未"): ["相害"],
        ("子", "卯"): ["相刑"],          # 三刑表唯一的二支组
        ("寅", "巳"): ["相害", "相刑"],  # 相害 + 同属 寅巳申
        ("寅", "申"): ["六冲", "相刑"],  # 六冲 + 同属 寅巳申
        ("巳", "申"): ["六合", "相刑"],  # 六合 + 同属 寅巳申
        ("丑", "戌"): ["相刑"],          # 同属 丑戌未(丑戌不是相害;相害是 丑午)
        ("子", "寅"): [],                # 无关系
        ("子", "子"): ["本命"],          # 同支
        ("午", "午"): ["本命"],          # 午是自刑支,两支比较时不计自刑,仍是本命
    }
    for (a, b), expected in cases.items():
        assert relations_between(a, b) == expected, (a, b)


def test_relations_between_is_symmetric():
    for a in "子丑寅卯辰巳午未申酉戌亥":
        for b in "子丑寅卯辰巳午未申酉戌亥":
            assert relations_between(a, b) == relations_between(b, a), (a, b)


def test_relations_between_consistent_with_friends_and_clash():
    """年份页口径与 App 生肖屏口径同源:六合 1 + 三合 2 恰是好朋友,六冲恰是需磨合。"""
    for a in "子丑寅卯辰巳午未申酉戌亥":
        friends, clash = compute_friends_and_clash(a)
        liuhe = [b for b in friends if "六合" in relations_between(a, b)]
        sanhe = [b for b in friends if "三合" in relations_between(a, b)]
        assert liuhe == friends[:1] and sanhe == friends[1:], a
        assert "六冲" in relations_between(a, clash), a


def test_relations_between_rejects_unknown_zhi():
    for bad in (("猫", "子"), ("子", "猫"), ("X", "Y")):
        with pytest.raises(ValueError, match="未知地支"):
            relations_between(*bad)


def test_relations_between_label_order_is_fixed():
    """多标签时按 PAIR_RELATION_ORDER 输出(页面照序展示,不随集合迭代漂移)。"""
    assert PAIR_RELATION_ORDER == ("本命", "六合", "三合", "六冲", "相害", "相刑")
    assert relations_between("寅", "申") == ["六冲", "相刑"]
    assert relations_between("申", "寅") == ["六冲", "相刑"]

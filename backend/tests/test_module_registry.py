"""模块注册表(app/module_registry.py)与各处派生集合的一致性锁定。

注册表是每个模块属性的单一声明处;prompts / config / models / interpret /
server_context / term_translations 里按模块划分的集合都从 MODULES 派生。
本文件锁三件事:
1. 注册表自身的健全性(名字唯一、章节上游无环且拓扑序自洽)
2. 三处手写例外(Module Literal / PROMPT_VERSIONS / REQUIRED_FIELDS)与注册表一致
3. 各派生集合确实等于注册表的派生值(防有人把某处改回手写字面量而漂移)
"""

from __future__ import annotations

import typing

from app.ai.prompts import COMPATIBILITY_MODULES, PROMPT_VERSIONS, REQUIRED_FIELDS, CHAPTER_CHAIN_PRODUCER
from app.api.interpret.compat_postprocess import (
    _COMPAT_POSTPROCESS_MODULES, _TRANSLATE_COMPAT_MODULES,
)
from app.api.interpret.quota import (
    _REFUND_CONTRACT_EXEMPT_MODULES, _REFUND_FIDELITY_EXEMPT_MODULES,
)
from app.api.interpret.server_context import _CHAPTER_UPSTREAMS
from app.config import MODULE_EFFORTS, MODULE_TEMPERATURES, resolve_effort
from app.engine.term_translations import _COMPAT_FREE_PAID_MODULES, _CHAPTER_TEXT_MODULES
from app.models.entitlement import EntitlementModule
from app.models.interpret import (
    PAID_MODULES,
    TRANSLATE_MODULES,
    CHAPTERS_NEEDING_USER_INPUT,
    CHAPTERS_WITH_UPSTREAM,
    CHAPTER_MODULES,
    _ENTITLEMENT_BASE_MODULE,
    Module,
)
from app.module_registry import ASK, IMAGE, INTERPRET, MODULES, TRANSLATE, ModuleSpec

_NAMES = [m.name for m in MODULES]
_V1 = {m.name for m in MODULES if m.family == "chapter"}
_COMPAT = {m.name for m in MODULES if m.family == "compat"}
_WITH_UPSTREAM = {m.name for m in MODULES if m.chain_upstream}
_BY_NAME = {m.name: m for m in MODULES}


# ===== 1. 注册表自身 =====


def test_registry_names_unique_and_specs_well_formed():
    assert len(_NAMES) == len(set(_NAMES)), "模块名重复"
    for m in MODULES:
        assert isinstance(m, ModuleSpec)
        assert m.entry in {INTERPRET, ASK, IMAGE, TRANSLATE}, m
        assert m.entitlement is None or m.family is not None, (
            f"{m.name}: 付费模块不可能不签发 token(付费内容必经验签)")
        # 章节上游只属于 v1 模块;非 v1 一律为空
        assert m.family == "chapter" or not m.chain_upstream, (
            f"{m.name}: 非 v1 模块不应有章节上游")
        # paid 是 entitlement 的派生属性,不另存
        assert m.paid == (m.entitlement is not None)


def test_effort_values_and_scope():
    """思考强度只认供应商接受的三档;合盘、命书、每日、问事声明 "low",其余不声明(供应商默认)。
    翻译没有实测过低档,改它之前先跑样张。"""
    assert {m.effort for m in MODULES} <= {None, "low", "high", "max"}
    assert {m.name for m in MODULES if m.effort == "low"} == _V1 | _COMPAT | {"daily_fortune", "daily_ask"}
    assert MODULE_EFFORTS == {m.name: m.effort for m in MODULES if m.effort}
    assert resolve_effort("m0_structure") == "low"
    assert resolve_effort("daily_fortune") == resolve_effort("daily_ask") == "low"
    for name in ("translate", "translate:m0_structure", "nope", None):
        assert resolve_effort(name) is None


def test_chain_upstream_only_v1_and_acyclic_topological():
    """章节上游只引用 v1 模块;无环;元组内拓扑序自洽(祖先的祖先排在祖先之前)。"""
    for m in MODULES:
        for up in m.chain_upstream:
            assert up in _V1, f"{m.name} 的上游 {up} 不是 v1 模块"
            assert up != m.name, f"{m.name} 引用自己"
            # 祖先的祖先必须是本模块的祖先,且排在它前面(与 _iter_v1_chain_branches 的层序一致)
            for grand in _BY_NAME[up].chain_upstream:
                assert grand in m.chain_upstream, (
                    f"{m.name} 上游含 {up} 但缺 {up} 的祖先 {grand}")
                assert m.chain_upstream.index(grand) < m.chain_upstream.index(up), (
                    f"{m.name} 上游序错:{grand} 应排在 {up} 之前")
    # m0 是唯一没有上游的 v1 模块(链的根)
    assert {n for n in _V1 if not _BY_NAME[n].chain_upstream} == {"m0_structure"}
    # 全部 v1 模块都能回溯到 m0(链是连通的)
    for n in _V1 - {"m0_structure"}:
        assert "m0_structure" in _BY_NAME[n].chain_upstream, n


def test_chain_field_producers_covered_by_upstream():
    """模块 REQUIRED_FIELDS 里的链字段,其产出模块必须在该模块的上游里
    (漏一个 = 走查到该层时重建不出源键 → 翻译 409)。"""
    for m in MODULES:
        if not m.chain_upstream:
            continue
        for field in REQUIRED_FIELDS[m.name]:
            producer = CHAPTER_CHAIN_PRODUCER.get(field)
            if producer is not None:
                assert producer in m.chain_upstream, (
                    f"{m.name} 的链字段 {field} 由 {producer} 产出,但不在其上游 "
                    f"{m.chain_upstream} 里")
    assert set(CHAPTER_CHAIN_PRODUCER.values()) <= _V1


# ===== 2. 三处手写例外与注册表一致 =====


def test_module_literal_equals_interpret_entry_modules():
    """Module Literal 必须恰好等于 entry == "interpret" 的模块(Literal 是静态的,
    加模块时两处都要改)。"""
    interpret_entry = {m.name for m in MODULES if m.entry == INTERPRET}
    assert set(typing.get_args(Module)) == interpret_entry


def test_prompt_versions_and_required_fields_match_registry():
    """PROMPT_VERSIONS 覆盖注册表全部模块(含不走 /api/interpret 的 ask / image /
    translate);REQUIRED_FIELDS 键是其子集。"""
    assert set(PROMPT_VERSIONS) == set(_NAMES)
    assert set(REQUIRED_FIELDS) <= set(_NAMES)
    # 不消费 context 的模块不应有必填字段
    assert REQUIRED_FIELDS.keys().isdisjoint(
        {m.name for m in MODULES if m.entry in {IMAGE, TRANSLATE}})


def test_paid_modules_have_entitlement_and_free_do_not():
    paid = {m.name for m in MODULES if m.entitlement is not None}
    assert PAID_MODULES == paid
    assert set(_ENTITLEMENT_BASE_MODULE) == paid
    entitlement_names = set(typing.get_args(EntitlementModule))
    for m in MODULES:
        if m.entitlement is not None:
            assert m.entitlement in entitlement_names, (
                f"{m.name} 的权益名 {m.entitlement!r} 不在 EntitlementModule 里")
            assert _ENTITLEMENT_BASE_MODULE[m.name] == m.entitlement
        else:
            assert m.name not in PAID_MODULES
            assert m.name not in _ENTITLEMENT_BASE_MODULE


# ===== 3. 各派生集合等于注册表派生值(防改回手写字面量)=====


def test_derived_sets_equal_registry_derivations():
    assert COMPATIBILITY_MODULES == _COMPAT
    assert _COMPAT_POSTPROCESS_MODULES == _COMPAT
    assert _REFUND_FIDELITY_EXEMPT_MODULES == _COMPAT
    assert _TRANSLATE_COMPAT_MODULES == _COMPAT
    assert _COMPAT_FREE_PAID_MODULES == _COMPAT
    assert CHAPTER_MODULES == _V1
    assert _CHAPTER_TEXT_MODULES == _V1
    assert CHAPTERS_WITH_UPSTREAM == _WITH_UPSTREAM
    # TASK-31 D5:契约失败不退的只有带用户自由文本的章节(m4 / m5)
    assert _REFUND_CONTRACT_EXEMPT_MODULES == CHAPTERS_NEEDING_USER_INPUT
    assert _REFUND_CONTRACT_EXEMPT_MODULES == {"m4_health", "m5_wealth"}
    assert _CHAPTER_UPSTREAMS == {
        m.name: m.chain_upstream for m in MODULES if m.chain_upstream}
    assert TRANSLATE_MODULES == {m.name for m in MODULES if m.translatable}
    assert MODULE_TEMPERATURES == {m.name: m.temperature for m in MODULES}

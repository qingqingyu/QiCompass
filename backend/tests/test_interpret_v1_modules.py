"""POST /api/interpret v1 prompt 系统 m0-m7 module 行为测试(Stage 4)。

覆盖:
- Module Literal 接受 m0-m7 + 非 v1 模块(daily_fortune / compatibility_free / compatibility_paid);未登记名 422
- PAID_MODULES 白名单含 m2-m7,不含 m0/m1
- M1-M7 缺 parent_fingerprint → 422(链式调用契约)
- M0 缺 parent_fingerprint 不报错(它是 fingerprint 产生者)
- M4 缺 m4_age / m4_current_concern → 422(按需模块契约)
- M5 缺 m5_assets_summary / m5_preference → 422
- m0-m7 在 PROMPT_VERSIONS 未注册 → 422 "尚未支持"(Stage 5 落地前保护)
- 路由层接入 resolve_temperature(MockAIClient.last_temperature 验证)
- CacheKey parent_hash / user_input_hash 正确计算(单元测)

注:Stage 5 落地 PROMPT_VERSIONS + 模板后,m0-m7 才能真正调通。
本测试文件重点验证 schema 层契约 + 路由层 v1 接入正确性。
"""

from __future__ import annotations

import hashlib
import typing

import pytest

from app.api.interpret.prompt_prep import _hash_parent_fingerprint, _hash_user_input
from app.config import resolve_temperature
from app.models.interpret import (
    PAID_MODULES,
    CHAPTERS_WITH_UPSTREAM,
    CHAPTER_MODULES,
    InterpretRequest,
)
from app.models.interpret import Module as ModuleType  # noqa: F401 (类型导出检查)
from tests.fixtures.legacy_birth import legacy  # 旧 context 形态构造,只要对象过 schema
from tests.fixtures.interpret_cases import (
    BAZI_DEEP_CONTEXT,
    COMPATIBILITY_CONTEXT,
    DAILY_FORTUNE_CONTEXT,
)


# ===== Module Literal / 白名单常量 =====


def test_module_literal_accepts_v1_modules():
    """m0_structure ~ m7_manual 必须能被 InterpretRequest.module 接受。

    直接构造 InterpretRequest,绕开 FastAPI 验证,纯 Pydantic 层断言。
    所有必填字段都补齐(parent_fingerprint / user_local_id / 用户输入),
    避免 422 触发让 Literal 校验失败。
    """
    base_kwargs = dict(
        content_hash="hash-v1",
        context=BAZI_DEEP_CONTEXT,
        target_date=None,
    )
    # M0 不需要 parent,免费
    legacy(InterpretRequest, module="m0_structure", **base_kwargs)
    # M1 免费
    legacy(InterpretRequest,
        module="m1_talent", parent_fingerprint="fp", **base_kwargs,
    )
    # M2/M3/M6/M7 付费,需 user_local_id + parent_fingerprint
    for m in ("m2_high_low", "m3_system", "m6_dynamics", "m7_manual"):
        legacy(InterpretRequest,
            module=m, parent_fingerprint="fp",
            user_local_id="user-1", **base_kwargs,
        )
    # M4 付费 + 用户输入
    legacy(InterpretRequest,
        module="m4_health", parent_fingerprint="fp",
        user_local_id="user-1", m4_age=30, m4_current_concern="睡眠",
        **base_kwargs,
    )
    # M5 付费 + 用户输入
    legacy(InterpretRequest,
        module="m5_wealth", parent_fingerprint="fp",
        user_local_id="user-1", m5_assets_summary="中等",
        m5_preference="平衡", **base_kwargs,
    )


def test_paid_modules_includes_v1_m2_to_m7_excludes_m0_m1():
    """PAID_MODULES 必须:含 m2-m7,不含 m0/m1。

    v1 设计决策:M0+M1 免费,M2-M7 付费。
    """
    assert "m0_structure" not in PAID_MODULES, "M0 应免费"
    assert "m1_talent" not in PAID_MODULES, "M1 应免费"
    for m in ("m2_high_low", "m3_system", "m4_health",
              "m5_wealth", "m6_dynamics", "m7_manual"):
        assert m in PAID_MODULES, f"{m} 应在 PAID_MODULES"


def test_paid_modules_subset_of_module_literal():
    """PAID_MODULES ⊆ Module Literal:白名单里不得残留任何已从 Module 删除的名字
    (遗留 alias 模块随 TASK-30.6 删除后即靠这条锁定)。"""
    unknown = PAID_MODULES - set(typing.get_args(ModuleType))
    assert not unknown, f"PAID_MODULES 含未登记 module: {sorted(unknown)}"


async def test_unregistered_module_returns_422(interpret_client):
    """未登记的 module 名 → Schema 层 422(Literal 校验,先于 token 闸)。"""
    resp = await interpret_client.post("/api/interpret", json={
        "content_hash": "h-unknown-module", "module": "nonexistent_module",
        "context": {}, "target_date": None,
    })
    assert resp.status_code == 422


def test_v1_children_excludes_m0():
    """CHAPTERS_WITH_UPSTREAM = CHAPTER_MODULES - {m0_structure}。"""
    assert CHAPTERS_WITH_UPSTREAM == CHAPTER_MODULES - {"m0_structure"}


# ===== 422:Schema 层交叉校验 =====


async def test_m1_without_parent_fingerprint_returns_422(interpret_client):
    """M1-M7 缺 parent_fingerprint → 422(链式调用契约:M0 输出必须注入)。"""
    resp = await interpret_client.post("/api/interpret", json={
        "content_hash": "hash-m1-no-parent",
        "module": "m1_talent",
        "context": BAZI_DEEP_CONTEXT,
        "target_date": None,
        # 故意不传 parent_fingerprint
    })
    assert resp.status_code == 422
    body = resp.json()
    assert "parent_fingerprint" in str(body)


async def test_m0_without_parent_fingerprint_does_not_422_on_schema(interpret_client):
    """M0 不需要 parent_fingerprint,Schema 层不报 422(虽然路由层会因为
    PROMPT_VERSIONS 未注册返 422,但 Schema 层 parent 校验不触发)。"""
    resp = await interpret_client.post("/api/interpret", json={
        "content_hash": "hash-m0",
        "module": "m0_structure",
        "context": BAZI_DEEP_CONTEXT,
        "target_date": None,
    })
    # Stage 4 期间 M0 必然因 PROMPT_VERSIONS 未注册返 422(不是因 parent 缺失)
    assert resp.status_code == 422, (
        f"M0 在 Stage 4 应返 422(PROMPT_VERSIONS 未注册),"
        f"实得 {resp.status_code}: {resp.json()}"
    )
    body = resp.json()
    assert "parent_fingerprint" not in str(body), (
        "M0 不应该被 parent_fingerprint 校验拦下"
    )


@pytest.mark.parametrize("module", ["m4_health", "m5_wealth"])
async def test_paid_v1_module_without_user_local_id_returns_422(
    interpret_client, module,
):
    """M4/M5 付费 module 缺 user_local_id → 422(PAID_MODULES 校验)。"""
    base = {
        "content_hash": f"hash-{module}-no-user",
        "module": module,
        "context": BAZI_DEEP_CONTEXT,
        "target_date": None,
        "parent_fingerprint": "test-fingerprint",
    }
    if module == "m4_health":
        base.update(m4_age=30, m4_current_concern="睡眠不好")
    else:
        base.update(m5_assets_summary="中等", m5_preference="平衡")
    # 故意不传 user_local_id
    resp = await interpret_client.post("/api/interpret", json=base)
    assert resp.status_code == 422
    assert "user_local_id" in str(resp.json())


async def test_m4_without_age_returns_422(interpret_client):
    """M4 缺 m4_age → 422。"""
    resp = await interpret_client.post("/api/interpret", json={
        "content_hash": "hash-m4-no-age",
        "module": "m4_health",
        "context": BAZI_DEEP_CONTEXT,
        "target_date": None,
        "parent_fingerprint": "fp",
        "user_local_id": "user-1",
        "m4_current_concern": "睡眠不好",
        # 故意不传 m4_age
    })
    assert resp.status_code == 422
    assert "m4_age" in str(resp.json())


async def test_m4_without_concern_returns_422(interpret_client):
    """M4 缺 m4_current_concern → 422。"""
    resp = await interpret_client.post("/api/interpret", json={
        "content_hash": "hash-m4-no-concern",
        "module": "m4_health",
        "context": BAZI_DEEP_CONTEXT,
        "target_date": None,
        "parent_fingerprint": "fp",
        "user_local_id": "user-1",
        "m4_age": 30,
        # 故意不传 m4_current_concern
    })
    assert resp.status_code == 422
    assert "m4_current_concern" in str(resp.json())


async def test_m5_without_assets_returns_422(interpret_client):
    """M5 缺 m5_assets_summary → 422。"""
    resp = await interpret_client.post("/api/interpret", json={
        "content_hash": "hash-m5-no-assets",
        "module": "m5_wealth",
        "context": BAZI_DEEP_CONTEXT,
        "target_date": None,
        "parent_fingerprint": "fp",
        "user_local_id": "user-1",
        "m5_preference": "平衡",
        # 故意不传 m5_assets_summary
    })
    assert resp.status_code == 422
    assert "m5_assets_summary" in str(resp.json())


async def test_m5_without_preference_returns_422(interpret_client):
    """M5 缺 m5_preference → 422。"""
    resp = await interpret_client.post("/api/interpret", json={
        "content_hash": "hash-m5-no-pref",
        "module": "m5_wealth",
        "context": BAZI_DEEP_CONTEXT,
        "target_date": None,
        "parent_fingerprint": "fp",
        "user_local_id": "user-1",
        "m5_assets_summary": "中等收入",
        # 故意不传 m5_preference
    })
    assert resp.status_code == 422
    assert "m5_preference" in str(resp.json())


# ===== Stage 5 落地后:m0-m7 已注册到 PROMPT_VERSIONS,context 校验生效 =====


@pytest.mark.parametrize("module", [
    "m0_structure", "m1_talent", "m2_high_low", "m3_system",
    "m4_health", "m5_wealth", "m6_dynamics", "m7_manual",
])
async def test_v1_module_with_legacy_context_returns_422_missing_fields(
    interpret_client, module, tmp_entitlement_store,
):
    """m0-m7 已注册到 PROMPT_VERSIONS(Stage 5);用老 BAZI_DEEP_CONTEXT 调用
    会因缺 chart / structure_fingerprint 等 v1 必填字段返 422。

    Stage 4 期间这些测试断言"尚未支持";Stage 5 落地后 PROMPT_VERSIONS
    已注册,行为变为 validate_context 拦截 context 缺字段。
    """
    payload = {
        "content_hash": f"hash-{module}-legacy-ctx",
        "module": module,
        "context": BAZI_DEEP_CONTEXT,  # 不含 chart / structure_fingerprint 等
        "target_date": None,
    }
    if module in CHAPTERS_WITH_UPSTREAM:
        payload["parent_fingerprint"] = "fp"
    if module in PAID_MODULES:
        payload["user_local_id"] = "user-1"
        _seed_entitlement_for_v1(
            tmp_entitlement_store,
            content_hash=payload["content_hash"],
            module=module,
            user_local_id="user-1",
        )
    if module == "m4_health":
        payload["m4_age"] = 30
        payload["m4_current_concern"] = "睡眠"
    if module == "m5_wealth":
        payload["m5_assets_summary"] = "中等"
        payload["m5_preference"] = "平衡"

    resp = await interpret_client.post("/api/interpret", json=payload)
    assert resp.status_code == 422
    body = resp.json()
    # 不再返"尚未支持"(PROMPT_VERSIONS 已注册);返"prompt 渲染缺字段"
    assert "尚未支持" not in str(body), (
        f"Stage 5 后 PROMPT_VERSIONS 已注册 {module},不应返'尚未支持': {body}"
    )
    assert "缺字段" in str(body) or "chart" in str(body).lower(), (
        f"应返 validate_context 的缺字段错误,body={body}"
    )


def _seed_entitlement_for_v1(
    store, *, content_hash: str, module: str, user_local_id: str,
) -> None:
    """给 v1 付费 module 塞 entitlement(避免 403 卡在 entitlement 层)。

    2026-08-23 断链修复:module 一律存 base 名 "bazi_deep"——路由层对 v1
    module 也映射回 bazi_deep 查询(单 SKU 解锁全部深度付费内容),iOS
    redeem 恒写 bazi_deep,seed 形态与生产数据一致。module 参数保留
    (用于 tx_id 区分),不再进 entitlement 行。
    """
    store.insert(
        transaction_id=f"tx-{module}-{content_hash[:8]}",
        product_id="com.qicompass.deep_analysis.single",
        content_hash=content_hash,
        module="bazi_deep",
        user_local_id=user_local_id,
        purchased_at="2026-08-01T00:00:00+00:00",
        original_purchase_date="2026-08-01T00:00:00+00:00",
        environment="production",
    )


# ===== 路由层 temperature 接入 =====


async def test_old_module_passes_default_temperature_to_provider(
    interpret_client, mock_ai_client,
):
    """非 v1 模块(compatibility_free,散文无 JSON 契约)走
    resolve_temperature = AI_DEFAULT_TEMPERATURE = 0.6。"""
    resp = await interpret_client.post("/api/interpret", json={
        "content_hash": "hash-old-temp",
        "module": "compatibility_free",
        "context": COMPATIBILITY_CONTEXT,
        "target_date": None,
    })
    assert resp.status_code == 200, resp.json()
    # MockAIClient 接 interpret(prompt, *, temperature=0.6) 应被调到
    assert mock_ai_client.last_temperature == 0.6


def test_resolve_temperature_returns_expected_for_all_v1_modules():
    """所有 v1 module 必须返回 v1 §1 设计的 temperature 分级值。

    单元测:不需要走 HTTP,直接调函数。
    """
    expected = {
        "m0_structure": 0.3, "m1_talent": 0.3, "m2_high_low": 0.3,
        "m3_system": 0.6, "m4_health": 0.6, "m5_wealth": 0.6,
        "m6_dynamics": 0.6, "m7_manual": 0.6,
    }
    for module, temp in expected.items():
        assert resolve_temperature(module) == temp, (
            f"{module} 应返回 {temp},实得 {resolve_temperature(module)}"
        )


# ===== CacheKey 维度扩展:parent_hash / user_input_hash 计算(单元测)=====


def test_hash_parent_fingerprint_none_returns_empty():
    """parent_fingerprint=None(老模块 + M0)→ 空串。"""
    assert _hash_parent_fingerprint(None) == ""


def test_hash_parent_fingerprint_empty_returns_empty():
    """parent_fingerprint="" → 空串(同 None 行为)。"""
    assert _hash_parent_fingerprint("") == ""


def test_hash_parent_fingerprint_value_returns_sha256():
    """parent_fingerprint 非空 → sha256 hex 64 字符。"""
    result = _hash_parent_fingerprint("结构指纹示例")
    assert result == hashlib.sha256("结构指纹示例".encode("utf-8")).hexdigest()
    assert len(result) == 64


def test_hash_user_input_old_module_returns_empty():
    """非 v1 模块(daily_fortune)无用户输入维度 → 空串。"""
    req = legacy(InterpretRequest,
        content_hash="h",
        module="daily_fortune",
        context=DAILY_FORTUNE_CONTEXT,
        target_date="2026-07-12",
    )
    assert _hash_user_input(req) == ""


def test_hash_user_input_m0_returns_empty():
    """M0 自身无用户输入 → 空串。"""
    req = legacy(InterpretRequest,
        content_hash="h",
        module="m0_structure",
        context=BAZI_DEEP_CONTEXT,
        target_date=None,
    )
    assert _hash_user_input(req) == ""


def test_hash_user_input_m4_returns_deterministic_hash():
    """M4 用户输入 → sha256,确定性。"""
    req = legacy(InterpretRequest,
        content_hash="h",
        module="m4_health",
        context=BAZI_DEEP_CONTEXT,
        target_date=None,
        parent_fingerprint="fp",
        user_local_id="u1",
        m4_age=30,
        m4_current_concern="睡眠不好",
    )
    h1 = _hash_user_input(req)
    h2 = _hash_user_input(req)
    assert h1 == h2, "同输入必须同哈希(确定性)"
    assert h1 != ""


def test_hash_user_input_m4_different_age_different_hash():
    """M4 不同 age → 不同哈希(隔离维度有效)。"""
    req_30 = legacy(InterpretRequest,
        content_hash="h", module="m4_health", context=BAZI_DEEP_CONTEXT,
        target_date=None, parent_fingerprint="fp", user_local_id="u1",
        m4_age=30, m4_current_concern="睡眠",
    )
    req_35 = legacy(InterpretRequest,
        content_hash="h", module="m4_health", context=BAZI_DEEP_CONTEXT,
        target_date=None, parent_fingerprint="fp", user_local_id="u1",
        m4_age=35, m4_current_concern="睡眠",
    )
    assert _hash_user_input(req_30) != _hash_user_input(req_35)


def test_hash_user_input_m5_returns_deterministic_hash():
    """M5 用户输入 → sha256,确定性。"""
    req = legacy(InterpretRequest,
        content_hash="h",
        module="m5_wealth",
        context=BAZI_DEEP_CONTEXT,
        target_date=None,
        parent_fingerprint="fp",
        user_local_id="u1",
        m5_assets_summary="中等收入",
        m5_preference="平衡",
    )
    h1 = _hash_user_input(req)
    expected_payload = "assets=中等收入|preference=平衡"
    expected = hashlib.sha256(expected_payload.encode("utf-8")).hexdigest()
    assert h1 == expected


def test_hash_user_input_m5_different_preference_different_hash():
    """M5 不同 preference → 不同哈希。"""
    req_balanced = legacy(InterpretRequest,
        content_hash="h", module="m5_wealth", context=BAZI_DEEP_CONTEXT,
        target_date=None, parent_fingerprint="fp", user_local_id="u1",
        m5_assets_summary="中等", m5_preference="平衡",
    )
    req_aggressive = legacy(InterpretRequest,
        content_hash="h", module="m5_wealth", context=BAZI_DEEP_CONTEXT,
        target_date=None, parent_fingerprint="fp", user_local_id="u1",
        m5_assets_summary="中等", m5_preference="进攻",
    )
    assert _hash_user_input(req_balanced) != _hash_user_input(req_aggressive)


# ===== 2026-08-23 断链修复:entitlement base module 映射 =====


def test_entitlement_base_module_mapping_covers_all_paid_modules():
    """映射键域与 PAID_MODULES 严格一致(加白名单漏映射会 RuntimeError,
    此处提前在测试层暴露)。"""
    from app.models.interpret import _ENTITLEMENT_BASE_MODULE
    assert set(_ENTITLEMENT_BASE_MODULE) == PAID_MODULES, (
        f"PAID_MODULES 与 _ENTITLEMENT_BASE_MODULE 键域漂移:"
        f"仅白名单={PAID_MODULES - set(_ENTITLEMENT_BASE_MODULE)} "
        f"仅映射={set(_ENTITLEMENT_BASE_MODULE) - PAID_MODULES}"
    )


def test_entitlement_base_module_deep_modules_map_to_bazi_deep():
    """v1 M2-M7 → bazi_deep(单 SKU 解锁全部深度付费内容,
    MONETIZATION.md 设计本意;iOS redeem 恒写 bazi_deep;bazi_deep_paid
    遗留模块已删,权益名沿用)。"""
    from app.models.interpret import entitlement_base_module
    for m in ("m2_high_low", "m3_system", "m4_health",
              "m5_wealth", "m6_dynamics", "m7_manual"):
        assert entitlement_base_module(m) == "bazi_deep", (
            f"{m} 应映射到 bazi_deep"
        )


def test_entitlement_base_module_compatibility_modules_map_to_compatibility():
    """compatibility_paid + compatibility alias → compatibility。"""
    from app.models.interpret import entitlement_base_module
    assert entitlement_base_module("compatibility_paid") == "compatibility"


def test_entitlement_base_module_unknown_raises_runtime_error():
    """未知付费 module → RuntimeError(代码 bug 显式暴露,不静默兜底)。"""
    from app.models.interpret import entitlement_base_module
    with pytest.raises(RuntimeError, match="需同步补映射"):
        entitlement_base_module("not_a_real_module")


# 能过 validate_context 的最小 m2 context(全部标量;内容值任意)
_V1_M2_CONTEXT = {
    "chart": '{"pillars": "test-chart"}',
    "structure_fingerprint": "fp-test",
    "core_loop": '{"from":"A","to":"B"}',
    "innate": '["天赋A"]',
    "defensive": '["防御B"]',
}


def test_module_literal_accepts_compatibility_split_modules():
    """M4 拆分:compatibility_free / compatibility_paid 必须过 Literal
    (2026-08-23 修复:此前 iOS 发这两值会被 Literal 422,合盘 AI 解读
    对真后端全量不可用)。"""
    base_kwargs = dict(
        content_hash="hash-compat-split",
        context=BAZI_DEEP_CONTEXT,  # Literal 层测试,context 内容无关
        target_date=None,
    )
    legacy(InterpretRequest, module="compatibility_free", **base_kwargs)
    legacy(InterpretRequest,
        module="compatibility_paid", user_local_id="user-1", **base_kwargs,
    )


async def test_v1_paid_module_no_entitlement_returns_403(interpret_client):
    """v1 付费 module 无 entitlement → 403(越狱保护覆盖 v1 链)。

    用能过 validate_context 的最小 v1 context,确保请求走到 entitlement
    检查(步骤 2.5)而非提前 422。
    """
    payload = {
        "content_hash": "hash-m2-no-ent",
        "module": "m2_high_low",
        "context": _V1_M2_CONTEXT,
        "target_date": None,
        "parent_fingerprint": "fp",
        "user_local_id": "user-1",
    }
    resp = await interpret_client.post("/api/interpret", json=payload)
    assert resp.status_code == 403, resp.json()
    assert resp.json()["error"]["code"] == "ENTITLEMENT_NOT_FOUND"


async def test_v1_paid_module_with_bazi_deep_entitlement_passes_gate(
    interpret_client, tmp_entitlement_store, mock_ai_client,
):
    """断链修复核心回归:一条 module="bazi_deep" 的 entitlement
    (iOS redeem 实际写入形态)→ v1 付费 module(m2)过门控 → 200。

    修复前:路由按 m2_high_low 原名查 entitlement,已购用户同样 403;
    修复后:映射回 bazi_deep,与 iOS 写入形态对齐。
    2026-09-27:mock 应答换 JSON(v1 模块输出契约是 JSON,散文会被
    新增的 _validate_chapter_json 拦 503)。
    """
    content_hash = "hash-m2-ent-pass"
    payload = {
        "content_hash": content_hash,
        "module": "m2_high_low",
        "context": _V1_M2_CONTEXT,
        "target_date": None,
        "parent_fingerprint": "fp",
        "user_local_id": "user-1",
    }
    _seed_entitlement_for_v1(
        tmp_entitlement_store,
        content_hash=content_hash,
        module="m2_high_low",
        user_local_id="user-1",
    )
    # 下游消费的链字段(threshold / switch_actions)须齐:生成侧契约(2026-12-05)
    mock_ai_client.set_response(
        '{"threshold": {"environment": {"enables": "自主"}}, "switch_actions": ["复盘"],'
        ' "high_config": "mock"}')
    resp = await interpret_client.post("/api/interpret", json=payload)
    assert resp.status_code == 200, resp.json()
    assert "mock" in resp.json()["interpretation"]


# ===== T1(i18n-trilingual)review 修复:en 深度链路 chart 非法 JSON 的错误口径 =====


async def test_m0_en_invalid_chart_json_returns_structured_500(interpret_client):
    """en + chart 字段非合法 JSON → 结构化 500(BAZI_CALCULATION_FAILED)。

    T1 的 _translate_deep_context 会对客户端提交的 chart 做 json.loads;
    坏 JSON 抛 ValueError。review 修复前未被路由捕获 → 裸 500(无 code/信息);
    修复后对齐 KeyError/FileNotFoundError 的包装口径,错误仍显式传播。
    """
    resp = await interpret_client.post(
        "/api/interpret",
        json={
            "content_hash": "hash-m0-bad-chart",
            "module": "m0_structure",
            "context": {"chart": "not-a-json{{{"},
            "target_date": None,
        },
        headers={"Accept-Language": "en-US,en;q=0.9"},
    )
    assert resp.status_code == 500, resp.json()
    body = resp.json()
    assert body["error"]["code"] == "BAZI_CALCULATION_FAILED"
    # message 可定位(chart 字段 + JSON 字样),不是裸栈
    assert "chart" in body["error"]["message"]
    assert "JSON" in body["error"]["message"]


# ===== V1 JSON 契约校验(2026-09-27:max_tokens 截断修复的回归锁定)=====
#
# 事故形态(真机 m1_talent,2026-09-26):LLM 输出在 max_tokens=1024 截断,
# 半截 JSON 通过禁词扫描入缓存 → iOS ChapterContent.parse 失败退回散文 =
# 正文 JSON 裸奔。修复三层:max_tokens 8192 / client 层截断显式报错 /
# 本层 JSON 契约校验(不入库 + 命中自愈)。


# m0 最小合法 context(REQUIRED_FIELDS["m0_structure"] = ["chart"],chart 须 JSON 字符串)
_V1_M0_CONTEXT = {"chart": '{"pillars": "test-chart"}'}


# ===== _strip_code_fences:与 iOS OrderedJSONParser.stripCodeFences 逐字符对齐 =====
# 校验层只能比渲染层严或同等,不能更宽(更宽 = 放行 iOS 解析不了的内容入缓存
# = JSON 裸奔事故复发通道)。

@pytest.mark.parametrize("text,expected", [
    # 正常契约输出(无围栏)原样返回
    ('{"a": 1}', '{"a": 1}'),
    # 标准围栏:剥首行语言标记 + 末尾围栏
    ('```json\n{"a": 1}\n```', '{"a": 1}'),
    # 无语言标记围栏
    ('```\n{"a": 1}\n```', '{"a": 1}'),
    # 围栏后无换行、JSON 同行:iOS drop-letters 后能拿到 JSON,同口径放行
    ('```json{"a": 1}```', '{"a": 1}'),
    # 围栏后带空格:iOS drop-letters 遇空格即停留下 "json" 前缀(渲染必失败),
    # 后端必须同样留下前缀 → 校验拒绝(不得比 iOS 宽而放行入缓存)
    ('``` json\n{"a": 1}\n```', 'json\n{"a": 1}'),
    # 围栏截断(无闭合):正文原样保留,由 json.loads 判截断
    ('```json\n{"a": 1', '{"a": 1'),
])
def test_strip_code_fences_matches_ios_parser(text, expected):
    from app.api.interpret.output_contracts import _strip_code_fences
    assert _strip_code_fences(text) == expected


async def test_v1_module_prose_response_returns_503_and_not_cached(
    interpret_client, mock_ai_client,
):
    """v1 模块收到非 JSON(散文)→ 503 AI_PROVIDER_ERROR,不写缓存。"""
    payload = {
        "content_hash": "hash-m0-prose",
        "module": "m0_structure",
        "context": _V1_M0_CONTEXT,
        "target_date": None,
    }
    resp = await interpret_client.post("/api/interpret", json=payload)
    assert resp.status_code == 503, resp.json()
    body = resp.json()
    assert body["error"]["code"] == "AI_PROVIDER_ERROR"
    assert "JSON" in body["error"]["message"]
    # 坏输出不写缓存:重试时 provider 必须重新被调(而非命中坏缓存)
    resp2 = await interpret_client.post("/api/interpret", json=payload)
    assert resp2.status_code == 503
    assert mock_ai_client.call_count == 2, "坏输出不得入缓存(两次都应真调 provider)"


async def test_v1_module_truncated_json_returns_503(
    interpret_client, mock_ai_client,
):
    """真机事故原样形态:JSON 在字符串中间截断 → 503(不缓存不返回)。"""
    mock_ai_client.set_response(
        '{"innate": [{"name": "Fast output", "behavior": "To outsiders'
    )
    payload = {
        "content_hash": "hash-m0-truncated",
        "module": "m0_structure",
        "context": _V1_M0_CONTEXT,
        "target_date": None,
    }
    resp = await interpret_client.post("/api/interpret", json=payload)
    assert resp.status_code == 503, resp.json()
    assert resp.json()["error"]["code"] == "AI_PROVIDER_ERROR"
    assert "截断" in resp.json()["error"]["message"]


async def test_v1_module_fenced_json_passes_and_caches(
    interpret_client, mock_ai_client,
):
    """LLM 违约加 ```json 围栏但 JSON 完整 → 放行(iOS stripCodeFences 同口径),
    原文入缓存;第二次命中缓存(命中侧同样围栏容忍,不误删自愈)。"""
    fenced = ('```json\n{"structure_fingerprint": "mock", "main_axis": {"dominant": "a"},'
              '\n "core_loop": {"from": "a"}}\n```')
    mock_ai_client.set_response(fenced)
    payload = {
        "content_hash": "hash-m0-fenced",
        "module": "m0_structure",
        "context": _V1_M0_CONTEXT,
        "target_date": None,
    }
    resp = await interpret_client.post("/api/interpret", json=payload)
    assert resp.status_code == 200, resp.json()
    assert resp.json()["cached"] is False
    assert resp.json()["interpretation"] == fenced
    resp2 = await interpret_client.post("/api/interpret", json=payload)
    assert resp2.status_code == 200, resp2.json()
    assert resp2.json()["cached"] is True, "围栏完整 JSON 缓存应命中,不被自愈误删"
    assert mock_ai_client.call_count == 1


async def test_v1_module_json_array_top_level_returns_503(
    interpret_client, mock_ai_client,
):
    """顶层非对象(JSON 数组)→ 503(iOS `guard case .object` 同口径)。"""
    mock_ai_client.set_response('["not", "an", "object"]')
    payload = {
        "content_hash": "hash-m0-array",
        "module": "m0_structure",
        "context": _V1_M0_CONTEXT,
        "target_date": None,
    }
    resp = await interpret_client.post("/api/interpret", json=payload)
    assert resp.status_code == 503, resp.json()
    assert "顶层非对象" in resp.json()["error"]["message"]


@pytest.mark.parametrize("bad_json", [
    "{}",                                  # 空对象:iOS nodes.isEmpty → 退散文
    '{"a": null}',                         # 全 null 值:node 全 nil → 退散文
    '{"a": null, "b": [null, null]}',      # null + 全 null 数组:同上
    '{"a": []}',                           # 空数组:arrayNode nonNull 空 → nil
])
async def test_v1_module_unrenderable_object_returns_503(
    interpret_client, mock_ai_client, bad_json,
):
    """顶层对象但无可渲染值(iOS `nodes.isEmpty → nil` 同口径)→ 503。

    后端若放行入缓存,iOS 渲染层会退回散文把这段退化 JSON 原样展示
    (= JSON 裸奔的退化形态),与截断事故同通道,须拦。
    """
    mock_ai_client.set_response(bad_json)
    payload = {
        "content_hash": f"hash-m0-unrenderable-{abs(hash(bad_json))}",
        "module": "m0_structure",
        "context": _V1_M0_CONTEXT,
        "target_date": None,
    }
    resp = await interpret_client.post("/api/interpret", json=payload)
    assert resp.status_code == 503, resp.json()
    assert "无可渲染值" in resp.json()["error"]["message"]


async def test_v1_module_object_with_mixed_null_renderable_passes(
    interpret_client, mock_ai_client,
):
    """null 与可渲染值混存 → 放行(iOS compactMap 丢掉 null 仍有节点;链字段齐)。"""
    mock_ai_client.set_response(
        '{"a": null, "b": "有效内容", "structure_fingerprint": "fp",'
        ' "main_axis": {"dominant": "a"}, "core_loop": {"from": "a"}}')
    payload = {
        "content_hash": "hash-m0-mixed-null",
        "module": "m0_structure",
        "context": _V1_M0_CONTEXT,
        "target_date": None,
    }
    resp = await interpret_client.post("/api/interpret", json=payload)
    assert resp.status_code == 200, resp.json()
    assert '"a": null' in resp.json()["interpretation"]
    assert '"b": "有效内容"' in resp.json()["interpretation"]


async def test_old_module_prose_response_still_passes(
    interpret_client, mock_ai_client,
):
    """compatibility_free 无 JSON 契约:散文应答照常 200(校验只拦 v1/daily 族)。"""
    payload = {
        "content_hash": "hash-old-prose",
        "module": "compatibility_free",
        "context": COMPATIBILITY_CONTEXT,
        "target_date": None,
    }
    resp = await interpret_client.post("/api/interpret", json=payload)
    assert resp.status_code == 200, resp.json()
    assert resp.json()["interpretation"] == "【mock 命书文本】"


async def test_v1_poisoned_cache_hit_deletes_and_regenerates(
    interpret_client, mock_ai_client, tmp_cache,
):
    """缓存命中自愈:坏 JSON 行命中 → 删除 + 落穿重新生成。

    场景说明:截断时代的坏行是 prompt_version=1 键,已被 D3A 版本 bump
    孤立(新键永不命中),本测的是纵深防御层——拦未来回归(生成侧校验被
    弱化后写入的 v2 键坏行)与旁路写入。命中不返回坏内容,删行后走正常
    生成,用户只多等一次生成(无感自愈)。
    """
    from app.ai.cache_key import CacheKey
    from app.ai.prompts import PROMPT_VERSIONS, render_prompt
    from app.engine.term_translations import translate_context

    content_hash = "hash-m0-poisoned"
    # 复刻路由的缓存键计算(prompt_hash = 渲染后 prompt 的 sha256)
    translated = translate_context(_V1_M0_CONTEXT, "zh", "m0_structure")
    prompt = render_prompt("m0_structure", translated, language="zh")
    key = CacheKey(
        content_hash=content_hash,
        module="m0_structure",
        prompt_version=PROMPT_VERSIONS["m0_structure"],
        target_date=None,
        prompt_hash=hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        provider=mock_ai_client.provider,
        model=mock_ai_client.model,
        parent_hash="",
        user_input_hash="",
        language="zh",
    )
    tmp_cache.set(key, '{"innate": [{"name": "半截', "2026-09-26T00:00:00+00:00")

    fresh = ('{"structure_fingerprint": "fresh-valid", "main_axis": {"dominant": "a"},'
             ' "core_loop": {"from": "a"}}')
    mock_ai_client.set_response(fresh)
    payload = {
        "content_hash": content_hash,
        "module": "m0_structure",
        "context": _V1_M0_CONTEXT,
        "target_date": None,
    }
    resp = await interpret_client.post("/api/interpret", json=payload)
    assert resp.status_code == 200, resp.json()
    assert resp.json()["cached"] is False, "坏缓存应被删除后重新生成,不是命中返回"
    assert resp.json()["interpretation"] == fresh
    assert mock_ai_client.call_count == 1
    # 防「key 复算错位 → 预置行从未被命中 → 自愈路径空转」:预置 key 下
    # 必须已是重新生成的新行(若语言/键计算漂移导致 key 不匹配,老的中毒行
    # 会原样留在 tmp_cache,此断言失败暴露)
    row = tmp_cache.get(key)
    assert row is not None and row["interpretation"] == fresh, (
        "预置中毒行应被删除并由新行替换(否则自愈路径未真正触发)")
    # 自愈后的新缓存可正常命中
    resp2 = await interpret_client.post("/api/interpret", json=payload)
    assert resp2.status_code == 200, resp2.json()
    assert resp2.json()["cached"] is True
    assert mock_ai_client.call_count == 1

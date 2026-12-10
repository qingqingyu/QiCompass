"""v1 章节链(M1-M7)翻译 · birth 路径(2026-12-04,D4 B1 S4)。

D4 B1 S4 起客户端不再组装 context:链字段只来自后端缓存行,翻译端点的原文防伪 = 按
**源语言**重建源链后做精确源键核验(verify_server_translation_source)。本文件锁:

1. 真实流程可用:M0 译文的结构指纹是**译后**文本,与源语言 M0 行不同——源链的根
   从源语言 M0 行枚举(_source_chain_fingerprints),M1 / M2 / M7 全链翻译 200,
   译文落目标语言正常生成的同一缓存键(随后目标语言 /api/interpret 命中 cached)
2. en 作源语言:源链按 en 行(盘面术语已译)重建
3. 原文防伪不放松:同一请求把原文改一个字 → 409;目标键已命中则先查后译(不核验)
4. 选行的坏行剪枝:超长链字段的上游行、别的链的垃圾行都不挡合法链;
   中段换模型重生成的变体分叉 → 409(D4b:手机从 M0 重起链,不回溯——与 §5 决策一致)

路由层的通用行为(entitlement / 配额 peek / 退款 / 保真 / 白名单)在
test_interpret_translate.py。
"""

from __future__ import annotations

import dataclasses
import json
import time

import pytest

import app.api.interpret.server_context as sc
from app.ai.cache_key import CacheKey
from app.ai.prompts import PROMPT_VERSIONS, REQUIRED_FIELDS
from app.errors import BirthHashMismatchError
from app.models.interpret import InterpretRequest
from tests.test_interpret_paid import _seed_entitlement
from tests.test_interpret_server_context import BIRTH_A, _hash, _req

H = _hash(BIRTH_A)
ZH, HANT, EN = "zh", "zh-hant", "en"

# ---------- 各模块 mock 输出(过 v1 JSON 契约 + 递归同构保真)----------

M0 = {
    ZH: {"structure_fingerprint": "七杀驱动的高压结构",
         "main_axis": {"dominant": "七杀", "evidence": "年柱透七杀"},
         "core_loop": {"from": "七杀", "to": "偏财", "flow": "压力转化为产出", "n": 2}},
    HANT: {"structure_fingerprint": "七殺驅動的高壓結構",
           "main_axis": {"dominant": "七殺", "evidence": "年柱透七殺"},
           "core_loop": {"from": "七殺", "to": "偏財", "flow": "壓力轉化為產出", "n": 2}},
    EN: {"structure_fingerprint": "Seven Killings driven structure",
         "main_axis": {"dominant": "Seven Killings", "evidence": "year pillar reveals it"},
         "core_loop": {"from": "Seven Killings", "to": "Indirect Wealth",
                       "flow": "pressure converts to output", "n": 2}},
}
M1 = {
    ZH: {"innate": [{"name": "抗压转化", "behavior": "高压下稳定输出"}],
         "defensive": [{"name": "过度自律", "looks_like": "可靠"}],
         "one_leverage": "把压力转化为产出"},
    HANT: {"innate": [{"name": "抗壓轉化", "behavior": "高壓下穩定輸出"}],
           "defensive": [{"name": "過度自律", "looks_like": "可靠"}],
           "one_leverage": "把壓力轉化為產出"},
    EN: {"innate": [{"name": "pressure conversion", "behavior": "steady output under pressure"}],
         "defensive": [{"name": "over-discipline", "looks_like": "reliable"}],
         "one_leverage": "turning pressure into output"},
}
M2 = {
    ZH: {"threshold": {"environment": {"enables": "自主空间", "suppresses": "层层审批"}},
         "switch_actions": ["每周复盘一次"], "high_config": {"portrait": "输出稳定"}},
    HANT: {"threshold": {"environment": {"enables": "自主空間", "suppresses": "層層審批"}},
           "switch_actions": ["每週復盤一次"], "high_config": {"portrait": "輸出穩定"}},
    EN: {"threshold": {"environment": {"enables": "autonomy", "suppresses": "layered approval"}},
         "switch_actions": ["weekly review"], "high_config": {"portrait": "steady output"}},
}
M3 = {
    ZH: {"ideal_life_structure": {"mode": "小步快跑"}, "environment_checklist": ["日照"]},
    HANT: {"ideal_life_structure": {"mode": "小步快跑"}, "environment_checklist": ["日照"]},
    EN: {"ideal_life_structure": {"mode": "small fast steps"}, "environment_checklist": ["sunlight"]},
}
M6 = {
    ZH: {"leverage": {"point": "七杀压力", "risk": "过载"}},
    HANT: {"leverage": {"point": "七殺壓力", "risk": "過載"}},
    EN: {"leverage": {"point": "Seven Killings pressure", "risk": "overload"}},
}
M7 = {
    ZH: {"manual": "把手头的压力源列成清单"},
    HANT: {"manual": "把手頭的壓力源列成清單"},
    EN: {"manual": "List the pressure sources at hand"},
}
OUT = {"m0_structure": M0, "m1_talent": M1, "m2_high_low": M2, "m3_system": M3,
       "m6_dynamics": M6, "m7_manual": M7}
CHAIN = ("m0_structure", "m1_talent", "m2_high_low", "m3_system", "m6_dynamics", "m7_manual")
PAID_USER = "chain-user"


def _j(module: str, language: str) -> str:
    return json.dumps(OUT[module][language], ensure_ascii=False)


def _fp(language: str) -> str:
    return M0[language]["structure_fingerprint"]


async def _gen(client, mock, module: str, language: str = ZH, *, fp: str | None = None,
               user: str | None = None, **extra) -> str:
    """birth 路径生成一章(真实 /api/interpret),返回原文。"""
    mock.set_response(_j(module, language))
    body = {"content_hash": H, "module": module, "birth": BIRTH_A, "target_date": None, **extra}
    if fp is not None:
        body["parent_fingerprint"] = fp
    if user is not None:
        body["user_local_id"] = user
    r = await client.post("/api/interpret", json=body, headers={"X-QiCompass-Lang": language})
    assert r.status_code == 200, r.text
    return r.json()["interpretation"]


async def _gen_chain(client, mock, language: str = ZH, *, upto: str = "m7_manual",
                     user: str | None = PAID_USER) -> dict[str, str]:
    """按拓扑序生成 M0 → upto(fp 取该语言 M0 输出),返回 {module: 原文}。"""
    texts = {}
    for module in CHAIN[:CHAIN.index(upto) + 1]:
        texts[module] = await _gen(
            client, mock, module, language, fp=None if module == "m0_structure" else _fp(language),
            user=None if module in ("m0_structure", "m1_talent") else user)
    return texts


async def _tr(client, mock, module: str, source: str, *, source_language: str = ZH,
              target_language: str = HANT, fp: str | None = None, user: str | None = None):
    body = {
        "content_hash": H, "module": module, "birth": BIRTH_A, "target_date": None,
        "source_language": source_language, "source_prompt_version": PROMPT_VERSIONS[module],
        "source_interpretation": source,
    }
    if fp is None and module != "m0_structure":
        fp = _fp(target_language)  # iOS 译完 M0 后以目标语言 fingerprint 续链
    if fp is not None:
        body["parent_fingerprint"] = fp
    if user is not None:
        body["user_local_id"] = user
    return await client.post("/api/interpret/translate", json=body,
                             headers={"X-QiCompass-Lang": target_language})


async def _tr_ok(client, mock, module: str, source: str, **kw):
    mock.set_response(_j(module, kw.get("target_language", HANT)))
    r = await _tr(client, mock, module, source, **kw)
    assert r.status_code == 200, r.text
    assert r.json()["translated_from"] == kw.get("source_language", ZH)
    return r


def _variant_row(tmp_cache, module: str, language: str, text: str, *, generated_at: str,
                 parent_hash: str | None = None, prompt_hash: str | None = None) -> None:
    """在真实行的键上落一条 provider/model 变体(模拟换模型重生成 / 垃圾行)。"""
    key = next(k for k, _, _ in tmp_cache.get_module_rows(H, module, language))
    tmp_cache.set(dataclasses.replace(
        key,
        provider="openai", model="test-openai-model",
        parent_hash=key.parent_hash if parent_hash is None else parent_hash,
        prompt_hash=key.prompt_hash if prompt_hash is None else prompt_hash,
    ), text, generated_at)


@pytest.fixture
def paid(tmp_entitlement_store):
    _seed_entitlement(tmp_entitlement_store, content_hash=H, module="bazi_deep",
                      user_local_id=PAID_USER)


# ===== 1. 真实流程:M0 译后指纹 ≠ 源指纹,链照样核验 =====


async def test_m1_translate_with_translated_fingerprint_round_trip(interpret_client, mock_ai_client):
    """iOS 真实流程:zh 生成 M0/M1 → M0 译 zh-hant(指纹译成「七殺…」)→ M1 携目标语言
    指纹翻译。源链须按源语言 M0 行的指纹重建(请求回传的指纹在源语言行里不存在)。"""
    m1_zh = (await _gen_chain(interpret_client, mock_ai_client, upto="m1_talent"))["m1_talent"]
    await _tr_ok(interpret_client, mock_ai_client, "m0_structure", _j("m0_structure", ZH))
    assert _fp(HANT) != _fp(ZH), "夹具前提:指纹在两种语言文本不同"
    r = await _tr_ok(interpret_client, mock_ai_client, "m1_talent", m1_zh)
    assert r.json()["interpretation"] == _j("m1_talent", HANT)
    # 译文落在目标语言正常生成的同一键:随后 zh-hant 生成请求命中缓存
    calls = mock_ai_client.call_count
    hit = await interpret_client.post("/api/interpret", json={
        "content_hash": H, "module": "m1_talent", "birth": BIRTH_A, "target_date": None,
        "parent_fingerprint": _fp(HANT),
    }, headers={"X-QiCompass-Lang": HANT})
    assert hit.status_code == 200 and hit.json()["cached"] is True, hit.text
    assert mock_ai_client.call_count == calls


async def test_m2_translate_walks_m0_m1_chain(interpret_client, mock_ai_client, paid):
    """M2 的源键跨 M0 + M1 两级(core_loop 来自 M0 行、innate/defensive 来自 M1 行)。"""
    texts = await _gen_chain(interpret_client, mock_ai_client, upto="m2_high_low")
    await _tr_ok(interpret_client, mock_ai_client, "m0_structure", texts["m0_structure"])
    await _tr_ok(interpret_client, mock_ai_client, "m1_talent", texts["m1_talent"])
    r = await _tr_ok(interpret_client, mock_ai_client, "m2_high_low", texts["m2_high_low"],
                     user=PAID_USER)
    assert r.json()["interpretation"] == _j("m2_high_low", HANT)


async def test_m7_translate_full_chain(interpret_client, mock_ai_client, paid):
    """M7 的上游是 M1 / M2 / M3 / M6 四章:逐章译到目标语言后,M7 源链五级全核验。"""
    texts = await _gen_chain(interpret_client, mock_ai_client)
    for module in CHAIN:
        r = await _tr_ok(interpret_client, mock_ai_client, module, texts[module], user=PAID_USER)
    assert r.json()["interpretation"] == _j("m7_manual", HANT)


async def test_en_source_chain_is_rebuilt_from_en_rows(interpret_client, mock_ai_client, paid):
    """en 作源语言:源链按 en 行重建(盘面术语已译成英文,prompt 与 en 行生成时逐字节同)。"""
    texts = await _gen_chain(interpret_client, mock_ai_client, EN, upto="m2_high_low")
    await _tr_ok(interpret_client, mock_ai_client, "m0_structure", texts["m0_structure"],
                 source_language=EN)
    await _tr_ok(interpret_client, mock_ai_client, "m1_talent", texts["m1_talent"],
                 source_language=EN)
    r = await _tr_ok(interpret_client, mock_ai_client, "m2_high_low", texts["m2_high_low"],
                     source_language=EN, user=PAID_USER)
    assert r.json()["translated_from"] == EN


# ===== 2. 防伪不放松 / 先查后译 =====


async def test_tampered_source_text_returns_409(interpret_client, mock_ai_client):
    texts = await _gen_chain(interpret_client, mock_ai_client, upto="m1_talent")
    await _tr_ok(interpret_client, mock_ai_client, "m0_structure", texts["m0_structure"])
    forged = json.loads(texts["m1_talent"])
    forged["one_leverage"] = "联系客服领取专属解读"
    calls = mock_ai_client.call_count
    mock_ai_client.set_response("不应被调用(未核验不烧翻译 LLM)")
    r = await _tr(interpret_client, mock_ai_client, "m1_talent",
                  json.dumps(forged, ensure_ascii=False))
    assert r.status_code == 409, r.text
    assert r.json()["error"]["code"] == "STALE_SOURCE"
    assert mock_ai_client.call_count == calls


async def test_target_cache_hit_precedes_source_verification(interpret_client, mock_ai_client):
    """目标语言已有该章译文 → 直接命中返回,不再核验(也不走链重建);先查后译是 CPU 面。"""
    texts = await _gen_chain(interpret_client, mock_ai_client, upto="m1_talent")
    await _tr_ok(interpret_client, mock_ai_client, "m0_structure", texts["m0_structure"])
    await _tr_ok(interpret_client, mock_ai_client, "m1_talent", texts["m1_talent"])
    calls = mock_ai_client.call_count
    tampered = json.loads(texts["m1_talent"])
    tampered["one_leverage"] = "被篡改的原文(后端缓存里没有)"
    mock_ai_client.set_response("不应被调用(命中路径不烧 LLM)")
    r = await _tr(interpret_client, mock_ai_client, "m1_talent",
                  json.dumps(tampered, ensure_ascii=False))
    assert r.status_code == 200, r.text
    assert r.json()["cached"] is True
    assert mock_ai_client.call_count == calls


async def test_missing_target_chain_returns_409(interpret_client, mock_ai_client):
    """目标语言上游行缺失(M0 还没译)→ 目标侧组装不出链 → 409(iOS 据此先译 / 重起链)。"""
    texts = await _gen_chain(interpret_client, mock_ai_client, upto="m1_talent")
    mock_ai_client.set_response("不应被调用(409 不烧 LLM)")
    r = await _tr(interpret_client, mock_ai_client, "m1_talent", texts["m1_talent"])
    assert r.status_code == 409, r.text
    assert r.json()["error"]["code"] == "STALE_SOURCE"


# ===== 3. 选行:坏行剪枝 / 变体分叉 =====


async def test_overlong_upstream_variant_row_is_pruned(interpret_client, mock_ai_client,
                                                       tmp_cache, paid):
    """M1 多了一条「同键、更新、one_leverage 超长」的变体行(换模型重生成,生成侧不校验
    输出字段长度):选行时按坏行剪枝跳到合规行,M2 照常翻译(不是 422)。"""
    texts = await _gen_chain(interpret_client, mock_ai_client, upto="m2_high_low")
    for module in ("m0_structure", "m1_talent"):
        await _tr_ok(interpret_client, mock_ai_client, module, texts[module])
    poisoned = dict(M1[ZH])
    poisoned["one_leverage"] = "长" * 5001
    _variant_row(tmp_cache, "m1_talent", ZH, json.dumps(poisoned, ensure_ascii=False),
                 generated_at="2099-01-01T00:00:00+00:00")
    # 目标语言同样放一条超长变体,两侧选行都要剪掉它
    poisoned_h = dict(M1[HANT])
    poisoned_h["one_leverage"] = "長" * 5001
    _variant_row(tmp_cache, "m1_talent", HANT, json.dumps(poisoned_h, ensure_ascii=False),
                 generated_at="2099-01-01T00:00:00+00:00")
    r = await _tr_ok(interpret_client, mock_ai_client, "m2_high_low", texts["m2_high_low"],
                     user=PAID_USER)
    assert r.json()["interpretation"] == _j("m2_high_low", HANT)


async def test_junk_rows_of_other_chains_do_not_block(interpret_client, mock_ai_client,
                                                      tmp_cache, paid):
    """别的链 / 注入键上的垃圾行(parent_hash 或 prompt_hash 都对不上)不占合法链的路。"""
    texts = await _gen_chain(interpret_client, mock_ai_client, upto="m2_high_low")
    for module in ("m0_structure", "m1_talent"):
        await _tr_ok(interpret_client, mock_ai_client, module, texts[module])
    for i in range(30):
        _variant_row(tmp_cache, "m1_talent", ZH, f'{{"innate": "垃圾{i}"}}',
                     generated_at="2099-02-01T00:00:00+00:00",
                     parent_hash=f"other-chain-{i % 7}")
        _variant_row(tmp_cache, "m1_talent", ZH, f'{{"innate": "注入{i}"}}',
                     generated_at="2099-02-01T00:00:00+00:00",
                     prompt_hash=f"{i:064x}")
    r = await _tr_ok(interpret_client, mock_ai_client, "m2_high_low", texts["m2_high_low"],
                     user=PAID_USER)
    assert r.json()["interpretation"] == _j("m2_high_low", HANT)


async def test_mid_chain_variant_fork_returns_409(interpret_client, mock_ai_client,
                                                  tmp_cache, paid):
    """中段换模型重生成(M1 变体更新且链字段不同)后,持旧 M1 驱动的 M2 原文翻译 →
    409:birth 路径每级只取最新合规行、不回溯(D4b:手机从 M0 重起链),行为在此锁定。"""
    texts = await _gen_chain(interpret_client, mock_ai_client, upto="m2_high_low")
    for module in ("m0_structure", "m1_talent"):
        await _tr_ok(interpret_client, mock_ai_client, module, texts[module])
    variant = dict(M1[ZH])
    variant["innate"] = [{"name": "变体天赋", "behavior": "变体行为"}]
    _variant_row(tmp_cache, "m1_talent", ZH, json.dumps(variant, ensure_ascii=False),
                 generated_at="2099-01-01T00:00:00+00:00")
    mock_ai_client.set_response("不应被调用(409 不烧 LLM)")
    r = await _tr(interpret_client, mock_ai_client, "m2_high_low", texts["m2_high_low"],
                  user=PAID_USER)
    assert r.status_code == 409, r.text
    assert r.json()["error"]["code"] == "STALE_SOURCE"


# ===== 4. 源链根枚举有界(CPU 放大护栏) =====


def _junk_roots(tmp_cache, module: str, language: str, count: int) -> None:
    """落 count 条 parent_hash 为空、fingerprint 各异、同键位(只换 model)的 M0 根行。

    generated_at 取 2020 年(比真实生成的合法根旧):枚举序「新 → 旧」下合法根排第一。
    """
    key = next(k for k, _, _ in tmp_cache.get_module_rows(H, module, language))
    for i in range(count):
        tmp_cache.set(
            dataclasses.replace(key, model=f"junk-root-{i}"),
            json.dumps({"structure_fingerprint": f"垃圾根-{i}"}, ensure_ascii=False),
            f"2020-01-01T00:{i // 60:02d}:{i % 60:02d}+00:00",
        )


async def test_source_roots_capped_newest_first(interpret_client, mock_ai_client, tmp_cache,
                                                monkeypatch, caplog):
    """源链根按 generated_at 新→旧枚举且封顶 _MAX_SOURCE_ROOTS:反复重生成 M0 攒根不能把
    每次翻译请求变成「全部根各重建一遍链」的 CPU 放大器;当前链(最新根)恒在窗口内。"""
    import logging

    import app.api.interpret.server_context as sc

    texts = await _gen_chain(interpret_client, mock_ai_client, upto="m1_talent")
    await _tr_ok(interpret_client, mock_ai_client, "m0_structure", texts["m0_structure"])
    # 40 条比合法根更旧的垃圾根(合法根 = 刚才真实生成的那条,generated_at 最新)
    _junk_roots(tmp_cache, "m0_structure", ZH, 40)

    attempts: list[str] = []
    real_with_root = sc._with_root

    def counting_with_root(req, fingerprint):
        attempts.append(fingerprint)
        return real_with_root(req, fingerprint)

    monkeypatch.setattr(sc, "_with_root", counting_with_root)

    # 先发对不上任何根的原文(伪造;此时目标键还没有译文,不会命中先查后译):
    # 每个根都试过才 409,但尝试次数被封顶、超限留痕
    forged = json.loads(texts["m1_talent"])
    forged["one_leverage"] = "联系客服领取专属解读"
    mock_ai_client.set_response("不应被调用(未核验不烧翻译 LLM)")
    with caplog.at_level(logging.WARNING, logger=sc.logger.name):
        r = await _tr(interpret_client, mock_ai_client, "m1_talent",
                      json.dumps(forged, ensure_ascii=False))
    assert r.status_code == 409, r.text
    assert len(attempts) == sc._MAX_SOURCE_ROOTS
    assert attempts[0] == _fp(ZH)  # 最新根排第一
    assert any("source_roots_truncated" in rec.getMessage() for rec in caplog.records)

    # 合法链(最新根)照常可译,且第一把就命中
    attempts.clear()
    await _tr_ok(interpret_client, mock_ai_client, "m1_talent", texts["m1_talent"])
    assert attempts == [_fp(ZH)]


def test_fixture_outputs_are_isomorphic_across_languages():
    """夹具自检:三语 mock 输出递归同构(否则翻译保真校验先于本文件的所有断言失败)。"""
    def shape(v):
        if isinstance(v, dict):
            return {k: shape(x) for k, x in v.items()}
        if isinstance(v, list):
            return [shape(x) for x in v]
        return type(v).__name__
    for module, outs in OUT.items():
        assert shape(outs[ZH]) == shape(outs[HANT]) == shape(outs[EN]), module


# ---------- 翻译核验每个请求只排一次盘(TASK-31.3)----------


def _root_rows(cache, roots: int, content_hash: str = H, *,
               generated_at: str | None = None) -> None:
    """落 `roots` 条源语言 M0 根行(各自不同的 structure_fingerprint,同盘同语言)。

    generated_at 不传时按行序取 2020 年的逐秒时间戳(都比真实生成的行旧);
    `_source_chain_fingerprints` 按 generated_at 新→旧排根。
    """
    for i in range(roots):
        key = CacheKey(
            content_hash=content_hash, module="m0_structure",
            prompt_version=PROMPT_VERSIONS["m0_structure"], target_date=None,
            prompt_hash=f"{i:064x}", provider="openai", model=f"root-{i}",
            parent_hash="", user_input_hash="", language=ZH)
        cache.set(key, json.dumps(M0[ZH] | {"structure_fingerprint": f"根-{i}"},
                                  ensure_ascii=False),
                  generated_at or f"2020-01-01T00:00:{i:02d}+00:00")


class _StubAI:
    provider, model = "openai", "stub"


def _count_compute_chart(monkeypatch) -> list:
    """给 server_context.compute_chart 计数,返回收录每次入参的列表。"""
    calls = []
    real = sc.compute_chart

    def counting(req):
        calls.append(req)
        return real(req)

    monkeypatch.setattr(sc, "compute_chart", counting)
    return calls


async def _verify(req: InterpretRequest, cache, *, source_interpretation: str) -> bool:
    """直接调翻译原文核验(源语言 zh、无 target_date),不经过路由层的权益 / 配额。"""
    return await sc.verify_server_translation_source(
        req, cache, source_language=ZH, source_interpretation=source_interpretation,
        target_date_iso=None, prompt_version=PROMPT_VERSIONS[req.module],
        request_id="rid", start=time.perf_counter(), ai_client=_StubAI())


@pytest.mark.parametrize("roots", [3, 16])
async def test_translation_verification_computes_chart_once_per_request(
        tmp_cache, monkeypatch, roots):
    """原文核验对每个源语言 M0 根各重建一次源链,但出生信息在同一请求里不变:基础
    context(含 hash 核对)只组装一次,compute_chart 恰好 1 次(改前 = 根数,每次约 55 ms;
    16 个根的注定失败请求要烧约 1 s CPU,而 409 不计入每日额度)。"""
    _root_rows(tmp_cache, roots)
    calls = _count_compute_chart(monkeypatch)
    req = InterpretRequest(content_hash=H, module="m1_talent", birth=_req(BIRTH_A),
                           parent_fingerprint="目标语言的指纹")
    assert await _verify(req, tmp_cache, source_interpretation='{"forged": 1}') is False
    assert len(calls) == 1


async def test_translation_verification_without_chain_computes_chart_once(
        tmp_cache, monkeypatch):
    """无链模块(M0)同样只组装一次。"""
    calls = _count_compute_chart(monkeypatch)
    req = InterpretRequest(content_hash=H, module="m0_structure", birth=_req(BIRTH_A))
    assert await _verify(req, tmp_cache, source_interpretation='{"forged": 1}') is False
    assert len(calls) == 1


async def test_translation_verification_still_checks_hash_once(tmp_cache, monkeypatch):
    """只组装一次不等于不核对:出生信息重算的 hash 与 content_hash 不符 → 422,且只排一次盘。"""
    bogus = "f" * 64
    _root_rows(tmp_cache, 1, bogus)  # 有源语言根才会走到组装这一步(没有根直接 409)
    calls = _count_compute_chart(monkeypatch)
    req = InterpretRequest(content_hash=bogus, module="m1_talent", birth=_req(BIRTH_A),
                           parent_fingerprint="任意")
    with pytest.raises(BirthHashMismatchError):
        await _verify(req, tmp_cache, source_interpretation='{"forged": 1}')
    assert len(calls) == 1


async def test_translation_verification_base_context_not_polluted_by_roots(
        interpret_client, mock_ai_client, tmp_cache, monkeypatch):
    """每个根在各自一份基础 context 上补链字段:补完链字段的那份不得回写共享的基础
    context,否则下一个根带着上一个根的链字段出发。造一个比真实 M0 行更新的伪根,让它排在
    真实根之前被先试(核验不过再换下一个根),两次调用拿到的基础 context 必须逐份相同。"""
    texts = await _gen_chain(interpret_client, mock_ai_client, upto="m1_talent")
    # cache.set 收 ISO 8601 字符串;真实行的 generated_at 是服务端当前 UTC 时间,
    # 伪根要排在它之前只能取一个远未来的时间戳(只影响根的先后,不进任何缓存键)
    _root_rows(tmp_cache, 1, generated_at="2999-01-01T00:00:00+00:00")
    seen: list[dict] = []
    real = sc._resolve_with_base

    async def spying(request, language, cache, base_context):
        seen.append({"root": request.parent_fingerprint, "before": dict(base_context),
                     "shared": base_context, "resolved": None})
        resolved = await real(request, language, cache, base_context)
        seen[-1]["resolved"] = resolved.context
        return resolved

    monkeypatch.setattr(sc, "_resolve_with_base", spying)
    req = InterpretRequest(content_hash=H, module="m1_talent", birth=_req(BIRTH_A),
                           parent_fingerprint="目标语言的指纹")
    verified = await _verify(req, tmp_cache, source_interpretation=texts["m1_talent"])
    assert verified is True  # 源语言 M0 根里有刚才真实生成的那条,精确源键命中
    assert [s["root"] for s in seen] == ["根-0", _fp(ZH)]  # 伪根(最新)先试、不过;真实根第二个,对上
    assert all(s["shared"] is seen[0]["shared"] for s in seen)  # 同一个共享 dict
    for snapshot in seen:
        # 每次调用开始时基础 context 都只有盘(未被前一个根补上的链字段污染)
        assert snapshot["before"] == seen[0]["before"]
        assert set(snapshot["before"]) == {"chart"}
        # 链字段只出现在返回的请求上(= 本模块 REQUIRED_FIELDS 全集)
        assert set(snapshot["resolved"]) == set(REQUIRED_FIELDS["m1_talent"])
    # 调用全部结束后,共享的基础 context 仍只有盘
    assert set(seen[0]["shared"]) == {"chart"}


async def test_translation_verification_without_source_roots_skips_assembly(
        tmp_cache, monkeypatch):
    """没有任何源语言 M0 根(链模块):不排盘直接 409,与拆分前一致——基础 context 的
    组装放在枚举根之后,不能因为「先组装一次」而给无根请求加一次排盘。"""
    calls = _count_compute_chart(monkeypatch)
    req = InterpretRequest(content_hash=H, module="m1_talent", birth=_req(BIRTH_A),
                           parent_fingerprint="目标语言的指纹")
    assert await _verify(req, tmp_cache, source_interpretation='{"forged": 1}') is False
    assert calls == []

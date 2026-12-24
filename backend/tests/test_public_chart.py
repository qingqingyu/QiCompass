"""POST /api/public/chart(官网免费排盘器公开端点,TASK-45.1;规格 docs/官网实现-slices/S09)。

锁五件事:
1. 与 App 同盘:对 upstream 对盘夹具直接对柱 / 对首步大运;与 /api/bazi/calculate 逐字段相等
   (含时辰未知、立春当天、23:30 出生、南半球、从格、夏令时边角等 18 个输入)
2. 响应白名单:没有 content_hash / prompt 字段 / App 专用字段,字段集合与模型一致;
   引擎失败时错误体里也没有 content_hash
3. 限流与鉴权形状:独立桶的 429 带 Retry-After(桶语义在 test_rate_limit.py),不带 token /
   带坏 token 都不是 401;不加 Cache-Control
4. CORS:白名单来源的预检与实际请求带 CORS 头(只放行 POST + Content-Type,预检缓存 86400);
   非白名单来源预检与实际请求都不带 Access-Control-Allow-Origin;/api/* 其他路由不被放开
5. 日志不含出生信息:正常 / 422 / 引擎 500 / 响应组装 500 四条路径,caplog 里找不到输入的
   日期、时间、经纬度,也没有引擎带 content_hash 的审计行(content_hash 可枚举反推出生信息)
"""

from __future__ import annotations

import logging

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

import app.api.public_chart as public_chart
from app import config
from app.errors import BaziCalculationFailedError
from app.main import app
from app.models.public_chart import PublicChartResponse
# 复用 redeem 测试的 JWT 夹具(auth_headers = 带 sub 的有效 JWT)
from tests.test_entitlement_redeem import auth_headers  # noqa: F401
from tests.fixtures.eightchar_test_cases import EIGHTCHAR_CASES
from tests.fixtures.yun_test_cases import YUN_CASES

PUBLIC_PATH = "/api/public/chart"
APP_PATH = "/api/bazi/calculate"
ALLOWED_ORIGIN = "https://knowfate.app"        # conftest 钉死的白名单之一
LOCAL_ORIGIN = "http://localhost:4321"         # conftest 钉死的白名单之二
EVIL_ORIGIN = "https://evil.example"

GOLDEN = {
    "birth_datetime": "1992-04-18T09:30:00", "timezone": "Asia/Shanghai", "gender": "male",
    "longitude": 116.4074, "latitude": 39.9042, "place_name": "北京", "zi_hour_rule": "zi_next_day",
}

# 与 App 端点逐字段比对的输入。前 8 条改自 upstream 对盘夹具(EightCharTest / YunTest,
# 经度 120.0 = 东八区中心;夹具记的是带 +08:00 的绝对时刻,API 契约是裸钟面 + IANA 时区,
# 这里按同一时刻改写),后 10 条覆盖边角:时辰未知 / 立春当天 / 23:30 / 南半球 / 从格 /
# 西半球负经度 / 夏令时跳过段 / 农历新年口径不一致 / 西偏时辰未知 / 立春当天 + 半夜不确定
PARITY_INPUTS = [
    {"id": "eightchar_test_gan_zhi",
     "body": {"birth_datetime": "2005-12-23T08:37:00", "gender": "male", "longitude": 120.0}},
    {"id": "eightchar_test7",
     "body": {"birth_datetime": "2022-08-28T01:50:00", "gender": "male", "longitude": 120.0}},
    {"id": "eightchar_test10_zi_hour_2330",   # 23:30 出生:setSect(1) 日柱 = 次日
     "body": {"birth_datetime": "1988-02-15T23:30:00", "gender": "male", "longitude": 120.0}},
    {"id": "yun_test_female",
     "body": {"birth_datetime": "1981-01-29T23:37:00", "gender": "female", "longitude": 120.0}},
    {"id": "yun_test2_male",
     "body": {"birth_datetime": "2020-01-06T11:22:00", "gender": "male", "longitude": 120.0}},
    {"id": "yun_test4_male",
     "body": {"birth_datetime": "2022-03-09T20:51:00", "gender": "male", "longitude": 120.0}},
    {"id": "golden_1992",
     "body": dict(GOLDEN)},
    {"id": "doc_example_1990",
     "body": {"birth_datetime": "1990-03-15T14:30:00", "longitude": 116.4074, "latitude": 39.9042,
              "place_name": "北京", "geoname_id": 1816670}},
    {"id": "hour_unknown",
     "body": {"birth_datetime": "1990-03-15T14:30:00", "longitude": 116.4074,
              "hour_known": False, "late_night": False}},
    {"id": "lichun_day_hour_unknown",          # 立春当天 + 时辰未知:年 / 月柱 null,不猜
     "body": {"birth_datetime": "1990-02-04T12:00:00", "longitude": 116.4074,
              "hour_known": False, "late_night": False}},
    {"id": "lichun_day_hour_unknown_late_night_unknown",   # 四柱全 null 的极端终态
     "body": {"birth_datetime": "1990-02-04T12:00:00", "longitude": 116.4074,
              "hour_known": False, "late_night": None}},
    {"id": "west_offset_hour_unknown_late_night_yes",      # 喀什:西偏,日柱确定
     "body": {"birth_datetime": "1990-03-15T23:30:00", "gender": "female", "longitude": 75.99,
              "hour_known": False, "late_night": True}},
    {"id": "special_pattern_zhuanwang",       # 从格:喜忌留空 + special_pattern
     "body": {"birth_datetime": "1903-12-01T00:30:00", "gender": "male", "longitude": 120.0}},
    {"id": "southern_hemisphere_sydney",      # 南半球(夏令时 +11:00)
     "tz": "Australia/Sydney",
     "body": {"birth_datetime": "1990-01-15T10:00:00", "gender": "female", "longitude": 151.2093,
              "latitude": -33.8688, "place_name": "Sydney"}},
    {"id": "southern_hemisphere_sao_paulo",   # 南半球 + 西半球负经度(冬令时 -03:00)
     "tz": "America/Sao_Paulo",
     "body": {"birth_datetime": "1985-06-20T08:15:00", "gender": "male", "longitude": -46.6333,
              "latitude": -23.5505}},
    {"id": "new_york",
     "tz": "America/New_York",
     "body": {"birth_datetime": "1990-03-15T10:00:00", "gender": "male", "longitude": -74.006,
              "latitude": 40.7128}},
    {"id": "dst_gap_detroit",                 # 夏令时跳过段:dst_flags 非空
     "tz": "America/Detroit",
     "body": {"birth_datetime": "2024-03-10T02:30:00", "gender": "female", "longitude": -83.05}},
    {"id": "lunar_new_year_mismatch",         # 按春节算的年份与立春不一致:透出对照
     "body": {"birth_datetime": "1986-02-05T10:00:00", "gender": "male", "longitude": 116.4074}},
]


def _parity_body(case_id: str) -> dict:
    """按 id 取对拍输入,补齐缺省项(时区东八区 / male / zi_next_day)成可发的请求体。"""
    case = next(c for c in PARITY_INPUTS if c["id"] == case_id)
    body = {**case["body"], "timezone": case.get("tz", "Asia/Shanghai"),
            "zi_hour_rule": "zi_next_day"}
    body.setdefault("gender", "male")
    return body


async def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _post(path: str, body: dict, **kwargs) -> httpx.Response:
    async with await _client() as ac:
        return await ac.post(path, json=body, **kwargs)


@pytest.fixture
def small_limiters():
    """三个桶都换成容量 2 + 固定时钟的小实例(借用 test_rate_limit 的装 / 还原),产出可拨动的时钟。"""
    from tests.test_rate_limit import _install_small_limiters, _restore_limiters

    saved, clock = _install_small_limiters()
    try:
        yield clock
    finally:
        _restore_limiters(saved)


# ===== 1. 与 App 同盘 =====


def _fixture_body(case: dict) -> dict:
    """对盘夹具(带 +08:00 的绝对时刻)→ API 契约的裸钟面 + IANA 时区(同一时刻)。

    时区取固定偏移的 Etc/GMT-8 而不是 Asia/Shanghai:夹具记的是「+08:00 的绝对时刻」,
    1991-05-18 这类落在 中国夏令时(1986–91,+09:00)里的钟面若按 Asia/Shanghai 解释会早
    一小时,时柱随之不同(那是 Asia/Shanghai 的正确结果,不是夹具的对盘对象)。
    """
    inp = case["input"]
    return {"birth_datetime": inp["birth_datetime"].replace("+08:00", ""),
            "timezone": "Etc/GMT-8", "gender": inp["gender"],
            "longitude": inp["longitude"], "zi_hour_rule": inp["zi_hour_rule"]}


@pytest.mark.parametrize("case", EIGHTCHAR_CASES, ids=[c["name"] for c in EIGHTCHAR_CASES])
async def test_public_pillars_match_upstream_ground_truth(case):
    """封装层四柱对盘(EightCharTest 7 条):公开端点的四柱干支 == upstream 期望(sect=1)。"""
    resp = await _post(PUBLIC_PATH, _fixture_body(case))
    assert resp.status_code == 200, resp.text
    pillars = resp.json()["pillars"]
    for key, expected in case["expected_pillars"].items():
        assert pillars[key]["gan_zhi"] == expected, f"{case['name']}: 柱{key}"


@pytest.mark.parametrize("case", YUN_CASES, ids=[c["name"] for c in YUN_CASES])
async def test_public_first_luck_pillar_matches_upstream_ground_truth(case):
    """封装层大运对盘(YunTest 3 条):luck_pillars[0] == upstream 期望(已跳 index=0 童限)。"""
    resp = await _post(PUBLIC_PATH, _fixture_body(case))
    assert resp.status_code == 200, resp.text
    first = resp.json()["luck_pillars"][0]
    for key, expected in case["expected_first_luck"].items():
        assert first[key] == expected, f"{case['name']}: luck[0].{key}"


@pytest.mark.parametrize(
    "case", [*EIGHTCHAR_CASES, *YUN_CASES],
    ids=[c["name"] for c in EIGHTCHAR_CASES] + [c["name"] for c in YUN_CASES],
)
async def test_public_matches_app_endpoint_on_upstream_fixtures(case):
    """验收原文:取现有对盘用例 ≥ 10 个,公开端点与 /api/bazi/calculate 逐字段相等——这 10 条
    (EightCharTest 7 + YunTest 3)就是现有夹具,同一请求体打两个端点逐字段比。"""
    body = _fixture_body(case)
    async with await _client() as ac:
        public = await ac.post(PUBLIC_PATH, json=body)
        app_resp = await ac.post(APP_PATH, json=body)
    assert public.status_code == 200 and app_resp.status_code == 200, (public.text, app_resp.text)
    pub, full = public.json(), app_resp.json()
    for field in PublicChartResponse.model_fields:
        assert pub[field] == full[field], f"{case['name']}: {field}"


async def test_public_golden_1992_04_18_beijing():
    """验收:1992-04-18 09:30 北京 男 → 壬申 甲辰 甲子 己巳,首步大运乙巳。"""
    resp = await _post(PUBLIC_PATH, dict(GOLDEN))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [body["pillars"][p]["gan_zhi"] for p in ("year", "month", "day", "hour")] == [
        "壬申", "甲辰", "甲子", "己巳"]
    assert body["luck_pillars"][0]["gan_zhi"] == "乙巳"
    assert body["year_branch_zodiac"] == "Monkey"


@pytest.mark.parametrize("case", PARITY_INPUTS, ids=[c["id"] for c in PARITY_INPUTS])
async def test_public_matches_app_endpoint_field_by_field(case):
    """同一输入,公开端点与 /api/bazi/calculate 的每个公开字段逐字段相等(与 App 同盘)。"""
    body = _parity_body(case["id"])
    async with await _client() as ac:
        public = await ac.post(PUBLIC_PATH, json=body)
        app_resp = await ac.post(APP_PATH, json=body)
    assert public.status_code == 200, public.text
    assert app_resp.status_code == 200, app_resp.text
    pub, full = public.json(), app_resp.json()
    for field in PublicChartResponse.model_fields:
        assert pub[field] == full[field], f"{case['id']}: {field}"
    # 四柱里的十神 / 藏干 / 纳音 / 长生(验收点名的子字段)确实在、且与 App 相同
    for pos in ("year", "month", "day", "hour"):
        assert pub["pillars"][pos] == full["pillars"][pos], f"{case['id']}: pillars.{pos}"
        if pub["pillars"][pos] is not None:
            for sub in ("gan_zhi", "shishen_gan", "shishen_zhi", "hide_gan", "nayin", "dishi"):
                assert sub in pub["pillars"][pos]


async def test_public_hour_unknown_and_lichun_day_shapes():
    """时辰未知 → 时柱 null、喜忌 unknown_hour、真太阳时与对照柱 null;立春当天 → 年 / 月柱 null +
    pillar_ambiguity.year=True、生肖 null(TASK-46 生肖查询据此提示补时间,不猜)。"""
    unknown = (await _post(PUBLIC_PATH, _parity_body("hour_unknown"))).json()
    assert unknown["pillars"]["hour"] is None and unknown["day_master_strength"] == "unknown_hour"
    assert unknown["true_solar_time"] is None and unknown["clock_time_pillars"] is None
    assert unknown["favorable_elements"] == [] and unknown["unfavorable_elements"] == []
    assert unknown["pillar_ambiguity"] == {"year": False, "month": False, "day": False}
    assert unknown["shensha_incomplete"] is True

    lichun = (await _post(PUBLIC_PATH, _parity_body("lichun_day_hour_unknown"))).json()
    assert lichun["pillars"]["year"] is None and lichun["pillars"]["month"] is None
    assert lichun["pillar_ambiguity"] == {"year": True, "month": True, "day": False}
    assert lichun["year_branch_zodiac"] is None and lichun["lunar_new_year_year"] is None
    assert lichun["luck_pillars"] == []   # 月柱歧义 → 大运级联置空,不猜

    all_null = (await _post(PUBLIC_PATH, _parity_body("lichun_day_hour_unknown_late_night_unknown"))).json()
    assert all(p is None for p in all_null["pillars"].values())
    assert all_null["pillar_ambiguity"] == {"year": True, "month": True, "day": True}


async def test_public_special_pattern_leaves_elements_open():
    """从格:喜忌留空 + day_master_strength=special_pattern(网站显示「Special pattern · left open」)。"""
    body = (await _post(PUBLIC_PATH, _parity_body("special_pattern_zhuanwang"))).json()
    assert body["day_master_strength"] == "special_pattern"
    assert body["favorable_elements"] == [] and body["unfavorable_elements"] == []
    assert body["pattern_hint"] == "zhuanwang"


async def test_public_zodiac_fields_for_lunar_new_year_lookup():
    """生肖查询(TASK-46):年支生肖;按春节算的年份与立春不一致时透出对照。"""
    same = (await _post(PUBLIC_PATH, dict(GOLDEN))).json()
    assert same["year_branch_zodiac"] == "Monkey" and same["lunar_new_year_year"] is None
    mismatch = (await _post(PUBLIC_PATH, _parity_body("lunar_new_year_mismatch"))).json()
    assert mismatch["year_branch_zodiac"] == "Tiger"
    assert mismatch["lunar_new_year_year"] == {"gan_zhi": "乙丑", "zodiac": "Ox"}


async def test_public_luck_pillars_skip_index_zero():
    """大运跳过 index=0 童限:没有空干支,首步即起运的第一步。"""
    body = (await _post(PUBLIC_PATH, dict(GOLDEN))).json()
    assert body["luck_pillars"] and all(lp["gan_zhi"] for lp in body["luck_pillars"])
    assert body["luck_pillars"][0]["start_age"] < body["luck_pillars"][-1]["end_age"]


async def test_public_is_deterministic():
    async with await _client() as ac:
        first = (await ac.post(PUBLIC_PATH, json=dict(GOLDEN))).json()
        second = (await ac.post(PUBLIC_PATH, json=dict(GOLDEN))).json()
    assert first == second


# ===== 2. 响应白名单 =====

_APP_ONLY_FIELDS = {
    "content_hash", "utc_offset_seconds", "ming_gong", "shen_gong", "tai_yuan", "anchor_sentence",
    "ten_god_weights", "useful_god_candidates", "meta", "year_branch_friends", "year_branch_clash",
    "born_before_lichun", "past_node", "current_luck_pillar", "current_year_pillar",
    "current_day_pillar", "current_hour_pillar", "boundary_warning",
}


async def test_public_response_is_an_allowlist_without_app_or_prompt_fields():
    """响应字段集合 == 模型声明(白名单);没有 content_hash、prompt 注入字段、App 专用字段。"""
    body = (await _post(PUBLIC_PATH, dict(GOLDEN))).json()
    assert set(body) == set(PublicChartResponse.model_fields)
    assert "content_hash" not in body and "context_token" not in body and "token" not in body
    assert not _APP_ONLY_FIELDS & set(body)
    assert "content_hash" not in PublicChartResponse.model_fields
    # 规则快照原样透出(sect=1 / zi_hour_rule / 库版本 / 喜忌规则版本)
    snap = body["calc_rule_snapshot"]
    assert snap["sect"] == 1 and snap["zi_hour_rule"] == "zi_next_day"
    assert snap["library"] == "lunar_python 1.4.8" and "xiji_rule_version" in snap


async def test_public_response_has_no_cache_control_header():
    """任务书 45.1 第 1 条:不加 Cache-Control(POST,不做 CDN 缓存)。"""
    resp = await _post(PUBLIC_PATH, dict(GOLDEN))
    assert resp.status_code == 200
    assert "cache-control" not in resp.headers


async def test_public_engine_failure_error_body_has_no_content_hash(monkeypatch):
    """引擎失败 → 500 BAZI_CALCULATION_FAILED(错误显式传播),错误体里不带 content_hash。"""

    def failing_compute(req, **_kw):
        raise BaziCalculationFailedError("排盘计算失败: ValueError: forced", content_hash="a" * 64)

    monkeypatch.setattr(public_chart, "compute_chart", failing_compute)
    resp = await _post(PUBLIC_PATH, dict(GOLDEN))
    assert resp.status_code == 500
    err = resp.json()["error"]
    assert err["code"] == "BAZI_CALCULATION_FAILED" and err["request_id"]
    assert err["content_hash"] is None


async def test_public_response_assembly_failure_is_a_sanitized_500(monkeypatch):
    """引擎输出与响应模型不符(缺字段 / 形状不对)= 代码 bug → 500,错误体不带 content_hash。"""
    real = public_chart.compute_chart

    def missing_field(req, **kw):
        result = real(req, **kw)
        del result["pillars"]
        return result

    monkeypatch.setattr(public_chart, "compute_chart", missing_field)
    resp = await _post(PUBLIC_PATH, dict(GOLDEN))
    assert resp.status_code == 500
    assert resp.json()["error"]["code"] == "BAZI_CALCULATION_FAILED"
    assert resp.json()["error"]["content_hash"] is None

    def wrong_shape(req, **kw):
        return {**real(req, **kw), "pillars": {"year": "壬申"}}

    monkeypatch.setattr(public_chart, "compute_chart", wrong_shape)
    resp = await _post(PUBLIC_PATH, dict(GOLDEN))
    assert resp.status_code == 500
    assert resp.json()["error"]["code"] == "BAZI_CALCULATION_FAILED"
    assert "壬申" not in resp.text  # pydantic 的 ValidationError 文本不外泄到响应


# ===== 3. 参数校验 / 鉴权形状 =====


@pytest.mark.parametrize("patch, bad_field", [
    ({"longitude": 999.0}, "longitude"),
    ({"latitude": 95.0}, "latitude"),
    ({"timezone": "Mars/Olympus"}, "timezone"),
    ({"gender": "unknown"}, "gender"),
    ({"birth_datetime": "1992-04-18T09:30:00+08:00"}, "birth_datetime"),   # 带 offset → 拒
    ({"birth_datetime": "1992-04-18T09:30:15"}, "birth_datetime"),        # 秒不为 0 → 拒
    ({"zi_hour_rule": "zi_same_day"}, "zi_hour_rule"),
    ({"city": "北京"}, "city"),                                           # 未知字段 → 拒(extra=forbid)
    ({"utc_offset_seconds": 28800}, "utc_offset_seconds"),                # 偏移由服务端解析
])
async def test_public_invalid_input_returns_422_structured(patch, bad_field):
    """参数非法 → 422 结构化错误(沿用 App 排盘请求的校验 + 禁 utc_offset_seconds),不猜默认值。"""
    resp = await _post(PUBLIC_PATH, {**GOLDEN, **patch})
    assert resp.status_code == 422, resp.text
    err = resp.json()["error"]
    assert err["code"] == "INVALID_INPUT" and err["request_id"]
    assert bad_field in err["message"]


async def test_public_missing_required_fields_return_422():
    resp = await _post(PUBLIC_PATH, {"birth_datetime": "1992-04-18T09:30:00"})
    assert resp.status_code == 422
    assert "longitude" in resp.json()["error"]["message"]


async def test_public_unparseable_json_returns_422():
    async with await _client() as ac:
        resp = await ac.post(PUBLIC_PATH, content=b"{not json",
                             headers={"content-type": "application/json"})
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "INVALID_INPUT"


@pytest.mark.parametrize("headers", [
    {}, {"Authorization": "Bearer not-a-jwt"}, {"Authorization": "Bearer "},
    {"Authorization": "Basic abc"},
], ids=["no_token", "garbage", "empty_bearer", "basic"])
async def test_public_never_returns_401(headers):
    """不鉴权:不带 token、带坏 token 都照常排盘,按匿名 IP 计(桶语义见 test_rate_limit.py)。"""
    resp = await _post(PUBLIC_PATH, dict(GOLDEN), headers=headers)
    assert resp.status_code == 200, resp.text


async def test_public_ignores_a_valid_jwt_too(auth_headers):
    """有效 JWT 也不改变行为:不鉴权、不走用户桶,照常 200(桶语义见 test_rate_limit.py)。"""
    resp = await _post(PUBLIC_PATH, dict(GOLDEN), headers=auth_headers)
    assert resp.status_code == 200, resp.text


async def test_public_rate_limited_response_shape(small_limiters):
    """超限 429 带 Retry-After 与 RATE_LIMITED 码(独立桶,不消耗 App 的额度)。"""
    async with await _client() as ac:
        for _ in range(2):
            assert (await ac.post(PUBLIC_PATH, json=GOLDEN)).status_code == 200
        limited = await ac.post(PUBLIC_PATH, json=GOLDEN)
        app_ok = await ac.post(APP_PATH, json=GOLDEN)
    assert limited.status_code == 429
    assert limited.headers["Retry-After"].isdigit() and int(limited.headers["Retry-After"]) >= 1
    assert limited.json()["error"]["code"] == "RATE_LIMITED"
    assert limited.json()["error"]["request_id"]
    assert app_ok.status_code == 200   # App 匿名桶没被公开桶的超限影响


# ===== 4. CORS =====


def _preflight_headers(origin: str, method: str = "POST",
                       request_headers: str = "Content-Type") -> dict:
    return {"Origin": origin, "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": request_headers}


@pytest.mark.parametrize("origin", [ALLOWED_ORIGIN, LOCAL_ORIGIN])
async def test_cors_preflight_allowed_origins(origin):
    """白名单来源的预检:200,回显 Origin,只放行 POST,预检缓存 86400,头只放行 Content-Type
    (外加 CORS 安全清单里的 Accept / Accept-Language / Content-Language,浏览器本来就不为它们预检)。"""
    async with await _client() as ac:
        resp = await ac.options(PUBLIC_PATH, headers=_preflight_headers(origin))
    assert resp.status_code == 200, resp.text
    assert resp.headers["access-control-allow-origin"] == origin
    assert resp.headers["access-control-allow-methods"] == "POST"
    assert resp.headers["access-control-max-age"] == "86400"
    allowed = {h.strip().lower() for h in resp.headers["access-control-allow-headers"].split(",")}
    assert "content-type" in allowed
    assert not {"authorization", "x-request-id", "cookie", "x-custom"} & allowed
    assert "access-control-allow-credentials" not in resp.headers


async def test_cors_actual_request_allowed_origin():
    async with await _client() as ac:
        resp = await ac.post(PUBLIC_PATH, json=dict(GOLDEN), headers={"Origin": ALLOWED_ORIGIN})
    assert resp.status_code == 200
    assert resp.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    assert "origin" in resp.headers.get("vary", "").lower()


@pytest.mark.parametrize("origin", [EVIL_ORIGIN, "http://localhost:3000", "https://knowfate.app.evil.example",
                                    "http://knowfate.app", "https://www.knowfate.app"])
async def test_cors_non_whitelisted_origin_gets_no_cors_headers(origin):
    """非白名单来源:预检与实际请求都**不返回任何 CORS 头**(任务书 45.1 第 5 条,测试锁各一条)
    ——Starlette 原生对不放行的预检仍回 Allow-Methods / Max-Age / Allow-Headers,中间件子类摘掉了。
    实际请求仍会被处理(CORS 由浏览器执行,服务器不拦)——但浏览器读不到响应。"""
    async with await _client() as ac:
        preflight = await ac.options(PUBLIC_PATH, headers=_preflight_headers(origin))
        actual = await ac.post(PUBLIC_PATH, json=dict(GOLDEN), headers={"Origin": origin})
    assert not [k for k in preflight.headers if k.lower().startswith("access-control-")]
    assert not [k for k in actual.headers if k.lower().startswith("access-control-")]
    assert "Disallowed CORS origin" in preflight.text  # Starlette 对不放行的预检回 400
    assert preflight.status_code == 400
    assert actual.status_code == 200


async def test_cors_preflight_rejects_other_methods_and_headers():
    """只放行 POST 与 Content-Type:请求 GET、或请求带 Authorization 头的预检都回 400,
    浏览器据此不发出实际请求(来源本身在白名单里,所以 Allow-Origin 仍回显——失败的是方法 / 头)。"""
    async with await _client() as ac:
        get = await ac.options(PUBLIC_PATH, headers=_preflight_headers(ALLOWED_ORIGIN, method="GET"))
        auth = await ac.options(PUBLIC_PATH, headers=_preflight_headers(
            ALLOWED_ORIGIN, request_headers="Content-Type, Authorization"))
    assert get.status_code == 400 and "Disallowed CORS method" in get.text
    assert get.headers["access-control-allow-methods"] == "POST"  # 回显的仍只有 POST
    assert auth.status_code == 400 and "Disallowed CORS headers" in auth.text
    assert "authorization" not in auth.headers["access-control-allow-headers"].lower()


async def test_cors_is_not_enabled_for_other_api_routes():
    """CORSMiddleware 是全局的,这里按 /api/public/ 前缀收窄:App 排盘端点对白名单来源也不带
    任何 CORS 头(预检落到路由器 → 405),/api/* 其他路由的跨域行为与改动前一致。"""
    async with await _client() as ac:
        actual = await ac.post(APP_PATH, json=dict(GOLDEN), headers={"Origin": ALLOWED_ORIGIN})
        preflight = await ac.options(APP_PATH, headers=_preflight_headers(ALLOWED_ORIGIN))
        health = await ac.get("/api/health", headers={"Origin": ALLOWED_ORIGIN})
    assert actual.status_code == 200
    assert not [k for k in actual.headers if k.lower().startswith("access-control-")]
    assert "access-control-allow-origin" not in preflight.headers and preflight.status_code == 405
    assert "access-control-allow-origin" not in health.headers


async def test_cors_headers_present_on_error_responses(small_limiters):
    """白名单来源收到的 422 / 429 也带 CORS 头——否则浏览器里 JS 读不到错误体,官网没法区分
    「参数不对」和「稍后再试」。(未捕获异常的 500 由最外层 ServerErrorMiddleware 生成,带不上;
    官网对 5xx 与断网同一套文案。)"""
    async with await _client() as ac:
        invalid = await ac.post(PUBLIC_PATH, json={**GOLDEN, "longitude": 999.0},
                                headers={"Origin": ALLOWED_ORIGIN})
        await ac.post(PUBLIC_PATH, json=dict(GOLDEN), headers={"Origin": ALLOWED_ORIGIN})
        await ac.post(PUBLIC_PATH, json=dict(GOLDEN), headers={"Origin": ALLOWED_ORIGIN})
        limited = await ac.post(PUBLIC_PATH, json=dict(GOLDEN), headers={"Origin": ALLOWED_ORIGIN})
    assert invalid.status_code == 422 and limited.status_code == 429
    for resp in (invalid, limited):
        assert resp.headers["access-control-allow-origin"] == ALLOWED_ORIGIN


async def test_cors_requests_without_origin_header_get_no_cors_headers():
    async with await _client() as ac:
        resp = await ac.post(PUBLIC_PATH, json=dict(GOLDEN))
    assert resp.status_code == 200
    assert not [k for k in resp.headers if k.lower().startswith("access-control-")]


# ===== 5. 日志不含出生信息 =====

# 用不容易在别处出现的数值:断言这些片段在日志里找不到
_LOG_PROBE = {
    "birth_datetime": "1987-03-14T06:07:00", "timezone": "Europe/Zurich", "gender": "female",
    "longitude": 8.5417, "latitude": 47.3769, "place_name": "Zürich",
}
# 不拿裸的 4 位数字(如 "1987")当片段:request_id 是 uuid 十六进制,有小概率撞上
_LOG_FRAGMENTS = ("1987-03-14", "06:07", "8.5417", "47.3769", "Zürich", "Europe/Zurich")


def _captured_text(records: list[logging.LogRecord]) -> str:
    return "\n".join(f"{r.getMessage()} {r.exc_text or ''}" for r in records)


async def test_logs_never_contain_birth_info_on_ok_and_422_paths(caplog):
    """正常请求 + 422 请求:应用日志里找不到输入的日期 / 时间 / 经纬度 / 城市 / 时区,
    也没有引擎带 content_hash 的审计行(content_hash = 出生信息的无密钥 sha256,可枚举反推);
    本模块自己的三行日志(ok / invalid)确实记了——否则「找不到」是空话。"""
    with caplog.at_level(logging.DEBUG):
        ok = await _post(PUBLIC_PATH, dict(_LOG_PROBE))
        bad = await _post(PUBLIC_PATH, {**_LOG_PROBE, "longitude": 999.0})
    assert ok.status_code == 200 and bad.status_code == 422
    text = _captured_text(list(caplog.records))
    assert "public.chart.ok" in text and "public.chart.invalid" in text
    assert "body.longitude: value_error" in text   # 422 日志有字段名 + 错误类型,可排障
    for fragment in _LOG_FRAGMENTS:
        assert fragment not in text, f"日志里出现了出生信息片段 {fragment!r}:\n{text}"
    for audit in ("bazi.xiji", "bazi.shensha", "bazi.pillar_ambiguity", "bazi.day_pillar_unknown",
                  "bazi.calculate.start", "tz.offset_drift"):
        assert audit not in text, f"公开请求触发了带 content_hash / 入参的审计日志 {audit}"
    assert "content_hash=" not in text


async def test_logs_never_contain_birth_info_when_engine_fails(caplog):
    """引擎失败路径:异常消息里即使回显了出生信息(这里故意构造),日志也只记帧与类型;
    响应体里同样没有 content_hash。"""
    probe = _LOG_PROBE

    def leaky_compute(req, **_kw):
        # 消息先单独拼好再 raise:日志按设计带帧的源码行,Python 3.13 起多行语句会把
        # 整条 raise 的源码都印出来——消息字面量写在 raise 里,源码文本本身就会命中
        # 下面的 "bad date" 断言(3.12 只印首行,所以以前不红)。这里要验的是异常消息
        # 不进日志,与源码怎么排版无关
        leaked = f"排盘计算失败: ValueError: bad date {req.birth_datetime} lon {req.longitude}"
        raise BaziCalculationFailedError(leaked, content_hash="b" * 64)

    with caplog.at_level(logging.DEBUG):
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(public_chart, "compute_chart", leaky_compute)
            resp = await _post(PUBLIC_PATH, dict(probe))
    assert resp.status_code == 500 and resp.json()["error"]["content_hash"] is None
    text = _captured_text(list(caplog.records))
    assert "public.chart.failed" in text and "code=BAZI_CALCULATION_FAILED" in text
    # 排障信息还在:异常类型 + 帧(定位到代码行),但不带异常消息
    assert "BaziCalculationFailedError" in text and "leaky_compute" in text
    assert "bad date" not in text
    for fragment in _LOG_FRAGMENTS:
        assert fragment not in text, f"日志里出现了出生信息片段 {fragment!r}:\n{text}"
    assert "b" * 64 not in text


async def test_any_non_bazi_exception_is_sanitized_before_the_global_handler(caplog, monkeypatch):
    """穷尽收口:引擎 try 块之外冒出的非 BaziError 异常(这里故意让消息带出生信息)也不落到
    main.py 的全局兜底 handler——那里 `logging.exception` 会把异常消息 + traceback 原样写进日志。"""
    def leaky_runtime_error(req, **_kw):
        raise RuntimeError(f"boom at {req.birth_datetime.isoformat()} lon={req.longitude}")

    monkeypatch.setattr(public_chart, "compute_chart", leaky_runtime_error)
    with caplog.at_level(logging.DEBUG):
        resp = await _post(PUBLIC_PATH, dict(_LOG_PROBE))
    assert resp.status_code == 500
    assert resp.json()["error"]["code"] == "BAZI_CALCULATION_FAILED"
    text = _captured_text(list(caplog.records))
    assert "public.chart.failed" in text and "RuntimeError" in text and "leaky_runtime_error" in text
    assert "unhandled exception" not in text   # 没有落到底层兜底 handler
    # 帧里的源码行是代码文本(f-string 模板,所以 "boom at" 这几个字会在),运行时值只在
    # 异常消息里——而消息没进日志:出生信息的实际取值在日志里一个都找不到
    for fragment in _LOG_FRAGMENTS:
        assert fragment not in text, f"日志里出现了出生信息片段 {fragment!r}:\n{text}"


async def test_logs_never_contain_birth_info_when_response_assembly_fails(caplog):
    """响应组装失败:pydantic 的 ValidationError 文本带 input_value(整份引擎结果,含出生时间)
    ——不能进日志;记下来的只有帧与类型。"""
    real = public_chart.compute_chart

    def wrong_shape(req, **kw):
        return {**real(req, **kw), "pillars": {"year": "壬申"}}

    with caplog.at_level(logging.DEBUG):
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(public_chart, "compute_chart", wrong_shape)
            resp = await _post(PUBLIC_PATH, dict(_LOG_PROBE))
    assert resp.status_code == 500
    text = _captured_text(list(caplog.records))
    assert "public.chart.failed" in text and "ValidationError" in text
    assert "input_value" not in text and "birth_wall_minute" not in text
    for fragment in _LOG_FRAGMENTS:
        assert fragment not in text, f"日志里出现了出生信息片段 {fragment!r}:\n{text}"


async def test_content_hash_never_reaches_logs_for_public_requests(caplog):
    """拿同一份出生信息在 App 端点算出的 content_hash,在公开请求的日志里找不到。"""
    with caplog.at_level(logging.DEBUG):
        resp = await _post(PUBLIC_PATH, dict(_LOG_PROBE))
    assert resp.status_code == 200
    public_text = _captured_text(list(caplog.records))
    caplog.clear()
    full = await _post(APP_PATH, dict(_LOG_PROBE))
    content_hash = full.json()["content_hash"]
    assert len(content_hash) == 64
    assert content_hash not in public_text


# ===== 6. 配置:CORS 白名单 =====


def test_cors_origins_default_to_production_site(monkeypatch):
    monkeypatch.delenv("PUBLIC_CORS_ALLOWED_ORIGINS", raising=False)
    assert config._origin_list_env("PUBLIC_CORS_ALLOWED_ORIGINS", default=("https://knowfate.app",)) \
        == ("https://knowfate.app",)
    monkeypatch.setenv("PUBLIC_CORS_ALLOWED_ORIGINS", "   ")
    assert config._origin_list_env("PUBLIC_CORS_ALLOWED_ORIGINS", default=("https://knowfate.app",)) \
        == ("https://knowfate.app",)


def test_cors_origins_parse_comma_separated_and_lowercase(monkeypatch):
    monkeypatch.setenv("PUBLIC_CORS_ALLOWED_ORIGINS",
                       "https://KnowFate.App, http://localhost:4321 ,,https://Preview.example:8443")
    assert config._origin_list_env("PUBLIC_CORS_ALLOWED_ORIGINS", default=()) == (
        "https://knowfate.app", "http://localhost:4321", "https://preview.example:8443")


@pytest.mark.parametrize("bad", [
    "knowfate.app",                 # 没有协议
    "https://knowfate.app/",        # 尾斜杠
    "https://knowfate.app/en",      # 带路径
    "https://knowfate.app?x=1",     # 带查询串
    "ftp://knowfate.app",           # 非法协议
    "https://user@knowfate.app",    # 带 userinfo
])
def test_cors_origins_reject_malformed_entries(monkeypatch, bad):
    """不是 Origin 形态的值浏览器永远不会这样发 → 静默永不匹配;启动期直接报错。"""
    monkeypatch.setenv("PUBLIC_CORS_ALLOWED_ORIGINS", bad)
    with pytest.raises(ValueError, match="PUBLIC_CORS_ALLOWED_ORIGINS"):
        config._origin_list_env("PUBLIC_CORS_ALLOWED_ORIGINS", default=("https://knowfate.app",))


def test_cors_origins_drop_default_ports_like_browsers_do(monkeypatch):
    """浏览器发的 Origin 省略默认端口(RFC 6454):https://x:443 归一成 https://x 才能精确匹配;
    非默认端口原样保留;IPv6 字面量带端口时保留方括号。"""
    monkeypatch.setenv("PUBLIC_CORS_ALLOWED_ORIGINS",
                       "https://knowfate.app:443, http://localhost:80, http://localhost:4321, http://[::1]:4321")
    assert config._origin_list_env("PUBLIC_CORS_ALLOWED_ORIGINS", default=()) == (
        "https://knowfate.app", "http://localhost", "http://localhost:4321", "http://[::1]:4321")


def test_cors_origins_reject_unparseable_port_with_the_variable_name(monkeypatch):
    monkeypatch.setenv("PUBLIC_CORS_ALLOWED_ORIGINS", "https://knowfate.app:abc")
    with pytest.raises(ValueError, match="PUBLIC_CORS_ALLOWED_ORIGINS.*knowfate.app:abc"):
        config._origin_list_env("PUBLIC_CORS_ALLOWED_ORIGINS", default=("https://knowfate.app",))


def test_cors_origins_must_not_be_empty_after_parsing(monkeypatch):
    monkeypatch.setenv("PUBLIC_CORS_ALLOWED_ORIGINS", " , ,")
    with pytest.raises(ValueError, match="没有任何有效项"):
        config._origin_list_env("PUBLIC_CORS_ALLOWED_ORIGINS", default=("https://knowfate.app",))


async def test_response_serialization_failure_is_sanitized_too(caplog, monkeypatch):
    """路由返回之后 FastAPI 按 response_model 序列化,这一步失败(字段序列化器抛 PydanticSerializationError;
    值不符 response_model 时是 ResponseValidationError)也走脱敏 500:不落到全局兜底 handler(它的日志
    带异常原文 = 整份响应的序列化现场,含真太阳时),且响应带 CORS 头。
    用 model_copy 绕过校验造一个序列化不了的真太阳时字段。"""
    good_class = public_chart.PublicChartResponse

    class Broken(good_class):
        @classmethod
        def from_engine_result(cls, result):
            return good_class.from_engine_result(result).model_copy(
                update={"true_solar_time": object()})

    monkeypatch.setattr(public_chart, "PublicChartResponse", Broken)
    with caplog.at_level(logging.DEBUG):
        async with await _client() as ac:
            resp = await ac.post(PUBLIC_PATH, json=dict(_LOG_PROBE),
                                 headers={"Origin": ALLOWED_ORIGIN})
    assert resp.status_code == 500, resp.text
    assert resp.json()["error"]["code"] == "BAZI_CALCULATION_FAILED"
    assert resp.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    text = _captured_text(list(caplog.records))
    assert "public.chart.failed" in text and "unhandled exception" not in text
    assert "input_value" not in text
    for fragment in _LOG_FRAGMENTS:
        assert fragment not in text, f"日志里出现了出生信息片段 {fragment!r}:\n{text}"

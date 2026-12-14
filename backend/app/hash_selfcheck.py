"""content_hash 金样本自检——部署前在新镜像里跑,退出码非 0 就不上线。

为什么需要(TASK-31.2):D4 B1 起每个付费请求都由服务端用出生信息重算
`content_hash` 并与手机存的值比对。hash 里有一项是出生时刻的 UTC 偏移:首次排盘时
来自服务端的 tzdata,而 tzdata 不时修订历史数据,部署镜像又不固定版本。修订之后
新排的盘与此前同一出生信息的盘 hash 不同;已有用户不受影响(TASK-32.2 / D2:之后的
请求回传首次排盘时服务端给的偏移,不查 tzdata)。新镜像换了 tzdata、或有人改了
hash 公式 / 排盘规则,仓库里的测试都提示不了——测试跑在开发机的环境里。

做什么:对 14 个时区历史敏感的出生输入,走生产同一个入口
(`context_assembler.compute_chart`,含时区解析)重算 hash 与 UTC 偏移,与
写死的金样本比对。每个用例走两条路径(TASK-32.2 / D2):

- 不带偏移:首次排盘,偏移取自本机 tzdata。这一类变了 = 镜像的 tzdata 与
  生成金样本时不同(只影响新排的盘)
- 带偏移:之后的请求回传服务端给过的偏移,不查 tzdata。这一类变了 = hash
  公式或引擎变了(已有用户的盘都会受影响)

- 全部一致:退出码 0
- 有不一致:逐条打印差异、属于哪一类 + 当前 tzdata 版本,退出码 1。再决定是否上线

何时跑:只在发版步骤里跑(`docs/后端部署设计决策.md` §5),不接进服务启动
(TASK-31 D3)。`tests/test_hash_selfcheck.py` 保证本命令自身可用。

金样本的版本:hash v2(TASK-32.3 / D1,2026-12-13 重算)——墙钟时间精确到分钟 + 偏移
(秒)+ 性别 + 经度 + 子时规则,一个 hash 只对应一张盘。改 hash 公式或引擎排盘规则时
有意重算金样本,并在此处记一笔。
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import TZPATH

from app.context_assembler import compute_chart
from app.models.bazi import BaziCalculateRequest

# 生成金样本的环境。本机算出的 hash 与金样本不同时,先对照这三项。
GOLDEN_PYTHON_VERSION = "3.12.1"
GOLDEN_TZDATA_VERSION = "2026f-rearguard"
GOLDEN_LUNAR_PYTHON_VERSION = "1.4.8"


@dataclass(frozen=True)
class GoldenCase:
    name: str
    birth: datetime            # 出生本地钟面;时辰未知的用例传 12:00(引擎换成占位时刻)
    timezone: str
    gender: str
    longitude: float
    latitude: float
    hour_known: bool
    late_night: bool | None
    expected_hash: str
    expected_utcoffset_seconds: int


# 覆盖:中国 1986–1991 夏令时、1940 年代;台湾、香港的历史夏令时;印度战时
# 时区;英国 1968–1971 全年夏令时;美国夏令时的跳过段与重复段(验证 fold
# 规则);巴西夏令时(2019 年已废止);时辰未知的三种 late_night 状态和节气
# 当日的柱歧义。
GOLDEN_CASES: tuple[GoldenCase, ...] = (
    GoldenCase(
        name="cn_baseline", birth=datetime(1990, 3, 15, 14, 30),
        timezone="Asia/Shanghai", gender="male", longitude=116.40, latitude=39.90,
        hour_known=True, late_night=None,
        expected_hash="71d243de3fba11094a5fdab81a19f6bda5663372ce8067f19d6036ee375593f5",
        expected_utcoffset_seconds=28800),
    GoldenCase(
        name="cn_dst_1988", birth=datetime(1988, 7, 15, 10, 0),
        timezone="Asia/Shanghai", gender="female", longitude=121.47, latitude=31.23,
        hour_known=True, late_night=None,
        expected_hash="d66f40625c95f55d9b6decbb5614933282da3b3099eaadd85d92626dafc6d335",
        expected_utcoffset_seconds=32400),
    GoldenCase(
        name="cn_1940s", birth=datetime(1946, 6, 1, 8, 0),
        timezone="Asia/Shanghai", gender="male", longitude=121.47, latitude=31.23,
        hour_known=True, late_night=None,
        expected_hash="6914d67895cf680d66fc0c6a88f67d4f551cba1aac7db68aa310be9a2f522e5d",
        expected_utcoffset_seconds=32400),
    GoldenCase(
        name="tw_dst_1975", birth=datetime(1975, 6, 1, 12, 0),
        timezone="Asia/Taipei", gender="female", longitude=121.56, latitude=25.03,
        hour_known=True, late_night=None,
        expected_hash="0d29e7e890554977157867babd86077cf2b1505ddd75064db9c2f1841c5af345",
        expected_utcoffset_seconds=32400),
    GoldenCase(
        name="hk_1970", birth=datetime(1970, 6, 1, 12, 0),
        timezone="Asia/Hong_Kong", gender="male", longitude=114.17, latitude=22.32,
        hour_known=True, late_night=None,
        expected_hash="0814bb9a2e09466427a956a68b44aceb8957494a34257250d180bff0cd01210e",
        expected_utcoffset_seconds=32400),
    GoldenCase(
        name="in_1945", birth=datetime(1945, 8, 15, 12, 0),
        timezone="Asia/Kolkata", gender="female", longitude=88.36, latitude=22.57,
        hour_known=True, late_night=None,
        expected_hash="056b3fa59a064183f60ed3f1bac404ad4c20eb532e9c9b1afbc9cec95ee8427a",
        expected_utcoffset_seconds=23400),
    GoldenCase(
        name="uk_bst_1968", birth=datetime(1968, 11, 1, 12, 0),
        timezone="Europe/London", gender="male", longitude=-0.13, latitude=51.51,
        hour_known=True, late_night=None,
        expected_hash="78222b4f8c48debf3524bac17d0acabc45a8f94eba82c705593ac7be7a12f1fc",
        expected_utcoffset_seconds=3600),
    GoldenCase(
        name="us_gap_2021", birth=datetime(2021, 3, 14, 2, 30),   # 春令时跳过段
        timezone="America/New_York", gender="female", longitude=-74.01, latitude=40.71,
        hour_known=True, late_night=None,
        expected_hash="d2dce03ab44d52a0bec7b56a0eae7cbf9081a4e06c32907280f0f75a2f2c2e0f",
        expected_utcoffset_seconds=-18000),
    GoldenCase(
        name="us_overlap_2021", birth=datetime(2021, 11, 7, 1, 30),  # 秋令时重复段
        timezone="America/New_York", gender="male", longitude=-74.01, latitude=40.71,
        hour_known=True, late_night=None,
        expected_hash="2039719271eef98c63223bedb1047cdf48f1e65cc0b646025fa5ffeafe788719",
        expected_utcoffset_seconds=-14400),
    GoldenCase(
        name="br_dst_1995", birth=datetime(1995, 1, 15, 12, 0),
        timezone="America/Sao_Paulo", gender="female", longitude=-46.63, latitude=-23.55,
        hour_known=True, late_night=None,
        expected_hash="d726f94548423964d0681b1af592123bdfa59069e6632ea57e2009c76eeb24ad",
        expected_utcoffset_seconds=-7200),
    GoldenCase(
        name="cn_unknown_hour", birth=datetime(1995, 5, 20, 12, 0),
        timezone="Asia/Shanghai", gender="male", longitude=116.40, latitude=39.90,
        hour_known=False, late_night=None,
        expected_hash="9d569c8e842882a90f0a9352fb15687e9a45084970f2f12a971fb8ad1c71d3fd",
        expected_utcoffset_seconds=28800),
    GoldenCase(
        name="cn_unknown_lichun", birth=datetime(2000, 2, 4, 12, 0),  # 立春当日,三柱都有歧义
        timezone="Asia/Shanghai", gender="female", longitude=116.40, latitude=39.90,
        hour_known=False, late_night=None,
        expected_hash="fe9962cd82545d7d8e5ec3586910524c531d6ab4cb5760bb3886ee67e37229f5",
        expected_utcoffset_seconds=28800),
    GoldenCase(
        name="cn_unknown_latenight", birth=datetime(1992, 8, 8, 12, 0),
        timezone="Asia/Shanghai", gender="male", longitude=116.40, latitude=39.90,
        hour_known=False, late_night=True,
        expected_hash="c76f9f88e459f6dd014d49fd82ea244d3a4fae10196d675b9819818ac4169cbb",
        expected_utcoffset_seconds=28800),
    GoldenCase(
        name="cn_unknown_daytime", birth=datetime(1992, 8, 8, 12, 0),
        timezone="Asia/Shanghai", gender="male", longitude=116.40, latitude=39.90,
        hour_known=False, late_night=False,
        expected_hash="d33507d45407ec33b277b03db062a09dab7ea2df4f6772c489a14f1a05b254ab",
        expected_utcoffset_seconds=28800),
)


def _read_text(path: Path) -> str | None:
    """读诊断文件的全文;读不到返回 None。

    只服务于 tzdata 版本探测:它不是检查本身,所以文件不存在 / 无权限 / 被同名
    目录占名等 OSError 一律按「读不到」处理,不向上抛(TASK-31.2 明确允许的唯一
    例外)。编码按 ascii、解码失败替换成 U+FFFD,版本串仍可辨认。
    """
    try:
        with path.open("r", encoding="ascii", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def tzdata_version() -> str:
    """当前环境里 zoneinfo 搜索路径(TZPATH)下的 tzdata 版本,读不到返回 "unknown"。

    依次读 `zoneinfo.TZPATH` 各目录下的 `tzdata.zi` 首行(`# version 2026e`)
    与 `+VERSION` 文件。口径仅限 TZPATH 下的系统数据:装了 PyPI 的 `tzdata`
    包时 zoneinfo 会优先用它,这里读不到(本仓库不装该包,`requirements.txt`
    无此依赖)。版本只是诊断信息,不是检查本身,所以读不到不抛异常。
    """
    for root in TZPATH:
        text = _read_text(Path(root) / "tzdata.zi")
        if text is not None:
            match = re.match(r"#\s*version\s+(\S+)", text.partition("\n")[0].strip())
            if match:
                return match.group(1)
        content = _read_text(Path(root) / "+VERSION")
        if content is not None and content.strip():
            return content.strip()
    return "unknown"


def _request(case: GoldenCase, *, utc_offset_seconds: int | None = None) -> BaziCalculateRequest:
    return BaziCalculateRequest(
        birth_datetime=case.birth, timezone=case.timezone, gender=case.gender,
        longitude=case.longitude, latitude=case.latitude,
        hour_known=case.hour_known, late_night=case.late_night,
        utc_offset_seconds=utc_offset_seconds)


# 不一致的三种来源(check() 的分类文案;哪一类都不该上线,但处置不同)
_TZDATA_CHANGED = "不带偏移(首次排盘,偏移取自 tzdata)变了:镜像的 tzdata 与生成金样本时不同,只影响新排的盘"
_FORMULA_CHANGED = "带偏移(之后的请求,不查 tzdata)变了:hash 公式或引擎变了,已有用户的盘都会受影响"
_PATHS_DIVERGE = "带偏移与不带偏移排出的盘不同:引擎没有按请求回传的偏移排盘"


def check() -> list[str]:
    """重算全部金样本。返回不一致用例的说明;全部一致返回空列表。

    每个用例走两条路径(与生产的两种请求一一对应):
    - 不带偏移:首次排盘,偏移取自本机 tzdata
    - 带偏移:之后的请求,把该用例期望的偏移作为 `utc_offset_seconds` 传入,不查 tzdata

    两条路径算出的 hash 与四柱都必须等于金样本。按「哪条路径先不对」分类,一个根因
    只点名一类:
    - 不带偏移的偏移(秒)≠ 期望 = tzdata 变了。hash 里只有偏移(秒)来自 tzdata,
      所以这是 tzdata 漂移的充分判据;此时两条路径的 hash 不同是 D2 的预期,不另记
    - 其余 hash 对不上(带偏移变了;或不带偏移变了而偏移没变)= hash 公式 / 引擎变了
    - 不带偏移路径完好、两条路径却排出不同的盘 = 引擎没有按回传的偏移排盘
    排盘或时区解析本身抛的异常原样上抛(环境缺 tzdata 等),不转成「不一致」。
    """
    version = tzdata_version()
    mismatches: list[str] = []
    for case in GOLDEN_CASES:
        plain = compute_chart(_request(case))
        pinned = compute_chart(
            _request(case, utc_offset_seconds=case.expected_utcoffset_seconds))
        plain_hash, pinned_hash = plain["content_hash"], pinned["content_hash"]
        actual_offset = plain["utc_offset_seconds"]
        tzdata_changed = actual_offset != case.expected_utcoffset_seconds
        problems: list[str] = []
        if tzdata_changed:
            problems.append(_TZDATA_CHANGED)
        if (pinned_hash != case.expected_hash
                or (plain_hash != case.expected_hash and not tzdata_changed)):
            problems.append(_FORMULA_CHANGED)
        if (not tzdata_changed
                and (plain_hash != pinned_hash or plain["pillars"] != pinned["pillars"])):
            problems.append(_PATHS_DIVERGE)
        if not problems:
            continue
        mismatches.append(
            f"{case.name}[{' / '.join(problems)}]: "
            f"hash 期望 {case.expected_hash} / 实际 "
            f"不带偏移 {plain_hash}、带偏移 {pinned_hash}; "
            f"UTC 偏移(秒)期望 {case.expected_utcoffset_seconds} / 实际 {actual_offset}(本机 tzdata); "
            f"tzdata 版本 {version}")
    return mismatches


def main() -> int:
    version = tzdata_version()
    tzpath = " ".join(TZPATH)
    mismatches = check()
    if not mismatches:
        print(f"content_hash 金样本 {len(GOLDEN_CASES)} 个全部一致(带偏移 / 不带偏移两条路径;"
              f"tzdata {version},TZPATH {tzpath})")
        return 0
    print(f"content_hash 金样本 {len(mismatches)}/{len(GOLDEN_CASES)} 个与期望不一致,不要上线:")
    for line in mismatches:
        print(f"- {line}")
    print("怎么看:「带偏移变了」= hash 公式或引擎变了(已有用户全部受影响,回滚或有意重算"
          "金样本);「不带偏移变了」而带偏移没变 = 镜像的 tzdata 与生成金样本时不同,"
          "只影响新排的盘(对照发版说明决定是否接受,并把金样本的偏移更新到新 tzdata)")
    print(f"当前环境:tzdata {version},TZPATH {tzpath},"
          f"Python {sys.version.split()[0]};"
          f"金样本生成环境:tzdata {GOLDEN_TZDATA_VERSION},"
          f"Python {GOLDEN_PYTHON_VERSION},lunar_python {GOLDEN_LUNAR_PYTHON_VERSION}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

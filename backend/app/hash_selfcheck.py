"""content_hash 金样本自检——部署前在新镜像里跑,退出码非 0 就不上线。

为什么需要(TASK-31.2):D4 B1 起每个付费请求都由服务端用出生信息重算
`content_hash` 并与手机存的值比对。hash 里有一项是系统 tzdata 给出的历史
UTC 偏移;tzdata 不时修订历史数据,部署镜像又不固定版本。修订一旦覆盖到某位
用户的出生时刻,这位用户的 hash 就变:付费请求全部 422,挂在旧 hash 上的
权益和缓存都对不上,而仓库里此前没有任何测试能提示。

做什么:对 14 个时区历史敏感的出生输入,走生产同一个入口
(`context_assembler.compute_chart`,含时区解析)重算 hash 与 UTC 偏移,与
写死的金样本比对。

- 全部一致:退出码 0
- 有不一致:逐条打印差异 + 当前 tzdata 版本,退出码 1。此时先判断是哪种
  来源——部署镜像换了 tzdata 版本(预期内,但要在上线前知道有多少老用户
  受影响),还是有人改了 hash 公式(`core/content_hash.py`;D1 / D2 落地时
  金样本有意重算)——再决定是否上线

何时跑:只在发版步骤里跑(`docs/后端部署设计决策.md` §5),不接进服务启动
(TASK-31 D3)。`tests/test_hash_selfcheck.py` 保证本命令自身可用。

已知边界(本自检不覆盖):hash 按 2 小时时辰桶算,墙钟桶内的真太阳时可能
跨时辰,同一个 hash 可能对应时柱不同的盘(TASK-31 D1,由后续任务修)。
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import TZPATH

from app.context_assembler import compute_chart
from app.core.tz_resolution import resolve_wall_time
from app.engine.bazi_engine import hour_unknown_placeholder
from app.models.bazi import BaziCalculateRequest

# 生成金样本的环境。本机算出的 hash 与金样本不同时,先对照这三项。
GOLDEN_PYTHON_VERSION = "3.13.18"
GOLDEN_TZDATA_VERSION = "2026e"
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
    expected_utcoffset_minutes: int


# 覆盖:中国 1986–1991 夏令时、1940 年代;台湾、香港的历史夏令时;印度战时
# 时区;英国 1968–1971 全年夏令时;美国夏令时的跳过段与重复段(验证 fold
# 规则);巴西夏令时(2019 年已废止);时辰未知的三种 late_night 状态和节气
# 当日的柱歧义。
GOLDEN_CASES: tuple[GoldenCase, ...] = (
    GoldenCase(
        name="cn_baseline", birth=datetime(1990, 3, 15, 14, 30),
        timezone="Asia/Shanghai", gender="male", longitude=116.40, latitude=39.90,
        hour_known=True, late_night=None,
        expected_hash="8530d4675b28a2f3d7222da3c38d4475ce991e6193fc92e950b8df668df1afb9",
        expected_utcoffset_minutes=480),
    GoldenCase(
        name="cn_dst_1988", birth=datetime(1988, 7, 15, 10, 0),
        timezone="Asia/Shanghai", gender="female", longitude=121.47, latitude=31.23,
        hour_known=True, late_night=None,
        expected_hash="8345eaf1264e6c45f5ab492bcaf1c5d8b89483be9b0cbe167ee4ead5b46b2de1",
        expected_utcoffset_minutes=540),
    GoldenCase(
        name="cn_1940s", birth=datetime(1946, 6, 1, 8, 0),
        timezone="Asia/Shanghai", gender="male", longitude=121.47, latitude=31.23,
        hour_known=True, late_night=None,
        expected_hash="edca878a2ff4249077f8f8adcaa89ead2de8fe6169afbe07f778bd63e0b3f44c",
        expected_utcoffset_minutes=540),
    GoldenCase(
        name="tw_dst_1975", birth=datetime(1975, 6, 1, 12, 0),
        timezone="Asia/Taipei", gender="female", longitude=121.56, latitude=25.03,
        hour_known=True, late_night=None,
        expected_hash="ab9391cc8c429939a317f81421036e8c517314ad1ceb6bd8871f8c0202ddfbd1",
        expected_utcoffset_minutes=540),
    GoldenCase(
        name="hk_1970", birth=datetime(1970, 6, 1, 12, 0),
        timezone="Asia/Hong_Kong", gender="male", longitude=114.17, latitude=22.32,
        hour_known=True, late_night=None,
        expected_hash="74f06b902cb40c8cbfae86bac0d1b87137a972e4ddf63f710b01d0cee97d553b",
        expected_utcoffset_minutes=540),
    GoldenCase(
        name="in_1945", birth=datetime(1945, 8, 15, 12, 0),
        timezone="Asia/Kolkata", gender="female", longitude=88.36, latitude=22.57,
        hour_known=True, late_night=None,
        expected_hash="4bfd1a9a3a87c13af436234746aef07255e5a39a604ed0d9c8ad8f43b0bb309e",
        expected_utcoffset_minutes=390),
    GoldenCase(
        name="uk_bst_1968", birth=datetime(1968, 11, 1, 12, 0),
        timezone="Europe/London", gender="male", longitude=-0.13, latitude=51.51,
        hour_known=True, late_night=None,
        expected_hash="ae42016f86ea123bc26cd80639075728a0fb55e3f49bafde688460083bf7b4dc",
        expected_utcoffset_minutes=60),
    GoldenCase(
        name="us_gap_2021", birth=datetime(2021, 3, 14, 2, 30),   # 春令时跳过段
        timezone="America/New_York", gender="female", longitude=-74.01, latitude=40.71,
        hour_known=True, late_night=None,
        expected_hash="57b7a5df5e70dc748ad361cd81ffb29991810db7d6039134c6ae780d325d4067",
        expected_utcoffset_minutes=-300),
    GoldenCase(
        name="us_overlap_2021", birth=datetime(2021, 11, 7, 1, 30),  # 秋令时重复段
        timezone="America/New_York", gender="male", longitude=-74.01, latitude=40.71,
        hour_known=True, late_night=None,
        expected_hash="1c4ae2546c6cfd4e3959ce0353cac37f6fcff92ad33929939a6d31ae046a5b64",
        expected_utcoffset_minutes=-240),
    GoldenCase(
        name="br_dst_1995", birth=datetime(1995, 1, 15, 12, 0),
        timezone="America/Sao_Paulo", gender="female", longitude=-46.63, latitude=-23.55,
        hour_known=True, late_night=None,
        expected_hash="3d2cd8851797f1a2e5f6cc9e72b411a024b211ba93065fcc39d4c3d5f9d3cdd6",
        expected_utcoffset_minutes=-120),
    GoldenCase(
        name="cn_unknown_hour", birth=datetime(1995, 5, 20, 12, 0),
        timezone="Asia/Shanghai", gender="male", longitude=116.40, latitude=39.90,
        hour_known=False, late_night=None,
        expected_hash="4a253199edbc01cb808f881a7d06c744ed671d3102903743513ed8b307651643",
        expected_utcoffset_minutes=480),
    GoldenCase(
        name="cn_unknown_lichun", birth=datetime(2000, 2, 4, 12, 0),  # 立春当日,三柱都有歧义
        timezone="Asia/Shanghai", gender="female", longitude=116.40, latitude=39.90,
        hour_known=False, late_night=None,
        expected_hash="7995593b69b4d3cb7b8d9395fafc281e8bab9a5b8d5b820c6ade135e5d1af67c",
        expected_utcoffset_minutes=480),
    GoldenCase(
        name="cn_unknown_latenight", birth=datetime(1992, 8, 8, 12, 0),
        timezone="Asia/Shanghai", gender="male", longitude=116.40, latitude=39.90,
        hour_known=False, late_night=True,
        expected_hash="ed3e090d283a1402f69588cf4005dd07a969eaeec98157d1dd558249e519b090",
        expected_utcoffset_minutes=480),
    GoldenCase(
        name="cn_unknown_daytime", birth=datetime(1992, 8, 8, 12, 0),
        timezone="Asia/Shanghai", gender="male", longitude=116.40, latitude=39.90,
        hour_known=False, late_night=False,
        expected_hash="26c38bda87855bf62e89eae062b1182de02a51893b92802c0e75a275f2123a2a",
        expected_utcoffset_minutes=480),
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


def _request(case: GoldenCase) -> BaziCalculateRequest:
    return BaziCalculateRequest(
        birth_datetime=case.birth, timezone=case.timezone, gender=case.gender,
        longitude=case.longitude, latitude=case.latitude,
        hour_known=case.hour_known, late_night=case.late_night)


def _utcoffset_minutes(case: GoldenCase) -> int:
    """生产同款时区解析下,该出生时刻的 UTC 偏移(取整到分钟,与 hash payload 同口径)。

    时辰未知的用例与 compute_chart 一样先换成占位时刻——偏移按占位时刻所在
    的日期取,与 hash 里实际入 payload 的值一致。

    这两行是 `context_assembler.compute_chart` 前两步(占位 → resolve_wall_time)
    的同口径复写:排盘结果里不带 UTC 偏移,只能单独解析一次。改那边的解析方式
    时(如 TASK-31 D2「请求带偏移,不再查 tzdata」)必须同步改这里,否则不一致
    说明里的「实际偏移」会与 hash 实际用的值对不上。
    """
    wall = (case.birth if case.hour_known
            else hour_unknown_placeholder(case.birth, case.late_night))
    offset = resolve_wall_time(wall, case.timezone).aware.utcoffset()
    assert offset is not None  # aware datetime 的 utcoffset 恒非 None
    return int(offset.total_seconds() // 60)


def check() -> list[str]:
    """重算全部金样本。返回不一致用例的说明;全部一致返回空列表。

    排盘或时区解析本身抛的异常原样上抛(环境缺 tzdata 等),不转成「不一致」。
    """
    version = tzdata_version()
    mismatches: list[str] = []
    for case in GOLDEN_CASES:
        actual_hash = compute_chart(_request(case))["content_hash"]
        actual_offset = _utcoffset_minutes(case)
        if actual_hash == case.expected_hash and actual_offset == case.expected_utcoffset_minutes:
            continue
        mismatches.append(
            f"{case.name}: hash 期望 {case.expected_hash} / 实际 {actual_hash}; "
            f"UTC 偏移(分钟)期望 {case.expected_utcoffset_minutes} / 实际 {actual_offset}; "
            f"tzdata 版本 {version}")
    return mismatches


def main() -> int:
    version = tzdata_version()
    tzpath = " ".join(TZPATH)
    mismatches = check()
    if not mismatches:
        print(f"content_hash 金样本 {len(GOLDEN_CASES)} 个全部一致"
              f"(tzdata {version},TZPATH {tzpath})")
        return 0
    print(f"content_hash 金样本 {len(mismatches)}/{len(GOLDEN_CASES)} 个与期望不一致,不要上线:")
    for line in mismatches:
        print(f"- {line}")
    print(f"当前环境:tzdata {version},TZPATH {tzpath},"
          f"Python {sys.version.split()[0]};"
          f"金样本生成环境:tzdata {GOLDEN_TZDATA_VERSION},"
          f"Python {GOLDEN_PYTHON_VERSION},lunar_python {GOLDEN_LUNAR_PYTHON_VERSION}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""iOS 节气表导出器(引导流程日期弹层「实时读出三柱」的查表数据,2026-12-28)。

产出 ios/QiCompass/QiCompass/Shared/SolarTermTable.swift(整文件,生成物勿手改):
- ganzhi60:六十甲子(甲子 … 癸亥),天干 / 地支表取自 lunar_python
- dayAnchor:1900-01-01 正午的日柱在 ganzhi60 的序号(lunar_python 实排,setSect(1))
- years:1900–2100 每年一条 122 字符——2 位「立春后年柱序号」+ 12 节 × 10 字符
  「MMDDHHmm + 2 位月柱序号」;12 节按公历年内的顺序 = 小寒 立春 惊蛰 清明 立夏 芒种
  小暑 立秋 白露 寒露 立冬 大雪,时刻为北京时间(lunar_python 节气表的口径),
  月柱序号 = 交节 2 分钟后 EightChar.getMonth() 在 ganzhi60 的序号

为什么是查表不是客户端排盘:全局约束「所有排盘走后端 lunar_python,客户端不做历法计算」。
日期弹层里的读数只是预览,客户端**只查这张由 lunar_python 生成的表** + 做公历日序加减;
真正的四柱仍由后端排盘给出。

与后端口径(CLAUDE.md「八字计算必须确定性」;命理引擎设计决策.md 决策 5,2026-12-29):节气是全球
同一瞬间,lunar_python 的节气时刻是北京时间——后端把真太阳时放到北京标准钟面上再定年柱 / 月柱
(core/term_clock.py::term_clock;日柱 / 时柱仍按当地真太阳时);客户端照同一规则把当地钟面换算成
北京钟面查表,差别只在真太阳时修正量(客户端不算),所以交节时刻 ±BOUNDARY_MINUTES 内客户端标
「交界,排盘后确定」,不替后端下结论。

硬约束:
- **确定性**:同一 lunar_python 版本重跑 byte-identical(文件里不写时间戳)
- **自检 fail-loud**:年柱序号 ≠ (年−4) mod 60、相邻两节月柱序号不 +1、抽样日期按本表
  规则推出的三柱与 lunar_python 直排不一致、节气日期落在预期公历月之外 → 非零退出
- **--check**:重算后与仓库里的文件逐字节比对,不一致非零退出(tools/check.py 的
  `ios-solar-terms` 项;拦手改生成物与改了脚本 / 范围后忘记写回)

用法(需要 backend venv;非 venv 解释器自动切换,见 tools/backend_python.py):
  python3 tools/export_ios_solar_terms.py          # 写回 SolarTermTable.swift
  python3 tools/export_ios_solar_terms.py --check  # 只比对
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

# venv 定位统一走 tools/backend_python.py:lunar_python 只在 backend venv 里
sys.path.insert(0, str(Path(__file__).resolve().parent))
from backend_python import ensure_backend_python  # noqa: E402

ensure_backend_python(probe=("lunar_python",))

from lunar_python import Solar  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
OUT_SWIFT = REPO / "ios" / "QiCompass" / "QiCompass" / "Shared" / "SolarTermTable.swift"

FIRST_YEAR = 1900
LAST_YEAR = 2100
# 12 节(定月柱的节气;中气不换月)按公历年内的先后顺序
JIE_IN_ORDER = ["小寒", "立春", "惊蛰", "清明", "立夏", "芒种",
                "小暑", "立秋", "白露", "寒露", "立冬", "大雪"]
# 每个节应落在的公历月(自检用)
JIE_EXPECTED_MONTH = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
# 交节时刻附近客户端标「交界」的半宽(分钟):盖住中国境内真太阳时修正量
# (经度差 ±5° → ±20 分钟 + 均时差 ±16 分钟;西域 / 海外更宽,排盘后才知道)
BOUNDARY_MINUTES = 180
SECT = 1  # 23:00 换日,与产品全局决策一致(库默认 sect=2)


def lunar_python_version() -> str:
    from importlib.metadata import PackageNotFoundError, version
    try:
        return version("lunar_python")
    except PackageNotFoundError:
        fail("backend venv 里查不到 lunar_python 的版本元数据")
        raise  # 不可达,让类型检查安心


def fail(msg: str) -> None:
    print(f"[export_ios_solar_terms] FAIL: {msg}", file=sys.stderr)
    raise SystemExit(1)


def ganzhi_index_table() -> list[str]:
    """六十甲子:取 lunar_python 的 LunarUtil.JIA_ZI(0 起 = 甲子),并与其干支表交叉核对。"""
    from lunar_python.util import LunarUtil
    jiazi = list(LunarUtil.JIA_ZI)
    gan, zhi = LunarUtil.GAN[1:], LunarUtil.ZHI[1:]  # 库的表首位是占位空串
    if len(jiazi) != 60 or len(gan) != 10 or len(zhi) != 12:
        fail(f"lunar_python 甲子表长度异常 JIA_ZI={len(jiazi)} GAN={len(gan)} ZHI={len(zhi)}")
    for i, item in enumerate(jiazi):
        if item != f"{gan[i % 10]}{zhi[i % 12]}":
            fail(f"lunar_python JIA_ZI[{i}]={item} 与干支表拼出的不一致")
    return jiazi


def eight_char_at(moment: dt.datetime):
    solar = Solar.fromYmdHms(moment.year, moment.month, moment.day, moment.hour, moment.minute, 0)
    ec = solar.getLunar().getEightChar()
    ec.setSect(SECT)
    return ec


def jie_table(year: int) -> list[dict]:
    """某一公历年的 12 节:时刻(北京时间)+ 月柱序号。"""
    table = Solar.fromYmdHms(year, 6, 1, 12, 0, 0).getLunar().getJieQiTable()
    gz = ganzhi_index_table()
    index_of = {g: i for i, g in enumerate(gz)}
    entries = []
    for name, expected_month in zip(JIE_IN_ORDER, JIE_EXPECTED_MONTH):
        solar = table.get(name)
        if solar is None:
            fail(f"{year} 年节气表缺「{name}」")
        solar_year, solar_month, solar_day = solar.getYear(), solar.getMonth(), solar.getDay()
        if solar_month != expected_month:
            fail(f"{year} 年「{name}」落在 {solar_month} 月,应为 {expected_month} 月")
        moment = dt.datetime(solar_year, solar_month, solar_day, solar.getHour(), solar.getMinute())
        month_gz = eight_char_at(moment + dt.timedelta(minutes=2)).getMonth()
        if month_gz not in index_of:
            fail(f"{year} 年「{name}」后月柱「{month_gz}」不在六十甲子表")
        entries.append({"month": solar_month, "day": solar_day, "hour": solar.getHour(),
                        "minute": solar.getMinute(), "month_index": index_of[month_gz]})
    return entries


def build_years() -> tuple[list[str], int]:
    gz = ganzhi_index_table()
    index_of = {g: i for i, g in enumerate(gz)}
    rows: list[str] = []
    previous_month_index: int | None = None
    for year in range(FIRST_YEAR, LAST_YEAR + 1):
        entries = jie_table(year)
        lichun = entries[1]
        lichun_moment = dt.datetime(year, lichun["month"], lichun["day"], lichun["hour"], lichun["minute"])
        year_gz = eight_char_at(lichun_moment + dt.timedelta(minutes=2)).getYear()
        year_index = index_of[year_gz]
        if year_index != (year - 4) % 60:
            fail(f"{year} 年立春后年柱 {year_gz}(序号 {year_index})≠ (年−4) mod 60 = {(year - 4) % 60}")
        row = f"{year_index:02d}"
        for entry in entries:
            if previous_month_index is not None and entry["month_index"] != (previous_month_index + 1) % 60:
                fail(f"{year} 年节序断链:上一节月柱序号 {previous_month_index},本节 {entry['month_index']}")
            previous_month_index = entry["month_index"]
            row += (f"{entry['month']:02d}{entry['day']:02d}{entry['hour']:02d}"
                    f"{entry['minute']:02d}{entry['month_index']:02d}")
        rows.append(row)
    anchor_moment = dt.datetime(FIRST_YEAR, 1, 1, 12, 0, 0)
    day_gz = eight_char_at(anchor_moment).getDay()
    if day_gz not in index_of:
        fail(f"日柱锚「{day_gz}」不在六十甲子表")
    return rows, index_of[day_gz]


# ── 客户端查表规则的 Python 镜像(只给自检用;Swift 实现在 BirthPillarPreview)──

def _minutes_of_day(hour: int, minute: int) -> int:
    return hour * 60 + minute


def lookup(rows: list[str], day_anchor: int, date: dt.date, time_minutes: int | None):
    """返回 (年柱序号, 月柱序号, 日柱序号, 是否交节日)、("boundary",)(立春交界)或 None(出表)。"""
    y = date.year
    if not FIRST_YEAR <= y <= LAST_YEAR:
        return None

    def entry(year: int, k: int):
        row = rows[year - FIRST_YEAR]
        cell = row[2 + k * 10: 2 + k * 10 + 10]
        return int(cell[0:2]), int(cell[2:4]), int(cell[4:6]), int(cell[6:8]), int(cell[8:10])

    def side(year: int, k: int):
        jm, jd, jh, jmi, _ = entry(year, k)
        if (date.month, date.day) < (jm, jd):
            return -1
        if (date.month, date.day) > (jm, jd):
            return 1
        if time_minutes is None:
            return 0
        diff = time_minutes - _minutes_of_day(jh, jmi)
        return 0 if abs(diff) < BOUNDARY_MINUTES else (1 if diff > 0 else -1)

    ys = side(y, 1)
    if ys == 0:
        return ("boundary",)
    year_index = int(rows[y - FIRST_YEAR][0:2]) if ys > 0 else (
        int(rows[y - 1 - FIRST_YEAR][0:2]) if y - 1 >= FIRST_YEAR else None)
    if year_index is None:
        return None
    month_index = None
    month_boundary = False
    for k in range(11, -1, -1):
        s = side(y, k)
        if s == 1:
            month_index = entry(y, k)[4]
            break
        if s == 0:                                  # 当天就是交节日且(时刻未知 | 离交节不足半宽)
            month_index, month_boundary = entry(y, k)[4], True
            break
    if month_index is None:
        if y - 1 < FIRST_YEAR:
            return None
        month_index = entry(y - 1, 11)[4]
    days = (date - dt.date(FIRST_YEAR, 1, 1)).days
    day_index = (day_anchor + days) % 60
    return year_index, month_index, day_index, month_boundary


def self_test(rows: list[str], day_anchor: int, gz: list[str]) -> None:
    """抽样日期:按本表规则推三柱,与 lunar_python 直排(12:00,setSect(1))逐项相等。"""
    index_of = {g: i for i, g in enumerate(gz)}
    sample = dt.date(FIRST_YEAR, 1, 1)
    step = dt.timedelta(days=97)  # 与 60 / 365 互质,扫过整个范围
    checked = 0
    while sample <= dt.date(LAST_YEAR, 12, 31):
        got = lookup(rows, day_anchor, sample, 12 * 60)
        if got is not None and got != ("boundary",) and not got[3]:
            year_index, month_index, day_index, _ = got
            ec = eight_char_at(dt.datetime(sample.year, sample.month, sample.day, 12, 0, 0))
            expect = (index_of[ec.getYear()], index_of[ec.getMonth()], index_of[ec.getDay()])
            if expect != got[:3]:
                fail(f"抽样不一致 {sample}:表 {gz[year_index]}/{gz[month_index]}/{gz[day_index]},"
                     f"直排 {ec.getYear()}/{ec.getMonth()}/{ec.getDay()}")
            checked += 1
        sample += step
    if checked < 700:
        fail(f"抽样数过少({checked}),自检没覆盖到范围")
    # 已知锚点:App 夹具盘 1995-02-18(乙亥年 / 戊寅月 / 庚辰日)
    got = lookup(rows, day_anchor, dt.date(1995, 2, 18), 9 * 60 + 40)
    if got is None or got == ("boundary",) or tuple(gz[i] for i in got[:3]) != ("乙亥", "戊寅", "庚辰"):
        fail(f"1995-02-18 应为 乙亥/戊寅/庚辰,得到 {got}")
    # 交界日:1995-02-04 立春 15:12,时辰未知 → boundary;20:00 → 已过
    if lookup(rows, day_anchor, dt.date(1995, 2, 4), None) != ("boundary",):
        fail("1995-02-04 时辰未知应为 boundary")
    after = lookup(rows, day_anchor, dt.date(1995, 2, 4), 20 * 60)
    if after is None or after == ("boundary",) or gz[after[0]] != "乙亥":
        fail(f"1995-02-04 20:00 年柱应为乙亥,得到 {after}")
    print(f"[export_ios_solar_terms] self-test ok: {checked} 个抽样日期与 lunar_python 一致")


def render_swift(rows: list[str], day_anchor: int, gz: list[str]) -> str:
    version = lunar_python_version()
    lines = [
        "// 由 tools/export_ios_solar_terms.py 生成,勿手改;改范围 / 口径改脚本后重跑,",
        "// `python3 tools/check.py` 的 ios-solar-terms 项(--check)拦手改与忘记写回。",
        "//",
        f"// 内容:六十甲子 + {FIRST_YEAR}-01-01 日柱锚 + {FIRST_YEAR}–{LAST_YEAR} 每年 12 节(北京时间)与交节后的月柱序号。",
        "// 客户端只查表 + 公历日序加减(全局约束:排盘走后端 lunar_python,客户端不做历法计算),",
        "// 消费方见 Features/DeepAnalysis/BirthPillarPreview.swift。",
        f"// 数据源:lunar_python {version}(backend venv),setSect(1)。",
        "",
        "enum SolarTermTable {",
        "",
        "    /// 表覆盖的公历年范围(含两端);超出范围的日期查不了,调用方不显示预览。",
        # 范围常量从 FIRST_YEAR / LAST_YEAR 派生:写死数字的话改范围重跑后,Swift 侧下标基准与数据起点会静默错开
        f"    static let firstYear = {FIRST_YEAR}",
        f"    static let lastYear = {LAST_YEAR}",
        "",
        "    /// 1900-01-01 正午的日柱在 `ganzhi60` 的序号;某日的日柱 = (dayAnchor + 与该日的公历日数差) mod 60。",
        f"    static let dayAnchor: Int = {day_anchor}",
        "",
        "    /// 六十甲子,序号 0 = 甲子。",
        "    static let ganzhi60: [String] = [",
    ]
    for i in range(0, 60, 10):
        lines.append("        " + ", ".join(f'"{g}"' for g in gz[i:i + 10]) + ",")
    lines += [
        "    ]",
        "",
        "    /// 每年一条,下标 = 公历年 − firstYear:2 位「立春后年柱序号」+ 12 节 × 10 字符",
        "    /// 「MMDDHHmm + 2 位月柱序号」;12 节顺序 = 小寒 立春 惊蛰 清明 立夏 芒种 小暑 立秋 白露 寒露 立冬 大雪。",
        "    static let years: [String] = [",
    ]
    for y, row in zip(range(FIRST_YEAR, LAST_YEAR + 1), rows):
        lines.append(f'        "{row}", // {y}')
    lines += ["    ]", "}", ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--check", action="store_true", help="只比对,不写回")
    args = parser.parse_args()
    rows, day_anchor = build_years()
    gz = ganzhi_index_table()
    self_test(rows, day_anchor, gz)
    content = render_swift(rows, day_anchor, gz)
    if args.check:
        if not OUT_SWIFT.exists():
            fail(f"{OUT_SWIFT} 不存在,先跑一次导出")
        current = OUT_SWIFT.read_text(encoding="utf-8")
        if current != content:
            fail(f"{OUT_SWIFT} 与重新生成结果不一致——手改了生成物,或改了脚本 / 范围没写回;"
                 f"跑 python3 tools/export_ios_solar_terms.py")
        print(f"[export_ios_solar_terms] --check ok: {OUT_SWIFT.name} 与生成结果一致")
        return 0
    OUT_SWIFT.write_text(content, encoding="utf-8")
    print(f"[export_ios_solar_terms] wrote {OUT_SWIFT} ({len(content)} 字符,{len(rows)} 年)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

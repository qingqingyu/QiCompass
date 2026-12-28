"""四柱结构化:从 lunar_python EightChar 提取年/月/日/时四柱。

天干地支五行用自写查表(稳定,不依赖 lunar_python 的五行字符串格式)。
"""

from __future__ import annotations

from typing import Any

from lunar_python import EightChar, Solar
from lunar_python.util.LunarUtil import LunarUtil as _LunarUtil

from ..models.bazi import ElementBalance, GanZhiNaYin, Pillar, Pillars

# 天干 → 五行(英文 key,对齐文档 element_balance)
GAN_ELEMENT: dict[str, str] = {
    "甲": "wood", "乙": "wood",
    "丙": "fire", "丁": "fire",
    "戊": "earth", "己": "earth",
    "庚": "metal", "辛": "metal",
    "壬": "water", "癸": "water",
}

# 地支 → 五行
ZHI_ELEMENT: dict[str, str] = {
    "子": "water", "亥": "water",
    "寅": "wood", "卯": "wood",
    "巳": "fire", "午": "fire",
    "申": "metal", "酉": "metal",
    "辰": "earth", "戌": "earth", "丑": "earth", "未": "earth",
}

# 地支 → 英文生肖名(对齐 iOS Assets.xcassets/Zodiac_*.imageset 命名)
# 单一事实源:后端 lunar_python 已按立春算 year.zhi,这里仅做地支→动物查表暴露
ZODIAC_NAME: dict[str, str] = {
    "子": "Rat", "丑": "Ox", "寅": "Tiger", "卯": "Rabbit",
    "辰": "Dragon", "巳": "Snake", "午": "Horse", "未": "Goat",
    "申": "Monkey", "酉": "Rooster", "戌": "Dog", "亥": "Pig",
}

# 地支 → 简体生肖名(展示层用;2026-12-21 TASK-46.1 起 backend 是简繁生肖名的单一来源,
# 官网生肖页 / 年份页的 zodiac.json 自这两张表导出)。三种写法同处一个文件才好对齐。
# 简体与 lunar_python LunarUtil.SHENGXIAO 逐项相同(backend/tests/test_zodiac_names.py 锁)。
ZODIAC_NAME_ZH: dict[str, str] = {
    "子": "鼠", "丑": "牛", "寅": "虎", "卯": "兔",
    "辰": "龙", "巳": "蛇", "午": "马", "未": "羊",
    "申": "猴", "酉": "鸡", "戌": "狗", "亥": "猪",
}

# 地支 → 繁体生肖名(异形字只有 龍 / 馬 / 雞 / 豬 四个,其余与简体同形)。iOS 的同形表在
# ZodiacHelper.swift(zodiacToChar / zodiacToCharHant),backend/tests/test_zodiac_names.py
# 用纯文本解析锁两侧一致;任一侧改字须同时改(iOS 那份暂不改成生成)。
ZODIAC_NAME_ZH_HANT: dict[str, str] = {
    "子": "鼠", "丑": "牛", "寅": "虎", "卯": "兔",
    "辰": "龍", "巳": "蛇", "午": "馬", "未": "羊",
    "申": "猴", "酉": "雞", "戌": "狗", "亥": "豬",
}

# 三张生肖表键集合同步守卫(不同步即 import 报错,不等到某条路径取不到才炸)
assert set(ZODIAC_NAME) == set(ZODIAC_NAME_ZH) == set(ZODIAC_NAME_ZH_HANT), (
    "ZODIAC_NAME / ZODIAC_NAME_ZH / ZODIAC_NAME_ZH_HANT 键集合不同步(engine/pillars.py)")

# lunar_python 1.4.8 EightChar.__getDiShi 用的十二长生起点表(名称改写的私有属性,通过 getattr 取)。
# 拼装路径(_term_pillar,海外出生才有)离线复刻这条算式——日干来自当地那份 EightChar,不能直接拿
# 节气钟面那份的 getXxxDiShi。import 时校验形状:库升级改了名字 / 表长,立刻在 import 处报错,
# 而不是等到某张海外盘排到才 500(与下方 SHISHEN_GAN 的 assert 同一纪律)。
_CHANG_SHENG_OFFSET: dict[str, int] | None = getattr(
    EightChar, "_EightChar__CHANG_SHENG_OFFSET", None)
assert _CHANG_SHENG_OFFSET is not None and set(_CHANG_SHENG_OFFSET) == set(GAN_ELEMENT), (
    "EightChar._EightChar__CHANG_SHENG_OFFSET 表异常,lunar_python 版本不兼容,"
    "需复核 engine/pillars.py::_di_shi")
assert len(EightChar.CHANG_SHENG) == 12, (
    f"EightChar.CHANG_SHENG 表异常:{len(EightChar.CHANG_SHENG)} ≠ 12 项,lunar_python 版本不兼容")


def year_pillar_ganzhi(year: int) -> str:
    """某公历年的流年干支(按立春切换,与 current.py 流年口径一致)。

    2026-10-20 从 compatibility._build_year_pillar_for_future 泛化改名而来
    (生肖屏节点句引擎需要过去年份)。锚点取该年 6 月 1 日正午:立春恒在 2 月 3–5 日,
    6 月 1 日必已过本年立春、未到次年立春,getYearInGanZhiByLiChun() 即该年干支。
    2026-12-21 TASK-46.1 修正:此前锚在 2 月 4 日正午,立春落在 2 月 5 日的年份
    (1900–2100 内是 1902–1980 共 34 年,如 1924-02-05 09:49;导出窗 1924–2043 内
    20 年)正午仍在立春之前,取到上一年干支(1924 返回 癸亥,实为 甲子);导出
    1924–2043 生肖年份表时暴露。调用方 bazi_engine.born_before_lichun 与
    past_nodes 在这些年份上的结果随之由错转对;不涉及 calc_rule_snapshot,
    已落库的存档不因此触发重算。
    """
    solar = Solar.fromYmdHms(year, 6, 1, 12, 0, 0)
    return solar.getLunar().getYearInGanZhiByLiChun()


def compute_year_zodiac(year_zhi: str) -> str:
    """年柱地支 → 英文生肖名(如 '辰' → 'Dragon')。

    由调用方保证 year_zhi 来自 pillars.year.zhi(lunar_python 已按立春算)。
    未知地支 → ValueError(对齐 _build_pillar 范式,不静默吞)。
    """
    if year_zhi not in ZODIAC_NAME:
        raise ValueError(f"未知年柱地支: {year_zhi!r}")
    return ZODIAC_NAME[year_zhi]

# ---------- 五行基础映射(单一事实源,xiji.py / compatibility.py 共用) ----------

# 英→中五行映射
EN2ZH: dict[str, str] = {
    "wood": "木", "fire": "火", "earth": "土", "metal": "金", "water": "水",
}

# 我生(食伤): 木→火→土→金→水→木
WO_SHENG: dict[str, str] = {
    "wood": "fire", "fire": "earth", "earth": "metal",
    "metal": "water", "water": "wood",
}

# 我克(财): 木→土→水→火→金→木
WO_KE: dict[str, str] = {
    "wood": "earth", "fire": "metal", "earth": "water",
    "metal": "wood", "water": "fire",
}

# 生我(印): 木←水, 火←木, 土←火, 金←土, 水←金
SHENG_WO: dict[str, str] = {
    "wood": "water", "fire": "wood", "earth": "fire",
    "metal": "earth", "water": "metal",
}

# 克我(官杀): 木←金, 火←水, 土←木, 金←火, 水←土
KE_WO: dict[str, str] = {
    "wood": "metal", "fire": "water", "earth": "wood",
    "metal": "fire", "water": "earth",
}


def _gan_zhi_elements(gan: str, zhi: str) -> tuple[str, str]:
    """干支 → (干五行, 支五行)英文 key;未知干支 → ValueError(不静默吞)。"""
    gan_element = GAN_ELEMENT.get(gan)
    if gan_element is None:
        raise ValueError(f"未知天干: {gan!r}")
    zhi_element = ZHI_ELEMENT.get(zhi)
    if zhi_element is None:
        raise ValueError(f"未知地支: {zhi!r}")
    return gan_element, zhi_element


def _build_pillar(ec: Any, prefix: str) -> Pillar:
    """从 EightChar 构造单柱。

    prefix ∈ {"Year","Month","Day","Time"}
    """
    gan_zhi: str = getattr(ec, f"get{prefix}")()
    gan: str = getattr(ec, f"get{prefix}Gan")()
    zhi: str = getattr(ec, f"get{prefix}Zhi")()
    gan_element, zhi_element = _gan_zhi_elements(gan, zhi)
    hide_gan: list[str] = list(getattr(ec, f"get{prefix}HideGan")())
    shishen_gan: str = getattr(ec, f"get{prefix}ShiShenGan")()
    shishen_zhi: list[str] = list(getattr(ec, f"get{prefix}ShiShenZhi")())
    nayin: str = getattr(ec, f"get{prefix}NaYin")()
    dishi: str = getattr(ec, f"get{prefix}DiShi")()
    xunkong: str = getattr(ec, f"get{prefix}XunKong")()

    return Pillar(
        gan_zhi=gan_zhi,
        gan=gan,
        zhi=zhi,
        gan_element=gan_element,
        zhi_element=zhi_element,
        hide_gan=hide_gan,
        shishen_gan=shishen_gan,
        shishen_zhi=shishen_zhi,
        nayin=nayin,
        dishi=dishi,
        xunkong=xunkong,
    )


def build_pillars(ec: Any, ec_terms: Any | None = None) -> Pillars:
    """构造四柱。调用方必须已对两个 EightChar setSect(1)。

    ec_terms:年柱 / 月柱的节气上下文——真太阳时放到北京标准钟面那份(core/term_clock.py::
    term_clock;2026-12-29 口径 B)。None 或与 ec 同一对象 → 年 / 月柱照旧取 ec(出生地标准偏移
    为 UTC+8——中国,含 1986–1991 夏令时期间——时调用方直接复用 ec,与修前逐柱相同);
    不同对象 → 干支 / 藏干 / 纳音 / 旬空取 ec_terms,十神与地势按 ec 的日主算(日柱是当地的,
    两份 EightChar 的日柱可能不是同一天)。日柱 / 时柱恒取 ec(当地真太阳时)。
    """
    term_ec = ec if ec_terms is None else ec_terms
    return Pillars(
        year=_build_pillar(term_ec, "Year") if term_ec is ec else _term_pillar(ec, term_ec, "Year"),
        month=_build_pillar(term_ec, "Month") if term_ec is ec else _term_pillar(ec, term_ec, "Month"),
        day=_build_pillar(ec, "Day"),
        hour=_build_pillar(ec, "Time"),
    )


def _term_pillar(ec: Any, term_ec: Any, prefix: str) -> Pillar:
    """年 / 月柱:干支 / 藏干 / 纳音 / 旬空来自节气上下文 term_ec,十神 / 地势按 ec 的日主重算。

    十神 = LunarUtil.SHI_SHEN[日干 + 干],地势 = 十二长生表按日干与地支序——与 lunar_python
    EightChar.__getShiShenZhi / __getDiShi 同一张表同一条算式(它内部用的是同一份 EightChar
    的日干,而这里日干来自另一份,所以不能直接拿 term_ec 的 getXxxShiShenGan / getXxxDiShi)。
    """
    gan_zhi: str = getattr(term_ec, f"get{prefix}")()
    gan: str = getattr(term_ec, f"get{prefix}Gan")()
    zhi: str = getattr(term_ec, f"get{prefix}Zhi")()
    gan_element, zhi_element = _gan_zhi_elements(gan, zhi)
    hide_gan: list[str] = list(getattr(term_ec, f"get{prefix}HideGan")())
    day_gan = ec.getDayGan()
    shishen_gan = _LunarUtil.SHI_SHEN.get(day_gan + gan)
    if shishen_gan is None:
        raise ValueError(f"十神表缺项: 日干 {day_gan!r} + {gan!r}")
    shishen_zhi: list[str] = []
    for hidden in hide_gan:
        god = _LunarUtil.SHI_SHEN.get(day_gan + hidden)
        if god is None:
            raise ValueError(f"十神表缺项: 日干 {day_gan!r} + {hidden!r}")
        shishen_zhi.append(god)
    zhi_index = getattr(term_ec.getLunar(), f"get{prefix}ZhiIndexExact")()
    return Pillar(
        gan_zhi=gan_zhi,
        gan=gan,
        zhi=zhi,
        gan_element=gan_element,
        zhi_element=zhi_element,
        hide_gan=hide_gan,
        shishen_gan=shishen_gan,
        shishen_zhi=shishen_zhi,
        nayin=getattr(term_ec, f"get{prefix}NaYin")(),
        dishi=_di_shi(ec, zhi_index),
        xunkong=getattr(term_ec, f"get{prefix}XunKong")(),
    )


def _di_shi(ec: Any, zhi_index: int) -> str:
    """地势(十二长生):日干起算,阳干顺数 / 阴干逆数。复刻 EightChar.__getDiShi(表取库的)。"""
    day_gan = ec.getDayGan()
    index = _CHANG_SHENG_OFFSET[day_gan] + (zhi_index if ec.getDayGanIndex() % 2 == 0 else -zhi_index)
    if index >= 12:
        index -= 12
    if index < 0:
        index += 12
    return EightChar.CHANG_SHENG[index]


def compute_element_balance(pillars: Pillars) -> ElementBalance:
    """五行统计:遍历**已知柱**的天干 + 地支。

    藏干不计入主统计(避免重复加权);普通盘 4 柱 8 字,和 = 8。
    时辰未知(docs/时辰未知设计决策.md):时柱 None → 三柱 6 字,和 = 6;
    日柱亦歧义(D3 区间测试命中,如答「是/不确定」在东八区西侧)→
    两柱 4 字,和 = 4;
    年/月柱亦歧义(S02/D10 节气边界,如立春日年月双歧义)→ 最少一柱
    2 字,和 = 2。按已知字数如实计数,不加标注字段(求和即口径)。
    """
    counts = {"wood": 0, "fire": 0, "earth": 0, "metal": 0, "water": 0}
    for p in (pillars.year, pillars.month, pillars.day, pillars.hour):
        if p is None:
            continue
        if p.gan_element not in counts:
            raise ValueError(
                f"未知天干五行: {p.gan_element!r}, pillar={p.gan_zhi!r}"
            )
        if p.zhi_element not in counts:
            raise ValueError(
                f"未知地支五行: {p.zhi_element!r}, pillar={p.gan_zhi!r}"
            )
        counts[p.gan_element] += 1
        counts[p.zhi_element] += 1
    return ElementBalance(**counts)


# v1 prompt 系统 §1 chart.ten_god_weights
# 10 个十神固定清单(顺序与 lunar_python 八字保持一致)
TEN_GODS: tuple[str, ...] = (
    "比肩", "劫财", "食神", "伤官", "偏财",
    "正财", "七杀", "正官", "偏印", "正印",
)

# 日主字面值(lunar_python 日柱 shishen_gan 固定返回此值,非十神)
DAY_MASTER_LITERAL = "日主"
# 日柱在 (year, month, day, hour) 元组中的索引
_DAY_PILLAR_INDEX = 2

# 权重初值(待 prompt_validation spike 标定,目前是相对计数,LLM 看相对大小足够)
_GAN_WEIGHT = 5        # 天干十神:年/月/时柱 shishen_gan(日柱跳过,值是"日主")
_ZHI_MAIN_WEIGHT = 3   # 地支主气:shishen_zhi[0]
_ZHI_RESIDUAL_WEIGHT = 1  # 地支余气:shishen_zhi[1:]


def compute_ten_god_weights(pillars: Pillars) -> dict[str, int]:
    """全局十神权重统计(v1 prompt 系统 chart.ten_god_weights)。

    数据源:
    - 4 柱天干 shishen_gan 各 +_GAN_WEIGHT(日柱返回字面值"日主"非十神,跳过)
    - 4 柱地支主气 shishen_zhi[0] 各 +_ZHI_MAIN_WEIGHT
    - 4 柱地支余气 shishen_zhi[1:] 每个 +_ZHI_RESIDUAL_WEIGHT

    Returns:
        完整 10 个十神 → 计数 dict(未出现的十神为 0)。同输入同输出(确定性)。

    Raises:
        ValueError: 某柱 shishen_zhi 为空列表(地支必有藏干,空则数据异常);
            或某柱 shishen_gan 不在 TEN_GODS 且日柱不为"日主"(数据异常)
    """
    weights = {name: 0 for name in TEN_GODS}

    # 用 enumerate 索引显式跳过日柱,不依赖 Pydantic model 对象身份比较
    # (未来若 Pillars 改为 frozen / validate_all / __getattr__ 重建,"is" 比较会静默失败)
    all_pillars = (pillars.year, pillars.month, pillars.day, pillars.hour)
    for idx, p in enumerate(all_pillars):
        # 天干十神:跳过日柱("日主"非十神)
        if idx == _DAY_PILLAR_INDEX:
            # 防御:日柱 shishen_gan 必须是"日主";若数据异常返回其它值,
            # 不能静默跳过(CLAUDE.md 错误显式传播)
            if p.shishen_gan != DAY_MASTER_LITERAL:
                raise ValueError(
                    f"日柱 shishen_gan 应为 {DAY_MASTER_LITERAL!r},实得 "
                    f"{p.shishen_gan!r}, pillar={p.gan_zhi!r}"
                )
        else:
            if p.shishen_gan not in weights:
                raise ValueError(
                    f"未知天干十神: {p.shishen_gan!r}, pillar={p.gan_zhi!r}"
                )
            weights[p.shishen_gan] += _GAN_WEIGHT

        # 地支十神(藏干十神):主气 + 余气
        if not p.shishen_zhi:
            # 地支必有藏干,空则数据异常(不吞,显式抛)
            raise ValueError(
                f"地支藏干十神为空: pillar={p.gan_zhi!r} zhi={p.zhi!r}"
            )
        for zhi_idx, name in enumerate(p.shishen_zhi):
            if name not in weights:
                raise ValueError(
                    f"未知地支十神: {name!r}, pillar={p.gan_zhi!r}"
                )
            weights[name] += _ZHI_MAIN_WEIGHT if zhi_idx == 0 else _ZHI_RESIDUAL_WEIGHT

    return weights


# ---------- 十神查表(日干 + 他干 → 十神)----------

# lunar_python 1.4.8 内部 SHI_SHEN 表(100 条,10×10),通过内部 import 取用。
# requirements.txt 已锁 1.4.8,此处 assert 防版本不兼容(升级时立即报错)。
# 单一事实源:任意两干(含非四柱之干,如大运/流年/流日天干)的十神都查本表
# (2026-11-07 自 daily_fortune.py 上移,chart_builder 大运运神标注同源)。
SHISHEN_GAN: dict[str, str] = dict(_LunarUtil.SHI_SHEN)
assert len(SHISHEN_GAN) == 100, (
    f"SHI_SHEN 表异常:{len(SHISHEN_GAN)} ≠ 100 条,"
    "lunar_python 版本不兼容,需复核 engine/pillars.py")


def ten_god(day_master: str, other_gan: str) -> str:
    """日干 + 他干 → 十神(查 SHISHEN_GAN 表,缺键抛 ValueError 不静默)。

    用于任意非四柱之干对日主的十神:大运运神 / 流年 / 流日 / 流时
    (四柱自身的十神由 lunar_python EightChar 直接给出,不走本函数)。
    """
    key = day_master + other_gan
    god = SHISHEN_GAN.get(key)
    if god is None:
        raise ValueError(
            f"十神查表失败:day_master={day_master!r} other_gan={other_gan!r}"
            f" key={key!r} 不在 SHISHEN_GAN 表")
    return god


def build_auxiliary_gong(ec: Any, ec_terms: Any | None = None
                         ) -> tuple[GanZhiNaYin, GanZhiNaYin, GanZhiNaYin]:
    """命宫 / 身宫 / 胎元。

    None 或同一对象 → 库自带(出生地标准偏移为 UTC+8 时,含 1986–1991 夏令时期间,与修前相同)。
    不同对象 → 年干(立春)/ 月柱取节气上下文 ec_terms,时支取 ec(当地真太阳时),按 lunar_python
    EightChar 的算式重算(getMingGong / getShenGong / getTaiYuan 同一张表同一条算式;tests 锁两路一致)。
    """
    if ec_terms is None or ec_terms is ec:
        return _auxiliary_gong_from_library(ec)
    term_lunar = ec_terms.getLunar()
    year_gan_index = term_lunar.getYearGanIndexExact()
    month_zhi = ec_terms.getMonthZhi()
    time_zhi = ec.getTimeZhi()
    month_i = EightChar.MONTH_ZHI.index(month_zhi)
    # 库里两处的时支序号用的不是同一张表:命宫在 MONTH_ZHI(寅=1…丑=12)里数,
    # 身宫在 LunarUtil.ZHI(子=1…亥=12)里数——照抄,不能「统一」
    ming_time_i = EightChar.MONTH_ZHI.index(time_zhi)
    shen_time_i = _LunarUtil.ZHI.index(time_zhi)

    offset = month_i + ming_time_i
    offset = 26 - offset if offset >= 14 else 14 - offset
    gan_index = (year_gan_index + 1) * 2 + offset
    while gan_index > 10:
        gan_index -= 10
    ming_gz = _LunarUtil.GAN[gan_index] + EightChar.MONTH_ZHI[offset]

    offset = month_i + shen_time_i
    if offset > 12:
        offset -= 12
    gan_index = (year_gan_index + 1) * 2 + offset
    while gan_index > 10:
        gan_index -= 10
    shen_gz = _LunarUtil.GAN[gan_index] + EightChar.MONTH_ZHI[offset]

    gan_index = term_lunar.getMonthGanIndexExact() + 1
    if gan_index >= 10:
        gan_index -= 10
    zhi_index = term_lunar.getMonthZhiIndexExact() + 3
    if zhi_index >= 12:
        zhi_index -= 12
    tai_gz = _LunarUtil.GAN[gan_index + 1] + _LunarUtil.ZHI[zhi_index + 1]

    return (
        GanZhiNaYin(gan_zhi=ming_gz, nayin=_nayin(ming_gz)),
        GanZhiNaYin(gan_zhi=shen_gz, nayin=_nayin(shen_gz)),
        GanZhiNaYin(gan_zhi=tai_gz, nayin=_nayin(tai_gz)),
    )


def _auxiliary_gong_from_library(ec: Any) -> tuple[GanZhiNaYin, GanZhiNaYin, GanZhiNaYin]:
    ming = GanZhiNaYin(gan_zhi=ec.getMingGong(), nayin=ec.getMingGongNaYin())
    shen = GanZhiNaYin(gan_zhi=ec.getShenGong(), nayin=ec.getShenGongNaYin())
    tai = GanZhiNaYin(gan_zhi=ec.getTaiYuan(), nayin=ec.getTaiYuanNaYin())
    return ming, shen, tai


def _nayin(gan_zhi: str) -> str:
    nayin = _LunarUtil.NAYIN.get(gan_zhi)
    if nayin is None:
        raise ValueError(f"纳音表缺项: {gan_zhi!r}")
    return nayin

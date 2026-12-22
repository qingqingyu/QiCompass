#!/usr/bin/env python3
"""导出官网城市子集(TASK-45.2):cities.sqlite → site/src/data/cities.json。

官网排盘器 / 日主查询的城市自动补全用这份 JSON(首屏不加载,用户第一次点开城市框时
再 fetch;加载在 site/src/scripts/city-autocomplete.ts,搜索 / 解析在 site/src/lib/city-search.mjs)。

子集(任务书 45.2):
  - 人口 ≥ 15 万的城市(cities.sqlite 的 population 列)
  - ∪ 全部首都——cities.sqlite 没存 feature_code,库内分不出首都,判定来源是
    tools/city-data/capitals.tsv(国家码 → 首都英文名,取自 GeoNames countryInfo.txt);
    首都按「同国家码 ∩ 名字等于首都名(主名 / 英文名 / 归一化键)」解析到城市行,
    多条取人口最大的(并列取 geoname_id 小的);解析不到的必须是 KNOWN_UNMATCHED_CAPITALS
    里登记过的(人口不足 1000、不在 cities1000 的首都,如帕劳梅莱凯奥克)——新出现的
    解析失败直接报错点名,不静默少一座首都。

每座城市的字段(数组按 COLUMNS 的顺序,压缩体积;文档见产物 _meta.columns):
  geoname_id / 英文名(GeoNames 主名)/ 简体名(无则 null)/ 国家码 / 一级行政区英文名
  (admin1_en.tsv;库里的 admin1_name 是「中文优先」,英文站用不上)/ 纬度 / 经度 /
  IANA 时区(下标 → 顶层 tz 表)/ 人口 / 归一化搜索键(含简体、繁体、英文、拼音、
  首字母、别名——全部 key 类型,与 iOS CitySearchEngine 的 search_keys 同源)。
  国家表 countries:国家码 → [英文名, 简体名](countries_zh.tsv);繁体国家名不在这里——
  它随页面走(排盘器页 / 日主查询页 / 日主页右栏小工具的数据岛,由 CalculatorPage /
  DayMasterCalculatorPage / DayMasterPage 三个组件经 lib/calculator-data.mjs 拼进 HTML,
  字体子集按 HTML 取字才扫得到)。

单一事实源:
  - 归一化 normalize_key 与 build_city_db.py 同一个函数(iOS CitySearchEngine.normalizeKey
    的 Python 复刻,网页 city-search.mjs 再复刻一份,由 site/tests/city-search.test.mjs 用
    tools/city-data/golden_queries.json 锁三端排序一致)
  - 国家中英文名:countries_zh.tsv(与 build_city_db.py 的 load_countries_tsv 同一份)
  - 国家繁体名:countries_zh_hant.tsv(只做校验:子集里出现的国家码都必须有繁体名)

确定性:同输入 → 同字节(cities 按 geoname_id 升序,键排序,不写构建时刻)。
错误显式传播:sqlite / tsv 读不了、字段缺失、国家码缺译名、首都解析不到且未登记 → 退出码 2。

第二个产物 site/src/data/site-countries.json:两种语言的国家展示名(en ← countries_zh.tsv 的英文列,
zh-hant ← countries_zh_hant.tsv),全量国家码(不只子集)。排盘器页面把它静态 import 进页面数据岛:
繁体国家名要在页面 HTML 里,build_site_fonts.py 才会把这些字收进繁体字体子集(懒加载的 JSON
字体扫描看不到);en 名也在这里是为了两种语言走同一条路。

用法(仓库根):
  python3 tools/export_site_cities.py            # 写 site/src/data/cities.json + site-countries.json
  python3 tools/export_site_cities.py --check    # 重算后与文件比对,有差异退出码 1
退出码:0 成功;1 --check 有差异;2 脚本错误。纯标准库,不需要 backend venv。
"""

from __future__ import annotations

import contextlib
import gzip
import json
import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_city_db import (  # noqa: E402
    COUNTRIES_TSV, DEFAULT_DB, KEY_ALIAS, KEY_EN, KEY_ZH, KEY_ZH_HANT, normalize_key,
)

CITY_DATA = REPO_ROOT / "tools" / "city-data"
CAPITALS_TSV = CITY_DATA / "capitals.tsv"
ADMIN1_EN_TSV = CITY_DATA / "admin1_en.tsv"
COUNTRIES_HANT_TSV = CITY_DATA / "countries_zh_hant.tsv"
OUT_JSON = REPO_ROOT / "site" / "src" / "data" / "cities.json"
OUT_COUNTRIES_JSON = REPO_ROOT / "site" / "src" / "data" / "site-countries.json"

MIN_POPULATION = 150_000
# 首都名只在「名字类」搜索键里找(简体 / 繁体 / 英文 / 别名);拼音与首字母键太短,
# 拿首都名去比会误中别的城市(如 "dali" 既是大理的拼音也是别的城市的英文名开头)
CAPITAL_KEY_TYPES = (KEY_ZH, KEY_ZH_HANT, KEY_EN, KEY_ALIAS)
# 这些国家/地区的城市在 GeoNames 里挂的 admin1 码不在 admin1CodesASCII 里(新加坡的城区码
# 02–05、澳门的 02、马耳他 Valletta 的 60):英文一级行政区名留空,不算错误;别的码查不到
# 仍然报错(那是 dump 版本漂移)
ADMIN1_OPTIONAL_COUNTRIES = frozenset({"HK", "MO", "MT", "SG"})

# 解析不到城市行的首都(按 (国家码, 首都名) 登记)。都是人口不到 cities1000 门槛的小首都;
# 库里本来就没有,官网补不出来。新增条目前先核对 GeoNames 该城人口确实 < 1000。
KNOWN_UNMATCHED_CAPITALS: frozenset[tuple[str, str]] = frozenset({
    ("PW", "Melekeok"),     # 帕劳:政府所在地 Melekeok 人口 ~0,不在 cities1000(首都名按 countryInfo 原文)
})

COLUMNS = [
    "geoname_id", "name_en", "name_zh", "country_code", "admin1_en",
    "latitude", "longitude", "tz_index", "population", "search_keys",
]


def read_tsv(path: Path, ncols: int, label: str) -> list[list[str]]:
    """跳过 # 注释与空行;列数不对点名报错(不静默跳行)。"""
    if not path.exists():
        raise ValueError(f"缺少 {path.relative_to(REPO_ROOT)}")
    rows: list[list[str]] = []
    for ln, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        cols = [x.strip() for x in line.split("\t")]
        if len(cols) != ncols:
            raise ValueError(f"{label}:{ln} 列数 != {ncols} — {line}")
        rows.append(cols)
    return rows


def load_capitals() -> list[tuple[str, str]]:
    rows = read_tsv(CAPITALS_TSV, 2, "capitals.tsv")
    codes = [cc for cc, _ in rows]
    if len(set(codes)) != len(codes):
        raise ValueError("capitals.tsv 国家码重复")
    return [(cc, capital) for cc, capital in rows]


def load_admin1_en() -> dict[str, str]:
    # 4 列:code / name / asciiname / geonameId;官网显示用 name(保留重音)
    return {code: name for code, name, _ascii, _gid in read_tsv(ADMIN1_EN_TSV, 4, "admin1_en.tsv")}


def load_countries_zh() -> tuple[dict[str, str], dict[str, str]]:
    """国家码 → (简体名, 英文名),与 build_city_db.load_countries_tsv 同一张表同一格式
    (这里自己读是为了不把它的终端打印带进 --check 的输出)。"""
    rows = read_tsv(COUNTRIES_TSV, 3, "countries_zh.tsv")
    zh = {cc: zh_name for cc, zh_name, _en in rows}
    en = {cc: en_name for cc, _zh, en_name in rows}
    if len(zh) != len(rows):
        raise ValueError("countries_zh.tsv 国家码重复")
    return zh, en


def load_countries_hant() -> dict[str, str]:
    rows = read_tsv(COUNTRIES_HANT_TSV, 2, "countries_zh_hant.tsv")
    out = {cc: name for cc, name in rows}
    if len(out) != len(rows):
        raise ValueError("countries_zh_hant.tsv 国家码重复")
    return out


def capital_city_ids(conn: sqlite3.Connection, capitals: list[tuple[str, str]]) -> set[int]:
    """首都 → 城市行 geoname_id(解析不到 → 必须是已登记的,否则报错点名)。"""
    unmatched: list[tuple[str, str]] = []
    ids: set[int] = set()
    for cc, capital in sorted(capitals):
        key = normalize_key(capital)
        # 两步查,都走索引:先把名字类搜索键等于首都名归一化键的城市拿出来,再按国家码 + 主键回表;
        # 此前写成相关子查询,每座首都都要扫一遍全表(246 座 × 17 万行,实测跑不完)。
        # search_keys 的索引建在 `key COLLATE NOCASE` 上(build_city_db.py),而列本身是 BINARY 排序——
        # 比较不显式写 COLLATE NOCASE 就用不上索引,EXPLAIN QUERY PLAN 退成 SCAN search_keys
        # (27.5 万行 × 246 座,2026-12-21 review 实测;键都是归一化后的小写,NOCASE 比较结果不变)
        key_gids = sorted({
            int(r[0]) for r in conn.execute(
                "SELECT geoname_id FROM search_keys WHERE key = ? COLLATE NOCASE "
                "AND key_type IN ({})".format(",".join("?" * len(CAPITAL_KEY_TYPES))),
                (key, *CAPITAL_KEY_TYPES))
        })
        sql = ("SELECT geoname_id, population FROM cities WHERE country_code = ? AND ("
               "name = ? COLLATE NOCASE OR name_en = ? COLLATE NOCASE")
        params: list[object] = [cc, capital, capital]
        if key_gids:
            sql += " OR geoname_id IN ({})".format(",".join("?" * len(key_gids)))
            params.extend(key_gids)
        rows = conn.execute(sql + ") ORDER BY population DESC, geoname_id ASC", params).fetchall()
        if not rows:
            unmatched.append((cc, capital))
            continue
        ids.add(int(rows[0][0]))  # ORDER BY 已定序:人口最大,并列取 id 小的
    known = KNOWN_UNMATCHED_CAPITALS
    new = sorted(set(unmatched) - known)
    if new:
        raise ValueError(
            "以下首都解析不到城市行,且未在 KNOWN_UNMATCHED_CAPITALS 登记(库变了?先核对 GeoNames "
            f"人口再决定登记或修 capitals.tsv):{new}")
    stale = sorted(known - set(unmatched))
    if stale:
        raise ValueError(
            f"KNOWN_UNMATCHED_CAPITALS 里这些条目现在解析得到城市行了(库里有了?),请从集合删掉:{stale}")
    return ids


def build() -> tuple[dict, dict]:
    if not DEFAULT_DB.exists():
        raise ValueError(f"缺少 {DEFAULT_DB}(城市库由 tools/build_city_db.py 产出)")
    countries_zh, countries_en = load_countries_zh()
    countries_hant = load_countries_hant()
    admin1_en = load_admin1_en()
    capitals = load_capitals()
    # 只读打开;with closing 保证中途报错(字段缺失 / 首都解析失败)时连接也关掉——错误照常上抛
    with contextlib.closing(sqlite3.connect(f"file:{DEFAULT_DB}?mode=ro", uri=True)) as conn:
        capital_ids = capital_city_ids(conn, capitals)
        rows = conn.execute(
            """SELECT c.geoname_id, c.name, c.name_zh, c.country_code, c.admin1_code,
                      c.lat, c.lon, t.iana_name, c.population
               FROM cities c JOIN timezones t ON t.tz_id = c.tz_id
               WHERE c.population >= ? OR c.geoname_id IN ({ids})
               ORDER BY c.geoname_id ASC""".format(ids=",".join("?" * len(capital_ids))),
            (MIN_POPULATION, *sorted(capital_ids)),
        ).fetchall()
        if not rows:
            raise ValueError("城市子集为空(population 阈值或 cities.sqlite 异常)")
        gids = [int(r[0]) for r in rows]
        keys: dict[int, list[str]] = {gid: [] for gid in gids}
        for gid, key in conn.execute(
                "SELECT geoname_id, key FROM search_keys WHERE geoname_id IN ({})".format(
                    ",".join("?" * len(gids))),
                gids):
            keys[gid].append(key)

    tz_names = sorted({r[7] for r in rows})
    tz_index = {name: i for i, name in enumerate(tz_names)}
    used_cc: set[str] = set()
    cities: list[list] = []
    for (gid, name, name_zh, cc, admin1_code, lat, lon, tz, pop) in rows:
        used_cc.add(cc)
        admin1 = None
        if admin1_code:
            code = f"{cc}.{admin1_code}"
            admin1 = admin1_en.get(code)
            if admin1 is None:
                if code.endswith(".00") or cc in ADMIN1_OPTIONAL_COUNTRIES:
                    # GeoNames 自己的坑:「.00」是「全国无分區」伪码(开罗 / 九龙 / 新界…),
                    # 新加坡的城区码根本不在 admin1CodesASCII 里——这些城市没有英文一级行政区名
                    admin1 = None
                else:
                    raise ValueError(
                        f"城市 {name}({cc}) 的一级行政区码 {code} 不在 admin1_en.tsv 里"
                        "(admin1CodesASCII 与城市库 dump 版本漂移?更新 admin1_en.tsv)")
        city_keys = sorted(set(keys[gid]))
        cities.append([
            gid, name, name_zh, cc, admin1,
            int(lat) / 10_000, int(lon) / 10_000, tz_index[tz], int(pop), city_keys,
        ])

    missing_hant = sorted(used_cc - set(countries_hant))
    if missing_hant:
        raise ValueError(f"以下国家码缺繁体译名(补 tools/city-data/countries_zh_hant.tsv):{missing_hant}")
    countries = {cc: [countries_en[cc], countries_zh[cc]] for cc in sorted(used_cc)}

    pop_only = sum(1 for c in cities if c[8] >= MIN_POPULATION)
    countries_data = {
        "_meta": {
            "source": "tools/city-data/countries_zh.tsv(英文列)+ countries_zh_hant.tsv(CLDR 49 zh-Hant)",
            "generator": "tools/export_site_cities.py",
            "order": "两种语言各按国家码升序;勿手改,重跑生成器",
        },
        "en": dict(sorted(countries_en.items())),
        "zh-hant": dict(sorted(countries_hant.items())),
    }
    return {
        "_meta": {
            "source": "ios/QiCompass/QiCompass/Resources/cities.sqlite(cities1000;GeoNames,CC-BY-4.0)",
            "generator": "tools/export_site_cities.py",
            "subset": f"population >= {MIN_POPULATION} ∪ 全部首都(capitals.tsv)",
            "counts": {"cities": len(cities), "byPopulation": pop_only,
                       "capitalsAdded": len(cities) - pop_only, "countries": len(countries),
                       "timezones": len(tz_names), "searchKeys": sum(len(c[9]) for c in cities)},
            "columns": COLUMNS,
            "tzIndex": "tz_index 是顶层 tz 数组的下标(IANA 时区名)",
            "order": "cities 按 geoname_id 升序;勿手改,重跑生成器",
        },
        "tz": tz_names,
        "countries": countries,
        "cities": cities,
    }, countries_data


def render_countries(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def render(data: dict) -> str:
    """确定性的可读排版:_meta / tz / countries 常规缩进,cities 一城一行(便于 diff)。"""
    out: list[str] = ["{"]
    for k in ("_meta", "tz", "countries"):
        body = json.dumps(data[k], ensure_ascii=False, indent=2)
        body = "\n".join("    " + line for line in body.splitlines())
        out.append(f'  "{k}": {body},')
    out.append('  "cities": [')
    lines = ["    " + json.dumps(c, ensure_ascii=False) for c in data["cities"]]
    out.append(",\n".join(lines))
    out.append("  ]")
    out.append("}")
    return "\n".join(out) + "\n"


def display_path(path: Path) -> Path:
    try:
        return path.relative_to(REPO_ROOT)
    except ValueError:
        return path


def write_or_check(out: Path, rendered: str, check_only: bool, label: str) -> int:
    """--check 比对、否则写入;返回退出码(0 / 1)。两个产物共用同一段。"""
    if not check_only:
        out.write_text(rendered, encoding="utf-8")
        return 0
    if not out.exists():
        print(f"FAIL: {display_path(out)} 不存在(先跑 python3 tools/export_site_cities.py)", file=sys.stderr)
        return 1
    if out.read_text(encoding="utf-8") != rendered:
        print(f"FAIL: {display_path(out)}({label})与重算结果不一致(改了 cities.sqlite / city-data 表 / "
              "导出脚本后重跑 python3 tools/export_site_cities.py)", file=sys.stderr)
        return 1
    return 0


def main() -> int:
    check_only = sys.argv[1:] == ["--check"]
    if sys.argv[1:] not in ([], ["--check"]):
        print("用法: export_site_cities.py [--check]", file=sys.stderr)
        return 2
    data, countries_data = build()
    rendered = render(data)
    rendered_countries = render_countries(countries_data)
    raw = len(rendered.encode("utf-8"))
    gz = len(gzip.compress(rendered.encode("utf-8"), compresslevel=9, mtime=0))
    counts = data["_meta"]["counts"]
    if (rc := write_or_check(OUT_COUNTRIES_JSON, rendered_countries, check_only, "国家展示名")) != 0:
        return rc
    if (rc := write_or_check(OUT_JSON, rendered, check_only, "城市子集")) != 0:
        return rc
    if check_only:
        print(f"OK: cities.json / site-countries.json 与重算结果一致({counts['cities']} 城 / "
              f"{counts['searchKeys']} 键 / {len(countries_data['zh-hant'])} 个繁体国家名;"
              f"城市文件原始 {raw / 1024:.0f} KB / gzip-9 {gz / 1024:.0f} KB)")
        return 0
    print(f"已写入 {display_path(OUT_JSON)}:{counts['cities']} 城(人口 ≥ {MIN_POPULATION} 的 "
          f"{counts['byPopulation']} + 补入首都 {counts['capitalsAdded']})/ {counts['countries']} 国 / "
          f"{counts['searchKeys']} 个搜索键;原始 {raw / 1024:.0f} KB / gzip-9 {gz / 1024:.0f} KB")
    print(f"已写入 {display_path(OUT_COUNTRIES_JSON)}:en {len(countries_data['en'])} / zh-hant "
          f"{len(countries_data['zh-hant'])} 个国家名")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as e:
        print(f"FAIL(脚本错误/输入数据变化): {e}", file=sys.stderr)
        sys.exit(2)

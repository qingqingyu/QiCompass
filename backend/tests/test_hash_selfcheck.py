"""content_hash 金样本自检(TASK-31.2)。

金样本在生成环境(Python 3.13.18 / tzdata 2026e / lunar_python 1.4.8)算出后写死在
app/hash_selfcheck.py,与任务书附录 A1 逐字相同;本文件断言它们在当前环境按现行
hash 公式重算仍一致,另锁定「不一致时的说明带够定位信息」、命令行退出码,以及
tzdata 版本探测(读得到给出准确版本,读不到给 unknown 而不抛异常)。
"""

from dataclasses import replace

import pytest

from app import hash_selfcheck


def _with_first_case(**changes):
    """把第一个金样本用例的期望值改掉,其余用例不动。"""
    first, *rest = hash_selfcheck.GOLDEN_CASES
    return (replace(first, **changes), *rest)


def test_golden_cases_match_current_formula():
    assert hash_selfcheck.check() == []


def test_hash_mismatch_names_case_with_both_hashes_and_both_offsets(monkeypatch):
    original = hash_selfcheck.GOLDEN_CASES[0]
    broken = _with_first_case(expected_hash="0" * 64)
    monkeypatch.setattr(hash_selfcheck, "GOLDEN_CASES", broken)

    problems = hash_selfcheck.check()

    assert len(problems) == 1
    line = problems[0]
    case = broken[0]
    assert line.startswith(f"{case.name}[")
    assert f"hash 期望 {'0' * 64} / 实际 不带偏移 {original.expected_hash}、带偏移 {original.expected_hash}" in line
    assert f"UTC 偏移(秒)期望 {original.expected_utcoffset_seconds} / 实际 {original.expected_utcoffset_seconds}" in line
    assert f"tzdata 版本 {hash_selfcheck.tzdata_version()}" in line
    # 两条路径都算不出这个期望值而偏移没变:与「hash 公式变了」无法区分,只点名公式
    # 那一类;本机 tzdata 没漂,不冤枉它
    assert hash_selfcheck._FORMULA_CHANGED in line
    assert hash_selfcheck._TZDATA_CHANGED not in line
    assert hash_selfcheck._PATHS_DIVERGE not in line


def test_tzdata_drift_is_told_apart_from_formula_change(monkeypatch):
    """只让「不带偏移」路径算错(模拟镜像 tzdata 与金样本生成环境不同,给出另一个
    偏移):说明里只点名 tzdata 那一类,带偏移路径照常对得上——已有用户的盘不受
    影响。两条路径的 hash 因此不同是 D2 的预期,不记成「引擎没按回传偏移排盘」。"""
    real = hash_selfcheck.compute_chart

    def drifting(request, *args, **kwargs):
        result = real(request, *args, **kwargs)
        if request.utc_offset_seconds is None:
            result = {**result, "utc_offset_seconds": result["utc_offset_seconds"] + 60,
                      "content_hash": "f" * 64}
        return result

    monkeypatch.setattr(hash_selfcheck, "compute_chart", drifting)

    problems = hash_selfcheck.check()

    assert len(problems) == len(hash_selfcheck.GOLDEN_CASES)
    for line in problems:
        assert hash_selfcheck._TZDATA_CHANGED in line
        assert hash_selfcheck._FORMULA_CHANGED not in line
        assert hash_selfcheck._PATHS_DIVERGE not in line


def test_formula_change_is_not_blamed_on_tzdata(monkeypatch):
    """两条路径算出同一个别的 hash、偏移没变(= hash 公式 / 引擎变了):只点名公式
    那一类,两条路径彼此一致,不记分歧。"""
    real = hash_selfcheck.compute_chart

    def reformulated(request, *args, **kwargs):
        return {**real(request, *args, **kwargs), "content_hash": "e" * 64}

    monkeypatch.setattr(hash_selfcheck, "compute_chart", reformulated)

    problems = hash_selfcheck.check()

    assert len(problems) == len(hash_selfcheck.GOLDEN_CASES)
    for line in problems:
        assert hash_selfcheck._FORMULA_CHANGED in line
        assert hash_selfcheck._TZDATA_CHANGED not in line
        assert hash_selfcheck._PATHS_DIVERGE not in line


def test_offset_mismatch_reports_expected_and_actual(monkeypatch):
    original = hash_selfcheck.GOLDEN_CASES[0]
    broken = _with_first_case(
        expected_utcoffset_seconds=original.expected_utcoffset_seconds + 1)
    monkeypatch.setattr(hash_selfcheck, "GOLDEN_CASES", broken)

    problems = hash_selfcheck.check()

    assert len(problems) == 1
    line = problems[0]
    assert (f"UTC 偏移(秒)期望 {original.expected_utcoffset_seconds + 1} / "
            f"实际 {original.expected_utcoffset_seconds}") in line
    assert hash_selfcheck._TZDATA_CHANGED in line


def test_main_exits_zero_when_all_match(capsys):
    assert hash_selfcheck.main() == 0
    out = capsys.readouterr().out
    assert f"{len(hash_selfcheck.GOLDEN_CASES)} 个全部一致" in out


def test_main_exits_one_and_prints_diagnostics_on_mismatch(monkeypatch, capsys):
    broken = _with_first_case(expected_hash="f" * 64)
    monkeypatch.setattr(hash_selfcheck, "GOLDEN_CASES", broken)

    assert hash_selfcheck.main() == 1

    out = capsys.readouterr().out
    assert "不要上线" in out
    assert broken[0].name in out
    assert f"tzdata 版本 {hash_selfcheck.tzdata_version()}" in out
    assert hash_selfcheck.GOLDEN_TZDATA_VERSION in out  # 金样本生成环境一并列出


@pytest.mark.parametrize("name", ["cn_baseline", "us_gap_2021", "us_overlap_2021",
                                  "in_1945", "cn_unknown_latenight"])
def test_golden_cases_cover_dst_history_and_fold_rules(name):
    """覆盖面不被顺手删空:逐个点名附录 A1 里代表各关键场景的用例,总数锁 14。

    点名的五个分别代表:常规盘 / 夏令时跳过段 / 夏令时重复段(fold 规则)/
    战时时区 / 时辰未知。完整清单(含时辰未知三态)以附录 A1 为准,这里不重复
    抄一遍 14 个名字。
    """
    assert name in {case.name for case in hash_selfcheck.GOLDEN_CASES}
    assert len(hash_selfcheck.GOLDEN_CASES) == 14


def test_tzdata_version_reads_tzdata_zi_first_line(tmp_path, monkeypatch):
    (tmp_path / "tzdata.zi").write_text("# version 2030a\n", encoding="ascii")
    monkeypatch.setattr(hash_selfcheck, "TZPATH", (str(tmp_path),))

    assert hash_selfcheck.tzdata_version() == "2030a"


def test_tzdata_version_falls_back_to_version_file(tmp_path, monkeypatch):
    # tzdata.zi 存在但首行不是版本行 → 不认,退到同目录 +VERSION
    (tmp_path / "tzdata.zi").write_text("# some other header\n", encoding="ascii")
    (tmp_path / "+VERSION").write_text("2030b\n", encoding="ascii")
    monkeypatch.setattr(hash_selfcheck, "TZPATH", (str(tmp_path),))

    assert hash_selfcheck.tzdata_version() == "2030b"


def test_tzdata_version_is_unknown_when_unreadable(tmp_path, monkeypatch):
    # 目录被同名目录占名:open 抛 IsADirectoryError(OSError 子类),不得上抛
    (tmp_path / "tzdata.zi").mkdir()
    (tmp_path / "+VERSION").mkdir()
    monkeypatch.setattr(hash_selfcheck, "TZPATH", (str(tmp_path),))

    assert hash_selfcheck.tzdata_version() == "unknown"


def test_tzdata_version_is_unknown_when_no_candidates(tmp_path, monkeypatch):
    monkeypatch.setattr(hash_selfcheck, "TZPATH", (str(tmp_path / "missing"),))

    assert hash_selfcheck.tzdata_version() == "unknown"

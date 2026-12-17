"""app.state 的测试替换工具。

conftest.py 的各 fixture 只替换自己用到的那几个属性;测试体里要临时换别的
属性(例如 ai_client 换成路由 client、user_store 置 None),用这里。
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

from starlette.datastructures import State

_ABSENT = object()


@contextmanager
def patched_app_state(**values: Any) -> Iterator[State]:
    """临时替换 app.state 的属性,退出时按原样写回(原来没有的就删掉)。

    不要用 monkeypatch 直接 setattr app.state 的属性:State 把属性存在 _state
    字典里,pytest 9.2 起 monkeypatch 还原时会把属性删掉,污染后续测试(TASK-31.1)。
    """
    from app.main import app

    state = app.state
    saved = {name: getattr(state, name, _ABSENT) for name in values}
    for name, value in values.items():
        setattr(state, name, value)
    try:
        yield state
    finally:
        for name, original in saved.items():
            if original is _ABSENT:
                # 体内已经删掉就不再删:State.__delattr__ 对缺失键抛 KeyError,
                # 会盖掉体内正在传播的异常
                if hasattr(state, name):
                    delattr(state, name)
            else:
                setattr(state, name, original)

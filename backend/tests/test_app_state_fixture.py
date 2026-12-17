"""patched_app_state 的还原语义(TASK-31.1)。

pytest 9.2 起用 monkeypatch 直接 setattr app.state 的属性,还原时会把属性删掉
(State 把属性存在 _state 字典里,monkeypatch 从实例 __dict__ 取不到旧值),
这里锁定替代写法的保证:原有的属性写回原值,原本没有的属性退出时删掉;
体内已把该属性删掉时,退出不报错。
"""

import pytest

from app.main import app
from tests.fixtures.app_state import patched_app_state


def test_restores_existing_attribute():
    original = app.state.cache
    sentinel = object()
    with patched_app_state(cache=sentinel):
        assert app.state.cache is sentinel
    assert app.state.cache is original


def test_removes_previously_absent_attribute():
    name = "_task31_absent_attr"
    assert not hasattr(app.state, name)
    with patched_app_state(**{name: 1}):
        assert app.state._task31_absent_attr == 1
    assert not hasattr(app.state, name)


def test_restores_even_when_body_raises():
    original = app.state.cache
    with pytest.raises(RuntimeError), patched_app_state(cache=object()):
        raise RuntimeError("boom")
    assert app.state.cache is original


def test_absent_attribute_removed_by_body_is_tolerated():
    name = "_task31_absent_attr"
    with patched_app_state(**{name: 1}):
        delattr(app.state, name)
    assert not hasattr(app.state, name)


def test_body_exception_not_masked_when_absent_attribute_removed():
    name = "_task31_absent_attr"
    with pytest.raises(RuntimeError, match="boom"), patched_app_state(**{name: 1}):
        delattr(app.state, name)
        raise RuntimeError("boom")
    assert not hasattr(app.state, name)

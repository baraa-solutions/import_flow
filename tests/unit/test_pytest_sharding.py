"""Unit tests for deterministic pytest test sharding across CI backend gate matrix."""
from types import SimpleNamespace

import pytest

from tests.conftest import pytest_collection_modifyitems, select_shard_items


def _fake_item(nodeid: str):
    return SimpleNamespace(nodeid=nodeid)


def test_select_shard_items_partitions_without_overlap_or_omission():
    items = [
        _fake_item("tests/unit/b_test.py::test_1"),
        _fake_item("tests/unit/b_test.py::test_2"),
        _fake_item("tests/unit/a_test.py::test_1"),
        _fake_item("tests/unit/a_test.py::test_2"),
        _fake_item("tests/unit/c_test.py::test_1"),
        _fake_item("tests/unit/c_test.py::test_2"),
        _fake_item("tests/unit/c_test.py::test_3"),
    ]
    all_selected = []
    shard_sets = []
    for idx in range(3):
        selected, deselected = select_shard_items(items, idx, 3)
        assert len(selected) + len(deselected) == len(items)
        shard_nodeids = [it.nodeid for it in selected]
        shard_sets.append(set(shard_nodeids))
        all_selected.extend(shard_nodeids)

    assert len(all_selected) == len(items)
    assert set(all_selected) == {it.nodeid for it in items}
    assert shard_sets[0].isdisjoint(shard_sets[1])
    assert shard_sets[1].isdisjoint(shard_sets[2])
    assert shard_sets[0].isdisjoint(shard_sets[2])


def test_select_shard_items_preserves_intra_file_order():
    items = [
        _fake_item("tests/unit/z.py::test_first"),
        _fake_item("tests/unit/a.py::test_first"),
        _fake_item("tests/unit/a.py::test_second"),
        _fake_item("tests/unit/a.py::test_third"),
        _fake_item("tests/unit/a.py::test_fourth"),
    ]
    sel, _ = select_shard_items(items, 0, 1)
    assert [it.nodeid for it in sel] == [
        "tests/unit/a.py::test_first",
        "tests/unit/a.py::test_second",
        "tests/unit/a.py::test_third",
        "tests/unit/a.py::test_fourth",
        "tests/unit/z.py::test_first",
    ]


@pytest.mark.parametrize("index,total", [(-1, 3), (3, 3), (0, 0)])
def test_select_shard_items_rejects_invalid_bounds(index, total):
    items = [_fake_item("tests/unit/a.py::test_1")]
    with pytest.raises(ValueError):
        select_shard_items(items, index, total)


def test_collection_modifyitems_noop_when_env_unset(monkeypatch):
    monkeypatch.delenv("IMPORTFLOW_PYTEST_SHARD_INDEX", raising=False)
    monkeypatch.delenv("IMPORTFLOW_PYTEST_SHARD_TOTAL", raising=False)
    items = [_fake_item("tests/unit/a.py::test_1"), _fake_item("tests/unit/b.py::test_1")]
    deselected_calls = []
    config = SimpleNamespace(hook=SimpleNamespace(pytest_deselected=lambda items: deselected_calls.append(items)))
    pytest_collection_modifyitems(config, items)
    assert len(items) == 2
    assert deselected_calls == []


def test_collection_modifyitems_requires_both_env_vars(monkeypatch):
    monkeypatch.setenv("IMPORTFLOW_PYTEST_SHARD_INDEX", "0")
    monkeypatch.delenv("IMPORTFLOW_PYTEST_SHARD_TOTAL", raising=False)
    config = SimpleNamespace(hook=SimpleNamespace(pytest_deselected=lambda items: None))
    with pytest.raises(pytest.UsageError):
        pytest_collection_modifyitems(config, [_fake_item("tests/unit/a.py::test_1")])

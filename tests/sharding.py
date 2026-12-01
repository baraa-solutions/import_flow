"""Deterministic pytest item sharding helpers (import-safe, no DB side effects)."""
from __future__ import annotations

import os
from typing import Iterable, List, Tuple, TypeVar

T = TypeVar("T")


def select_shard_items(items: Iterable[T], shard_index: int, shard_total: int) -> Tuple[List[T], List[T]]:
    """Deterministically partition collected pytest items across shard_total shards."""
    if shard_total < 1:
        raise ValueError(f"IMPORTFLOW_PYTEST_SHARD_TOTAL must be >= 1, got {shard_total}")
    if not (0 <= shard_index < shard_total):
        raise ValueError(
            f"IMPORTFLOW_PYTEST_SHARD_INDEX must be in [0, {shard_total - 1}], got {shard_index}"
        )
    ordered = sorted(
        enumerate(items),
        key=lambda pair: (pair[1].nodeid.split("::", 1)[0], pair[0]),
    )
    selected: List[T] = []
    deselected: List[T] = []
    for rank, (_, item) in enumerate(ordered):
        if rank % shard_total == shard_index:
            selected.append(item)
        else:
            deselected.append(item)
    return selected, deselected


def apply_shard_filter(config, items, env=None) -> None:
    """Filter pytest items in-place when IMPORTFLOW_PYTEST_SHARD_* env vars are set."""
    import pytest

    environ = os.environ if env is None else env
    raw_index = environ.get("IMPORTFLOW_PYTEST_SHARD_INDEX")
    raw_total = environ.get("IMPORTFLOW_PYTEST_SHARD_TOTAL")
    if raw_index is None and raw_total is None:
        return
    if raw_index is None or raw_total is None:
        raise pytest.UsageError(
            "Both IMPORTFLOW_PYTEST_SHARD_INDEX and IMPORTFLOW_PYTEST_SHARD_TOTAL must be set together."
        )
    try:
        shard_index = int(raw_index)
        shard_total = int(raw_total)
        selected, deselected = select_shard_items(items, shard_index, shard_total)
    except ValueError as exc:
        raise pytest.UsageError(str(exc)) from exc
    if deselected:
        config.hook.pytest_deselected(items=deselected)
    items[:] = selected

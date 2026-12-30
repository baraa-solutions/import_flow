"""Shared high-precision Decimal money helpers and remainder-to-last allocation (M4).

Owner Directive (M4):
- Perform intermediate financial arithmetic in pure ``Decimal`` (no IEEE-754 ``float``).
- Never rely on implicit context rounding (``ROUND_HALF_EVEN``); always pass explicit
  ``ROUND_HALF_UP`` at output/boundary quantization.
- When distributing a quantized total across items, floor each item to avoid overshooting
  and assign the remaining cents to the **last eligible positive item** (never push a
  zero-valued item negative on a negative remainder).
"""
from __future__ import annotations

import math
from decimal import Decimal, InvalidOperation, ROUND_FLOOR, ROUND_HALF_UP
from typing import Any, List, Sequence

MONEY_QUANTUM = Decimal("0.01")
RATE_QUANTUM = Decimal("0.00000001")
ZERO = Decimal("0")
# Safe upper bound on |value / quantum| so quantization and integer conversion stay inside
# Python's default 28-digit Decimal context (24 integer digits at quantum=0.01).
MAX_ALLOCATION_SCALED_UNITS = Decimal("1e26")


def _checked_scaled_units(value: Decimal, quantum: Decimal, label: str) -> Decimal:
    try:
        scaled = value / quantum
    except InvalidOperation as exc:
        raise ValueError(
            f"{label} exceeds supported Decimal precision for quantum {quantum!r}: {value!r}"
        ) from exc
    if not scaled.is_finite() or abs(scaled) >= MAX_ALLOCATION_SCALED_UNITS:
        max_abs = MAX_ALLOCATION_SCALED_UNITS * quantum
        raise ValueError(
            f"{label} exceeds supported Decimal precision "
            f"(max {MAX_ALLOCATION_SCALED_UNITS} scaled units / abs < {max_abs} at quantum {quantum!r}): {value!r}"
        )
    return scaled


def to_decimal(value: Any, default: Decimal = ZERO) -> Decimal:
    """Convert numeric/string input into a finite ``Decimal`` without float drift."""
    if value is None:
        return default
    if isinstance(value, bool):
        raise TypeError(f"Boolean value is not a valid Decimal money input: {value!r}")
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError(f"Non-finite Decimal value: {value!r}")
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"Non-finite float value: {value!r}")
        return Decimal(str(value))
    text = str(value).replace(",", "").strip()
    if not text:
        return default
    try:
        dec = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid Decimal value: {value!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"Non-finite Decimal value: {value!r}")
    return dec


def q_money(
    value: Any,
    quantum: Decimal = MONEY_QUANTUM,
    rounding: str = ROUND_HALF_UP,
) -> Decimal:
    """Quantize a monetary value with an explicit rounding mode (default ``ROUND_HALF_UP``)."""
    return to_decimal(value).quantize(quantum, rounding=rounding)


def allocate_remainder_to_last(
    raw_values: Sequence[Any],
    target_total: Any,
    quantum: Decimal = MONEY_QUANTUM,
) -> List[Decimal]:
    """Quantize ``raw_values`` to ``quantum`` so their sum equals ``q_money(target_total, quantum)``.

    Policy (M4 owner directive — Remainder to Last Eligible Positive Item):
    1. Each raw share is floored to ``quantum`` using ``ROUND_FLOOR`` (pure ``Decimal``).
    2. If ``deficit > 0``: the entire positive remainder is added to the **last item with
       ``raw > 0``** (if all items are ``<= 0``, falls back to the last item ``n - 1``).
    3. If ``deficit < 0``: the negative remainder is deducted backwards starting from the
       **last eligible positive item** (``raw >= 0`` and ``base > 0``), capping each deduction
       at that item's available positive balance so **no non-negative item ever becomes negative**.
       Only if all positive capacity is exhausted is the leftover applied to the last negative
       item (or last item if no negative items exist and the target itself is negative).

    Time complexity: ``O(n)`` independent of ``|deficit|``.
    """
    n = len(raw_values)
    if n == 0:
        return []
    if quantum <= ZERO:
        raise ValueError(f"quantum must be positive, got {quantum!r}")

    raw = [to_decimal(v) for v in raw_values]
    target_dec = to_decimal(target_total)
    _checked_scaled_units(target_dec, quantum, "Allocation target")
    try:
        target_q = q_money(target_dec, quantum)
    except InvalidOperation as exc:
        raise ValueError(
            f"Allocation target exceeds supported Decimal precision for quantum {quantum!r}: {target_total!r}"
        ) from exc
    target_units = int(_checked_scaled_units(target_q, quantum, "Allocation target").to_integral_value(rounding=ROUND_HALF_UP))

    scaled = [_checked_scaled_units(v, quantum, "Allocation share") for v in raw]
    base_units = [int(s.to_integral_value(rounding=ROUND_FLOOR)) for s in scaled]
    deficit = target_units - sum(base_units)

    if deficit > 0:
        pos_indices = [i for i in range(n) if raw[i] > ZERO]
        if pos_indices:
            sink_idx = pos_indices[-1]
        else:
            nonzero_indices = [i for i in range(n) if raw[i] != ZERO]
            sink_idx = nonzero_indices[-1] if nonzero_indices else (n - 1)
        base_units[sink_idx] += deficit
    elif deficit < 0:
        remaining = -deficit
        # Drain backwards from the last eligible positive item; never push zero/positive < 0.
        for i in range(n - 1, -1, -1):
            if remaining == 0:
                break
            if raw[i] >= ZERO and base_units[i] > 0:
                take = min(remaining, base_units[i])
                base_units[i] -= take
                remaining -= take

        if remaining > 0:
            neg_indices = [i for i in range(n - 1, -1, -1) if raw[i] < ZERO]
            sink_idx = neg_indices[0] if neg_indices else (n - 1)
            base_units[sink_idx] -= remaining

    max_units = int(MAX_ALLOCATION_SCALED_UNITS)
    result: List[Decimal] = []
    for u in base_units:
        if abs(u) >= max_units:
            raise ValueError(
                f"Allocation result exceeds supported Decimal precision "
                f"(max {MAX_ALLOCATION_SCALED_UNITS} scaled units at quantum {quantum!r})"
            )
        try:
            result.append((Decimal(u) * quantum).quantize(quantum, rounding=ROUND_HALF_UP))
        except InvalidOperation as exc:
            raise ValueError(
                f"Allocation result exceeds supported Decimal precision for quantum {quantum!r}"
            ) from exc
    return result

#!/usr/bin/env python3
"""
Read-only operational reference data audit script (MD-09).

Opens the target SQLite database strictly in read-only URI mode (`file:<path>?mode=ro`)
and verifies:
  1. Transport locations & ports (Egyptian sea/air/dry ports and key international hubs)
  2. Egyptian customs tariffs (baseline count, key HS codes, 3004.90.90 exemption, rate bounds)
  3. Currencies & active exchange rates (core currencies, active rates > 0, EGP = 1.0)

Never creates or modifies the database file. Returns non-zero exit code on any FAIL.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from utils.db_safety import default_db_path

REQUIRED_EGYPT_SEA_PORTS = ("EGALY", "EGSOK", "EGDAM", "EGPSD", "EGDKH")
REQUIRED_EGYPT_AIR_PORT = "EGCAI"
REQUIRED_EGYPT_DRY_PORT = "EG6OCT"
REQUIRED_INT_PORTS = ("CNSHA", "CNNGB", "CNTAO", "DEHAM", "ITGOA", "AEJEA")

# Alternative UN/LOCODEs found in populate_all_world_transport_locations.py
ALTERNATIVE_UN_LOCODES: Tuple[Tuple[str, str], ...] = (
    ("EGDKH", "EGEDK"),
    ("EG6OCT", "EGOCT"),
    ("CNTAO", "CNQDG"),
)

REQUIRED_CURRENCIES = ("EGP", "USD", "EUR", "GBP", "CNY", "SAR", "AED")


@dataclass
class AuditCheckResult:
    name: str
    passed: bool
    details: str
    warnings: List[str] = field(default_factory=list)


def _open_readonly(db_path: Path) -> sqlite3.Connection:
    uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    return sqlite3.connect(uri, uri=True)


def _audit_ports(cur: sqlite3.Cursor) -> AuditCheckResult:
    name = "ports_and_transport_locations"
    cur.execute(
        "SELECT un_locode, location_type, country FROM transport_locations WHERE is_active = 1"
    )
    rows = cur.fetchall()
    if len(rows) < 100:
        return AuditCheckResult(
            name=name,
            passed=False,
            details=f"Should have at least 100 active transport locations, found {len(rows)}",
        )

    int_locodes = {row[0]: (row[1], row[2]) for row in rows}
    egypt_locodes = {row[0]: row[1] for row in rows if row[2] == "Egypt"}

    warnings: List[str] = []
    for orig_code, alt_code in ALTERNATIVE_UN_LOCODES:
        if orig_code not in int_locodes and alt_code in int_locodes:
            warnings.append(
                f"Alternative UN/LOCODE '{alt_code}' found in place of expected '{orig_code}'"
            )

    errors: List[str] = []
    for locode in REQUIRED_EGYPT_SEA_PORTS:
        if locode not in egypt_locodes:
            errors.append(f"Required Egyptian Sea Port {locode} is missing")
        elif egypt_locodes[locode] != "Sea Port":
            errors.append(
                f"Egyptian Sea Port {locode} has type '{egypt_locodes[locode]}' instead of 'Sea Port'"
            )

    if REQUIRED_EGYPT_AIR_PORT not in egypt_locodes:
        errors.append(f"Cairo International Airport ({REQUIRED_EGYPT_AIR_PORT}) is missing")
    elif egypt_locodes[REQUIRED_EGYPT_AIR_PORT] != "Airport":
        errors.append(
            f"{REQUIRED_EGYPT_AIR_PORT} has type '{egypt_locodes[REQUIRED_EGYPT_AIR_PORT]}' instead of 'Airport'"
        )

    if REQUIRED_EGYPT_DRY_PORT not in egypt_locodes:
        errors.append(f"6th of October Dry Port ({REQUIRED_EGYPT_DRY_PORT}) is missing")
    elif egypt_locodes[REQUIRED_EGYPT_DRY_PORT] != "Dry Port":
        errors.append(
            f"{REQUIRED_EGYPT_DRY_PORT} has type '{egypt_locodes[REQUIRED_EGYPT_DRY_PORT]}' instead of 'Dry Port'"
        )

    for locode in REQUIRED_INT_PORTS:
        if locode not in int_locodes:
            errors.append(f"Required International Departure Port {locode} is missing")

    if errors:
        return AuditCheckResult(
            name=name,
            passed=False,
            details="; ".join(errors),
            warnings=warnings,
        )

    return AuditCheckResult(
        name=name,
        passed=True,
        details=f"{len(rows)} active transport locations verified (EG sea/air/dry ports & international hubs OK)",
        warnings=warnings,
    )


def _audit_tariffs(cur: sqlite3.Cursor) -> AuditCheckResult:
    name = "customs_tariffs"
    cur.execute(
        "SELECT hs_code, customs_duty_rate, vat_rate FROM customs_tariffs WHERE is_active = 1"
    )
    rows = cur.fetchall()
    if len(rows) < 10:
        return AuditCheckResult(
            name=name,
            passed=False,
            details=f"Should have at least 10 baseline Egyptian HS code tariffs, found {len(rows)}",
        )

    tariff_map = {row[0]: (row[1], row[2]) for row in rows}
    errors: List[str] = []

    if "8471.30.00" not in tariff_map:
        errors.append("Laptop/PC HS Code 8471.30.00 missing")
    if "8517.13.00" not in tariff_map:
        errors.append("Smartphones HS Code 8517.13.00 missing")

    if "3004.90.90" in tariff_map:
        duty_raw, vat_raw = tariff_map["3004.90.90"]
        if duty_raw is None or float(duty_raw) != 0.0:
            errors.append(f"Medicaments 3004.90.90 customs_duty_rate expected 0.0, found {duty_raw}")
        if vat_raw is None or float(vat_raw) != 0.0:
            errors.append(f"Medicaments 3004.90.90 vat_rate expected 0.0, found {vat_raw}")

    for hs_code, duty_raw, vat_raw in rows:
        if duty_raw is None or not (0.0 <= float(duty_raw) <= 3000.0):
            errors.append(f"HS {hs_code} has invalid customs_duty_rate: {duty_raw}")
            break
        if vat_raw is None or not (0.0 <= float(vat_raw) <= 100.0):
            errors.append(f"HS {hs_code} has invalid vat_rate: {vat_raw}")
            break

    if errors:
        return AuditCheckResult(name=name, passed=False, details="; ".join(errors))

    return AuditCheckResult(
        name=name,
        passed=True,
        details=f"{len(rows)} active tariffs verified (essential HS codes, exemptions, and rate bounds OK)",
    )


def _audit_currencies(cur: sqlite3.Cursor) -> AuditCheckResult:
    name = "currencies_and_exchange_rates"
    cur.execute(
        "SELECT currency_id, currency_code FROM currencies WHERE is_active = 1"
    )
    rows = cur.fetchall()
    if len(rows) < 8:
        return AuditCheckResult(
            name=name,
            passed=False,
            details=f"Should have at least 8 active currencies, found {len(rows)}",
        )

    curr_map = {row[1]: row[0] for row in rows}
    errors: List[str] = []

    for code in REQUIRED_CURRENCIES:
        if code not in curr_map:
            errors.append(f"Required currency {code} is missing")

    if not errors:
        for code in REQUIRED_CURRENCIES:
            currency_id = curr_map[code]
            cur.execute(
                """
                SELECT commercial_rate, customs_rate
                FROM exchange_rates
                WHERE currency_id = ? AND is_active = 1
                ORDER BY effective_date DESC
                LIMIT 1
                """,
                (currency_id,),
            )
            latest_rate = cur.fetchone()
            if latest_rate is None:
                errors.append(f"Currency {code} has no active exchange rate")
                continue
            comm_raw, cust_raw = latest_rate
            if comm_raw is None or float(comm_raw) <= 0.0:
                errors.append(f"Currency {code} has non-positive commercial_rate: {comm_raw}")
            if cust_raw is None or float(cust_raw) <= 0.0:
                errors.append(f"Currency {code} has non-positive customs_rate: {cust_raw}")
            if code == "EGP":
                if comm_raw is None or float(comm_raw) != 1.0:
                    errors.append(f"EGP commercial_rate expected 1.0, found {comm_raw}")
                if cust_raw is None or float(cust_raw) != 1.0:
                    errors.append(f"EGP customs_rate expected 1.0, found {cust_raw}")

    if errors:
        return AuditCheckResult(name=name, passed=False, details="; ".join(errors))

    return AuditCheckResult(
        name=name,
        passed=True,
        details=f"{len(rows)} active currencies and active exchange rates verified (EGP=1.0 OK)",
    )


def run_audit(db_path: Path) -> Tuple[int, List[AuditCheckResult]]:
    """Execute all MD-09 read-only audits against db_path and return (exit_code, results)."""
    if not db_path.exists() or not db_path.is_file():
        return 1, [
            AuditCheckResult(
                name="database_open",
                passed=False,
                details=f"Database file not found or not a regular file: {db_path}",
            )
        ]

    try:
        conn = _open_readonly(db_path)
    except sqlite3.Error as exc:
        return 1, [
            AuditCheckResult(
                name="database_open",
                passed=False,
                details=f"Cannot open database in read-only mode ({db_path}): {exc}",
            )
        ]

    results: List[AuditCheckResult] = []
    try:
        cur = conn.cursor()
        for check_name, check_fn in (
            ("ports_and_transport_locations", _audit_ports),
            ("customs_tariffs", _audit_tariffs),
            ("currencies_and_exchange_rates", _audit_currencies),
        ):
            try:
                results.append(check_fn(cur))
            except sqlite3.Error as exc:
                results.append(
                    AuditCheckResult(
                        name=check_name,
                        passed=False,
                        details=f"SQLite query failed during {check_name}: {exc}",
                    )
                )
    finally:
        conn.close()

    all_passed = all(r.passed for r in results)
    return (0 if all_passed else 1), results


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only MD-09 operational reference data audit.")
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="Path to SQLite database to audit in read-only mode (defaults to canonical DB path).",
    )
    args = parser.parse_args(argv)
    db_path = args.db if args.db is not None else default_db_path()

    exit_code, results = run_audit(db_path)
    for res in results:
        status_label = "PASS" if res.passed else "FAIL"
        print(f"[ {status_label} ] {res.name}: {res.details}")
        for warn in res.warnings:
            print(f"[ WARN ] {res.name}: {warn}")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())

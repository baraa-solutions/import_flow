"""
Unit tests for scripts/audit_reference_data.py (MD-09 read-only operational audit script).
Tests use isolated temporary SQLite databases only — never touching sorour_logistics.db.
"""
from __future__ import annotations

import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

import database.models  # noqa: F401
from database.database import Base
from modules.currencies.model import Currency, ExchangeRate
from modules.customs_tariff.model import CustomsTariff
from modules.transport_locations.model import TransportLocation
from scripts.audit_reference_data import main as audit_main, run_audit


def _build_populated_db(db_path: Path, *, use_alt_locodes: bool = False) -> None:
    engine = create_engine(f"sqlite:///{db_path.as_posix()}", poolclass=NullPool)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        now = datetime.now(timezone.utc)
        locations = [
            ("EGALY", "Alexandria Port", "Sea Port", "Egypt", "Alexandria"),
            ("EGSOK", "Ain Sokhna Port", "Sea Port", "Egypt", "Suez"),
            ("EGDAM", "Damietta Port", "Sea Port", "Egypt", "Damietta"),
            ("EGPSD", "Port Said Port", "Sea Port", "Egypt", "Port Said"),
            ("EGEDK" if use_alt_locodes else "EGDKH", "El Dekheila Port", "Sea Port", "Egypt", "Alexandria"),
            ("EGCAI", "Cairo Airport", "Airport", "Egypt", "Cairo"),
            ("EGOCT" if use_alt_locodes else "EG6OCT", "6th of October Dry Port", "Dry Port", "Egypt", "Giza"),
            ("CNSHA", "Shanghai Port", "Sea Port", "China", "Shanghai"),
            ("CNNGB", "Ningbo Port", "Sea Port", "China", "Ningbo"),
            ("CNQDG" if use_alt_locodes else "CNTAO", "Qingdao Port", "Sea Port", "China", "Qingdao"),
            ("DEHAM", "Hamburg Port", "Sea Port", "Germany", "Hamburg"),
            ("ITGOA", "Genoa Port", "Sea Port", "Italy", "Genoa"),
            ("AEJEA", "Jebel Ali Port", "Sea Port", "UAE", "Dubai"),
        ]
        for idx in range(90):
            locations.append((f"XX{idx:03d}", f"Extra Port {idx}", "Sea Port", "International", f"City {idx}"))

        for code, name, loc_type, country, city in locations:
            session.add(
                TransportLocation(
                    un_locode=code,
                    location_name=name,
                    location_type=loc_type,
                    country=country,
                    city=city,
                    is_active=True,
                    created_at=now,
                    updated_at=now,
                )
            )

        tariffs = [
            ("8471.30.00", "Laptops", 0.0, 14.0),
            ("8517.13.00", "Smartphones", 0.0, 14.0),
            ("3004.90.90", "Medicaments", 0.0, 0.0),
            ("9403.10.00", "Metal Furniture", 30.0, 14.0),
            ("9403.30.00", "Wooden Furniture", 30.0, 14.0),
            ("9401.30.00", "Swivel Seats", 30.0, 14.0),
            ("8415.10.00", "Air Conditioners", 40.0, 14.0),
            ("8528.52.00", "Monitors", 5.0, 14.0),
            ("3926.90.90", "Plastic Articles", 10.0, 14.0),
            ("7318.15.00", "Steel Screws", 5.0, 14.0),
        ]
        for hs, desc, duty, vat in tariffs:
            session.add(
                CustomsTariff(
                    hs_code=hs,
                    hs_description=desc,
                    customs_duty_rate=duty,
                    vat_rate=vat,
                    schedule_tax_rate=0.0,
                    development_fee_rate=0.0,
                    import_fee_rate=0.0,
                    customs_service_fee_rate=1.0,
                    requires_coo=False,
                    requires_inspection=False,
                    requires_acid=True,
                    is_active=True,
                )
            )

        currencies = [
            ("EGP", "Egyptian Pound", "EGP", True, 1.0, 1.0),
            ("USD", "US Dollar", "$", False, 50.0, 49.5),
            ("EUR", "Euro", "€", False, 54.0, 53.5),
            ("GBP", "British Pound", "£", False, 63.0, 62.5),
            ("CNY", "Chinese Yuan", "¥", False, 7.0, 6.9),
            ("SAR", "Saudi Riyal", "SAR", False, 13.3, 13.2),
            ("AED", "UAE Dirham", "AED", False, 13.6, 13.5),
            ("JPY", "Japanese Yen", "¥", False, 0.33, 0.32),
        ]
        for code, name, sym, is_base, comm_rate, cust_rate in currencies:
            c = Currency(
                currency_code=code,
                currency_name=name,
                currency_symbol=sym,
                is_base_currency=is_base,
                decimal_places=2,
                is_active=True,
                created_at=now,
                updated_at=now,
            )
            session.add(c)
            session.flush()
            session.add(
                ExchangeRate(
                    currency_id=c.currency_id,
                    commercial_rate=comm_rate,
                    customs_rate=cust_rate,
                    effective_date=date(2026, 11, 1),
                    is_active=True,
                )
            )

        session.commit()
    finally:
        session.close()
        engine.dispose()


def test_audit_passes_on_populated_temp_db(tmp_path, capsys):
    db_path = tmp_path / "populated_audit.db"
    _build_populated_db(db_path, use_alt_locodes=False)

    exit_code = audit_main(["--db", str(db_path)])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "[ PASS ] ports_and_transport_locations" in captured.out
    assert "[ PASS ] customs_tariffs" in captured.out
    assert "[ PASS ] currencies_and_exchange_rates" in captured.out
    assert "[ FAIL ]" not in captured.out
    assert "[ WARN ]" not in captured.out


def test_audit_warns_when_alternative_locodes_present_instead_of_originals(tmp_path, capsys):
    db_path = tmp_path / "alt_locodes_audit.db"
    _build_populated_db(db_path, use_alt_locodes=True)

    exit_code = audit_main(["--db", str(db_path)])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "[ FAIL ] ports_and_transport_locations" in captured.out
    assert "[ WARN ] ports_and_transport_locations: Alternative UN/LOCODE 'EGEDK' found in place of expected 'EGDKH'" in captured.out
    assert "[ WARN ] ports_and_transport_locations: Alternative UN/LOCODE 'EGOCT' found in place of expected 'EG6OCT'" in captured.out
    assert "[ WARN ] ports_and_transport_locations: Alternative UN/LOCODE 'CNQDG' found in place of expected 'CNTAO'" in captured.out


def test_audit_fails_on_incomplete_db(tmp_path, capsys):
    db_path = tmp_path / "incomplete_audit.db"
    engine = create_engine(f"sqlite:///{db_path.as_posix()}", poolclass=NullPool)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        now = datetime.now(timezone.utc)
        # Only 1 transport location, 1 tariff, 1 currency -> fails all 3 thresholds
        session.add(
            TransportLocation(
                un_locode="EGALY",
                location_name="Alexandria Port",
                location_type="Sea Port",
                country="Egypt",
                city="Alexandria",
                is_active=True,
                created_at=now,
                updated_at=now,
            )
        )
        session.add(
            CustomsTariff(
                hs_code="8471.30.00",
                hs_description="Laptops",
                customs_duty_rate=0.0,
                vat_rate=14.0,
                is_active=True,
            )
        )
        session.add(
            Currency(
                currency_code="EGP",
                currency_name="Egyptian Pound",
                currency_symbol="EGP",
                is_base_currency=True,
                decimal_places=2,
                is_active=True,
                created_at=now,
                updated_at=now,
            )
        )
        session.commit()
    finally:
        session.close()
        engine.dispose()

    exit_code = audit_main(["--db", str(db_path)])
    captured = capsys.readouterr()

    assert exit_code != 0
    assert "[ FAIL ] ports_and_transport_locations" in captured.out
    assert "[ FAIL ] customs_tariffs" in captured.out
    assert "[ FAIL ] currencies_and_exchange_rates" in captured.out


def test_audit_fails_on_empty_db_file(tmp_path, capsys):
    db_path = tmp_path / "empty_zero_bytes.db"
    db_path.write_bytes(b"")

    exit_code = audit_main(["--db", str(db_path)])
    captured = capsys.readouterr()

    assert exit_code != 0
    assert "[ FAIL ]" in captured.out
    assert "no such table" in captured.out


def test_audit_fails_explicitly_on_missing_path_without_creating_file(tmp_path, capsys):
    missing_db = tmp_path / "does_not_exist.db"
    assert not missing_db.exists()

    exit_code, results = run_audit(missing_db)
    assert exit_code != 0
    assert len(results) == 1
    assert results[0].passed is False
    assert "not found" in results[0].details

    cli_exit = audit_main(["--db", str(missing_db)])
    captured = capsys.readouterr()
    assert cli_exit != 0
    assert "[ FAIL ] database_open" in captured.out
    assert not missing_db.exists()


def test_audit_never_modifies_db_bytes(tmp_path):
    db_path = tmp_path / "readonly_check.db"
    _build_populated_db(db_path)
    before_bytes = db_path.read_bytes()

    exit_code, _ = run_audit(db_path)
    assert exit_code == 0
    assert db_path.read_bytes() == before_bytes

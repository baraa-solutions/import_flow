"""Comprehensive unit tests for master-data Excel import endpoints (BEX-T06).

Covers all 5 `/import-excel` endpoints using an isolated in-memory SQLite DB:
- `/api/v1/import-companies/import-excel`
- `/api/v1/suppliers/import-excel`
- `/api/v1/external-service-providers/import-excel`
- `/api/v1/projects/import-excel`
- `/api/v1/transport-locations/import-excel`

Assertions:
1. File validation (.csv, .xls, .exe, spoofed .xlsx non-ZIP magic bytes) -> 415 MD_IMPORT_FILE_TYPE
2. Size cap (.xlsx > 5 MB) -> 413 MD_IMPORT_TOO_LARGE
3. Corrupt / empty file -> 400 MD_IMPORT_CORRUPT_FILE with zero raw exception/traceback leaks
4. Atomic rollback (row 1 valid + row 2 invalid) -> 400 MD_IMPORT_ROW_FAILED, 0 rows, 0 audit logs
5. No fabricated defaults for required fields across all 5 entities
6. Happy path (2 valid rows) -> {"message", "imported_count": 2, "errors": []} & actor stamping
7. Duplicate detection (intra-file & Arabic stopword-normalized duplicates) rolled back atomically
"""
from __future__ import annotations

import io
from dataclasses import dataclass
from typing import Any, Callable

import openpyxl
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token
from modules.common.upload_guard import MASTER_DATA_MAX_UPLOAD_BYTES
from modules.external_service_providers.model import ExternalServiceProvider
from modules.external_service_providers.router import router as esp_router
from modules.import_companies.model import ImportCompany
from modules.import_companies.router import import_router as import_companies_router
from modules.incoterms.model import Incoterm
from modules.projects.model import Project
from modules.projects.router import router as projects_router
from modules.suppliers.model import Supplier
from modules.suppliers.router import supplier_router as suppliers_router
from modules.transport_locations.model import TransportLocation
from modules.transport_locations.router import router as transport_locations_router
from modules.users.model import Permission, Role, RolePermission, User
from utils.cache_manager import memory_cache

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ACTOR_USERNAME = "excel_importer"
LEAK_MARKERS = (
    "BadZipFile",
    "InvalidFileException",
    "Traceback",
    "File \"",
    "openpyxl",
    "sqlite3",
    "sqlalchemy",
    "IntegrityError",
    "OperationalError",
)


def _build_xlsx(headers: list[str], rows: list[list[Any]]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def _make_memory_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return engine, session_factory


def _seed_editor_user(db: Session, username: str = ACTOR_USERNAME) -> tuple[User, str]:
    role = Role(
        role_code="MD_IMPORT_EDITOR",
        name_en="Master Data Import Editor",
        name_ar="محرر استيراد البيانات الأساسية",
        is_active=True,
    )
    db.add(role)
    db.flush()

    for code in ("master_data.view", "master_data.create", "master_data.edit"):
        perm = db.query(Permission).filter(Permission.permission_code == code).first()
        if not perm:
            perm = Permission(
                permission_code=code,
                module_name="master_data",
                action=code.split(".", 1)[-1],
                name_en=code,
                name_ar=code,
            )
            db.add(perm)
            db.flush()
        db.add(RolePermission(role_id=role.role_id, permission_id=perm.permission_id))

    user = User(
        username=username,
        full_name="Excel Importer",
        email=f"{username}@example.test",
        hashed_password="not-used-in-jwt-test",
        role="OPERATIONS_MANAGER",
        role_id=role.role_id,
        is_active=True,
        token_version=0,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    invalidate_permission_cache()

    token = create_access_token({"sub": str(user.user_id), "tv": user.token_version or 0})
    return user, token


def _seed_project_fks(db: Session) -> dict[str, int]:
    from datetime import date

    company = ImportCompany(
        importer_name="Seed Anchor Importer",
        entity_type="LOCAL_IMPORTER",
        address="10 Nile St, Cairo",
        country="Egypt",
        importer_id="IMP-SEED-001",
        importer_id_expiry=date(2028, 12, 31),
        vat_id="VAT-SEED-001",
        vat_id_expiry=date(2028, 12, 31),
        registration_number="REG-SEED-001",
        registration_expiry=date(2028, 12, 31),
        created_by="seed",
        is_active=True,
    )
    supplier = Supplier(
        supplier_code="SUP-900001",
        company_name="Seed Anchor Supplier",
        supplier_type="Manufacturer",
        registration_type="Factory Registration",
        foreign_exporter_id="EXP-SEED-001",
        foreign_exporter_country="Italy",
        foreign_exporter_country_code="IT",
        address="Via Roma 1, Milan",
        created_by="seed",
        is_active=True,
    )
    incoterm = Incoterm(
        incoterm_code="CIF",
        incoterm_name="Cost, Insurance and Freight",
        is_active=True,
    )
    db.add_all([company, supplier, incoterm])
    db.commit()
    db.refresh(company)
    db.refresh(supplier)
    db.refresh(incoterm)
    return {
        "company_id": company.company_id,
        "supplier_id": supplier.supplier_id,
        "incoterm_id": incoterm.incoterm_id,
    }


@dataclass(frozen=True)
class ImportSpec:
    name: str
    url: str
    model: Any
    audit_entity_type: str | None
    headers: list[str]
    make_valid_rows: Callable[[dict[str, int]], list[dict[str, Any]]]
    make_invalid_row: Callable[[dict[str, int]], dict[str, Any]]


def _company_rows(_fks: dict[str, int]) -> list[dict[str, Any]]:
    return [
        {
            "importer_name": "Alpha Delta Trading",
            "address": "10 Tahrir Sq, Cairo",
            "country": "Egypt",
            "importer_id": "IMP-A-1001",
            "importer_id_expiry": "2028-12-31",
            "vat_id": "VAT-A-1001",
            "vat_id_expiry": "2028-12-31",
            "registration_number": "REG-A-1001",
            "registration_expiry": "2028-12-31",
            "phone": "+20 2 1000 0001",
            "email": "alpha@example.test",
        },
        {
            "importer_name": "Beta Red Sea Imports",
            "address": "25 Corniche Rd, Alexandria",
            "country": "Egypt",
            "importer_id": "IMP-B-1002",
            "importer_id_expiry": "2029-06-30",
            "vat_id": "VAT-B-1002",
            "vat_id_expiry": "2029-06-30",
            "registration_number": "REG-B-1002",
            "registration_expiry": "2029-06-30",
            "phone": "+20 3 2000 0002",
            "email": "beta@example.test",
        },
    ]


def _company_invalid_row(_fks: dict[str, int]) -> dict[str, Any]:
    row = _company_rows(_fks)[1].copy()
    row["importer_id_expiry"] = ""
    return row


def _supplier_rows(_fks: dict[str, int]) -> list[dict[str, Any]]:
    return [
        {
            "company_name": "Nordic Turbines AB",
            "supplier_type": "Manufacturer",
            "registration_type": "Factory Registration",
            "foreign_exporter_id": "EXP-SE-1001",
            "foreign_exporter_country": "Sweden",
            "foreign_exporter_country_code": "SE",
            "address": "Kungsgatan 1, Stockholm",
            "email": "sales@nordic.test",
        },
        {
            "company_name": "Bavaria Precision GmbH",
            "supplier_type": "Exporter",
            "registration_type": "Commercial Exporter",
            "foreign_exporter_id": "EXP-DE-1002",
            "foreign_exporter_country": "Germany",
            "foreign_exporter_country_code": "DE",
            "address": "Maximilianstrasse 5, Munich",
            "email": "info@bavaria.test",
        },
    ]


def _supplier_invalid_row(_fks: dict[str, int]) -> dict[str, Any]:
    row = _supplier_rows(_fks)[1].copy()
    row["foreign_exporter_country_code"] = ""
    return row


def _esp_rows(_fks: dict[str, int]) -> list[dict[str, Any]]:
    return [
        {
            "partner_name": "Mediterranean Maritime Line",
            "partner_type": "Shipping Line",
            "tax_id": "TAX-ESP-1001",
            "commercial_register": "CR-ESP-1001",
            "country": "Egypt",
        },
        {
            "partner_name": "Alexandria Clearing Office",
            "partner_type": "Customs Broker",
            "tax_id": "TAX-ESP-1002",
            "commercial_register": "CR-ESP-1002",
            "country": "Egypt",
        },
    ]


def _esp_invalid_row(_fks: dict[str, int]) -> dict[str, Any]:
    row = _esp_rows(_fks)[1].copy()
    row["partner_type"] = ""
    return row


def _project_rows(fks: dict[str, int]) -> list[dict[str, Any]]:
    return [
        {
            "project_code": "PRJ-IMP-001",
            "project_name": "Desalination Unit Alpha",
            "project_owner": "Eng. Tarek Hassan",
            "company_id": str(fks["company_id"]),
            "supplier_id": str(fks["supplier_id"]),
            "incoterm_id": str(fks["incoterm_id"]),
            "total_budget_usd": "250000",
            "budget_currency": "USD",
            "import_type": "Direct Commercial",
            "priority": "High",
            "shipment_category": "FCL Container",
            "target_end_date": "2027-06-30",
            "notes": "Batch 1",
        },
        {
            "project_code": "PRJ-IMP-002",
            "project_name": "Substation Upgrade Beta",
            "project_owner": "Eng. Mona Farid",
            "company_id": str(fks["company_id"]),
            "supplier_id": str(fks["supplier_id"]),
            "incoterm_id": str(fks["incoterm_id"]),
            "total_budget_usd": "400000",
            "budget_currency": "USD",
            "import_type": "Direct Commercial",
            "priority": "Medium",
            "shipment_category": "FCL Container",
            "target_end_date": "2027-12-31",
            "notes": "Batch 2",
        },
    ]


def _project_invalid_row(fks: dict[str, int]) -> dict[str, Any]:
    row = _project_rows(fks)[1].copy()
    row["budget_currency"] = ""
    return row


def _location_rows(_fks: dict[str, int]) -> list[dict[str, Any]]:
    return [
        {
            "location_name": "Alexandria Sea Port",
            "un_locode": "EGALY",
            "location_type": "Sea Port",
            "country": "Egypt",
            "city": "Alexandria",
            "notes": "Main Mediterranean port",
        },
        {
            "location_name": "Cairo International Airport",
            "un_locode": "EGCAI",
            "location_type": "Airport",
            "country": "Egypt",
            "city": "Cairo",
            "notes": "Primary air cargo hub",
        },
    ]


def _location_invalid_row(_fks: dict[str, int]) -> dict[str, Any]:
    row = _location_rows(_fks)[1].copy()
    row["city"] = ""
    return row


IMPORT_SPECS = [
    ImportSpec(
        name="import_companies",
        url="/api/v1/import-companies/import-excel",
        model=ImportCompany,
        audit_entity_type="ImportCompany",
        headers=[
            "importer_name", "address", "country", "importer_id", "importer_id_expiry",
            "vat_id", "vat_id_expiry", "registration_number", "registration_expiry",
            "phone", "email",
        ],
        make_valid_rows=_company_rows,
        make_invalid_row=_company_invalid_row,
    ),
    ImportSpec(
        name="suppliers",
        url="/api/v1/suppliers/import-excel",
        model=Supplier,
        audit_entity_type="Supplier",
        headers=[
            "company_name", "supplier_type", "registration_type", "foreign_exporter_id",
            "foreign_exporter_country", "foreign_exporter_country_code", "address", "email",
        ],
        make_valid_rows=_supplier_rows,
        make_invalid_row=_supplier_invalid_row,
    ),
    ImportSpec(
        name="external_service_providers",
        url="/api/v1/external-service-providers/import-excel",
        model=ExternalServiceProvider,
        audit_entity_type="ExternalServiceProvider",
        headers=["partner_name", "partner_type", "tax_id", "commercial_register", "country"],
        make_valid_rows=_esp_rows,
        make_invalid_row=_esp_invalid_row,
    ),
    ImportSpec(
        name="projects",
        url="/api/v1/projects/import-excel",
        model=Project,
        audit_entity_type=None,
        headers=[
            "project_code", "project_name", "project_owner", "company_id", "supplier_id",
            "incoterm_id", "total_budget_usd", "budget_currency", "import_type", "priority",
            "shipment_category", "target_end_date", "notes",
        ],
        make_valid_rows=_project_rows,
        make_invalid_row=_project_invalid_row,
    ),
    ImportSpec(
        name="transport_locations",
        url="/api/v1/transport-locations/import-excel",
        model=TransportLocation,
        audit_entity_type=None,
        headers=["location_name", "un_locode", "location_type", "country", "city", "notes"],
        make_valid_rows=_location_rows,
        make_invalid_row=_location_invalid_row,
    ),
]


def _rows_to_xlsx(spec: ImportSpec, row_dicts: list[dict[str, Any]]) -> bytes:
    return _build_xlsx(
        spec.headers,
        [[r.get(col, "") for col in spec.headers] for r in row_dicts],
    )


def _assert_no_raw_leak(response_text: str) -> None:
    for marker in LEAK_MARKERS:
        assert marker not in response_text, f"Raw internal error leaked ({marker}): {response_text}"


@pytest.fixture()
def import_env(monkeypatch):
    monkeypatch.setenv("IMPORTFLOW_TEST_MODE", "1")
    engine, session_factory = _make_memory_db()
    db = session_factory()
    memory_cache.clear_prefix("transport_locations:")
    try:
        user, token = _seed_editor_user(db)
        fks = _seed_project_fks(db)

        app = FastAPI()
        app.include_router(import_companies_router)
        app.include_router(suppliers_router)
        app.include_router(esp_router)
        app.include_router(projects_router)
        app.include_router(transport_locations_router)

        def _override_db():
            yield db

        app.dependency_overrides[get_db] = _override_db
        client = TestClient(app)
        headers = {"Authorization": f"Bearer {token}"}
        yield client, db, headers, user, fks
    finally:
        memory_cache.clear_prefix("transport_locations:")
        invalidate_permission_cache()
        db.close()
        engine.dispose()


# ---------------------------------------------------------------------------
# 1. File validation (extension allow-list + magic bytes signature)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("spec", IMPORT_SPECS, ids=lambda s: s.name)
@pytest.mark.parametrize(
    "filename,content,mime",
    [
        ("data.csv", b"a,b\n1,2\n", "text/csv"),
        ("data.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1fake-xls", "application/vnd.ms-excel"),
        ("malware.exe", b"MZ\x90\x00fake-exe", "application/octet-stream"),
        ("spoofed.xlsx", b"MZ\x90\x00not-a-zip-file", XLSX_MIME),
        ("spoofed_csv.xlsx", b"col1,col2\nval1,val2\n", XLSX_MIME),
    ],
)
def test_import_excel_rejects_invalid_file_type_and_spoofed_signature(
    import_env, spec: ImportSpec, filename: str, content: bytes, mime: str
):
    client, _db, headers, _user, _fks = import_env
    resp = client.post(
        spec.url,
        headers=headers,
        files={"file": (filename, content, mime)},
    )
    assert resp.status_code == 415, resp.text
    detail = resp.json()["detail"]
    assert isinstance(detail, dict)
    assert detail["code"] == "MD_IMPORT_FILE_TYPE"


# ---------------------------------------------------------------------------
# 2. Size cap (> 5 MB)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("spec", IMPORT_SPECS, ids=lambda s: s.name)
def test_import_excel_rejects_oversized_file(import_env, spec: ImportSpec):
    client, _db, headers, _user, _fks = import_env
    oversized = b"PK\x03\x04" + b"\x00" * MASTER_DATA_MAX_UPLOAD_BYTES
    assert len(oversized) > MASTER_DATA_MAX_UPLOAD_BYTES
    resp = client.post(
        spec.url,
        headers=headers,
        files={"file": ("huge.xlsx", oversized, XLSX_MIME)},
    )
    assert resp.status_code == 413, resp.text
    detail = resp.json()["detail"]
    assert isinstance(detail, dict)
    assert detail["code"] == "MD_IMPORT_TOO_LARGE"


# ---------------------------------------------------------------------------
# 3. Corrupt / empty file (no raw exception/traceback leaked)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("spec", IMPORT_SPECS, ids=lambda s: s.name)
@pytest.mark.parametrize(
    "filename,payload",
    [
        ("empty.xlsx", b""),
        ("corrupt.xlsx", b"PK\x03\x04this-is-not-a-valid-zip-central-directory"),
    ],
)
def test_import_excel_rejects_empty_and_corrupt_file_safely(
    import_env, spec: ImportSpec, filename: str, payload: bytes
):
    client, _db, headers, _user, _fks = import_env
    resp = client.post(
        spec.url,
        headers=headers,
        files={"file": (filename, payload, XLSX_MIME)},
    )
    assert resp.status_code == 400, resp.text
    _assert_no_raw_leak(resp.text)
    detail = resp.json()["detail"]
    assert isinstance(detail, dict)
    assert detail["code"] == "MD_IMPORT_CORRUPT_FILE"


# ---------------------------------------------------------------------------
# 4. Atomic rollback (row 1 valid + row 2 invalid -> 0 rows, 0 audit logs)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("spec", IMPORT_SPECS, ids=lambda s: s.name)
def test_import_excel_atomic_rollback_on_partial_failure(import_env, spec: ImportSpec):
    client, db, headers, _user, fks = import_env
    before_entities = db.query(spec.model).count()
    before_audits = db.query(AuditLog).count()

    valid_row = spec.make_valid_rows(fks)[0]
    invalid_row = spec.make_invalid_row(fks)
    xlsx_bytes = _rows_to_xlsx(spec, [valid_row, invalid_row])

    resp = client.post(
        spec.url,
        headers=headers,
        files={"file": ("partial_fail.xlsx", xlsx_bytes, XLSX_MIME)},
    )
    assert resp.status_code == 400, resp.text
    _assert_no_raw_leak(resp.text)
    detail = resp.json()["detail"]
    assert detail["code"] == "MD_IMPORT_ROW_FAILED"
    assert detail["imported_count"] == 0
    assert len(detail["errors"]) >= 1

    db.expire_all()
    assert db.query(spec.model).count() == before_entities
    assert db.query(AuditLog).count() == before_audits


# ---------------------------------------------------------------------------
# 5. No fabricated defaults for required fields
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "missing_field",
    ["importer_id_expiry", "vat_id_expiry", "registration_expiry", "importer_id", "country", "address"],
)
def test_import_companies_rejects_missing_required_fields_without_defaults(import_env, missing_field: str):
    client, db, headers, _user, fks = import_env
    spec = next(s for s in IMPORT_SPECS if s.name == "import_companies")
    before = db.query(ImportCompany).count()
    row = spec.make_valid_rows(fks)[0]
    row[missing_field] = ""

    resp = client.post(
        spec.url,
        headers=headers,
        files={"file": ("missing.xlsx", _rows_to_xlsx(spec, [row]), XLSX_MIME)},
    )
    assert resp.status_code == 400, resp.text
    assert resp.json()["detail"]["code"] == "MD_IMPORT_ROW_FAILED"
    db.expire_all()
    assert db.query(ImportCompany).count() == before


@pytest.mark.parametrize(
    "missing_field",
    [
        "foreign_exporter_country",
        "foreign_exporter_country_code",
        "supplier_type",
        "registration_type",
        "foreign_exporter_id",
    ],
)
def test_suppliers_rejects_missing_required_fields_without_defaults(import_env, missing_field: str):
    client, db, headers, _user, fks = import_env
    spec = next(s for s in IMPORT_SPECS if s.name == "suppliers")
    before = db.query(Supplier).count()
    row = spec.make_valid_rows(fks)[0]
    row[missing_field] = ""

    resp = client.post(
        spec.url,
        headers=headers,
        files={"file": ("missing.xlsx", _rows_to_xlsx(spec, [row]), XLSX_MIME)},
    )
    assert resp.status_code == 400, resp.text
    assert resp.json()["detail"]["code"] == "MD_IMPORT_ROW_FAILED"
    db.expire_all()
    assert db.query(Supplier).count() == before


def test_external_service_providers_rejects_missing_partner_type(import_env):
    client, db, headers, _user, fks = import_env
    spec = next(s for s in IMPORT_SPECS if s.name == "external_service_providers")
    before = db.query(ExternalServiceProvider).count()
    row = spec.make_valid_rows(fks)[0]
    row["partner_type"] = ""

    resp = client.post(
        spec.url,
        headers=headers,
        files={"file": ("missing.xlsx", _rows_to_xlsx(spec, [row]), XLSX_MIME)},
    )
    assert resp.status_code == 400, resp.text
    assert resp.json()["detail"]["code"] == "MD_IMPORT_ROW_FAILED"
    db.expire_all()
    assert db.query(ExternalServiceProvider).count() == before


@pytest.mark.parametrize(
    "missing_field",
    ["company_id", "supplier_id", "incoterm_id", "project_owner", "budget_currency"],
)
def test_projects_rejects_missing_required_fields_and_budget_without_currency(import_env, missing_field: str):
    client, db, headers, _user, fks = import_env
    spec = next(s for s in IMPORT_SPECS if s.name == "projects")
    before = db.query(Project).count()
    row = spec.make_valid_rows(fks)[0]
    row[missing_field] = ""
    if missing_field == "budget_currency":
        row["total_budget_usd"] = "12345"

    resp = client.post(
        spec.url,
        headers=headers,
        files={"file": ("missing.xlsx", _rows_to_xlsx(spec, [row]), XLSX_MIME)},
    )
    assert resp.status_code == 400, resp.text
    assert resp.json()["detail"]["code"] == "MD_IMPORT_ROW_FAILED"
    db.expire_all()
    assert db.query(Project).count() == before


@pytest.mark.parametrize("missing_field", ["location_type", "country", "city", "un_locode"])
def test_transport_locations_rejects_missing_required_fields_without_defaults(import_env, missing_field: str):
    client, db, headers, _user, fks = import_env
    spec = next(s for s in IMPORT_SPECS if s.name == "transport_locations")
    before = db.query(TransportLocation).count()
    row = spec.make_valid_rows(fks)[0]
    row[missing_field] = ""

    resp = client.post(
        spec.url,
        headers=headers,
        files={"file": ("missing.xlsx", _rows_to_xlsx(spec, [row]), XLSX_MIME)},
    )
    assert resp.status_code == 400, resp.text
    assert resp.json()["detail"]["code"] == "MD_IMPORT_ROW_FAILED"
    db.expire_all()
    assert db.query(TransportLocation).count() == before


# ---------------------------------------------------------------------------
# 6. Happy path + actor stamping
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("spec", IMPORT_SPECS, ids=lambda s: s.name)
def test_import_excel_happy_path_and_actor_stamping(import_env, spec: ImportSpec):
    client, db, headers, user, fks = import_env
    before_entities = db.query(spec.model).count()
    before_audits = db.query(AuditLog).count()

    rows = spec.make_valid_rows(fks)
    assert len(rows) == 2
    resp = client.post(
        spec.url,
        headers=headers,
        files={"file": ("valid_two_rows.xlsx", _rows_to_xlsx(spec, rows), XLSX_MIME)},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body.keys()) == {"message", "imported_count", "errors"}
    assert body["imported_count"] == 2
    assert body["errors"] == []

    db.expire_all()
    all_rows = db.query(spec.model).all()
    assert len(all_rows) == before_entities + 2
    created_rows = [r for r in all_rows if r.created_by != "seed"]
    assert len(created_rows) == 2
    for row in created_rows:
        assert row.created_by == user.username

    if spec.audit_entity_type is not None:
        new_audits = (
            db.query(AuditLog)
            .filter(AuditLog.entity_type == spec.audit_entity_type)
            .all()
        )
        assert len(new_audits) == 2
        assert all(a.performed_by == user.username for a in new_audits)
    else:
        assert db.query(AuditLog).count() == before_audits


# ---------------------------------------------------------------------------
# 7. Duplicate detection (intra-file & Arabic stopword-normalized)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "entity_name,first_name,second_name",
    [
        ("import_companies", "Horizon Global", "Horizon Global"),
        ("import_companies", "شركة النيل", "النيل"),
        ("suppliers", "Apex Valves", "Apex Valves"),
        ("suppliers", "شركة النيل", "النيل"),
        ("external_service_providers", "Delta Logistics", "Delta Logistics"),
        ("external_service_providers", "شركة النيل", "النيل"),
    ],
    ids=[
        "companies_intra_file",
        "companies_arabic_stopword",
        "suppliers_intra_file",
        "suppliers_arabic_stopword",
        "partners_intra_file",
        "partners_arabic_stopword",
    ],
)
def test_import_excel_rejects_intra_file_and_arabic_stopword_duplicates_atomically(
    import_env, entity_name: str, first_name: str, second_name: str
):
    client, db, headers, _user, fks = import_env
    spec = next(s for s in IMPORT_SPECS if s.name == entity_name)
    before_entities = db.query(spec.model).count()
    before_audits = db.query(AuditLog).count()

    rows = spec.make_valid_rows(fks)
    if entity_name == "import_companies":
        rows[0]["importer_name"] = first_name
        rows[1]["importer_name"] = second_name
    elif entity_name == "suppliers":
        rows[0]["company_name"] = first_name
        rows[1]["company_name"] = second_name
    elif entity_name == "external_service_providers":
        rows[0]["partner_name"] = first_name
        rows[1]["partner_name"] = second_name

    resp = client.post(
        spec.url,
        headers=headers,
        files={"file": ("dupes.xlsx", _rows_to_xlsx(spec, rows), XLSX_MIME)},
    )
    assert resp.status_code == 400, resp.text
    _assert_no_raw_leak(resp.text)
    detail = resp.json()["detail"]
    assert detail["code"] == "MD_IMPORT_ROW_FAILED"
    assert detail["imported_count"] == 0

    db.expire_all()
    assert db.query(spec.model).count() == before_entities
    assert db.query(AuditLog).count() == before_audits

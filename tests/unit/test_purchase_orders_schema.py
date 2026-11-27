"""
Unit Tests for WP-A2: Purchase Orders Line Item Schema and Route Validation Regressions.

Validates that:
1. POLineItemBase and POLineItemCreate:
   - description_ar is Optional[str] with min_length=2, max_length=250.
   - None is accepted.
   - Valid Arabic strings (>= 2 chars) are accepted.
   - Exact boundary (250 chars) is accepted.
   - Single character ('A' or 'ب') is rejected with ValidationError.
   - Empty string ('') is rejected with ValidationError.
   - Length > 250 is rejected with ValidationError.
2. POLineItemResponse:
   - Legacy tolerance allows legacy database rows (e.g. 1 char description_ar='A').
3. Real HTTP route validation (/api/v1/purchase-orders):
   - POST with None description_ar returns 201 Created.
   - POST with valid Arabic string returns 201 Created.
   - POST with 'A' returns 422 Unprocessable Entity.
   - POST with single Arabic char returns 422 Unprocessable Entity.
   - POST with > 250 chars returns 422 Unprocessable Entity.
   - PUT with 'A' returns 422 Unprocessable Entity.
4. Database column length contract:
   - POLineItem.description_ar is String(250).
   - MasterItem.description_ar is String(500).
   - Neither column is shrunk, and schema matches po_line length (250).
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from main import app
from database.database import Base, get_db
from modules.currencies.model import Currency, ExchangeRate
from modules.currencies.service import clear_currency_cache
from modules.import_companies.model import ImportCompany
from modules.incoterms.model import Incoterm
from modules.master_items.model import MasterItem
from modules.projects.model import Project
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.purchase_orders.schemas import (
    POLineItemBase,
    POLineItemCreate,
    POLineItemResponse,
    PurchaseOrderCreate,
    PurchaseOrderUpdate,
)
from modules.suppliers.model import Supplier
from modules.users.model import User


# =========================================================================
# 1. Direct Schema Validation Unit Tests
# =========================================================================

def test_po_line_item_schema_accepts_none():
    """Positive test: None description_ar is accepted by POLineItemBase and POLineItemCreate."""
    item_base = POLineItemBase(description_ar=None, quantity=5.0)
    assert item_base.description_ar is None

    item_create = POLineItemCreate(description_ar=None, quantity=5.0)
    assert item_create.description_ar is None
    assert item_create.model_dump()["description_ar"] is None


def test_po_line_item_schema_accepts_valid_arabic_string():
    """Positive test: Valid Arabic string (>= 2 chars) is accepted."""
    arabic_desc = "شاحن لاسلكي 15 واط معتمد"
    item = POLineItemCreate(description_ar=arabic_desc, quantity=10.0, unit_price=25.0)
    assert item.description_ar == arabic_desc
    assert item.model_dump()["description_ar"] == arabic_desc


def test_po_line_item_schema_accepts_boundary_length_250():
    """Positive boundary test: String of exactly 250 characters is accepted."""
    desc_250 = "ص" * 250
    item = POLineItemCreate(description_ar=desc_250, quantity=1.0)
    assert item.description_ar == desc_250
    assert len(item.description_ar) == 250


def test_po_line_item_schema_rejects_single_latin_character():
    """Negative test: 'A' (1 character) is rejected with ValidationError (min_length=2)."""
    with pytest.raises(ValidationError) as exc_info:
        POLineItemCreate(description_ar="A", quantity=1.0)
    errors = exc_info.value.errors()
    assert any(err["loc"] == ("description_ar",) and err["type"] == "string_too_short" for err in errors)


def test_po_line_item_schema_rejects_single_arabic_character():
    """Negative test: 'ب' (1 Arabic character) is rejected with ValidationError (min_length=2)."""
    with pytest.raises(ValidationError) as exc_info:
        POLineItemCreate(description_ar="ب", quantity=1.0)
    errors = exc_info.value.errors()
    assert any(err["loc"] == ("description_ar",) and err["type"] == "string_too_short" for err in errors)


def test_po_line_item_schema_rejects_empty_string():
    """Negative test: Empty string '' is rejected with ValidationError (min_length=2)."""
    with pytest.raises(ValidationError) as exc_info:
        POLineItemCreate(description_ar="", quantity=1.0)
    errors = exc_info.value.errors()
    assert any(err["loc"] == ("description_ar",) and err["type"] == "string_too_short" for err in errors)


def test_po_line_item_schema_rejects_exceeding_max_length_251():
    """Negative boundary test: String of 251 characters is rejected with ValidationError (max_length=250)."""
    desc_251 = "أ" * 251
    with pytest.raises(ValidationError) as exc_info:
        POLineItemCreate(description_ar=desc_251, quantity=1.0)
    errors = exc_info.value.errors()
    assert any(err["loc"] == ("description_ar",) and err["type"] == "string_too_long" for err in errors)


def test_po_line_item_response_tolerates_legacy_invalid_data():
    """Legacy tolerance test: POLineItemResponse tolerates existing DB rows with 1-char description_ar."""
    legacy_payload = {
        "item_id": 99,
        "po_id": 1,
        "item_code": "LEGACY-01",
        "description_ar": "A",
        "quantity": 10.0,
        "unit_price": 5.0,
        "created_at": datetime.now(timezone.utc),
    }
    response = POLineItemResponse.model_validate(legacy_payload)
    assert response.description_ar == "A"
    assert response.item_id == 99


# =========================================================================
# 2. Database Column Length Contract Verification
# =========================================================================

def test_db_column_lengths_master_items_vs_po_line():
    """
    Contract test:
    - master_items.description_ar is String(500)
    - po_line_items.description_ar is String(250)
    - POLineItemBase max_length matches po_line_items (250)
    - Neither column is shrunk.
    """
    po_line_col = POLineItem.__table__.c.description_ar
    master_item_col = MasterItem.__table__.c.description_ar

    assert po_line_col.type.length == 250, f"Expected po_line_items.description_ar length 250, got {po_line_col.type.length}"
    assert master_item_col.type.length == 500, f"Expected master_items.description_ar length 500, got {master_item_col.type.length}"

    # Pydantic schema validation contract
    field_info = POLineItemBase.model_fields["description_ar"]
    # Verify metadata constraints
    min_len = next((m.min_length for m in field_info.metadata if hasattr(m, "min_length")), None)
    max_len = next((m.max_length for m in field_info.metadata if hasattr(m, "max_length")), None)
    assert min_len == 2, f"Expected min_length=2, got {min_len}"
    assert max_len == 250, f"Expected max_length=250 matching po_line DB column, got {max_len}"


# =========================================================================
# 3. Real Route / API Endpoint Validation Tests
# =========================================================================

@pytest.fixture
def po_test_context():
    """Sets up an isolated SQLite in-memory test database and client with necessary master data."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = session_factory()

    # Seed required foreign key records
    company = ImportCompany(
        company_id=1,
        importer_name="Test Importer Corp",
        address="Cairo",
        country="Egypt",
        importer_id="IMP-100200",
        importer_id_expiry=date.today() + timedelta(days=120),
        vat_id="VAT-998877",
        vat_id_expiry=date.today() + timedelta(days=90),
        registration_number="REG-554433",
        registration_expiry=date.today() + timedelta(days=60),
        is_active=True,
    )
    supplier = Supplier(
        supplier_id=1,
        supplier_code="SUP-001",
        company_name="Global Supplier Ltd",
        supplier_type="Manufacturer",
        registration_type="CargoX",
        foreign_exporter_id="EXP-123",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Berlin",
        is_active=True,
    )
    incoterm = Incoterm(incoterm_id=1, incoterm_code="FOB", incoterm_name="Free On Board", is_active=True)
    currency = Currency(currency_id=1, currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    project = Project(
        project_id=1,
        project_code="PRJ-2026-001",
        project_name="Solar Installation Project",
        project_owner="Eng. Ahmed",
        company_id=1,
        supplier_id=1,
        incoterm_id=1,
        is_active=True,
    )

    db.add_all([company, supplier, incoterm, currency, project])
    db.flush()
    db.add(ExchangeRate(
        currency_id=currency.currency_id,
        commercial_rate=Decimal("50.0"),
        customs_rate=Decimal("50.0"),
        effective_date=date(2020, 1, 1),
        is_active=True,
    ))
    db.commit()
    clear_currency_cache()

    def override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app, raise_server_exceptions=False)
    headers = {"X-User-Role": "ADMIN", "X-User-Name": "admin"}

    try:
        yield client, headers, db
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_route_create_po_with_none_description_ar(po_test_context):
    """Real route test: POST /api/v1/purchase-orders accepts description_ar=None with 201 Created."""
    client, headers, _ = po_test_context
    payload = {
        "project_id": 1,
        "company_id": 1,
        "supplier_id": 1,
        "incoterm_id": 1,
        "currency_id": 1,
        "exchange_rate": 50.0,
        "items": [
            {
                "item_code": "SOLAR-01",
                "description_ar": None,
                "description_en": "High Efficiency Solar Panel 550W",
                "quantity": 100.0,
                "unit_price": 75.0,
            }
        ],
    }
    resp = client.post("/api/v1/purchase-orders", json=payload, headers=headers)
    assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
    data = resp.json()
    assert len(data["items"]) == 1
    assert data["items"][0]["description_ar"] is None
    assert data["items"][0]["description_en"] == "High Efficiency Solar Panel 550W"


def test_route_create_po_with_valid_arabic_description_ar(po_test_context):
    """Real route test: POST /api/v1/purchase-orders accepts valid Arabic string (>= 2 chars) with 201 Created."""
    client, headers, _ = po_test_context
    payload = {
        "project_id": 1,
        "company_id": 1,
        "supplier_id": 1,
        "incoterm_id": 1,
        "currency_id": 1,
        "exchange_rate": 50.0,
        "items": [
            {
                "item_code": "SOLAR-02",
                "description_ar": "ألواح طاقة شمسية مونوكريستال 550 واط",
                "description_en": "Monocrystalline Solar Panel 550W",
                "quantity": 50.0,
                "unit_price": 80.0,
            }
        ],
    }
    resp = client.post("/api/v1/purchase-orders", json=payload, headers=headers)
    assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
    data = resp.json()
    assert len(data["items"]) == 1
    assert data["items"][0]["description_ar"] == "ألواح طاقة شمسية مونوكريستال 550 واط"


def test_route_create_po_rejects_single_char_latin_with_422(po_test_context):
    """Real route test: POST /api/v1/purchase-orders with description_ar='A' returns 422 Unprocessable Entity."""
    client, headers, _ = po_test_context
    payload = {
        "project_id": 1,
        "company_id": 1,
        "supplier_id": 1,
        "incoterm_id": 1,
        "currency_id": 1,
        "exchange_rate": 50.0,
        "items": [
            {
                "item_code": "INVALID-01",
                "description_ar": "A",
                "quantity": 10.0,
                "unit_price": 100.0,
            }
        ],
    }
    resp = client.post("/api/v1/purchase-orders", json=payload, headers=headers)
    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
    detail = resp.json().get("detail", [])
    # Verify the error is targeted at items -> 0 -> description_ar
    assert any("description_ar" in err.get("loc", []) and err.get("type") == "string_too_short" for err in detail)


def test_route_create_po_rejects_single_char_arabic_with_422(po_test_context):
    """Real route test: POST /api/v1/purchase-orders with description_ar='ب' returns 422 Unprocessable Entity."""
    client, headers, _ = po_test_context
    payload = {
        "project_id": 1,
        "company_id": 1,
        "supplier_id": 1,
        "incoterm_id": 1,
        "currency_id": 1,
        "exchange_rate": 50.0,
        "items": [
            {
                "item_code": "INVALID-02",
                "description_ar": "ب",
                "quantity": 10.0,
                "unit_price": 100.0,
            }
        ],
    }
    resp = client.post("/api/v1/purchase-orders", json=payload, headers=headers)
    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
    detail = resp.json().get("detail", [])
    assert any("description_ar" in err.get("loc", []) and err.get("type") == "string_too_short" for err in detail)


def test_route_create_po_rejects_exceeding_max_length_with_422(po_test_context):
    """Real route test: POST /api/v1/purchase-orders with description_ar length > 250 returns 422 Unprocessable Entity."""
    client, headers, _ = po_test_context
    payload = {
        "project_id": 1,
        "company_id": 1,
        "supplier_id": 1,
        "incoterm_id": 1,
        "currency_id": 1,
        "exchange_rate": 50.0,
        "items": [
            {
                "item_code": "INVALID-03",
                "description_ar": "أ" * 251,
                "quantity": 10.0,
                "unit_price": 100.0,
            }
        ],
    }
    resp = client.post("/api/v1/purchase-orders", json=payload, headers=headers)
    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
    detail = resp.json().get("detail", [])
    assert any("description_ar" in err.get("loc", []) and err.get("type") == "string_too_long" for err in detail)


def test_route_update_po_validates_description_ar(po_test_context):
    """Real route test: PUT /api/v1/purchase-orders/{id} validates description_ar on line item updates."""
    client, headers, _ = po_test_context
    # 1. Create a valid PO first
    create_payload = {
        "project_id": 1,
        "company_id": 1,
        "supplier_id": 1,
        "incoterm_id": 1,
        "currency_id": 1,
        "exchange_rate": 50.0,
        "items": [
            {
                "item_code": "ITEM-UPDATE-01",
                "description_ar": "وصف مبدئي معتمد",
                "quantity": 20.0,
                "unit_price": 50.0,
            }
        ],
    }
    create_resp = client.post("/api/v1/purchase-orders", json=create_payload, headers=headers)
    assert create_resp.status_code == 201
    po_data = create_resp.json()
    po_id = po_data["po_id"]
    item_id = po_data["items"][0]["item_id"]

    # 2. Update with invalid single character 'A' -> must return 422
    bad_update = {
        "items": [
            {
                "item_id": item_id,
                "item_code": "ITEM-UPDATE-01",
                "description_ar": "A",
                "quantity": 20.0,
                "unit_price": 50.0,
            }
        ]
    }
    bad_resp = client.put(f"/api/v1/purchase-orders/{po_id}", json=bad_update, headers=headers)
    assert bad_resp.status_code == 422, f"Expected 422, got {bad_resp.status_code}: {bad_resp.text}"

    # 3. Update with valid Arabic description -> returns 200 OK
    good_update = {
        "items": [
            {
                "item_id": item_id,
                "item_code": "ITEM-UPDATE-01",
                "description_ar": "وصف محدث معتمد نهائياً",
                "quantity": 20.0,
                "unit_price": 50.0,
            }
        ]
    }
    good_resp = client.put(f"/api/v1/purchase-orders/{po_id}", json=good_update, headers=headers)
    assert good_resp.status_code == 200, f"Expected 200, got {good_resp.status_code}: {good_resp.text}"
    assert good_resp.json()["items"][0]["description_ar"] == "وصف محدث معتمد نهائياً"

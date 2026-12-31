"""Batch E4 — Optimistic-locking `version` column & CAS HTTP 409 regression suite.

Covers all 27 Batch E4 tables across 20 model files:
1. cities, countries, transport_locations
2. pending_reference_records, step_configs
3. item_supplier_catalog, master_items
4. package_types, units_of_measure
5. supplier_credit_overrides, suppliers (inline CHECK preserved)
6. roles, users (token_version preserved; auth login/refresh/logout unguarded)
7. system_parameters
8. expense_catalog
9. guide_entries
10. external_service_providers
11. budget_variance_settings
12. tax_rates
13. import_companies
14. logistics_exceptions
15. logistics_operational_rules (version_id preserved)
16. projects
17. saved_simulation_scenarios
18. email_settings
19. smart_tasks (inline CHECK preserved + supplier_refunds bulk update bump)
20. stage_notes
"""
from __future__ import annotations

import shutil
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Generator

import pytest
from fastapi import HTTPException
from sqlalchemy import Integer, create_engine
from sqlalchemy.orm import Session, sessionmaker

import database.models  # noqa: F401
from database.database import Base
from modules.auth.schemas import UserCreate, UserPermissionItem, UserPermissionsUpdatePayload, UserUpdate
from modules.auth.service import AuthService
from modules.common.system_parameters import SystemParameter
from modules.currencies.model import Currency
from modules.expense_catalog.model import ExpenseCatalog
from modules.expense_catalog.schemas import ExpenseCatalogCreate, ExpenseCatalogUpdate
from modules.expense_catalog.service import ExpenseCatalogService
from modules.experience_guide.model import GuideEntry
from modules.experience_guide.schemas import GuideEntryCreate, GuideEntryPromoteRequest, GuideEntryRejectRequest, GuideEntryUpdate
from modules.experience_guide.service import ExperienceGuideService
from modules.external_service_providers.model import ExternalServiceProvider
from modules.external_service_providers.schemas import PartnerCreate, PartnerUpdate
from modules.external_service_providers.service import ExternalServiceProviderService
from modules.financial_approval.budget_variance_service import update_variance_threshold_service
from modules.financial_approval.model import BudgetVarianceSetting
from modules.financial_settlement.model import TaxRate
from modules.import_companies.model import ImportCompany
from modules.import_companies.schemas import ImportCompanyCreate, ImportCompanyUpdate
from modules.import_companies.service import (
    create_import_company,
    delete_import_company,
    restore_import_company,
    update_import_company,
)
from modules.incoterms.model import Incoterm
from modules.lifecycle_board.lifecycle_step_service import update_step_config_service
from modules.lifecycle_board.model import PendingReferenceRecord, StepConfig
from modules.lifecycle_board.schemas import StepConfigUpdateRequest
from modules.logistics_exceptions.model import LogisticsException
from modules.logistics_exceptions.schemas import (
    AcidImpactResolution,
    ExceptionResolveRequest,
    LogisticsExceptionCreate,
    LogisticsExceptionUpdate,
)
from modules.logistics_exceptions.service import LogisticsExceptionsService
from modules.logistics_rules.model import LogisticsOperationalRule
from modules.logistics_rules.schemas import (
    LogisticsRuleCreate,
    LogisticsRuleUpdate,
    LogisticsRuleVerify,
    ValueUnit,
)
from modules.logistics_rules.service import LogisticsRulesService
from modules.master_items.model import ItemSupplierCatalog, MasterItem
from modules.master_items.schemas import MasterItemCreate, MasterItemUpdate
from modules.master_items.service import MasterItemService
from modules.projects.model import Project
from modules.projects.schemas import ProjectCreate, ProjectUpdate
from modules.projects.service import ProjectService
from modules.purchase_orders.model import PackageType, UnitOfMeasure
from modules.simulation.model import SavedSimulationScenario
from modules.smart_email_listener.model import EmailSettings
from modules.smart_email_listener.repository import (
    save_or_update_email_settings,
    update_email_settings_sync_status,
)
from modules.smart_tasks.model import SmartTask
from modules.smart_tasks.schemas import SmartTaskCreate, SmartTaskUpdate
from modules.smart_tasks.service import (
    create_task_service,
    mark_task_not_applicable_service,
    restore_task_service,
    soft_delete_task_service,
    update_task_service,
)
from modules.stage_notes.model import StageNote
from modules.stage_notes.service import create_note_with_attachments_service, delete_note_service
from modules.supplier_refunds.model import SupplierRefund
from modules.supplier_refunds.service import close_surplus_alert_and_task
from modules.suppliers.ledger_service import update_supplier_credit_limit
from modules.suppliers.model import Supplier, SupplierCreditOverride
from modules.suppliers.schemas import SupplierCreate, SupplierUpdate
from modules.suppliers.service import (
    create_supplier_service,
    delete_supplier_service,
    restore_supplier_service,
    update_supplier_service,
)
from modules.system_parameters.schemas import SystemParameterUpdate
from modules.system_parameters.service import SystemParametersService
from modules.transport_locations.model import City, Country, TransportLocation
from modules.transport_locations.schemas import TransportLocationCreate, TransportLocationUpdate
from modules.transport_locations.service import TransportLocationService
from modules.users.model import Role, User

ALL_E4_MODELS = [
    City,
    Country,
    TransportLocation,
    PendingReferenceRecord,
    StepConfig,
    ItemSupplierCatalog,
    MasterItem,
    PackageType,
    UnitOfMeasure,
    SupplierCreditOverride,
    Supplier,
    Role,
    User,
    SystemParameter,
    ExpenseCatalog,
    GuideEntry,
    ExternalServiceProvider,
    BudgetVarianceSetting,
    TaxRate,
    ImportCompany,
    LogisticsException,
    LogisticsOperationalRule,
    Project,
    SavedSimulationScenario,
    EmailSettings,
    SmartTask,
    StageNote,
]


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _assert_409_conflict(exc_info: pytest.ExceptionInfo[HTTPException], expected_table: str) -> None:
    exc = exc_info.value
    assert exc.status_code == 409, f"Expected 409 for {expected_table}, got {exc.status_code}: {exc.detail}"
    assert isinstance(exc.detail, dict)
    assert exc.detail.get("code") == "RECORD_VERSION_CONFLICT"
    assert exc.detail.get("table") == expected_table


# ── 1. Schema / Metadata Verification for all 27 tables ───────────────────────


@pytest.mark.parametrize("model_cls", ALL_E4_MODELS, ids=lambda m: m.__tablename__)
def test_e4_model_has_version_column(model_cls: Any) -> None:
    col = model_cls.__table__.columns.get("version")
    assert col is not None, f"{model_cls.__tablename__} is missing `version` column"
    assert isinstance(col.type, Integer)
    assert col.nullable is False
    assert col.default is not None and col.default.arg == 1
    assert col.server_default is not None
    assert str(col.server_default.arg).strip("'\"") == "1"


def test_e4_special_columns_and_constraints_preserved() -> None:
    assert len(ALL_E4_MODELS) == 27

    # users keeps token_version alongside version
    assert "token_version" in User.__table__.columns
    assert "version" in User.__table__.columns

    # logistics_operational_rules keeps version_id alongside version
    assert "version_id" in LogisticsOperationalRule.__table__.columns
    assert "version" in LogisticsOperationalRule.__table__.columns

    # suppliers keeps inline CHECK constraint on credit_limit_policy
    sup_col = Supplier.__table__.columns["credit_limit_policy"]
    assert any("credit_limit_policy" in str(c.sqltext) for c in Supplier.__table__.constraints if hasattr(c, "sqltext")) or any(
        "credit_limit_policy" in str(c.sqltext) for c in sup_col.constraints
    )

    # smart_tasks keeps CHECK constraint ck_smart_tasks_execution_kind
    assert any("ck_smart_tasks_execution_kind" in (c.name or "") for c in SmartTask.__table__.constraints)


def test_e4_passive_models_default_version_is_one(db_session: Session) -> None:
    city = City(city_code="EGALY", city_name="Alexandria", country_code="EG")
    country = Country(country_code="EG", country_name="Egypt")
    pkg = PackageType(code="CT", name="Carton")
    uom = UnitOfMeasure(code="PCS", name="Pieces")
    tax = TaxRate(tax_code="WHT_TEST", rate_percent=Decimal("1.0"), effective_from=date(2026, 1, 1))
    scen = SavedSimulationScenario(scenario_name="Base Scenario")
    db_session.add_all([city, country, pkg, uom, tax, scen])
    db_session.commit()

    for row in (city, country, pkg, uom, tax, scen):
        db_session.refresh(row)
        assert row.version == 1


# ── 2. CAS 409 / Missing-Version / Success Tests ──────────────────────────────


def test_transport_location_cas(db_session: Session) -> None:
    svc = TransportLocationService(db_session)
    loc = svc.create(
        TransportLocationCreate(
            un_locode="EGALY",
            location_name="Alexandria Port",
            location_type="Sea Port",
            country="Egypt",
            city="Alexandria",
        ),
        actor="tester",
    )
    assert loc.version == 1

    with pytest.raises(HTTPException) as exc:
        svc.update(loc.location_id, TransportLocationUpdate(city="Alex"), actor="tester")
    _assert_409_conflict(exc, "transport_locations")

    with pytest.raises(HTTPException) as exc:
        svc.update(loc.location_id, TransportLocationUpdate(city="Alex", version=99), actor="tester")
    _assert_409_conflict(exc, "transport_locations")

    updated = svc.update(loc.location_id, TransportLocationUpdate(city="Alex", version=1), actor="tester")
    assert updated.version == 2

    with pytest.raises(HTTPException) as exc:
        svc.soft_delete(loc.location_id, expected_version=1, actor="tester")
    _assert_409_conflict(exc, "transport_locations")

    deleted = svc.soft_delete(loc.location_id, expected_version=2, actor="tester")
    assert deleted.version == 3
    assert deleted.is_active is False

    restored = svc.restore(loc.location_id, expected_version=3, actor="tester")
    assert restored.version == 4
    assert restored.is_active is True


def test_step_config_cas(db_session: Session) -> None:
    from modules.auth.seed_rbac import seed_rbac
    seed_rbac(db_session)

    res = update_step_config_service(
        db_session,
        step_code="STEP_01",
        payload=StepConfigUpdateRequest(
            skip_policy="single_approval",
            justification="Initial policy update test",
            version=1,
        ),
        current_user_role="ADMIN",
        current_username="admin",
    )
    assert res.version == 2

    with pytest.raises(HTTPException) as exc:
        update_step_config_service(
            db_session,
            step_code="STEP_01",
            payload=StepConfigUpdateRequest(
                skip_policy="blocked",
                justification="Missing version update",
            ),
            current_user_role="ADMIN",
            current_username="admin",
        )
    _assert_409_conflict(exc, "step_configs")

    with pytest.raises(HTTPException) as exc:
        update_step_config_service(
            db_session,
            step_code="STEP_01",
            payload=StepConfigUpdateRequest(
                skip_policy="blocked",
                justification="Stale version update",
                version=1,
            ),
            current_user_role="ADMIN",
            current_username="admin",
        )
    _assert_409_conflict(exc, "step_configs")


def test_master_item_cas(db_session: Session) -> None:
    item = MasterItemService.create_item(
        db_session,
        MasterItemCreate(item_code="ITM-E4-001", description_ar="صنف اختبار"),
        current_username="tester",
    )
    assert item.version == 1

    with pytest.raises(HTTPException) as exc:
        MasterItemService.update_item(
            db_session, item.item_id, MasterItemUpdate(description_en="Test"), current_username="tester"
        )
    _assert_409_conflict(exc, "master_items")

    with pytest.raises(HTTPException) as exc:
        MasterItemService.update_item(
            db_session, item.item_id, MasterItemUpdate(description_en="Test", version=5), current_username="tester"
        )
    _assert_409_conflict(exc, "master_items")

    updated = MasterItemService.update_item(
        db_session, item.item_id, MasterItemUpdate(description_en="Test", version=1), current_username="tester"
    )
    assert updated.version == 2

    with pytest.raises(HTTPException) as exc:
        MasterItemService.delete_item(db_session, item.item_id, expected_version=None, current_username="tester")
    _assert_409_conflict(exc, "master_items")

    MasterItemService.delete_item(db_session, item.item_id, expected_version=2, current_username="tester")


def test_supplier_and_credit_limit_cas(db_session: Session) -> None:
    db_session.add(Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True))
    db_session.commit()

    sup = create_supplier_service(
        db_session,
        SupplierCreate(
            company_name="Acme Export",
            foreign_exporter_id="EXP-E4-001",
            foreign_exporter_country="Italy",
            foreign_exporter_country_code="IT",
            address="Rome",
            wht_subject=False,
        ),
        actor="tester",
    )
    assert sup.version == 1

    with pytest.raises(HTTPException) as exc:
        update_supplier_service(db_session, sup.supplier_id, SupplierUpdate(city="Milan"), actor="tester")
    _assert_409_conflict(exc, "suppliers")

    updated = update_supplier_service(
        db_session, sup.supplier_id, SupplierUpdate(city="Milan", version=1), actor="tester"
    )
    assert updated.version == 2

    with pytest.raises(HTTPException) as exc:
        update_supplier_credit_limit(
            db_session, sup.supplier_id, 5000.0, "USD", "BLOCK", "admin", expected_version=1
        )
    _assert_409_conflict(exc, "suppliers")

    updated = update_supplier_credit_limit(
        db_session, sup.supplier_id, 5000.0, "USD", "BLOCK", "admin", expected_version=2
    )
    assert updated.version == 3

    deleted = delete_supplier_service(db_session, sup.supplier_id, expected_version=3, actor="admin")
    assert deleted.version == 4
    restored = restore_supplier_service(db_session, sup.supplier_id, expected_version=4, actor="admin")
    assert restored.version == 5


def test_users_cas_and_auth_flows_without_version(db_session: Session) -> None:
    from modules.auth.seed_rbac import seed_rbac
    from modules.auth.security import hash_password
    seed_rbac(db_session)

    admin_role = db_session.query(Role).filter(Role.role_code == "ADMIN").first()
    admin = User(
        username="e4_admin",
        email="e4_admin@example.com",
        full_name="E4 Admin",
        role="ADMIN",
        role_id=admin_role.role_id if admin_role else None,
        hashed_password=hash_password("AdminPass#2026!"),
        is_active=True,
    )
    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)
    assert admin.version == 1
    assert hasattr(admin, "token_version")

    svc = AuthService(db_session)
    op = svc.register_user(
        UserCreate(
            username="e4_op",
            email="e4_op@example.com",
            full_name="E4 Operator",
            role="OPERATOR",
            password="StrongPassword#2026!",
        ),
        actor=admin,
    )
    assert op.version == 1

    # Auth login / refresh / logout must work smoothly without client version
    authed = svc.authenticate_user("e4_op", "StrongPassword#2026!")
    assert authed is not None
    access, refresh, _ = svc.claim_active_session_and_issue_tokens(authed, client_ip="127.0.0.1", device_name="UnitTest")
    assert access and refresh
    new_access, new_refresh, _, rotated_user = svc.rotate_refresh_token(refresh, client_ip="127.0.0.1")
    assert new_access and new_refresh and rotated_user.user_id == op.user_id
    svc.logout_session(authorization=f"Bearer {new_access}", raw_refresh_token=new_refresh)

    # Admin user update strictly requires CAS version
    db_session.refresh(op)
    with pytest.raises(HTTPException) as exc:
        svc.update_user(op.user_id, UserUpdate(full_name="Renamed"), actor=admin)
    _assert_409_conflict(exc, "users")

    op = svc.update_user(op.user_id, UserUpdate(full_name="Renamed", version=op.version), actor=admin)
    assert op.version == 2

    with pytest.raises(HTTPException) as exc:
        svc.toggle_user_status(op.user_id, actor=admin, expected_version=1)
    _assert_409_conflict(exc, "users")

    op = svc.toggle_user_status(op.user_id, actor=admin, expected_version=2)
    assert op.version == 3
    assert op.token_version >= 1

    with pytest.raises(HTTPException) as exc:
        svc.update_user_permissions(
            op.user_id,
            UserPermissionsUpdatePayload(permissions=[UserPermissionItem(permission_code="reports.view", is_granted=True)]),
            actor=admin,
        )
    _assert_409_conflict(exc, "users")

    svc.update_user_permissions(
        op.user_id,
        UserPermissionsUpdatePayload(
            permissions=[UserPermissionItem(permission_code="reports.view", is_granted=True)],
            version=3,
        ),
        actor=admin,
    )
    db_session.refresh(op)
    assert op.version == 4


def test_system_parameters_and_budget_variance_settings_cas(db_session: Session) -> None:
    param = SystemParameter(param_key="ETA_ALERT_THRESHOLD_DAYS", param_value="1", description="Test")
    db_session.add(param)
    db_session.commit()

    sp_svc = SystemParametersService(db_session)
    with pytest.raises(HTTPException) as exc:
        sp_svc.update_parameter("ETA_ALERT_THRESHOLD_DAYS", SystemParameterUpdate(param_value="2", justification="Change threshold"), "admin")
    _assert_409_conflict(exc, "system_parameters")

    updated = sp_svc.update_parameter(
        "ETA_ALERT_THRESHOLD_DAYS",
        SystemParameterUpdate(param_value="2", justification="Change threshold", version=1),
        "admin",
    )
    assert updated.version == 2

    # First create of budget_variance_settings starts at 1
    bvs = update_variance_threshold_service(db_session, 7.5, updated_by="admin")
    assert bvs.version == 1

    with pytest.raises(HTTPException) as exc:
        update_variance_threshold_service(db_session, 9.0, updated_by="admin", expected_version=None)
    _assert_409_conflict(exc, "budget_variance_settings")

    bvs2 = update_variance_threshold_service(db_session, 9.0, updated_by="admin", expected_version=1)
    assert bvs2.version == 2


def test_expense_catalog_cas(db_session: Session) -> None:
    item = ExpenseCatalogService.create_item(
        db_session,
        ExpenseCatalogCreate(
            code="TST-E4-01",
            canonical_name_ar="مصروف اختبار",
            canonical_name_en="Test Expense",
            category="Clearance Fees",
        ),
        actor="tester",
    )
    assert item.version == 1

    with pytest.raises(HTTPException) as exc:
        ExpenseCatalogService.update_item(
            db_session, "TST-E4-01", ExpenseCatalogUpdate(canonical_name_en="New"), actor="tester"
        )
    _assert_409_conflict(exc, "expense_catalog")

    updated = ExpenseCatalogService.update_item(
        db_session, "TST-E4-01", ExpenseCatalogUpdate(canonical_name_en="New", version=1), actor="tester"
    )
    assert updated.version == 2

    updated = ExpenseCatalogService.add_pattern(
        db_session, "TST-E4-01", "extra pattern", expected_version=2, actor="tester"
    )
    assert updated.version == 3

    deactivated = ExpenseCatalogService.deactivate_item(
        db_session, "TST-E4-01", expected_version=3, actor="tester"
    )
    assert deactivated.version == 4


def test_guide_entry_cas(db_session: Session) -> None:
    svc = ExperienceGuideService(db_session)
    entry = svc.create_entry(
        GuideEntryCreate(title="Guide E4", content="Detailed test guidance")
    )
    assert entry.version == 1

    with pytest.raises(HTTPException) as exc:
        svc.update_entry(entry.entry_id, GuideEntryUpdate(title="Changed"))
    _assert_409_conflict(exc, "guide_entries")

    entry = svc.update_entry(entry.entry_id, GuideEntryUpdate(title="Changed", version=1))
    assert entry.version == 2

    entry = svc.upvote_entry(entry.entry_id, expected_version=2)
    assert entry.version == 3

    entry = svc.promote_inferred_entry(entry.entry_id, GuideEntryPromoteRequest(version=3))
    assert entry.version == 4

    entry = svc.reject_inferred_entry(
        entry.entry_id, GuideEntryRejectRequest(rejection_reason="Superseded", version=4)
    )
    assert entry.version == 5


def test_partner_import_company_project_cas(db_session: Session) -> None:
    esp_svc = ExternalServiceProviderService(db_session)
    partner = esp_svc.create_partner(
        PartnerCreate(partner_name="Cairo Logistics", partner_type="Customs Broker", wht_subject=True),
        actor="tester",
    )
    assert partner.version == 1

    with pytest.raises(HTTPException) as exc:
        esp_svc.update_partner(partner.provider_id, PartnerUpdate(notes="Note"), actor="tester")
    _assert_409_conflict(exc, "external_service_providers")

    partner = esp_svc.update_partner(partner.provider_id, PartnerUpdate(notes="Note", version=1), actor="tester")
    assert partner.version == 2
    esp_svc.soft_delete_partner(partner.provider_id, expected_version=2, actor="tester")
    esp_svc.restore_partner(partner.provider_id, expected_version=3, actor="tester")

    comp = create_import_company(
        db_session,
        ImportCompanyCreate(
            importer_name="Sorour Import Co",
            entity_type="LOCAL_IMPORTER",
            importer_id="IMP-E4-001",
            importer_id_expiry=date(2028, 1, 1),
            vat_id="VAT-E4-001",
            vat_id_expiry=date(2028, 1, 1),
            registration_number="REG-E4-001",
            registration_expiry=date(2028, 1, 1),
        ),
        actor="tester",
    )
    assert comp.version == 1
    with pytest.raises(HTTPException) as exc:
        update_import_company(db_session, comp.company_id, ImportCompanyUpdate(notes="X"), actor="tester")
    _assert_409_conflict(exc, "import_companies")
    comp = update_import_company(db_session, comp.company_id, ImportCompanyUpdate(notes="X", version=1), actor="tester")
    assert comp.version == 2
    comp = delete_import_company(db_session, comp.company_id, expected_version=2, actor="tester")
    assert comp.version == 3
    comp = restore_import_company(db_session, comp.company_id, expected_version=3, actor="tester")
    assert comp.version == 4

    sup = create_supplier_service(
        db_session,
        SupplierCreate(
            company_name="Supplier For Project",
            foreign_exporter_id="EXP-E4-PRJ",
            foreign_exporter_country="Germany",
            foreign_exporter_country_code="DE",
            address="Berlin",
            wht_subject=False,
        ),
        actor="tester",
    )
    inco = Incoterm(incoterm_code="FOB", incoterm_name="Free On Board", is_active=True)
    db_session.add(inco)
    db_session.commit()

    prj_svc = ProjectService(db_session)
    prj = prj_svc.create(
        ProjectCreate(
            project_name="E4 Project",
            project_owner="Owner",
            company_id=comp.company_id,
            supplier_id=sup.supplier_id,
            incoterm_id=inco.incoterm_id,
        ),
        actor="tester",
    )
    assert prj.version == 1
    with pytest.raises(HTTPException) as exc:
        prj_svc.update(prj.project_id, ProjectUpdate(notes="Upd"), actor="tester")
    _assert_409_conflict(exc, "projects")
    prj = prj_svc.update(prj.project_id, ProjectUpdate(notes="Upd", version=1), actor="tester")
    assert prj.version == 2
    prj = prj_svc.soft_delete(prj.project_id, expected_version=2, actor="tester")
    assert prj.version == 3
    prj = prj_svc.restore(prj.project_id, expected_version=3, actor="tester")
    assert prj.version == 4


def test_exceptions_rules_email_tasks_notes_cas_and_bulk_bump(db_session: Session) -> None:
    # LogisticsException
    exc_svc = LogisticsExceptionsService(db_session)
    le = exc_svc.log_exception(
        LogisticsExceptionCreate(
            exception_type="PORT_CONGESTION",
            title_ar="تكدس بالميناء",
            title_en="Port Congestion",
        )
    )
    assert le.version == 1
    with pytest.raises(HTTPException) as exc:
        exc_svc.update_exception(le.id, LogisticsExceptionUpdate(delay_impact_days=3))
    _assert_409_conflict(exc, "logistics_exceptions")
    le = exc_svc.update_exception(le.id, LogisticsExceptionUpdate(delay_impact_days=3, version=1))
    assert le.version == 2
    le = exc_svc.resolve_acid_impact(
        le.id,
        AcidImpactResolution(acid_adjusted_expiry=date(2027, 6, 1), acid_impact_status="RESOLVED", version=2),
    )
    assert le.version == 3
    le = exc_svc.resolve_exception(
        le.id, ExceptionResolveRequest(resolution_strategy="Handled smoothly", version=3)
    )
    assert le.version == 4
    exc_svc.delete_exception(le.id, expected_version=4)

    # LogisticsOperationalRule keeps version_id separate from version
    rule_svc = LogisticsRulesService(db_session)
    r1 = rule_svc.create_rule(
        LogisticsRuleCreate(
            rule_key="E4_TEST_RULE",
            rule_name_ar="قاعدة",
            rule_name_en="Rule",
            value_unit=ValueUnit.DAYS,
        ),
        current_user_id=1,
    )
    assert r1.version_id == 1
    assert r1.version == 1
    with pytest.raises(HTTPException) as exc:
        rule_svc.verify_rule(r1.id, LogisticsRuleVerify(verified_value="5"), current_user_id=2)
    _assert_409_conflict(exc, "logistics_operational_rules")
    r1_v = rule_svc.verify_rule(r1.id, LogisticsRuleVerify(verified_value="5", version=1), current_user_id=2)
    assert r1_v.version == 2
    assert r1_v.version_id == 1
    r2 = rule_svc.update_rule(r1_v.id, LogisticsRuleUpdate(conservative_default="7", version=2), current_user_id=2)
    assert r2.version_id == 2
    assert r2.version == 1

    # EmailSettings CAS + internal sync status bump
    es = save_or_update_email_settings(
        db_session,
        {"email_address": "ops@example.com", "username": "ops", "password": "secret"},
    )
    assert es.version == 1
    with pytest.raises(HTTPException) as exc:
        save_or_update_email_settings(db_session, {"email_address": "ops2@example.com"})
    _assert_409_conflict(exc, "email_settings")
    es = save_or_update_email_settings(db_session, {"email_address": "ops2@example.com", "version": 1})
    assert es.version == 2
    es = update_email_settings_sync_status(db_session, "SUCCESS", "OK")
    assert es is not None and es.version == 3

    # SmartTask CAS + SupplierRefund bulk update version bump
    t = create_task_service(db_session, SmartTaskCreate(title="E4 Manual Task"), user_name="tester")
    assert t.version == 1
    with pytest.raises(HTTPException) as exc:
        update_task_service(db_session, t.task_id, SmartTaskUpdate(priority="High"), user_name="tester")
    _assert_409_conflict(exc, "smart_tasks")
    t = update_task_service(db_session, t.task_id, SmartTaskUpdate(priority="High", version=1), user_name="tester")
    assert t.version == 2
    t = mark_task_not_applicable_service(
        db_session, t.task_id, "Not needed anymore", expected_version=2, user_name="tester"
    )
    assert t.version == 3
    assert soft_delete_task_service(db_session, t.task_id, expected_version=3) is True
    t = restore_task_service(db_session, t.task_id, expected_version=4)
    assert t is not None and t.version == 5

    # SupplierRefund bulk update bumps SmartTask.version atomically
    from types import SimpleNamespace
    fake_refund = SimpleNamespace(alert_notification_id=None, smart_task_id=t.task_id)
    close_surplus_alert_and_task(db_session, fake_refund, actor="tester")
    db_session.commit()
    db_session.refresh(t)
    assert t.status == "Completed"
    assert t.version == 6

    # StageNote CAS on delete
    note = create_note_with_attachments_service(
        db_session,
        screen_code="import_files",
        note_text="Test note",
        created_by="tester",
    )
    assert note.version == 1
    with pytest.raises(HTTPException) as exc:
        delete_note_service(db_session, note.id, user_name="tester", is_admin=False, expected_version=None)
    _assert_409_conflict(exc, "stage_notes")
    assert delete_note_service(db_session, note.id, user_name="tester", is_admin=False, expected_version=1) is True

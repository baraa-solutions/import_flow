"""
Canonical Table Sync Policy Registry (Single Source of Truth).

Classifies every SQLAlchemy model table in ``Base.metadata.tables`` plus explicit
infrastructure tables (``alembic_version``). Consumed by:
  - ``modules/production_sync/service.py`` (fail-closed dev <-> prod sync)
  - ``reset_clean_production_db.py`` (clean production DB build & verification)

CI drift guard: ``tests/unit/test_table_sync_policy_drift.py`` asserts:
  - 0 unclassified tables in ``Base.metadata.tables``
  - 0 dead/stale table names in ``TABLE_SYNC_POLICIES``
  - security invariants (auth/secret/infra tables are never ``REFERENCE_UPSERT``)
"""
from enum import Enum
import importlib
from pathlib import Path
from typing import Dict, FrozenSet, Optional

from sqlalchemy import MetaData


class SyncPolicy(str, Enum):
    """Synchronization and clean-production-reset policy for a database table."""

    OPERATIONAL = "OPERATIONAL"
    """User/business/auth/audit data: INSERT OR IGNORE on dev->prod, wiped on clean prod reset."""

    REFERENCE_UPSERT = "REFERENCE_UPSERT"
    """Pure code-owned reference/seed/RBAC catalog: controlled upsert on sync, kept on clean prod reset."""

    SEED_ONCE = "SEED_ONCE"
    """Admin-editable or hybrid config/master tables where prod edits must win:
    INSERT OR IGNORE on dev->prod, kept on clean prod reset."""

    EXCLUDE = "EXCLUDE"
    """NEVER synced in EITHER direction (dev->prod or prod->dev), regardless of flags."""


# Infrastructure tables that exist in SQLite/Alembic outside Base.metadata.tables.
INFRA_TABLES: FrozenSet[str] = frozenset({"alembic_version"})

# Tables that must NEVER be overwritten by REFERENCE_UPSERT under any circumstance.
NEVER_REFERENCE_UPSERT: FrozenSet[str] = frozenset(
    {
        "users",
        "user_permissions",
        "refresh_tokens",
        "revoked_tokens",
        "email_settings",
        "alembic_version",
    }
)


TABLE_SYNC_POLICIES: Dict[str, SyncPolicy] = {
    # ------------------------------------------------------------------ EXCLUDE
    # NEVER synced in either direction (secrets, tokens, schema version, local sync history).
    "alembic_version": SyncPolicy.EXCLUDE,
    "email_settings": SyncPolicy.EXCLUDE,
    "production_sync_logs": SyncPolicy.EXCLUDE,
    "record_locks": SyncPolicy.EXCLUDE,
    "refresh_tokens": SyncPolicy.EXCLUDE,
    "revoked_tokens": SyncPolicy.EXCLUDE,
    # --------------------------------------------------------- REFERENCE_UPSERT
    # Pure code-owned reference / seed / RBAC catalog tables.
    "cities": SyncPolicy.REFERENCE_UPSERT,
    "clearance_expense_types": SyncPolicy.REFERENCE_UPSERT,
    "container_specs": SyncPolicy.REFERENCE_UPSERT,
    "cost_items": SyncPolicy.REFERENCE_UPSERT,
    "countries": SyncPolicy.REFERENCE_UPSERT,
    "currencies": SyncPolicy.REFERENCE_UPSERT,
    "customs_tariffs": SyncPolicy.REFERENCE_UPSERT,
    "expense_catalog": SyncPolicy.REFERENCE_UPSERT,
    "fee_codes": SyncPolicy.REFERENCE_UPSERT,
    "hs_code_regulatory_requirements": SyncPolicy.REFERENCE_UPSERT,
    "incoterm_responsibilities": SyncPolicy.REFERENCE_UPSERT,
    "incoterms": SyncPolicy.REFERENCE_UPSERT,
    "package_types": SyncPolicy.REFERENCE_UPSERT,
    "permissions": SyncPolicy.REFERENCE_UPSERT,
    "preferential_agreements": SyncPolicy.REFERENCE_UPSERT,
    "recalculation_dependency_map": SyncPolicy.REFERENCE_UPSERT,
    "role_permissions": SyncPolicy.REFERENCE_UPSERT,
    "roles": SyncPolicy.REFERENCE_UPSERT,
    "transport_locations": SyncPolicy.REFERENCE_UPSERT,
    "units_of_measure": SyncPolicy.REFERENCE_UPSERT,
    # ---------------------------------------------------------------- SEED_ONCE
    # Admin-editable or hybrid tables: prod edits win on dev->prod (INSERT OR IGNORE),
    # preserved on clean prod reset (note: external_service_providers is filtered to
    # Shipping Lines during clean prod reset).
    "audit_change_reasons": SyncPolicy.SEED_ONCE,
    "budget_variance_settings": SyncPolicy.SEED_ONCE,
    "cairo_bank_holidays": SyncPolicy.SEED_ONCE,
    "carrier_demurrage_rates": SyncPolicy.SEED_ONCE,
    "carriers": SyncPolicy.SEED_ONCE,
    "demurrage_policies": SyncPolicy.SEED_ONCE,
    "demurrage_rules": SyncPolicy.SEED_ONCE,
    "document_validity_rules": SyncPolicy.SEED_ONCE,
    "exchange_rates": SyncPolicy.SEED_ONCE,
    "external_service_providers": SyncPolicy.SEED_ONCE,
    "form4_exemption_rules": SyncPolicy.SEED_ONCE,
    "gafta_member_countries": SyncPolicy.SEED_ONCE,
    "guide_entries": SyncPolicy.SEED_ONCE,
    "guide_entry_scopes": SyncPolicy.SEED_ONCE,
    "logistics_operational_rules": SyncPolicy.SEED_ONCE,
    "port_demurrage_tariff": SyncPolicy.SEED_ONCE,
    "port_terminal_rates": SyncPolicy.SEED_ONCE,
    "step_configs": SyncPolicy.SEED_ONCE,
    "system_parameters": SyncPolicy.SEED_ONCE,
    "tax_rates": SyncPolicy.SEED_ONCE,
    "terminal_storage_rates": SyncPolicy.SEED_ONCE,
    "terminals": SyncPolicy.SEED_ONCE,
    "trade_remedy_measures": SyncPolicy.SEED_ONCE,
    # -------------------------------------------------------------- OPERATIONAL
    # User, business, transactional, auth-identity, and audit tables.
    # Never overwritten on dev->prod (INSERT OR IGNORE); wiped on clean prod reset
    # (users is re-seeded to the single default admin by reset_clean_production_db.py).
    "acid_registration_sessions": SyncPolicy.OPERATIONAL,
    "action_block_overrides": SyncPolicy.OPERATIONAL,
    "air_operation_records": SyncPolicy.OPERATIONAL,
    "air_operation_review_sessions": SyncPolicy.OPERATIONAL,
    "air_shipment_records": SyncPolicy.OPERATIONAL,
    "audit_logs": SyncPolicy.OPERATIONAL,
    "autonomous_pattern_audit_logs": SyncPolicy.OPERATIONAL,
    "bank_form4_records": SyncPolicy.OPERATIONAL,
    "banking_document_sessions": SyncPolicy.OPERATIONAL,
    "broker_custody_advances": SyncPolicy.OPERATIONAL,
    "broker_expense_items": SyncPolicy.OPERATIONAL,
    "broker_price_list_items": SyncPolicy.OPERATIONAL,
    "broker_price_lists": SyncPolicy.OPERATIONAL,
    "broker_settlement_receipts": SyncPolicy.OPERATIONAL,
    "budget_variance_logs": SyncPolicy.OPERATIONAL,
    "cargo_claims_and_reservations": SyncPolicy.OPERATIONAL,
    "cargo_insurance_certificates": SyncPolicy.OPERATIONAL,
    "cargo_shipping_records": SyncPolicy.OPERATIONAL,
    "cargox_customs_invoice_tracks": SyncPolicy.OPERATIONAL,
    "cargox_envelope_documents": SyncPolicy.OPERATIONAL,
    "cargox_envelopes": SyncPolicy.OPERATIONAL,
    "cargox_standard_invoice_sessions": SyncPolicy.OPERATIONAL,
    "cbm_calculation_items": SyncPolicy.OPERATIONAL,
    "cbm_calculations": SyncPolicy.OPERATIONAL,
    "certificate_of_origin_review_sessions": SyncPolicy.OPERATIONAL,
    "certificate_records": SyncPolicy.OPERATIONAL,
    "coo_certificate_items": SyncPolicy.OPERATIONAL,
    "clearance_advance_payments": SyncPolicy.OPERATIONAL,
    "clearance_advance_settlements": SyncPolicy.OPERATIONAL,
    "clearance_expense_invoices": SyncPolicy.OPERATIONAL,
    "clearance_followup_logs": SyncPolicy.OPERATIONAL,
    "clearance_price_list_items": SyncPolicy.OPERATIONAL,
    "company_certifications": SyncPolicy.OPERATIONAL,
    "company_goeic_registrations": SyncPolicy.OPERATIONAL,
    "company_registration_steps": SyncPolicy.OPERATIONAL,
    "concurrency_conflict_logs": SyncPolicy.OPERATIONAL,
    "container_demurrage_charges": SyncPolicy.OPERATIONAL,
    "container_deposit_ledgers": SyncPolicy.OPERATIONAL,
    "container_lifecycle_units": SyncPolicy.OPERATIONAL,
    "container_loader_sessions": SyncPolicy.OPERATIONAL,
    "custody_release_dossiers": SyncPolicy.OPERATIONAL,
    "customs_abandonment_radars": SyncPolicy.OPERATIONAL,
    "customs_broker_advances": SyncPolicy.OPERATIONAL,
    "customs_broker_quote_items": SyncPolicy.OPERATIONAL,
    "customs_checklist_items": SyncPolicy.OPERATIONAL,
    "customs_clearance_quotations": SyncPolicy.OPERATIONAL,
    "customs_clearance_records": SyncPolicy.OPERATIONAL,
    "customs_clearance_rfqs": SyncPolicy.OPERATIONAL,
    "customs_consultation_sessions": SyncPolicy.OPERATIONAL,
    "customs_declaration_adjustments": SyncPolicy.OPERATIONAL,
    "customs_declaration_drafts": SyncPolicy.OPERATIONAL,
    "customs_document_approvals": SyncPolicy.OPERATIONAL,
    "customs_special_regimes": SyncPolicy.OPERATIONAL,
    "delivery_note_lines": SyncPolicy.OPERATIONAL,
    "delivery_notes": SyncPolicy.OPERATIONAL,
    "demurrage_trackings": SyncPolicy.OPERATIONAL,
    "discrepancy_rectification_tickets": SyncPolicy.OPERATIONAL,
    "docs_customs_approval_sessions": SyncPolicy.OPERATIONAL,
    "document_readiness_clearances": SyncPolicy.OPERATIONAL,
    "document_readiness_waivers": SyncPolicy.OPERATIONAL,
    "draft_awb_review_sessions": SyncPolicy.OPERATIONAL,
    "draft_bl_review_sessions": SyncPolicy.OPERATIONAL,
    "egs_code_mappings": SyncPolicy.OPERATIONAL,
    "external_api_quota_logs": SyncPolicy.OPERATIONAL,
    "file_closure_records": SyncPolicy.OPERATIONAL,
    "financial_settlement_records": SyncPolicy.OPERATIONAL,
    "formal_letters_history": SyncPolicy.OPERATIONAL,
    "form4_pre_send_attestations": SyncPolicy.OPERATIONAL,
    "form4_sla_pauses": SyncPolicy.OPERATIONAL,
    "freight_index_snapshots": SyncPolicy.OPERATIONAL,
    "freight_quotation_items": SyncPolicy.OPERATIONAL,
    "freight_rfq_requests": SyncPolicy.OPERATIONAL,
    "fx_hedging_and_variance": SyncPolicy.OPERATIONAL,
    "handling_unit_contents": SyncPolicy.OPERATIONAL,
    "handling_units": SyncPolicy.OPERATIONAL,
    "import_budget_approvals": SyncPolicy.OPERATIONAL,
    "import_companies": SyncPolicy.OPERATIONAL,
    "import_file_checklist_items": SyncPolicy.OPERATIONAL,
    "import_file_form4_exemptions": SyncPolicy.OPERATIONAL,
    "import_files": SyncPolicy.OPERATIONAL,
    "import_finance_instruments": SyncPolicy.OPERATIONAL,
    "import_requirement_assessments": SyncPolicy.OPERATIONAL,
    "import_supplier_document_versions": SyncPolicy.OPERATIONAL,
    "import_supplier_documents": SyncPolicy.OPERATIONAL,
    "inbound_email_logs": SyncPolicy.OPERATIONAL,
    "inland_transport_bookings": SyncPolicy.OPERATIONAL,
    "inspection_appeals": SyncPolicy.OPERATIONAL,
    "inspection_certificate_review_sessions": SyncPolicy.OPERATIONAL,
    "inspection_requests": SyncPolicy.OPERATIONAL,
    "insurance_policies": SyncPolicy.OPERATIONAL,
    "invoice_bl_match_sessions": SyncPolicy.OPERATIONAL,
    "invoice_knockoffs": SyncPolicy.OPERATIONAL,
    "item_price_history": SyncPolicy.OPERATIONAL,
    "item_supplier_catalog": SyncPolicy.OPERATIONAL,
    "item_uom_conversions": SyncPolicy.OPERATIONAL,
    "lc_bank_charges": SyncPolicy.OPERATIONAL,
    "logistics_exceptions": SyncPolicy.OPERATIONAL,
    "logistics_invoice_containers": SyncPolicy.OPERATIONAL,
    "logistics_invoice_lines": SyncPolicy.OPERATIONAL,
    "logistics_payment_vouchers": SyncPolicy.OPERATIONAL,
    "logistics_service_invoices": SyncPolicy.OPERATIONAL,
    "master_items": SyncPolicy.OPERATIONAL,
    "morning_digest_runs": SyncPolicy.OPERATIONAL,
    "multimodal_freight_details": SyncPolicy.OPERATIONAL,
    "ocr_corrections_log": SyncPolicy.OPERATIONAL,
    "original_documents_collection_sessions": SyncPolicy.OPERATIONAL,
    "packing_list_item_variants": SyncPolicy.OPERATIONAL,
    "packing_list_items": SyncPolicy.OPERATIONAL,
    "packing_lists": SyncPolicy.OPERATIONAL,
    "packing_lot_records": SyncPolicy.OPERATIONAL,
    "payment_request_sessions": SyncPolicy.OPERATIONAL,
    "payment_third_party_authorizations": SyncPolicy.OPERATIONAL,
    "pending_reference_records": SyncPolicy.OPERATIONAL,
    "po_line_invoice_allocations": SyncPolicy.OPERATIONAL,
    "po_line_items": SyncPolicy.OPERATIONAL,
    "po_packing_reconciliation_sessions": SyncPolicy.OPERATIONAL,
    "po_payment_installments": SyncPolicy.OPERATIONAL,
    "po_shipment_allocations": SyncPolicy.OPERATIONAL,
    "port_storage_accruals": SyncPolicy.OPERATIONAL,
    "preferential_origin_verifications": SyncPolicy.OPERATIONAL,
    "projects": SyncPolicy.OPERATIONAL,
    "purchase_orders": SyncPolicy.OPERATIONAL,
    "recalculation_logs": SyncPolicy.OPERATIONAL,
    "reexport_dossiers": SyncPolicy.OPERATIONAL,
    "refundable_deposits_ledger": SyncPolicy.OPERATIONAL,
    "route_operational_notes": SyncPolicy.OPERATIONAL,
    "saved_simulation_scenarios": SyncPolicy.OPERATIONAL,
    "shipment_bookings": SyncPolicy.OPERATIONAL,
    "shipment_containers": SyncPolicy.OPERATIONAL,
    "shipment_document_items": SyncPolicy.OPERATIONAL,
    "shipment_document_versions": SyncPolicy.OPERATIONAL,
    "shipment_eta_tracking_logs": SyncPolicy.OPERATIONAL,
    "shipment_stage_activity": SyncPolicy.OPERATIONAL,
    "shipment_timeline_snapshots": SyncPolicy.OPERATIONAL,
    "shipment_update_logs": SyncPolicy.OPERATIONAL,
    "shipment_vessel_trackings": SyncPolicy.OPERATIONAL,
    "shipping_evaluation_sessions": SyncPolicy.OPERATIONAL,
    "shipping_scenario_items": SyncPolicy.OPERATIONAL,
    "smart_tasks": SyncPolicy.OPERATIONAL,
    "split_shipment_allocations": SyncPolicy.OPERATIONAL,
    "stage_note_attachments": SyncPolicy.OPERATIONAL,
    "stage_notes": SyncPolicy.OPERATIONAL,
    "step_config_audit_logs": SyncPolicy.OPERATIONAL,
    "supplier_code_aliases": SyncPolicy.OPERATIONAL,
    "supplier_credit_overrides": SyncPolicy.OPERATIONAL,
    "supplier_invoice_charges": SyncPolicy.OPERATIONAL,
    "supplier_invoice_lines": SyncPolicy.OPERATIONAL,
    "supplier_invoice_swift_exceptions": SyncPolicy.OPERATIONAL,
    "supplier_invoices": SyncPolicy.OPERATIONAL,
    "supplier_ledger_entries": SyncPolicy.OPERATIONAL,
    "supplier_material_codes": SyncPolicy.OPERATIONAL,
    "supplier_refunds": SyncPolicy.OPERATIONAL,
    "suppliers": SyncPolicy.OPERATIONAL,
    "swift_extraction_batches": SyncPolicy.OPERATIONAL,
    "swift_extraction_fields": SyncPolicy.OPERATIONAL,
    "system_notifications": SyncPolicy.OPERATIONAL,
    "upload_sessions": SyncPolicy.OPERATIONAL,
    "user_permissions": SyncPolicy.OPERATIONAL,
    "users": SyncPolicy.OPERATIONAL,
    "vendor_quality_and_psi": SyncPolicy.OPERATIONAL,
    "vessel_position_logs": SyncPolicy.OPERATIONAL,
    "vessels": SyncPolicy.OPERATIONAL,
    "warehouse_receiving_records": SyncPolicy.OPERATIONAL,
}


def get_sync_policy(table_name: str) -> Optional[SyncPolicy]:
    """Return the SyncPolicy for ``table_name``, or ``None`` if unclassified."""
    return TABLE_SYNC_POLICIES.get(table_name)


def require_sync_policy(table_name: str) -> SyncPolicy:
    """Fail-closed lookup: raise RuntimeError if ``table_name`` has no SyncPolicy."""
    policy = TABLE_SYNC_POLICIES.get(table_name)
    if policy is None:
        raise RuntimeError(
            f"Unclassified table '{table_name}' has no SyncPolicy in "
            "modules/production_sync/sync_policy.py; refusing to synchronize."
        )
    return policy


def get_operational_tables() -> FrozenSet[str]:
    """Return all tables classified as OPERATIONAL."""
    return frozenset(t for t, p in TABLE_SYNC_POLICIES.items() if p is SyncPolicy.OPERATIONAL)


def get_reference_upsert_tables() -> FrozenSet[str]:
    """Return all tables classified as REFERENCE_UPSERT."""
    return frozenset(t for t, p in TABLE_SYNC_POLICIES.items() if p is SyncPolicy.REFERENCE_UPSERT)


def get_seed_once_tables() -> FrozenSet[str]:
    """Return all tables classified as SEED_ONCE."""
    return frozenset(t for t, p in TABLE_SYNC_POLICIES.items() if p is SyncPolicy.SEED_ONCE)


def get_preserved_master_tables() -> FrozenSet[str]:
    """Return all master/reference tables preserved on clean prod reset (REFERENCE_UPSERT | SEED_ONCE)."""
    return frozenset(
        t
        for t, p in TABLE_SYNC_POLICIES.items()
        if p in (SyncPolicy.REFERENCE_UPSERT, SyncPolicy.SEED_ONCE)
    )


def get_excluded_tables() -> FrozenSet[str]:
    """Return all tables classified as EXCLUDE (never synced in either direction)."""
    return frozenset(t for t, p in TABLE_SYNC_POLICIES.items() if p is SyncPolicy.EXCLUDE)


def load_all_models(root_dir: Optional[Path] = None) -> None:
    """Import every SQLAlchemy model so ``Base.metadata.tables`` is complete."""
    base_dir = Path(root_dir) if root_dir is not None else Path(__file__).resolve().parents[2]
    importlib.import_module("database.models")
    modules_dir = base_dir / "modules"
    for item in sorted(modules_dir.iterdir()):
        if item.is_dir() and (item / "model.py").exists():
            importlib.import_module(f"modules.{item.name}.model")


def assert_policies_match_metadata(metadata: MetaData) -> None:
    """Assert TABLE_SYNC_POLICIES matches ``metadata.tables | INFRA_TABLES`` with zero drift."""
    metadata_tables = set(metadata.tables.keys())
    expected_tables = metadata_tables | set(INFRA_TABLES)
    registered_tables = set(TABLE_SYNC_POLICIES.keys())

    invalid_policies = {
        name: policy
        for name, policy in TABLE_SYNC_POLICIES.items()
        if not isinstance(policy, SyncPolicy)
    }
    if invalid_policies:
        raise AssertionError(f"Invalid SyncPolicy values detected: {invalid_policies}")

    unclassified = sorted(expected_tables - registered_tables)
    dead_names = sorted(registered_tables - expected_tables)
    unsafe_upsert = sorted(
        t for t in NEVER_REFERENCE_UPSERT if TABLE_SYNC_POLICIES.get(t) is SyncPolicy.REFERENCE_UPSERT
    )

    errors = []
    if unclassified:
        errors.append(f"Unclassified tables ({len(unclassified)}): {unclassified}")
    if dead_names:
        errors.append(f"Dead/stale names in TABLE_SYNC_POLICIES ({len(dead_names)}): {dead_names}")
    if unsafe_upsert:
        errors.append(f"Security violation — must NEVER be REFERENCE_UPSERT: {unsafe_upsert}")

    if errors:
        raise AssertionError("TABLE_SYNC_POLICIES drift detected:\n  - " + "\n  - ".join(errors))

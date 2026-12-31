"""Automated CI guard ensuring optimistic locking `version` coverage across P0 and new tables.

- All 36 integer-CAS P0 tables (27 previously migrated + 9 Batch C tables) MUST carry a
  non-nullable Integer `version` column in `Base.metadata`.
- `incoterms.version` is tracked explicitly in `DOMAIN_STRING_VERSION_TABLES` (`VARCHAR(20)`,
  e.g. "Incoterms 2020"), NOT an integer optimistic-locking counter.
- All remaining tables without `version` are explicitly partitioned between:
  - `PENDING_VERSION_TABLES_BATCH_E` (shrinking allowlist of P1/P2 editable tables)
  - `NON_EDITABLE_OR_SYSTEM_TABLES` (append-only logs, join/child tables, auth/token/lock/system tables)
- Any brand-new table added without `version` fails CI immediately until it either adds
  `version` or is explicitly categorized.
"""
from __future__ import annotations

import sqlalchemy as sa

import database.models  # noqa: F401 - register every ORM model on Base.metadata
from database.database import Base

P0_VERSION_TABLES: frozenset[str] = frozenset({
    # Previously migrated (27 integer CAS tables)
    "audit_change_reasons",
    "broker_price_lists",
    "currencies",
    "customs_document_approvals",
    "delivery_notes",
    "docs_customs_approval_sessions",
    "document_readiness_clearances",
    "document_readiness_waivers",
    "egs_code_mappings",
    "exchange_rates",
    "financial_settlement_records",
    "form4_exemption_rules",
    "import_budget_approvals",
    "import_file_form4_exemptions",
    "import_files",
    "import_supplier_documents",
    "item_uom_conversions",
    "logistics_service_invoices",
    "packing_lists",
    "payment_request_sessions",
    "payment_third_party_authorizations",
    "po_payment_installments",
    "purchase_orders",
    "supplier_code_aliases",
    "supplier_invoices",
    "supplier_material_codes",
    "supplier_refunds",
    # Added in Batch C (9)
    "customs_clearance_records",
    "clearance_expense_invoices",
    "customs_declaration_adjustments",
    "acid_registration_sessions",
    "banking_document_sessions",
    "customs_declaration_drafts",
    "bank_form4_records",
    "clearance_advance_payments",
    "file_closure_records",
})

# E1, E3 and E4 use version. Incoterms uses row_version (see below).
BATCH_E_VERSIONED = frozenset({
    "broker_custody_advances",
    "broker_settlement_receipts",
    "budget_variance_settings",
    "cairo_bank_holidays",
    "carrier_demurrage_rates",
    "carriers",
    "cbm_calculations",
    "certificate_records",
    "cities",
    "clearance_expense_types",
    "company_certifications",
    "company_goeic_registrations",
    "company_registration_steps",
    "container_demurrage_charges",
    "container_deposit_ledgers",
    "container_lifecycle_units",
    "container_loader_sessions",
    "container_specs",
    "cost_items",
    "countries",
    "custody_release_dossiers",
    "customs_abandonment_radars",
    "customs_broker_advances",
    "customs_clearance_quotations",
    "customs_clearance_rfqs",
    "customs_consultation_sessions",
    "customs_special_regimes",
    "customs_tariffs",
    "demurrage_policies",
    "demurrage_rules",
    "demurrage_trackings",
    "discrepancy_rectification_tickets",
    "document_validity_rules",
    "email_settings",
    "expense_catalog",
    "external_service_providers",
    "fee_codes",
    "form4_sla_pauses",
    "fx_hedging_and_variance",
    "gafta_member_countries",
    "guide_entries",
    "hs_code_regulatory_requirements",
    "import_companies",
    "import_finance_instruments",
    "import_requirement_assessments",
    "incoterm_responsibilities",
    "inspection_appeals",
    "inspection_requests",
    "insurance_policies",
    "item_supplier_catalog",
    "logistics_exceptions",
    "logistics_operational_rules",
    "logistics_payment_vouchers",
    "master_items",
    "package_types",
    "pending_reference_records",
    "port_demurrage_tariff",
    "port_storage_accruals",
    "port_terminal_rates",
    "preferential_agreements",
    "preferential_origin_verifications",
    "projects",
    "reexport_dossiers",
    "refundable_deposits_ledger",
    "roles",
    "saved_simulation_scenarios",
    "shipment_containers",
    "smart_tasks",
    "stage_notes",
    "step_configs",
    "supplier_credit_overrides",
    "suppliers",
    "system_parameters",
    "tax_rates",
    "terminal_storage_rates",
    "terminals",
    "trade_remedy_measures",
    "transport_locations",
    "units_of_measure",
    "users",
})

# Only the unmerged E2 tables remain pending.
PENDING_VERSION_TABLES_BATCH_E: frozenset[str] = frozenset({
    "air_operation_records",
    "air_operation_review_sessions",
    "air_shipment_records",
    "cargo_claims_and_reservations",
    "cargo_insurance_certificates",
    "cargo_shipping_records",
    "cargox_customs_invoice_tracks",
    "cargox_envelopes",
    "cargox_standard_invoice_sessions",
    "certificate_of_origin_review_sessions",
    "draft_awb_review_sessions",
    "draft_bl_review_sessions",
    "freight_rfq_requests",
    "inland_transport_bookings",
    "inspection_certificate_review_sessions",
    "invoice_bl_match_sessions",
    "multimodal_freight_details",
    "original_documents_collection_sessions",
    "po_packing_reconciliation_sessions",
    "route_operational_notes",
    "shipment_bookings",
    "shipment_document_items",
    "shipping_evaluation_sessions",
    "split_shipment_allocations",
    "vendor_quality_and_psi",
    "vessels",
    "warehouse_receiving_records",
})

# Append-only audit/log tables, child/line/join tables, immutable snapshots, and auth/system tables.
NON_EDITABLE_OR_SYSTEM_TABLES: frozenset[str] = frozenset({
    "action_block_overrides",
    "audit_logs",
    "autonomous_pattern_audit_logs",
    "broker_expense_items",
    "broker_price_list_items",
    "budget_variance_logs",
    "cargox_envelope_documents",
    "cbm_calculation_items",
    "clearance_advance_settlements",
    "clearance_followup_logs",
    "clearance_price_list_items",
    "concurrency_conflict_logs",
    "coo_certificate_items",
    "customs_broker_quote_items",
    "customs_checklist_items",
    "delivery_note_lines",
    "external_api_quota_logs",
    "form4_pre_send_attestations",
    "formal_letters_history",
    "freight_index_snapshots",
    "freight_quotation_items",
    "guide_entry_scopes",
    "handling_unit_contents",
    "handling_units",
    "import_file_checklist_items",
    "import_supplier_document_versions",
    "inbound_email_logs",
    "invoice_knockoffs",
    "item_price_history",
    "lc_bank_charges",
    "logistics_invoice_containers",
    "logistics_invoice_lines",
    "morning_digest_runs",
    "ocr_corrections_log",
    "packing_list_item_variants",
    "packing_list_items",
    "packing_lot_records",
    "permissions",
    "po_line_invoice_allocations",
    "po_line_items",
    "po_shipment_allocations",
    "production_sync_logs",
    "recalculation_dependency_map",
    "recalculation_logs",
    "record_locks",
    "refresh_tokens",
    "revoked_tokens",
    "role_permissions",
    "shipment_document_versions",
    "shipment_eta_tracking_logs",
    "shipment_stage_activity",
    "shipment_timeline_snapshots",
    "shipment_update_logs",
    "shipment_vessel_trackings",
    "shipping_scenario_items",
    "stage_note_attachments",
    "step_config_audit_logs",
    "supplier_invoice_charges",
    "supplier_invoice_lines",
    "supplier_invoice_swift_exceptions",
    "supplier_ledger_entries",
    "swift_extraction_batches",
    "swift_extraction_fields",
    "system_notifications",
    "upload_sessions",
    "user_permissions",
    "vessel_position_logs",
})


# Tables whose existing `version` column is a business string (e.g. "Incoterms 2020"),
# NOT an integer optimistic-locking counter. Protected by a dedicated `row_version` column in Batch E.
DOMAIN_STRING_VERSION_TABLES: frozenset[str] = frozenset({
    "incoterms",
})


def test_all_p0_tables_have_non_nullable_integer_version_column():
    assert len(P0_VERSION_TABLES) == 36
    missing: list[str] = []
    invalid: list[str] = []
    for table_name in sorted(P0_VERSION_TABLES):
        table = Base.metadata.tables.get(table_name)
        if table is None or "version" not in table.columns:
            missing.append(table_name)
            continue
        col = table.columns["version"]
        if col.nullable or not isinstance(col.type, sa.Integer):
            invalid.append(f"{table_name}(type={col.type}, nullable={col.nullable})")
    assert not missing, f"P0 tables missing version column: {missing}"
    assert not invalid, f"P0 tables with invalid version column definition: {invalid}"
    # Verify the domain-string exception is still non-integer (remove it if migrated).
    for table_name in sorted(DOMAIN_STRING_VERSION_TABLES):
        col = Base.metadata.tables[table_name].columns["version"]
        assert not isinstance(col.type, sa.Integer), f"{table_name}.version is now Integer; move to P0_VERSION_TABLES"


def test_no_untracked_table_without_version():
    all_tables = set(Base.metadata.tables.keys())
    tables_with_version = {t for t, tbl in Base.metadata.tables.items() if "version" in tbl.columns}
    tables_without_version = all_tables - tables_with_version

    # Prevent overlap between allowlists and versioned tables
    assert not (PENDING_VERSION_TABLES_BATCH_E & tables_with_version), (
        f"Remove newly versioned tables from PENDING_VERSION_TABLES_BATCH_E: "
        f"{sorted(PENDING_VERSION_TABLES_BATCH_E & tables_with_version)}"
    )
    assert not (PENDING_VERSION_TABLES_BATCH_E & NON_EDITABLE_OR_SYSTEM_TABLES), (
        f"Tables listed in both allowlists: {sorted(PENDING_VERSION_TABLES_BATCH_E & NON_EDITABLE_OR_SYSTEM_TABLES)}"
    )

    known_unversioned = PENDING_VERSION_TABLES_BATCH_E | NON_EDITABLE_OR_SYSTEM_TABLES
    untracked = sorted(tables_without_version - known_unversioned)
    assert not untracked, (
        f"New table(s) added without optimistic locking `version` column: {untracked}. "
        "Add `version = Column(Integer, nullable=False, default=1, server_default=text('1'))` "
        "or classify explicitly."
    )

def test_merged_e_tables_have_distinct_non_nullable_counters():
    assert len(BATCH_E_VERSIONED) == 80
    assert BATCH_E_VERSIONED.isdisjoint(PENDING_VERSION_TABLES_BATCH_E | NON_EDITABLE_OR_SYSTEM_TABLES)
    for name in BATCH_E_VERSIONED | DOMAIN_STRING_VERSION_TABLES:
        key = "row_version" if name in DOMAIN_STRING_VERSION_TABLES else "version"
        column = Base.metadata.tables[name].columns[key]
        assert isinstance(column.type, sa.Integer) and not column.nullable, name
        assert column.server_default is not None, name


def test_e_migration_round_trip_preserves_rows_and_incoterms_version(tmp_path):
    from pathlib import Path
    from alembic import command
    from alembic.config import Config

    root = Path(__file__).resolve().parents[2]
    url = f"sqlite:///{(tmp_path / 'version_fixture.db').as_posix()}"
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    cfg.attributes["url"] = url
    cfg.attributes["configure_logger"] = False
    tables = BATCH_E_VERSIONED | DOMAIN_STRING_VERSION_TABLES
    assert len(tables) == 81
    engine = sa.create_engine(url)
    try:
        with engine.begin() as conn:
            for name in sorted(tables):
                extra = ", version VARCHAR(20) DEFAULT 'Incoterms 2020'" if name == "incoterms" else ""
                conn.exec_driver_sql(f'CREATE TABLE "{name}" (id INTEGER PRIMARY KEY, data TEXT{extra})')
                conn.exec_driver_sql(f'INSERT INTO "{name}" (id, data) VALUES (7, \'original\')')
        command.stamp(cfg, "c3d5e7f9a1b2")
        for up in (True, False, True):
            if up:
                command.upgrade(cfg, "e1e3e4c0a281")
            else:
                command.downgrade(cfg, "c3d5e7f9a1b2")
            with engine.connect() as conn:
                inspector = sa.inspect(conn)
                for name in sorted(tables):
                    key = "row_version" if name == "incoterms" else "version"
                    columns = {c["name"]: c for c in inspector.get_columns(name)}
                    assert (key in columns) == up, name
                    if up:
                        assert not columns[key]["nullable"]
                        assert isinstance(columns[key]["type"], sa.Integer)
                        assert conn.exec_driver_sql(f'SELECT {key} FROM "{name}"').all() == [(1,)]
                    assert conn.exec_driver_sql(f'SELECT id, data FROM "{name}"').all() == [(7, "original")]
                assert conn.exec_driver_sql("SELECT version FROM incoterms").scalar_one() == "Incoterms 2020"
                assert conn.exec_driver_sql("PRAGMA integrity_check").scalar_one() == "ok"
    finally:
        engine.dispose()

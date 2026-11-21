# WP-1.6 Hooks & File Ownership Declaration

## Owned Files & Target Sites

This work package (WP-1.6) owns the remediation of silent failures and swallowed exceptions on money, compliance, and quotation paths across the following service files:

1. `modules/financial_approval/swift_mt103_parser.py`: Lines 83, 126-155, 183-186, 204-207, 224-227, 449-451, 630-649 (Site 13: SWIFT MT103 amounts parsing).
2. `modules/financial_approval/swift_reconciliation_service.py`: Lines 335-339, 400-404 (Sites 14 & 15: SWIFT match candidate numeric conversion & reconciliation discrepancy).
3. `modules/freight_booking/service.py`: Lines 279-286 (Site 12: Freight quote currency conversion to USD).
4. `modules/customs_clearance/declaration_46_service.py`: Lines 268-290, 298-306 (Sites 2 & 3: Form 46 booking freight query & customs exchange rate).
5. `modules/financial_settlement/exw_freight_accrual.py`: Lines 46-65, 68-103, 137-153 (Sites 9, 10, 11: EXW RFQ estimate, booking freight, actual invoice verification).
6. `modules/customs_clearance/service.py`: Lines 1600-1609 (Site 1: Quarantine release warehouse lock lifting - verified and tested).
7. `modules/cargox/cargox_envelope_service.py`: Lines 55-64 (Site 4: CargoX blockchain envelope creation failure).
8. `modules/import_documentation/certificate_review_service.py`: Lines 1063-1087 (Site 5: Pre-shipment inspection cert expiry parsing).
9. `modules/goeic/service.py`: Lines 139-153 (Site 6: GOEIC Decree 43 company certificates table selection).
10. `modules/goeic/model.py`: Lines 146-149, 156-159 (Sites 7 & 8: GOEIC approved factories and HS codes JSON deserialization).
11. `modules/bank_form4/sequence_rules.py`: Lines 147-154, 164-176 (Site 16: CBE Form 4 sequence date queries).
12. `modules/import_documentation/acid_session_service.py`: Lines 68-74 (Site 20: Egyptian ACID remaining days calculation).
13. `modules/smart_document_upload/extractors/commercial_invoice.py`: Lines 28-36 (Site 17: Commercial invoice AI parser crash fallback).
14. `modules/smart_document_upload/extractors/packing_list.py`: Lines 28-38 (Site 18: Packing list AI parser crash fallback).
15. `modules/smart_document_upload/extractors/cargo_shipping.py`: Lines 34-42 (Site 19: B/L heuristic parser crash fallback).

## Hot Files & Cross-Cutting Constraints
- `cross_checker.py`: Untouched.
- Shared hot files: Untouched.
- All modifications are strictly self-contained within each module service, logging via `logger.exception` without PII or secrets, and raising or propagating explicit status/findings.

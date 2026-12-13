import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/features/financial_settlement/models/invoices_aggregation_model.dart';
import 'package:frontend/features/financial_settlement/models/supplier_refund_model.dart';
import 'package:frontend/features/import_documentation/widgets/po_reconciliation/po_reconciliation_swift_banner.dart';

void main() {
  group('W1.1 SWIFT Banner & Supplier Refund Model Tests', () {
    testWidgets('PoReconciliationSwiftBanner renders warning with amount & percentage on deficit', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: PoReconciliationSwiftBanner(
              swiftComparison: const {
                'has_swift_record': true,
                'invoice_amount': 10500.0,
                'total_swift_transferred_amount': 10000.0,
                'invoice_currency': 'USD',
                'difference_amount': -500.0,
                'difference_percentage': 4.7619,
                'has_difference': true,
                'exceeds_swift': true,
                'currency_mismatch': false,
                'exception_approved': false,
              },
              liveInvoiceTotal: 10500.0,
              currency: 'USD',
              hasActiveSession: true,
              onApproveException: (_) async {},
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.textContaining('500.00 USD'), findsWidgets);
      expect(find.textContaining('4.76%'), findsWidgets);
      expect(find.textContaining('Approve Exception'), findsOneWidget);
    });

    testWidgets('PoReconciliationSwiftBanner renders approved exception audit info on surplus', (tester) async {
      await tester.pumpWidget(
        const MaterialApp(
          home: Scaffold(
            body: PoReconciliationSwiftBanner(
              swiftComparison: {
                'has_swift_record': true,
                'invoice_amount': 9000.0,
                'total_swift_transferred_amount': 10000.0,
                'invoice_currency': 'EUR',
                'difference_amount': 1000.0,
                'difference_percentage': 11.1111,
                'has_difference': true,
                'exceeds_swift': false,
                'currency_mismatch': false,
                'exception_approved': true,
                'exception_approver': 'fin_mgr',
                'exception_reason': 'Supplier credit note',
                'exception_date': '2026-12-12',
              },
              liveInvoiceTotal: 9000.0,
              currency: 'EUR',
              hasActiveSession: true,
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.textContaining('1000.00 EUR'), findsWidgets);
      expect(find.textContaining('fin_mgr'), findsOneWidget);
      expect(find.textContaining('Supplier credit note'), findsOneWidget);
    });

    test('SupplierRefundModel and InvoicesAggregationResponseModel parse refund summary', () {
      final refund = SupplierRefundModel.fromJson(const {
        'refund_id': 7,
        'refund_code': 'REF-2026-001',
        'import_file_id': 12,
        'import_file_code': 'IMP-2026-0012',
        'swift_reference_no': 'FT26100999',
        'bank_name': 'CIB',
        'amount': 2000.0,
        'currency': 'USD',
        'status': 'DUE',
      });
      expect(refund.isOpen, isTrue);
      expect(refund.refundCode, 'REF-2026-001');
      expect(refund.bankName, 'CIB');

      final agg = InvoicesAggregationResponseModel.fromJson(const {
        'import_file_id': 12,
        'import_file_code': 'IMP-2026-0012',
        'supplier_name': 'Euro Supplier',
        'supplier_refunds_open_count': 1,
        'supplier_refunds_summary': {'open_count': 1, 'total_count': 1},
      });
      expect(agg.supplierRefundsOpenCount, 1);
      expect(agg.supplierRefundsSummary?['total_count'], 1);
    });
  });
}

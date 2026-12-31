import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/widgets/ltr_text.dart';
import 'package:frontend/features/customs_clearance/models/clearance_expense_invoice_model.dart';
import 'package:frontend/features/customs_clearance/models/customs_clearance_model.dart';
import 'package:frontend/features/customs_clearance/providers/customs_clearance_provider.dart';
import 'package:frontend/features/customs_clearance/widgets/clearance_expenses_dialog.dart';
import 'package:frontend/features/customs_clearance/widgets/expenses/clearance_add_invoice_form.dart';
import 'package:frontend/features/customs_clearance/widgets/expenses/clearance_expenses_kpis.dart';
import 'package:frontend/features/customs_clearance/widgets/expenses/clearance_invoice_card.dart';
import 'package:frontend/features/external_service_providers/models/partner_model.dart';
import 'package:frontend/features/external_service_providers/providers/partners_provider.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';

import '../../helpers/localized_app.dart';

class _StaticPartnersNotifier extends AllPartnersNotifier {
  _StaticPartnersNotifier(List<PartnerModel> partners) : super(dio: Dio()) {
    state = AsyncValue.data(partners);
  }

  @override
  Future<void> fetchPartners() async {}
}

PartnerModel _domesticBroker() => PartnerModel(
      providerId: 12,
      partnerCode: 'ESP-000012',
      partnerName: 'Al-Safa Brokerage',
      partnerType: 'Customs Broker',
      country: 'Egypt',
      isForeign: false,
      whtSubject: true,
    );

class _RecordingClearanceNotifier extends CustomsClearanceNotifier {
  _RecordingClearanceNotifier() : super(Dio());

  ClearanceInvoicesSummaryModel? _summary;
  final List<Map<String, dynamic>> submittedPayloads = [];

  @override
  Future<void> fetchRecords({
    bool includeInactive = false,
    int? importFileId,
    String? status,
    String? search,
  }) async {
    state = const AsyncValue.data(<CustomsClearanceModel>[]);
  }

  @override
  Future<ClearanceInvoicesSummaryModel?> fetchClearanceInvoices(int importFileId) async {
    return _summary ??
        ClearanceInvoicesSummaryModel(
          importFileId: importFileId,
          invoicesCount: 0,
          totalAmountEgp: 0.0,
          totalVatEgp: 0.0,
          totalWhtEgp: 0.0,
          netPayableEgp: 0.0,
          totalClearanceFeesEgp: 0.0,
          totalPortDuesEgp: 0.0,
          totalHandlingStevedoringEgp: 0.0,
          totalOtherExpensesEgp: 0.0,
          invoices: const [],
        );
  }

  @override
  Future<ClearanceExpenseInvoiceModel?> createClearanceInvoice(Map<String, dynamic> payload) async {
    submittedPayloads.add(Map<String, dynamic>.from(payload));
    final invoice = ClearanceExpenseInvoiceModel(
      invoiceId: submittedPayloads.length,
      invoiceCode: 'CLI-TEST-${submittedPayloads.length}',
      importFileId: payload['import_file_id'] as int,
      invoiceNumber: payload['invoice_number'] as String,
      invoiceDate: payload['invoice_date'] as String,
      providerName: payload['provider_name'] as String,
      expenseCategory: payload['expense_category'] as String,
      amountEgp: (payload['amount_egp'] as num).toDouble(),
      vatIncluded: payload['vat_included'] as bool,
      vatAmount: (payload['vat_amount'] as num).toDouble(),
      whtDeducted: payload['wht_deducted'] as bool,
      whtAmount: (payload['wht_amount'] as num).toDouble(),
      netPayableEgp: (payload['net_payable_egp'] as num).toDouble(),
      createdAt: '2026-12-30T10:00:00Z',
      updatedAt: '2026-12-30T10:00:00Z',
    );
    _summary = ClearanceInvoicesSummaryModel(
      importFileId: invoice.importFileId,
      invoicesCount: 1,
      totalAmountEgp: invoice.amountEgp,
      totalVatEgp: invoice.vatAmount,
      totalWhtEgp: invoice.whtAmount,
      netPayableEgp: invoice.netPayableEgp,
      totalClearanceFeesEgp: invoice.netPayableEgp,
      totalPortDuesEgp: 0.0,
      totalHandlingStevedoringEgp: 0.0,
      totalOtherExpensesEgp: 0.0,
      invoices: [invoice],
    );
    return invoice;
  }
}

ImportFileModel _sampleFile() => ImportFileModel(
      importFileId: 95,
      importFileCode: 'IMP-2026-Q2',
      customFileNumber: 'FILE-Q2',
      companyName: 'Delta LLC',
      supplierName: 'Bavaria Tech',
      portOfDischarge: 'Alexandria Port',
      form46No: 'DEC-2026-Q2',
      currentModule: 'Phase 7 - Customs Clearance & Release',
      currentStage: 'CL-05',
      progressPercent: 96.0,
      nextAction: 'CL-05',
      createdAt: '2026-12-30T08:00:00Z',
      updatedAt: '2026-12-30T08:00:00Z',
    );

ClearanceExpenseInvoiceModel _invoice({
  required bool vatIncluded,
  required double netPayableEgp,
  double amountEgp = 1000.0,
  double vatAmount = 140.0,
  bool whtDeducted = true,
  double whtAmount = 10.0,
}) =>
    ClearanceExpenseInvoiceModel(
      invoiceId: vatIncluded ? 1 : 2,
      invoiceCode: vatIncluded ? 'CLI-INCL' : 'CLI-EXCL',
      importFileId: 95,
      invoiceNumber: vatIncluded ? 'INV-INCL-1' : 'INV-EXCL-2',
      invoiceDate: '2026-12-30',
      providerName: 'Al-Safa Brokerage',
      expenseCategory: 'BROKER_FEES',
      amountEgp: amountEgp,
      vatIncluded: vatIncluded,
      vatAmount: vatAmount,
      whtDeducted: whtDeducted,
      whtAmount: whtAmount,
      netPayableEgp: netPayableEgp,
      createdAt: '2026-12-30T08:00:00Z',
      updatedAt: '2026-12-30T08:00:00Z',
    );

Future<void> _setLargeSurface(WidgetTester tester) async {
  tester.view.physicalSize = const Size(1440, 1200);
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
}

void main() {
  group('Q2: ClearanceExpensesDialog net_payable_egp parity with backend', () {
    test('computeNetPayable matches backend formula without extra rounding', () {
      expect(
        ClearanceAddInvoiceForm.computeNetPayable(
          amountEgp: 1000.0,
          vatAmount: 140.0,
          whtAmount: 10.0,
          vatIncluded: true,
        ),
        990.0,
      );
      expect(
        ClearanceAddInvoiceForm.computeNetPayable(
          amountEgp: 1000.0,
          vatAmount: 140.0,
          whtAmount: 10.0,
          vatIncluded: false,
        ),
        1130.0,
      );
      expect(
        ClearanceAddInvoiceForm.computeNetPayable(
          amountEgp: 1000.555,
          vatAmount: 0.0,
          whtAmount: 0.0,
          vatIncluded: false,
        ),
        1000.555,
      );
    });

    testWidgets('vat_included == true (1000, vat=140, wht=10) displays and submits net_payable_egp == 990.0',
        (tester) async {
      await _setLargeSurface(tester);
      final notifier = _RecordingClearanceNotifier();

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            customsClearanceProvider.overrideWith((_) => notifier),
            allPartnersProvider.overrideWith((_) => _StaticPartnersNotifier([_domesticBroker()])),
          ],
          child: localizedApp(
            locale: AppLocales.english,
            home: Scaffold(body: ClearanceExpensesDialog(file: _sampleFile())),
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('addClearanceInvoiceBtn')));
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('invoiceProviderPicker')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Al-Safa Brokerage').last);
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const Key('invoiceNumberField')), 'INV-Q2-INCL');
      await tester.enterText(find.byKey(const Key('invoiceAmountField')), '1000');

      // Check vat_included == true
      await tester.tap(find.byKey(const Key('invoiceVatIncludedCheckbox')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('invoiceVatAmountField')), findsOneWidget);
      await tester.enterText(find.byKey(const Key('invoiceVatAmountField')), '140');

      // Domestic WHT-subject partner defaults whtSubject=true
      await tester.tap(find.byKey(const Key('invoiceWhtDeductedCheckbox')));
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const Key('invoiceWhtAmountField')), '10');
      await tester.pumpAndSettle();

      // Pre-VAT WHT base hint shows 860.00 (1000 - 140)
      expect(find.byKey(const Key('invoiceWhtBaseHint')), findsOneWidget);
      expect(find.textContaining('860.00'), findsOneWidget);

      // Live preview displays 990.00 (VAT NOT double-added)
      final preview = tester.widget<LtrText>(find.byKey(const Key('invoiceNetPayablePreview')));
      expect(preview.data, contains('990.00'));
      expect(preview.data, isNot(contains('1,130.00')));

      await tester.tap(find.byKey(const Key('saveClearanceInvoiceBtn')));
      await tester.pumpAndSettle();

      expect(notifier.submittedPayloads, hasLength(1));
      final payload = notifier.submittedPayloads.single;
      expect(payload['provider_id'], 12);
      expect(payload['wht_subject'], isTrue);
      expect(payload['amount_egp'], 1000.0);
      expect(payload['vat_included'], isTrue);
      expect(payload['vat_amount'], 140.0);
      expect(payload['wht_deducted'], isTrue);
      expect(payload['wht_amount'], 10.0);
      expect(payload['net_payable_egp'], 990.0);

      // Saved card and KPI display 990.00 and inclusive VAT wording (no '+140.00')
      expect(find.byType(ClearanceExpensesKpis), findsOneWidget);
      expect(find.textContaining('990.00'), findsWidgets);
      expect(find.textContaining('incl. VAT: 140.00'), findsOneWidget);
      expect(find.textContaining('VAT: +140.00'), findsNothing);
    });

    testWidgets('vat_included == false (1000, vat=140, wht=10) displays and submits net_payable_egp == 1130.0',
        (tester) async {
      await _setLargeSurface(tester);
      final notifier = _RecordingClearanceNotifier();

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            customsClearanceProvider.overrideWith((_) => notifier),
            allPartnersProvider.overrideWith((_) => _StaticPartnersNotifier([_domesticBroker()])),
          ],
          child: localizedApp(
            locale: AppLocales.english,
            home: Scaffold(body: ClearanceExpensesDialog(file: _sampleFile())),
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('addClearanceInvoiceBtn')));
      await tester.pumpAndSettle();

      // VAT field must be visible and editable even when vat_included == false
      expect(find.byKey(const Key('invoiceVatAmountField')), findsOneWidget);

      await tester.tap(find.byKey(const Key('invoiceProviderPicker')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Al-Safa Brokerage').last);
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const Key('invoiceNumberField')), 'INV-Q2-EXCL');
      await tester.enterText(find.byKey(const Key('invoiceAmountField')), '1000');
      await tester.enterText(find.byKey(const Key('invoiceVatAmountField')), '140');

      await tester.tap(find.byKey(const Key('invoiceWhtDeductedCheckbox')));
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const Key('invoiceWhtAmountField')), '10');
      await tester.pumpAndSettle();

      // Live preview displays 1,130.00 (additive VAT)
      final preview = tester.widget<LtrText>(find.byKey(const Key('invoiceNetPayablePreview')));
      expect(preview.data, contains('1,130.00'));

      await tester.tap(find.byKey(const Key('saveClearanceInvoiceBtn')));
      await tester.pumpAndSettle();

      expect(notifier.submittedPayloads, hasLength(1));
      final payload = notifier.submittedPayloads.single;
      expect(payload['amount_egp'], 1000.0);
      expect(payload['vat_included'], isFalse);
      expect(payload['vat_amount'], 140.0);
      expect(payload['wht_deducted'], isTrue);
      expect(payload['wht_amount'], 10.0);
      expect(payload['net_payable_egp'], 1130.0);

      // Saved card and KPI display 1,130.00 and additive VAT breakdown
      expect(find.textContaining('1,130.00'), findsWidgets);
      expect(find.textContaining('VAT: +140.00'), findsOneWidget);
    });

    testWidgets('ClearanceInvoiceCard shows accurate Arabic RTL breakdown with isolated numeric tokens',
        (tester) async {
      await _setLargeSurface(tester);
      await tester.pumpWidget(
        localizedApp(
          locale: AppLocales.arabic,
          home: Scaffold(
            body: Column(
              children: [
                ClearanceInvoiceCard(
                  invoice: _invoice(vatIncluded: true, netPayableEgp: 990.0),
                  onDelete: (_) {},
                ),
                ClearanceInvoiceCard(
                  invoice: _invoice(
                    vatIncluded: false,
                    netPayableEgp: 1140.0,
                    whtDeducted: false,
                    whtAmount: 0.0,
                  ),
                  onDelete: (_) {},
                ),
              ],
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      // vat_included=true card: uses ambient RTL Text (not LtrText), isolates numeric tokens, never '+140.00'
      final inclCardFinder = find.byKey(const Key('invoiceBreakdown_1'));
      final inclText = tester.widget<Text>(inclCardFinder);
      expect(inclText.textDirection, isNull); // inherits ambient RTL Directionality
      expect(inclText.data, contains('شامل ض.م: \u2066140.00\u2069'));
      expect(inclText.data, contains('\u2066-10.00\u2069'));
      expect(inclText.data, isNot(contains('+140.00')));
      expect(
        find.ancestor(of: inclCardFinder, matching: find.byType(LtrText)),
        findsNothing,
      );

      // vat_included=false card with whtDeducted=false: still renders isolated '+140.00' in ambient RTL
      final exclCardFinder = find.byKey(const Key('invoiceBreakdown_2'));
      final exclText = tester.widget<Text>(exclCardFinder);
      expect(exclText.textDirection, isNull);
      expect(exclText.data, contains('ض.م: \u2066+140.00\u2069'));
      expect(
        find.ancestor(of: exclCardFinder, matching: find.byType(LtrText)),
        findsNothing,
      );

      expect(find.textContaining('990.00'), findsOneWidget);
      expect(find.textContaining('1,140.00'), findsOneWidget);
    });

    testWidgets('Arabic RTL form shows live preview and rejects negative/invalid VAT and WHT',
        (tester) async {
      await _setLargeSurface(tester);
      final notifier = _RecordingClearanceNotifier();

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            customsClearanceProvider.overrideWith((_) => notifier),
            allPartnersProvider.overrideWith((_) => _StaticPartnersNotifier([_domesticBroker()])),
          ],
          child: localizedApp(
            locale: AppLocales.arabic,
            home: Scaffold(body: ClearanceExpensesDialog(file: _sampleFile())),
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('addClearanceInvoiceBtn')));
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('invoiceProviderPicker')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Al-Safa Brokerage').last);
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const Key('invoiceNumberField')), 'INV-AR-1');
      await tester.enterText(find.byKey(const Key('invoiceAmountField')), '1000');

      // Invalid VAT inputs must fail validation and never corrupt live preview or submit
      for (final bad in ['-100', 'abc', 'NaN', 'Infinity']) {
        await tester.enterText(find.byKey(const Key('invoiceVatAmountField')), bad);
        await tester.pumpAndSettle();
        final preview = tester.widget<LtrText>(find.byKey(const Key('invoiceNetPayablePreview')));
        expect(preview.data, contains('1,000.00'));
        await tester.tap(find.byKey(const Key('saveClearanceInvoiceBtn')));
        await tester.pumpAndSettle();
        expect(find.text('أدخل مبلغاً صحيحاً غير سالب'), findsOneWidget);
        expect(notifier.submittedPayloads, isEmpty);
      }

      // Valid VAT + invalid WHT must also fail validation
      await tester.enterText(find.byKey(const Key('invoiceVatAmountField')), '140');
      await tester.tap(find.byKey(const Key('invoiceWhtDeductedCheckbox')));
      await tester.pumpAndSettle();
      for (final bad in ['-5', 'xyz']) {
        await tester.enterText(find.byKey(const Key('invoiceWhtAmountField')), bad);
        await tester.pumpAndSettle();
        final preview = tester.widget<LtrText>(find.byKey(const Key('invoiceNetPayablePreview')));
        expect(preview.data, contains('1,140.00'));
        await tester.tap(find.byKey(const Key('saveClearanceInvoiceBtn')));
        await tester.pumpAndSettle();
        expect(find.text('أدخل مبلغاً صحيحاً غير سالب'), findsOneWidget);
        expect(notifier.submittedPayloads, isEmpty);
      }

      // Valid additive values show 1,130.00; toggling vat_included updates preview to 990.00
      await tester.enterText(find.byKey(const Key('invoiceWhtAmountField')), '10');
      await tester.pumpAndSettle();
      expect(
        tester.widget<LtrText>(find.byKey(const Key('invoiceNetPayablePreview'))).data,
        contains('1,130.00'),
      );
      await tester.tap(find.byKey(const Key('invoiceVatIncludedCheckbox')));
      await tester.pumpAndSettle();
      expect(
        tester.widget<LtrText>(find.byKey(const Key('invoiceNetPayablePreview'))).data,
        contains('990.00'),
      );
    });

    testWidgets('vat_included == true with empty VAT blocks submit when whtSubject == true (no / 1.14)',
        (tester) async {
      await _setLargeSurface(tester);
      final notifier = _RecordingClearanceNotifier();

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            customsClearanceProvider.overrideWith((_) => notifier),
            allPartnersProvider.overrideWith((_) => _StaticPartnersNotifier([_domesticBroker()])),
          ],
          child: localizedApp(
            locale: AppLocales.english,
            home: Scaffold(body: ClearanceExpensesDialog(file: _sampleFile())),
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('addClearanceInvoiceBtn')));
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('invoiceProviderPicker')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Al-Safa Brokerage').last);
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const Key('invoiceNumberField')), 'INV-Q2-EMPTY-VAT');
      await tester.enterText(find.byKey(const Key('invoiceAmountField')), '1000');
      await tester.tap(find.byKey(const Key('invoiceVatIncludedCheckbox')));
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const Key('invoiceVatAmountField')), '');
      await tester.tap(find.byKey(const Key('invoiceWhtDeductedCheckbox')));
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const Key('invoiceWhtAmountField')), '10');
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('saveClearanceInvoiceBtn')));
      await tester.pumpAndSettle();

      // Must block submit with explicit VAT required message instead of dividing by 1.14
      expect(notifier.submittedPayloads, isEmpty);
      expect(
        find.text('Enter the explicit VAT amount for a VAT-inclusive invoice before applying withholding tax'),
        findsOneWidget,
      );

      // When whtSubject == false, empty VAT is allowed and WHT is forced to 0
      await tester.tap(find.byKey(const Key('invoiceWhtSubjectField')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const Key('saveClearanceInvoiceBtn')));
      await tester.pumpAndSettle();

      expect(notifier.submittedPayloads, hasLength(1));
      expect(notifier.submittedPayloads.single['vat_included'], isTrue);
      expect(notifier.submittedPayloads.single['vat_amount'], 0.0);
      expect(notifier.submittedPayloads.single['wht_subject'], isFalse);
      expect(notifier.submittedPayloads.single['wht_deducted'], isFalse);
      expect(notifier.submittedPayloads.single['wht_amount'], 0.0);
      expect(notifier.submittedPayloads.single['net_payable_egp'], 1000.0);
    });

    testWidgets('Submit preserves unrounded float net_payable_egp (no unwanted local rounding)',
        (tester) async {
      await _setLargeSurface(tester);
      final notifier = _RecordingClearanceNotifier();

      await tester.pumpWidget(
        ProviderScope(
          overrides: [customsClearanceProvider.overrideWith((_) => notifier)],
          child: localizedApp(
            locale: AppLocales.english,
            home: Scaffold(body: ClearanceExpensesDialog(file: _sampleFile())),
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('addClearanceInvoiceBtn')));
      await tester.pumpAndSettle();

      await tester.enterText(find.byKey(const Key('invoiceProviderNameField')), 'Al-Safa Brokerage');
      await tester.enterText(find.byKey(const Key('invoiceNumberField')), 'INV-Q2-FLOAT');
      await tester.enterText(find.byKey(const Key('invoiceAmountField')), '1000.555');
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('saveClearanceInvoiceBtn')));
      await tester.pumpAndSettle();

      expect(notifier.submittedPayloads.single['net_payable_egp'], 1000.555);
    });
  });
}

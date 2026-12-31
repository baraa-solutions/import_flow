import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/api_error_text.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/localization/app_localizations_ar.dart';
import 'package:frontend/core/localization/app_localizations_en.dart';
import 'package:frontend/core/widgets/wht_subject_field.dart';
import 'package:frontend/features/broker_custody/models/broker_custody_model.dart' as bc_wave1;
import 'package:frontend/features/broker_custody/widgets/official_receipts_grid.dart';
import 'package:frontend/features/broker_custody/widgets/settlement_variance_footer_bar.dart';
import 'package:frontend/features/customs_clearance/models/broker_custody_model.dart';
import 'package:frontend/features/customs_clearance/models/clearance_expense_invoice_model.dart';
import 'package:frontend/features/customs_clearance/models/customs_clearance_model.dart';
import 'package:frontend/features/customs_clearance/providers/customs_clearance_provider.dart';
import 'package:frontend/features/customs_clearance/services/broker_custody_service.dart';
import 'package:frontend/features/customs_clearance/widgets/broker_custody/add_broker_custody_expense_dialog.dart';
import 'package:frontend/features/customs_clearance/widgets/clearance_expenses_dialog.dart';
import 'package:frontend/features/customs_clearance/widgets/expenses/clearance_add_invoice_form.dart';
import 'package:frontend/features/customs_clearance/widgets/expenses/clearance_invoice_card.dart';
import 'package:frontend/features/external_service_providers/models/partner_model.dart';
import 'package:frontend/features/suppliers/models/supplier_model.dart';
import 'package:frontend/features/external_service_providers/providers/partners_provider.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/logistics_invoices/models/logistics_invoice_models.dart';
import 'package:frontend/features/logistics_invoices/repositories/logistics_invoices_repository.dart';
import 'package:frontend/features/logistics_invoices/widgets/invoice_form/invoice_form_taxes_totals.dart';
import 'package:frontend/features/logistics_invoices/widgets/invoice_form_dialog.dart';

import 'helpers/localized_app.dart';

class _CapturingAdapter implements HttpClientAdapter {
  RequestOptions? lastRequest;
  final Map<String, dynamic> responseData;

  _CapturingAdapter(this.responseData);

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    lastRequest = options;
    return ResponseBody.fromString(
      jsonEncode(responseData),
      200,
      headers: {
        Headers.contentTypeHeader: [Headers.jsonContentType],
      },
    );
  }

  @override
  void close({bool force = false}) {}
}

class _StaticPartnersNotifier extends AllPartnersNotifier {
  _StaticPartnersNotifier(List<PartnerModel> partners) : super(dio: Dio()) {
    state = AsyncValue.data(partners);
  }

  @override
  Future<void> fetchPartners() async {}
}

class _RecordingClearanceNotifier extends CustomsClearanceNotifier {
  _RecordingClearanceNotifier() : super(Dio());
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
    return ClearanceInvoicesSummaryModel(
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
    return ClearanceExpenseInvoiceModel(
      invoiceId: 1,
      invoiceCode: 'CLI-1',
      importFileId: payload['import_file_id'] as int,
      invoiceNumber: payload['invoice_number'] as String,
      invoiceDate: payload['invoice_date'] as String,
      providerId: payload['provider_id'] as int?,
      providerName: payload['provider_name'] as String,
      expenseCategory: payload['expense_category'] as String,
      amountEgp: (payload['amount_egp'] as num).toDouble(),
      vatIncluded: payload['vat_included'] as bool,
      vatAmount: (payload['vat_amount'] as num).toDouble(),
      whtSubject: payload['wht_subject'] as bool?,
      whtDeducted: payload['wht_deducted'] as bool,
      whtAmount: (payload['wht_amount'] as num).toDouble(),
      netPayableEgp: (payload['net_payable_egp'] as num).toDouble(),
      createdAt: '2026-12-31T00:00:00Z',
      updatedAt: '2026-12-31T00:00:00Z',
    );
  }
}

class _StubLsiRepository extends LogisticsInvoicesRepository {
  _StubLsiRepository() : super(Dio());

  @override
  Future<PrefillLinesModel> getPrefillLines(int shipmentId, String partnerType) async {
    return PrefillLinesModel(
      shipmentId: shipmentId,
      partnerType: partnerType,
      currency: 'EGP',
      exchangeRate: 1.0,
      lines: [
        LogisticsInvoiceLineModel(
          lineDescription: 'Clearance Service Fee',
          quantity: 1.0,
          unitPriceFx: 11400.0,
          currency: 'EGP',
          amountFx: 11400.0,
          exchangeRate: 1.0,
          amountEgp: 11400.0,
          taxType: 'professional_fee',
        ),
      ],
    );
  }

  @override
  Future<PartnerBalanceCardModel> getPartnerBalanceCard(int partnerId) async {
    return PartnerBalanceCardModel(
      partnerId: partnerId,
      partnerName: 'Partner',
      partnerType: 'clearance',
      totalInvoicedEgp: 0,
      totalPaidEgp: 0,
      balanceDueEgp: 0,
      openInvoicesCount: 0,
      aging: AgingBucketModel(),
    );
  }
}

DioException _codedError(String code, {int status = 422}) {
  final req = RequestOptions(path: '/test');
  return DioException(
    requestOptions: req,
    response: Response(
      requestOptions: req,
      statusCode: status,
      data: {
        'detail': {'code': code, 'message': 'backend fallback'},
      },
    ),
    type: DioExceptionType.badResponse,
  );
}

void main() {
  group('WHT Policy UI — Backend error codes', () {
    test('ApiErrorText renders localized AR and EN messages for all WHT codes', () {
      const ar = AppLocalizationsAr();
      const en = AppLocalizationsEn();
      for (final code in [
        ApiErrorCode.whtForeignForbidden,
        ApiErrorCode.whtProviderRequired,
        ApiErrorCode.whtVatInvalid,
        ApiErrorCode.whtVatRequired,
      ]) {
        final err = _codedError(code);
        final msgAr = ApiErrorText.of(ar, err);
        final msgEn = ApiErrorText.of(en, err);
        expect(msgAr, isNot('backend fallback'));
        expect(msgEn, isNot('backend fallback'));
        expect(msgAr, isNot(equals(msgEn)));
      }
    });
  });

  group('WHT Policy UI — CL-05 Clearance Expense Invoice', () {
    test('computeTaxableBase and computeNetPayable match WHT-POLICY for 11400 incl 1400 VAT', () {
      final base = ClearanceAddInvoiceForm.computeTaxableBase(
        amountEgp: 11400.0,
        vatAmount: 1400.0,
        vatIncluded: true,
      );
      final net = ClearanceAddInvoiceForm.computeNetPayable(
        amountEgp: 11400.0,
        vatAmount: 1400.0,
        whtAmount: 100.0,
        vatIncluded: true,
      );
      expect(base, 10000.0);
      expect(net, 11300.0);
    });

    testWidgets('Selecting foreign provider locks WHT subject to false and sends provider_id', (tester) async {
      tester.view.physicalSize = const Size(1440, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);

      final foreignPartner = PartnerModel(
        providerId: 21,
        partnerCode: 'ESP-000021',
        partnerName: 'SITC Container Lines Co., Ltd.',
        partnerType: 'Shipping Line',
        country: 'China',
        isForeign: true,
        whtSubject: false,
      );
      final notifier = _RecordingClearanceNotifier();
      final file = ImportFileModel(
        importFileId: 95,
        importFileCode: 'IMP-2026-WHT',
        companyName: 'Delta LLC',
        supplierName: 'Foreign Supplier',
        portOfDischarge: 'Alexandria',
        currentModule: 'Phase 7',
        currentStage: 'CL-05',
        progressPercent: 90,
        nextAction: 'CL-05',
        createdAt: '2026-12-31T00:00:00Z',
        updatedAt: '2026-12-31T00:00:00Z',
      );

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            customsClearanceProvider.overrideWith((_) => notifier),
            allPartnersProvider.overrideWith((_) => _StaticPartnersNotifier([foreignPartner])),
          ],
          child: localizedApp(
            locale: AppLocales.english,
            home: Scaffold(body: ClearanceExpensesDialog(file: file)),
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('addClearanceInvoiceBtn')));
      await tester.pumpAndSettle();

      // Open provider picker and select foreign partner
      await tester.tap(find.byKey(const Key('invoiceProviderPicker')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('SITC Container Lines Co., Ltd.').last);
      await tester.pumpAndSettle();

      // WHT subject must be locked to false
      final whtWidget = tester.widget<WhtSubjectField>(find.byKey(const Key('invoiceWhtSubjectField')));
      expect(whtWidget.isForeign, isTrue);
      expect(whtWidget.value, isFalse);
      final whtDeductTile = tester.widget<CheckboxListTile>(find.byKey(const Key('invoiceWhtDeductedCheckbox')));
      expect(whtDeductTile.value, isFalse);
      expect(whtDeductTile.onChanged, isNull);

      await tester.enterText(find.byKey(const Key('invoiceNumberField')), 'INV-FOR-21');
      await tester.enterText(find.byKey(const Key('invoiceAmountField')), '5000');
      await tester.tap(find.byKey(const Key('saveClearanceInvoiceBtn')));
      await tester.pumpAndSettle();

      expect(notifier.submittedPayloads, hasLength(1));
      expect(notifier.submittedPayloads.single['provider_id'], 21);
      expect(notifier.submittedPayloads.single['wht_subject'], isFalse);
      expect(notifier.submittedPayloads.single['wht_deducted'], isFalse);
      expect(notifier.submittedPayloads.single['wht_amount'], 0.0);
    });

    testWidgets('ClearanceInvoiceCard renders wht_subject badge when present', (tester) async {
      final inv = ClearanceExpenseInvoiceModel(
        invoiceId: 7,
        invoiceCode: 'CLI-7',
        importFileId: 95,
        invoiceNumber: 'INV-7',
        invoiceDate: '2026-12-31',
        providerName: 'Al-Safa',
        expenseCategory: 'BROKER_FEES',
        amountEgp: 11400,
        vatIncluded: true,
        vatAmount: 1400,
        whtSubject: true,
        whtDeducted: true,
        whtAmount: 100,
        netPayableEgp: 11300,
        createdAt: '2026-12-31T00:00:00Z',
        updatedAt: '2026-12-31T00:00:00Z',
      );
      await tester.pumpWidget(
        localizedApp(
          locale: AppLocales.english,
          home: Scaffold(body: ClearanceInvoiceCard(invoice: inv, onDelete: (_) {})),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('invoiceWhtBadge_7')), findsOneWidget);
      expect(find.text('WHT Subject'), findsOneWidget);
    });
  });

  group('WHT Policy UI — LSI vat_included parity & foreign lock', () {
    test('InvoiceFormTaxesTotals.computeTotals matches CL-05 semantics', () {
      final incl = InvoiceFormTaxesTotals.computeTotals(
        subtotalEgp: 11400.0,
        vatAmount: 1400.0,
        whtAmount: 100.0,
        vatIncluded: true,
      );
      expect(incl.taxableBase, 10000.0);
      expect(incl.netPayable, 11300.0);

      final excl = InvoiceFormTaxesTotals.computeTotals(
        subtotalEgp: 10000.0,
        vatAmount: 1400.0,
        whtAmount: 100.0,
        vatIncluded: false,
      );
      expect(excl.taxableBase, 10000.0);
      expect(excl.netPayable, 11300.0);
    });

    testWidgets('LSI locks whtSubject for foreign partner and uses Amount includes VAT label', (tester) async {
      tester.view.physicalSize = const Size(1440, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);

      final foreignPartner = PartnerModel(
        providerId: 21,
        partnerCode: 'ESP-000021',
        partnerName: 'SITC China',
        partnerType: 'Shipping Line',
        country: 'China',
        isForeign: true,
        whtSubject: false,
      );

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            logisticsInvoicesRepositoryProvider.overrideWithValue(_StubLsiRepository()),
            allPartnersProvider.overrideWith((_) => _StaticPartnersNotifier([foreignPartner])),
          ],
          child: localizedApp(
            locale: AppLocales.english,
            home: const Scaffold(
              body: InvoiceFormDialog(
                defaultPartnerType: 'freight',
                initialPartnerId: 21,
                initialPartnerName: 'SITC China',
                initialShipmentId: 95,
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Misleading old label must be gone
      expect(find.text('Add 14% VAT'), findsNothing);
      final whtField = tester.widget<WhtSubjectField>(find.byKey(const Key('lsiWhtSubjectField')));
      expect(whtField.isForeign, isTrue);
      expect(whtField.value, isFalse);

      final whtDeduct = tester.widget<CheckboxListTile>(find.byKey(const Key('lsiWhtDeductedCheckbox')));
      expect(whtDeduct.value, isFalse);
      expect(whtDeduct.onChanged, isNull);
    });
  });

  group('WHT Policy UI — Broker Custody', () {
    test('BrokerExpenseItemModel defaults missing tax_withholding_rate to 0.0', () {
      final item = BrokerExpenseItemModel.fromJson(const {
        'item_id': 1,
        'advance_id': 10,
        'expense_category': 'OFFICIAL_DUTIES_TAXES',
        'amount': 5000.0,
        'net_settled_amount': 5000.0,
      });
      expect(item.taxWithholdingRate, 0.0);
    });

    test('BrokerCustodyService.addExpenseItem defaults tax_withholding_rate to 0.0', () async {
      final adapter = _CapturingAdapter({
        'item_id': 1,
        'advance_id': 10,
        'expense_category': 'OFFICIAL_DUTIES_TAXES',
        'amount': 5000.0,
        'tax_withholding_rate': 0.0,
        'tax_withheld_amount': 0.0,
        'net_settled_amount': 5000.0,
      });
      final dio = Dio()..httpClientAdapter = adapter;
      final service = BrokerCustodyService(dio);
      await service.addExpenseItem(
        10,
        expenseCategory: 'OFFICIAL_DUTIES_TAXES',
        amount: 5000.0,
      );
      final body = adapter.lastRequest!.data as Map<String, dynamic>;
      expect(body['tax_withholding_rate'], 0.0);
      expect(body['vat_included'], isFalse);
      expect(body['vat_amount'], 0.0);
    });

    test('OFFICIAL_DUTIES_TAXES and foreign brokers always get 0.0 WHT rate', () {
      expect(AddBrokerCustodyExpenseDialog.isExemptCategory('OFFICIAL_DUTIES_TAXES'), isTrue);
      expect(AddBrokerCustodyExpenseDialog.isExemptCategory('PORT_AUTHORITY_FEES'), isTrue);
      expect(
        AddBrokerCustodyExpenseDialog.defaultWhtRateFor(
          category: 'OFFICIAL_DUTIES_TAXES',
          isForeignBroker: false,
          whtSubject: true,
          configuredRate: 0.01,
        ),
        0.0,
      );
      expect(
        AddBrokerCustodyExpenseDialog.defaultWhtRateFor(
          category: 'HANDLING_AND_PORTERAGE',
          isForeignBroker: true,
          whtSubject: true,
          configuredRate: 0.01,
        ),
        0.0,
      );
      expect(
        AddBrokerCustodyExpenseDialog.defaultWhtRateFor(
          category: 'HANDLING_AND_PORTERAGE',
          isForeignBroker: false,
          whtSubject: true,
          configuredRate: 0.01,
        ),
        0.01,
      );
    });

    testWidgets('AddBrokerCustodyExpenseDialog locks WHT on OFFICIAL_DUTIES_TAXES', (tester) async {
      const advance = BrokerCustodyAdvanceModel(
        advanceId: 10,
        advanceCode: 'ADV-10',
        importFileId: 95,
        brokerId: 5,
        brokerName: 'Al-Safa',
        advanceAmount: 20000,
        disbursementDate: '2026-12-31',
        paymentMethod: 'BANK_TRANSFER',
        status: 'OPEN',
        settledAmount: 0,
        remainingBalance: 20000,
        expenseItems: [],
      );
      await tester.pumpWidget(
        localizedApp(
          locale: AppLocales.arabic,
          home: Scaffold(
            body: AddBrokerCustodyExpenseDialog(
              advance: advance,
              defaultWhtSubject: true,
              onSubmit: ({
                required String expenseCategory,
                required double amount,
                required bool isEInvoiceBacked,
                String? eInvoiceUuid,
                String? receiptReference,
                bool whtSubject = false,
                bool vatIncluded = false,
                double vatAmount = 0.0,
                double taxWithholdingRate = 0.0,
                String? notes,
              }) async {},
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      final whtField = tester.widget<WhtSubjectField>(find.byKey(const Key('brokerExpenseWhtSubjectField')));
      expect(whtField.isForeign, isTrue);
      expect(whtField.value, isFalse);
      expect(find.textContaining('تلقائياً خصم 1%'), findsNothing);
    });

    testWidgets('OfficialReceiptsGrid and SettlementVarianceFooterBar omit hardcoded 1% labels', (tester) async {
      const receipt = bc_wave1.BrokerSettlementReceiptModel(
        id: 1,
        advanceId: 10,
        receiptType: 'WHITE_RECEIPT_CUSTOMS_DUTIES',
        receiptNumber: 'R-100',
        receiptDate: '2026-12-31',
        issuingEntity: 'Customs Authority',
        amount: 10000,
        taxWithholdingRate: 0.0,
        taxWithheldAmount: 0.0,
        netAmount: 10000,
        isOfficialReceipt: true,
        verificationStatus: 'VERIFIED',
      );
      const variance = bc_wave1.CustomsSettlementVarianceModel(
        advanceId: 10,
        advanceCode: 'ADV-10',
        advanceAmount: 10000,
        totalReceiptsAmount: 10000,
        totalTaxWithheld: 0,
        totalNetSettled: 10000,
        varianceAmount: 0,
        status: 'SETTLED',
        whiteReceiptsTotal: 10000,
        redReceiptsTotal: 0,
        portReceiptsTotal: 0,
        brokerFeesTotal: 0,
        otherReceiptsTotal: 0,
        verifiedReceiptsCount: 1,
        pendingReceiptsCount: 0,
      );

      tester.view.physicalSize = const Size(1440, 1000);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);

      await tester.pumpWidget(
        localizedApp(
          locale: AppLocales.arabic,
          home: const Scaffold(
            body: SingleChildScrollView(
              child: Column(
                children: [
                  OfficialReceiptsGrid(receipts: [receipt]),
                  SettlementVarianceFooterBar(reconciliation: variance),
                ],
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.textContaining('1%'), findsNothing);
      expect(find.text('ضريبة الخصم'), findsOneWidget);
      expect(find.text('إجمالي الخصم من المنبع'), findsOneWidget);
    });
  });

  group('WHT Policy UI — Round 2 regression tests (#1–#11)', () {
    test('#6: Missing is_foreign fails closed to true for PartnerModel and SupplierModel', () {
      final partner = PartnerModel.fromJson(const {'provider_id': 9, 'wht_subject': true});
      final supplier = SupplierModel.fromJson(const {'supplier_id': 9, 'wht_subject': true});
      expect(partner.isForeign, isTrue);
      expect(partner.whtSubject, isFalse);
      expect(supplier.isForeign, isTrue);
      expect(supplier.whtSubject, isFalse);
    });

    testWidgets('#5: Exempt broker category shows exempt reason, NOT foreign vendor hint', (tester) async {
      const advance = BrokerCustodyAdvanceModel(
        advanceId: 10,
        advanceCode: 'ADV-10',
        importFileId: 95,
        brokerId: 5,
        brokerName: 'Al-Safa',
        advanceAmount: 20000,
        disbursementDate: '2026-12-31',
        paymentMethod: 'BANK_TRANSFER',
        status: 'OPEN',
        settledAmount: 0,
        remainingBalance: 20000,
        expenseItems: [],
      );
      await tester.pumpWidget(
        localizedApp(
          locale: AppLocales.english,
          home: Scaffold(
            body: AddBrokerCustodyExpenseDialog(
              advance: advance,
              isForeignBroker: false,
              defaultWhtSubject: true,
              onSubmit: ({
                required String expenseCategory,
                required double amount,
                required bool isEInvoiceBacked,
                String? eInvoiceUuid,
                String? receiptReference,
                bool whtSubject = false,
                bool vatIncluded = false,
                double vatAmount = 0.0,
                double taxWithholdingRate = 0.0,
                String? notes,
              }) async {},
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Exempt official item - locked to Not Subject'), findsOneWidget);
      expect(find.text('Foreign vendor - locked to Not Subject'), findsNothing);
    });

    testWidgets('#11: AddBrokerCustodyExpenseDialog stays open on backend error', (tester) async {
      const advance = BrokerCustodyAdvanceModel(
        advanceId: 10,
        advanceCode: 'ADV-10',
        importFileId: 95,
        brokerId: 5,
        brokerName: 'Al-Safa',
        advanceAmount: 20000,
        disbursementDate: '2026-12-31',
        paymentMethod: 'BANK_TRANSFER',
        status: 'OPEN',
        settledAmount: 0,
        remainingBalance: 20000,
        expenseItems: [],
      );
      await tester.pumpWidget(
        localizedApp(
          locale: AppLocales.english,
          home: Builder(
            builder: (ctx) => Scaffold(
              body: ElevatedButton(
                onPressed: () => showDialog(
                  context: ctx,
                  builder: (_) => AddBrokerCustodyExpenseDialog(
                    advance: advance,
                    onSubmit: ({
                      required String expenseCategory,
                      required double amount,
                      required bool isEInvoiceBacked,
                      String? eInvoiceUuid,
                      String? receiptReference,
                      bool whtSubject = false,
                      bool vatIncluded = false,
                      double vatAmount = 0.0,
                      double taxWithholdingRate = 0.0,
                      String? notes,
                    }) async {
                      throw _codedError(ApiErrorCode.whtForeignForbidden);
                    },
                  ),
                ),
                child: const Text('Open'),
              ),
            ),
          ),
        ),
      );
      await tester.tap(find.text('Open'));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField).first, '1000');
      await tester.tap(find.text('حفظ واحتساب البند'));
      await tester.pumpAndSettle();

      // Dialog stays open after backend 422 error
      expect(find.byType(AddBrokerCustodyExpenseDialog), findsOneWidget);
      expect(find.text('Withholding tax cannot be applied to a foreign vendor.'), findsOneWidget);
    });

    testWidgets('#3 & #7: CL-05 blocks wht_subject without provider_id, clears stale provider on edit, and rejects vat > amount',
        (tester) async {
      tester.view.physicalSize = const Size(1440, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);

      final domesticPartner = PartnerModel(
        providerId: 12,
        partnerCode: 'ESP-000012',
        partnerName: 'Al-Safa Brokerage',
        partnerType: 'Customs Broker',
        country: 'Egypt',
        isForeign: false,
        whtSubject: true,
      );
      final notifier = _RecordingClearanceNotifier();
      final file = ImportFileModel(
        importFileId: 95,
        importFileCode: 'IMP-2026-R2',
        companyName: 'Delta LLC',
        supplierName: 'Supplier',
        portOfDischarge: 'Alexandria',
        currentModule: 'Phase 7',
        currentStage: 'CL-05',
        progressPercent: 90,
        nextAction: 'CL-05',
        createdAt: '2026-12-31T00:00:00Z',
        updatedAt: '2026-12-31T00:00:00Z',
      );

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            customsClearanceProvider.overrideWith((_) => notifier),
            allPartnersProvider.overrideWith((_) => _StaticPartnersNotifier([domesticPartner])),
          ],
          child: localizedApp(
            locale: AppLocales.english,
            home: Scaffold(body: ClearanceExpensesDialog(file: file)),
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('addClearanceInvoiceBtn')));
      await tester.pumpAndSettle();

      // Enable wht_subject without selecting provider -> inline warning + block submit
      await tester.tap(find.byKey(const Key('invoiceWhtSubjectField')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('invoiceWhtProviderRequiredHint')), findsOneWidget);

      await tester.enterText(find.byKey(const Key('invoiceProviderNameField')), 'Manual Name');
      await tester.enterText(find.byKey(const Key('invoiceNumberField')), 'INV-R2-1');
      await tester.enterText(find.byKey(const Key('invoiceAmountField')), '1000');
      await tester.tap(find.byKey(const Key('saveClearanceInvoiceBtn')));
      await tester.pumpAndSettle();
      expect(notifier.submittedPayloads, isEmpty);

      // Select domestic partner -> clear button appears; editing name away resets wht_subject & provider_id
      await tester.tap(find.byKey(const Key('invoiceProviderPicker')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Al-Safa Brokerage').last);
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('clearInvoiceProviderBtn')), findsOneWidget);

      await tester.enterText(find.byKey(const Key('invoiceProviderNameField')), 'Someone Else');
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('clearInvoiceProviderBtn')), findsNothing);
      final whtAfterEdit = tester.widget<WhtSubjectField>(find.byKey(const Key('invoiceWhtSubjectField')));
      expect(whtAfterEdit.value, isFalse);

      // #7: vat_included with vatAmount > amountEgp is rejected
      await tester.tap(find.byKey(const Key('invoiceVatIncludedCheckbox')));
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const Key('invoiceVatAmountField')), '1500');
      await tester.tap(find.byKey(const Key('saveClearanceInvoiceBtn')));
      await tester.pumpAndSettle();
      expect(notifier.submittedPayloads, isEmpty);
      expect(find.text('Enter a valid non-negative amount'), findsOneWidget);
    });

    testWidgets('#1 & #8: LSI reacts to async partner load via ref.listen and shows backend rate hint', (tester) async {
      tester.view.physicalSize = const Size(1440, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);

      final partnersNotifier = _StaticPartnersNotifier(const []);
      final domesticPartner = PartnerModel(
        providerId: 30,
        partnerCode: 'ESP-000030',
        partnerName: 'Cairo Clearance',
        partnerType: 'Customs Broker',
        country: 'Egypt',
        isForeign: false,
        whtSubject: true,
      );
      final foreignPartner = PartnerModel(
        providerId: 30,
        partnerCode: 'ESP-000030',
        partnerName: 'Cairo Clearance',
        partnerType: 'Shipping Line',
        country: 'China',
        isForeign: true,
        whtSubject: false,
      );

      final initialInv = LogisticsInvoiceModel(
        invoiceId: 50,
        invoiceCode: 'LSI-50',
        shipmentId: 95,
        partnerId: 30,
        partnerType: 'clearance',
        partnerName: 'Cairo Clearance',
        invoiceNumber: 'INV-50',
        invoiceDate: DateTime(2026, 12, 31),
        currency: 'EGP',
        totalAmountFx: 10000,
        exchangeRate: 1.0,
        totalAmountEgp: 10000,
        vatIncluded: false,
        vatAmount: 0,
        whtSubject: true,
        whtDeducted: true,
        whtAmount: 100,
        netPayableEgp: 9900,
        paidAmountEgp: 0,
        remainingAmountEgp: 9900,
        paymentStatus: 'unpaid',
        status: 'draft',
        approvalStatus: 'pending',
        isActive: true,
        createdAt: DateTime(2026, 12, 31),
        createdBy: 'Tester',
        lines: [
          LogisticsInvoiceLineModel(
            lineDescription: 'Service',
            quantity: 1.0,
            unitPriceFx: 10000.0,
            currency: 'EGP',
            amountFx: 10000.0,
            exchangeRate: 1.0,
            amountEgp: 10000.0,
            taxType: 'professional_fee',
            whtRate: 0.0,
            whtAmount: 0.0,
          ),
        ],
      );

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            logisticsInvoicesRepositoryProvider.overrideWithValue(_StubLsiRepository()),
            allPartnersProvider.overrideWith((_) => partnersNotifier),
          ],
          child: localizedApp(
            locale: AppLocales.english,
            home: Scaffold(body: InvoiceFormDialog(initialInvoice: initialInv)),
          ),
        ),
      );
      await tester.pumpAndSettle();

      // #8: backend rate hint shown when taxable line has whtRate == 0.0
      partnersNotifier.state = AsyncValue.data([domesticPartner]);
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('lsiBackendRateHint')), findsOneWidget);

      // #1: when partner profile resolves as foreign, ref.listen locks WHT & zeroes line WHT
      partnersNotifier.state = AsyncValue.data([foreignPartner]);
      await tester.pumpAndSettle();
      final whtField = tester.widget<WhtSubjectField>(find.byKey(const Key('lsiWhtSubjectField')));
      expect(whtField.isForeign, isTrue);
      expect(whtField.value, isFalse);
      expect(find.byKey(const Key('lsiBackendRateHint')), findsNothing);
    });
  });
}

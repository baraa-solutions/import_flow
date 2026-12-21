import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/widgets/widgets.dart';
import 'package:frontend/features/logistics_invoices/models/logistics_invoice_models.dart';
import 'package:frontend/features/logistics_invoices/repositories/logistics_invoices_repository.dart';
import 'package:frontend/features/logistics_invoices/widgets/invoice_form_dialog.dart';
import 'package:frontend/features/logistics_invoices/widgets/invoices_screen/invoice_list_card.dart';

import '../../helpers/localized_app.dart';

class _NullRateHttpAdapter implements HttpClientAdapter {
  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    return ResponseBody.fromString(
      jsonEncode({'currency': 'USD', 'date': '2026-12-21', 'rate': null}),
      200,
      headers: {
        Headers.contentTypeHeader: [Headers.jsonContentType],
      },
    );
  }

  @override
  void close({bool force = false}) {}
}

class _FakeLogisticsRepository extends LogisticsInvoicesRepository {
  double? nextPrefillRate;
  double? nextCbeRate;
  int createCalls = 0;
  int submitCalls = 0;
  int approveCalls = 0;

  _FakeLogisticsRepository({this.nextPrefillRate, this.nextCbeRate})
      : super(Dio());

  @override
  Future<PrefillLinesModel> getPrefillLines(int shipmentId, String partnerType) async {
    return PrefillLinesModel(
      shipmentId: shipmentId,
      partnerType: partnerType,
      currency: 'USD',
      exchangeRate: nextPrefillRate,
      lines: [
        LogisticsInvoiceLineModel(
          lineDescription: 'Ocean Freight',
          lineGroup: 'ocean_freight',
          quantity: 1.0,
          unitPriceFx: 1000.0,
          currency: 'USD',
          amountFx: 1000.0,
          exchangeRate: nextPrefillRate,
          amountEgp: 0.0,
        ),
      ],
    );
  }

  @override
  Future<double?> getCbeExchangeRate(String currency, [String? targetDate]) async {
    return nextCbeRate;
  }

  @override
  Future<PartnerBalanceCardModel> getPartnerBalanceCard(int partnerId) async {
    return PartnerBalanceCardModel(
      partnerId: partnerId,
      partnerName: 'Partner Co.',
      partnerType: 'freight',
      totalInvoicedEgp: 0.0,
      totalPaidEgp: 0.0,
      balanceDueEgp: 0.0,
      openInvoicesCount: 0,
      aging: AgingBucketModel(),
    );
  }

  @override
  Future<LogisticsInvoiceModel> createInvoice(Map<String, dynamic> data) async {
    createCalls++;
    return _sampleInvoice(status: 'draft', exchangeRate: (data['exchange_rate'] as num?)?.toDouble());
  }

  @override
  Future<LogisticsInvoiceModel> submitInvoice(int id) async {
    submitCalls++;
    return _sampleInvoice(status: 'submitted', exchangeRate: 50.0);
  }

  @override
  Future<LogisticsInvoiceModel> approveInvoice(int id) async {
    approveCalls++;
    return _sampleInvoice(status: 'approved', exchangeRate: 50.0);
  }
}

LogisticsInvoiceModel _sampleInvoice({
  required String status,
  required double? exchangeRate,
}) {
  return LogisticsInvoiceModel(
    invoiceId: 99,
    invoiceCode: 'LSI-2026-0099',
    shipmentId: 12,
    partnerId: 5,
    partnerType: 'freight',
    partnerName: 'MSC',
    invoiceNumber: 'MSC-99',
    invoiceDate: DateTime(2026, 12, 21),
    currency: 'USD',
    totalAmountFx: 1000.0,
    exchangeRate: exchangeRate,
    totalAmountEgp: 0.0,
    vatIncluded: false,
    vatAmount: 0.0,
    whtDeducted: false,
    whtAmount: 0.0,
    netPayableEgp: 0.0,
    paidAmountEgp: 0.0,
    remainingAmountEgp: 0.0,
    paymentStatus: 'unpaid',
    status: status,
    approvalStatus: 'pending',
    isActive: true,
    createdAt: DateTime(2026, 12, 21),
    createdBy: 'Tester',
  );
}

void main() {
  group('Logistics Invoices fail-closed null exchange rate', () {
    test('getCbeExchangeRate returns null instead of 1.0 when backend rate is null', () async {
      final dio = Dio()..httpClientAdapter = _NullRateHttpAdapter();
      final repo = LogisticsInvoicesRepository(dio);

      final rate = await repo.getCbeExchangeRate('USD');

      expect(rate, isNull);
    });

    test('fromJson preserves null exchangeRate in line, prefill, and invoice models', () {
      final line = LogisticsInvoiceLineModel.fromJson({
        'line_description': 'Ocean Freight',
        'currency': 'USD',
        'exchange_rate': null,
      });
      final prefill = PrefillLinesModel.fromJson({
        'shipment_id': 1,
        'partner_type': 'freight',
        'currency': 'USD',
        'exchange_rate': null,
        'lines': [
          {'line_description': 'THC', 'currency': 'USD', 'exchange_rate': null},
        ],
      });
      final inv = LogisticsInvoiceModel.fromJson({
        'invoice_id': 1,
        'currency': 'USD',
        'exchange_rate': null,
      });

      expect(line.exchangeRate, isNull);
      expect(prefill.exchangeRate, isNull);
      expect(prefill.lines.single.exchangeRate, isNull);
      expect(inv.exchangeRate, isNull);
    });

    testWidgets('InvoiceFormDialog displays غير متاح and disables Save when rate is null', (tester) async {
      tester.view.physicalSize = const Size(1440, 1000);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);

      final fakeRepo = _FakeLogisticsRepository(nextPrefillRate: null, nextCbeRate: 49.25);

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            logisticsInvoicesRepositoryProvider.overrideWithValue(fakeRepo),
          ],
          child: localizedApp(
            locale: AppLocales.arabic,
            home: const Scaffold(
              body: InvoiceFormDialog(defaultPartnerType: 'freight'),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('غير متاح'), findsWidgets);

      final saveBtn = tester.widget<AppButton>(
        find.widgetWithText(AppButton, 'حفظ الفاتورة'),
      );
      expect(saveBtn.onPressed, isNull);
      expect(fakeRepo.createCalls, 0);

      await tester.tap(find.byIcon(Icons.sync));
      await tester.pumpAndSettle();

      final enabledSaveBtn = tester.widget<AppButton>(
        find.widgetWithText(AppButton, 'حفظ الفاتورة'),
      );
      expect(enabledSaveBtn.onPressed, isNotNull);
    });

    testWidgets('InvoiceListCard blocks submit and approve when FX exchangeRate is null', (tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);

      final fakeRepo = _FakeLogisticsRepository();

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            logisticsInvoicesRepositoryProvider.overrideWithValue(fakeRepo),
          ],
          child: localizedApp(
            locale: AppLocales.arabic,
            home: Scaffold(
              body: Column(
                children: [
                  InvoiceListCard(
                    inv: _sampleInvoice(status: 'draft', exchangeRate: null),
                    isDark: false,
                    onEdit: () {},
                    onPay: (_, __) {},
                  ),
                  InvoiceListCard(
                    inv: _sampleInvoice(status: 'submitted', exchangeRate: null),
                    isDark: false,
                    onEdit: () {},
                    onPay: (_, __) {},
                  ),
                ],
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('1000.00 USD @ غير متاح'), findsNWidgets(2));

      await tester.tap(find.text('ترحيل'));
      await tester.pump();
      expect(fakeRepo.submitCalls, 0);
      expect(find.byType(SnackBar), findsOneWidget);

      await tester.tap(find.text('اعتماد'));
      await tester.pump();
      expect(fakeRepo.approveCalls, 0);
    });
  });
}

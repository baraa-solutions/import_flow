import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/app_localizations_ar.dart';
import 'package:frontend/core/network/api_client.dart';
import 'package:frontend/core/widgets/searchable_dropdown_field.dart';
import 'package:frontend/features/currencies/models/currency_model.dart';
import 'package:frontend/features/financial_settlement/widgets/settlement_form_dialog.dart';
import 'package:frontend/features/import_documentation/widgets/form46_three_column_panel.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/purchase_orders/widgets/po_form/po_form_rate_resolver.dart';

class _TestLocalizationsDelegate extends LocalizationsDelegate<AppLocalizations> {
  const _TestLocalizationsDelegate();

  @override
  bool isSupported(Locale locale) => true;

  @override
  Future<AppLocalizations> load(Locale locale) async => const AppLocalizationsAr();

  @override
  bool shouldReload(covariant _TestLocalizationsDelegate old) => false;
}

class _StubFxAdapter implements HttpClientAdapter {
  final List<RequestOptions> requests = [];
  final List<Map<String, dynamic>> importFilesJson;

  _StubFxAdapter({required this.importFilesJson});

  @override
  void close({bool force = false}) {}

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    requests.add(options);
    final path = options.path;
    Object body;
    if (path.endsWith('/import-files')) {
      body = importFilesJson;
    } else if (path.endsWith('/currencies')) {
      body = [
        {
          'currency_id': 2,
          'currency_code': 'USD',
          'currency_name': 'US Dollar',
          'currency_symbol': r'$',
          'is_base_currency': false,
          'is_active': true,
        },
      ];
    } else if (path.endsWith('/currencies/rate')) {
      final asOf = options.queryParameters['as_of_date']?.toString() ?? '';
      body = {
        'currency_code': 'USD',
        'currency_name': 'US Dollar',
        'rate_type': 'commercial',
        'rate': 49.25,
        'effective_date': '2026-10-10',
        'as_of_date': asOf,
        'rate_id': 11,
        'note_ar': 'السعر التجاري بالبنك المعلن بتاريخ 2026-10-10: 1 USD = 49.2500 ج.م',
      };
    } else {
      body = <dynamic>[];
    }
    return ResponseBody.fromString(
      jsonEncode(body),
      200,
      headers: {Headers.contentTypeHeader: ['application/json']},
    );
  }
}

ImportFileModel _makeImportFile({
  int id = 1,
  String? customsReleasedAt,
  String? form46Date,
}) {
  return ImportFileModel(
    importFileId: id,
    importFileCode: 'IMP-2026-000$id',
    companyName: 'Test Co',
    supplierName: 'Test Supplier',
    customsReleasedAt: customsReleasedAt,
    form46Date: form46Date,
    currentModule: 'STEP_01',
    currentStage: 'Phase 1',
    nextAction: 'Review',
    createdAt: '2026-01-01',
    updatedAt: '2026-01-01',
  );
}

Widget _wrapLocalized(Widget child, {Dio? dio}) {
  final app = MaterialApp(
    locale: const Locale('ar'),
    supportedLocales: const [Locale('ar'), Locale('en')],
    localizationsDelegates: const [
      _TestLocalizationsDelegate(),
      GlobalMaterialLocalizations.delegate,
      GlobalWidgetsLocalizations.delegate,
      GlobalCupertinoLocalizations.delegate,
    ],
    home: Scaffold(body: child),
  );
  if (dio == null) return app;
  return ProviderScope(
    overrides: [dioProvider.overrideWithValue(dio)],
    child: app,
  );
}

void main() {
  group('TASK-CURR-001: resolveSettlementFxAsOfDate', () {
    test('prefers customsReleasedAt and normalizes timestamp to date-only', () {
      final file = _makeImportFile(
        customsReleasedAt: '2026-10-15T14:30:00Z',
        form46Date: '2026-10-01',
      );
      expect(resolveSettlementFxAsOfDate(file), DateTime(2026, 10, 15));
    });

    test('falls back to form46Date when customsReleasedAt is null or empty', () {
      final file = _makeImportFile(
        customsReleasedAt: '  ',
        form46Date: '2026-09-20',
      );
      expect(resolveSettlementFxAsOfDate(file), DateTime(2026, 9, 20));
    });

    test('returns null when neither date is available or valid', () {
      expect(resolveSettlementFxAsOfDate(null), isNull);
      expect(resolveSettlementFxAsOfDate(_makeImportFile()), isNull);
      expect(
        resolveSettlementFxAsOfDate(_makeImportFile(
          customsReleasedAt: 'not-a-date',
          form46Date: '',
        )),
        isNull,
      );
    });
  });

  group('TASK-CURR-001: SettlementFormDialog historical FX lookup', () {
    testWidgets('passes release date as as_of_date and displays note_ar', (tester) async {
      tester.view.physicalSize = const Size(1280, 1400);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      final adapter = _StubFxAdapter(importFilesJson: [
        {
          'import_file_id': 1,
          'import_file_code': 'IMP-2026-0001',
          'company_name': 'Test Co',
          'supplier_name': 'Test Supplier',
          'customs_released_at': '2026-10-15T09:00:00',
          'form46_date': '2026-10-05',
          'current_module': 'STEP_01',
          'current_stage': 'Phase 1',
          'next_action': 'Review',
          'created_at': '2026-01-01',
          'updated_at': '2026-01-01',
        },
      ]);
      final dio = Dio(BaseOptions(baseUrl: 'http://stub'))..httpClientAdapter = adapter;

      await tester.pumpWidget(_wrapLocalized(const SettlementFormDialog(), dio: dio));
      await tester.pumpAndSettle();

      tester
          .widget<SearchableDropdownField<int?>>(find.byKey(const Key('settlementImportFileField')))
          .onChanged!(1);
      await tester.pump();
      tester
          .widget<SearchableDropdownField<String?>>(find.byKey(const Key('settlementCurrencyField')))
          .onChanged!('USD');
      await tester.pumpAndSettle();

      final rateRequests = adapter.requests.where((r) => r.path.endsWith('/currencies/rate')).toList();
      expect(rateRequests, hasLength(1));
      expect(rateRequests.first.queryParameters['code'], 'USD');
      expect(rateRequests.first.queryParameters['rate_type'], 'commercial');
      expect(rateRequests.first.queryParameters['as_of_date'], '2026-10-15');
      expect(
        tester
            .widget<TextFormField>(
              find.descendant(
                of: find.byKey(const Key('settlementRateField')),
                matching: find.byType(TextFormField),
              ),
            )
            .controller!
            .text,
        '49.25',
      );
      expect(
        find.text('السعر التجاري بالبنك المعلن بتاريخ 2026-10-10: 1 USD = 49.2500 ج.م'),
        findsOneWidget,
      );
    });

    testWidgets('skips rate lookup and shows manual notice when file has no date', (tester) async {
      tester.view.physicalSize = const Size(1280, 1400);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      final adapter = _StubFxAdapter(importFilesJson: [
        {
          'import_file_id': 2,
          'import_file_code': 'IMP-2026-0002',
          'company_name': 'Test Co',
          'supplier_name': 'Test Supplier',
          'current_module': 'STEP_01',
          'current_stage': 'Phase 1',
          'next_action': 'Review',
          'created_at': '2026-01-01',
          'updated_at': '2026-01-01',
        },
      ]);
      final dio = Dio(BaseOptions(baseUrl: 'http://stub'))..httpClientAdapter = adapter;

      await tester.pumpWidget(_wrapLocalized(const SettlementFormDialog(), dio: dio));
      await tester.pumpAndSettle();

      tester
          .widget<SearchableDropdownField<int?>>(find.byKey(const Key('settlementImportFileField')))
          .onChanged!(2);
      await tester.pump();
      tester
          .widget<SearchableDropdownField<String?>>(find.byKey(const Key('settlementCurrencyField')))
          .onChanged!('USD');
      await tester.pumpAndSettle();

      expect(adapter.requests.where((r) => r.path.endsWith('/currencies/rate')), isEmpty);
      expect(
        find.text('لا يوجد تاريخ إفراج أو بيان جمركي بالملف المحدد — يرجى إدخال سعر الصرف يدوياً'),
        findsOneWidget,
      );
    });
  });

  group('TASK-CURR-001: PoFormRateResolver local cache localizedNotice', () {
    final currencies = [
      CurrencyModel(
        currencyId: 2,
        currencyCode: 'USD',
        currencyName: 'US Dollar',
        currencySymbol: r'$',
        exchangeRates: [
          ExchangeRateModel(
            rateId: 1,
            currencyId: 2,
            commercialRate: 48.5,
            customsRate: 48.0,
            effectiveDate: '2026-03-01',
          ),
          ExchangeRateModel(
            rateId: 2,
            currencyId: 2,
            commercialRate: 50.25,
            customsRate: 50.0,
            effectiveDate: '2026-06-01',
          ),
        ],
      ),
    ];

    test('local cache hit returns formatted localized noticeAr and noticeEn', () {
      final res = PoFormRateResolver.resolveExchangeRate(
        currencyId: 2,
        currencies: currencies,
        orderDate: DateTime(2026, 4, 15),
      );
      expect(res.hasRate, isTrue);
      expect(res.rateText, '48.5');
      expect(res.dateStr, '2026-03-01');
      expect(
        res.noticeEn,
        'Commercial bank rate effective 2026-03-01: 1 USD = 48.5000 EGP',
      );
      expect(
        res.localizedNotice(false),
        'Commercial bank rate effective 2026-03-01: 1 USD = 48.5000 EGP',
      );
      expect(
        res.noticeAr,
        'السعر التجاري بالبنك المعلن بتاريخ 2026-03-01: 1 USD = 48.5000 ج.م',
      );
      expect(
        res.localizedNotice(true),
        'السعر التجاري بالبنك المعلن بتاريخ 2026-03-01: 1 USD = 48.5000 ج.م',
      );
    });

    test('date before all rates returns hasRate false and null notices', () {
      final res = PoFormRateResolver.resolveExchangeRate(
        currencyId: 2,
        currencies: currencies,
        orderDate: DateTime(2025, 12, 1),
      );
      expect(res.hasRate, isFalse);
      expect(res.noticeEn, isNull);
      expect(res.noticeAr, isNull);
      expect(res.localizedNotice(false), isNull);
      expect(res.dateStr, '2025-12-01');
    });
  });

  group('TASK-CURR-001: Form46ThreeColumnPanel revisedFxRateNote', () {
    testWidgets('renders note under revised FX rate field when present and hides when null', (tester) async {
      tester.view.physicalSize = const Size(1200, 1000);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      const note = 'السعر الجمركي الرسمي المعلن بتاريخ 2026-11-01: 1 USD = 49.5000 ج.م';

      Widget buildPanel(String? fxNote) => _wrapLocalized(
            SingleChildScrollView(
              child: Form46ThreeColumnPanel(
                studyFigures: null,
                appliedTariff: null,
                revisedFxRateCtrl: TextEditingController(text: '49.5000'),
                approvedFreightCtrl: TextEditingController(),
                actualInsuranceCtrl: TextEditingController(),
                dischargeExpensesCtrl: TextEditingController(),
                newCustomsFeesCtrl: TextEditingController(),
                revisedCifCtrl: TextEditingController(),
                revisedDutyCtrl: TextEditingController(),
                revisedVatCtrl: TextEditingController(),
                revisedOtherFeesCtrl: TextEditingController(),
                revisedTotalDutiesCtrl: TextEditingController(),
                onRevisedVariableChanged: () {},
                revisedFxRateNote: fxNote,
                actualCifCtrl: TextEditingController(),
                actualDutyCtrl: TextEditingController(),
                actualVatCtrl: TextEditingController(),
                actualOtherFeesCtrl: TextEditingController(),
                actualTotalDutiesCtrl: TextEditingController(),
                nafezaClaimNoCtrl: TextEditingController(),
                nafezaClaimDateCtrl: TextEditingController(),
                onActualComponentChanged: () {},
                onNafezaDataExtracted: (_) {},
              ),
            ),
          );

      await tester.pumpWidget(buildPanel(note));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('form46RevisedFxRateNote')), findsOneWidget);
      expect(find.text(note), findsOneWidget);

      await tester.pumpWidget(buildPanel(null));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('form46RevisedFxRateNote')), findsNothing);
    });
  });
}

import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:frontend/core/localization/api_error_text.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/app_localizations_ar.dart';
import 'package:frontend/core/localization/app_localizations_en.dart';
import 'package:frontend/core/localization/locale_provider.dart';
import 'package:frontend/core/network/api_client.dart';
import 'package:frontend/features/auth/providers/current_permissions_provider.dart';
import 'package:frontend/features/cargo_insurance/models/cargo_insurance_model.dart';
import 'package:frontend/features/cargo_insurance/providers/cargo_insurance_provider.dart';
import 'package:frontend/features/cargo_insurance/screens/cargo_insurance_screen.dart';
import 'package:frontend/features/cargo_insurance/widgets/insurance_defer_activate_dialog.dart';
import 'package:frontend/features/cargo_shipping/models/cargo_shipping_model.dart';
import 'package:frontend/features/cargo_shipping/providers/cargo_shipping_provider.dart';
import 'package:frontend/features/currencies/models/currency_model.dart';
import 'package:frontend/features/currencies/providers/currencies_provider.dart';
import 'package:frontend/features/external_service_providers/models/partner_model.dart';
import 'package:frontend/features/external_service_providers/providers/partners_provider.dart';
import 'package:frontend/features/freight_booking/models/freight_booking_model.dart';
import 'package:frontend/features/freight_booking/providers/freight_booking_provider.dart';
import 'package:frontend/features/import_companies/models/import_company_model.dart';
import 'package:frontend/features/import_companies/providers/import_companies_provider.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/import_files/providers/import_files_provider.dart';
import 'package:frontend/features/purchase_orders/providers/purchase_orders_provider.dart';

class _MockAdapter implements HttpClientAdapter {
  final ResponseBody Function(RequestOptions options) handler;

  _MockAdapter(this.handler);

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async =>
      handler(options);

  @override
  void close({bool force = false}) {}
}

CargoInsuranceModel _cert(int id, String status, {bool arrived = false, bool alertSent = false}) {
  return CargoInsuranceModel.fromJson({
    'certificate_id': id,
    'certificate_code': 'INS-2026-000$id',
    'import_file_id': 700 + id,
    'insurance_company_name': 'Misr Insurance',
    'insured_entity_name': 'Sorour Logistics',
    'transport_mode': 'OCEAN',
    'port_of_loading': 'Shanghai',
    'port_of_discharge': 'Alexandria',
    'currency': 'USD',
    'exchange_rate': 50.0,
    'invoice_value': 100000.0,
    'freight_cost': 5000.0,
    'cif_value': 105000.0,
    'insured_value': 115500.0,
    'coverage_clause': 'ICC_A',
    'total_payable_premium': 630.0,
    'total_premium_egp': 31500.0,
    'cif_value_egp': 5250000.0,
    'status': status,
    'is_deferred': status == 'DEFERRED',
    'expected_issuance_date': '2026-12-28',
    'deferral_reason': 'Awaiting port arrival',
    'shipment_arrived': arrived,
    'arrival_alert_sent_at': alertSent ? '2026-12-15T10:00:00Z' : null,
    'cif_premium_rate_pct': 0.6,
  });
}

class _FakeInsuranceNotifier extends CargoInsuranceNotifier {
  _FakeInsuranceNotifier(super.dio, List<CargoInsuranceModel> initial) {
    state = AsyncValue.data(initial);
  }

  @override
  Future<void> fetchCertificates({int? importFileId, String? status, String? search}) async {}
}

class _StubImportFiles extends StateNotifier<AsyncValue<List<ImportFileModel>>> implements ImportFilesNotifier {
  _StubImportFiles() : super(const AsyncValue.data([]));
  @override dynamic noSuchMethod(Invocation i) => Future<void>.value();
}

class _StubPartners extends StateNotifier<AsyncValue<List<PartnerModel>>> implements PartnersNotifier {
  _StubPartners() : super(const AsyncValue.data([]));
  @override dynamic noSuchMethod(Invocation i) => Future<void>.value();
}

class _StubCompanies extends StateNotifier<AsyncValue<List<ImportCompanyModel>>> implements ImportCompaniesNotifier {
  _StubCompanies() : super(const AsyncValue.data([]));
  @override dynamic noSuchMethod(Invocation i) => Future<void>.value();
}

class _StubCurrencies extends StateNotifier<AsyncValue<List<CurrencyModel>>> implements CurrenciesNotifier {
  _StubCurrencies() : super(const AsyncValue.data([]));
  @override dynamic noSuchMethod(Invocation i) => Future<void>.value();
}

class _StubShipping extends StateNotifier<AsyncValue<List<CargoShippingModel>>> implements CargoShippingNotifier {
  _StubShipping() : super(const AsyncValue.data([]));
  @override dynamic noSuchMethod(Invocation i) => Future<void>.value();
}

class _StubFreight extends StateNotifier<AsyncValue<List<ShipmentBookingModel>>> implements FreightBookingNotifier {
  _StubFreight() : super(const AsyncValue.data([]));
  @override dynamic noSuchMethod(Invocation i) => Future<void>.value();
}

class _StubPO extends StateNotifier<PurchaseOrdersState> implements PurchaseOrdersNotifier {
  _StubPO() : super(PurchaseOrdersState(purchaseOrders: []));
  @override dynamic noSuchMethod(Invocation i) => Future<void>.value();
}

class _StubLocale extends LocaleNotifier {
  _StubLocale(Locale initial) {
    state = initial;
  }
}

void main() {
  test('W2.4 Cargo Insurance model helpers & AR/EN ApiErrorText codes', () {
    final draft = _cert(1, 'DRAFT');
    final deferredArrived = _cert(2, 'DEFERRED', arrived: true, alertSent: true);
    final issued = _cert(3, 'ISSUED');
    final cancelled = _cert(4, 'CANCELLED');

    expect(draft.canDefer, isTrue);
    expect(draft.canActivate, isFalse);
    expect(deferredArrived.canDefer, isFalse);
    expect(deferredArrived.canActivate, isTrue);
    expect(deferredArrived.hasPendingArrivalAlert, isTrue);
    expect(issued.canDefer, isFalse);
    expect(issued.canActivate, isFalse);
    expect(cancelled.canDefer, isFalse);
    expect(cancelled.canActivate, isFalse);

    final cif = ShipmentCifSummaryModel.fromJson({
      'import_file_id': 702,
      'import_file_code': 'IMP-2026-0702',
      'invoice_value_fc': 100000.0,
      'invoice_currency': 'USD',
      'freight_cost_fc': 5000.0,
      'freight_currency': 'USD',
      'cif_value_target': 105000.0,
      'target_currency': 'USD',
      'cif_value_egp': 5250000.0,
    });
    expect(cif.cifValueTarget, 105000.0);
    expect(cif.cifValueEgp, 5250000.0);

    final fxErr = DioException(
      requestOptions: RequestOptions(path: '/cargo-insurance/defer'),
      response: Response(
        requestOptions: RequestOptions(path: '/cargo-insurance/defer'),
        statusCode: 400,
        data: {
          'detail': {
            'error_code': 'INS_FX_RATE_MISSING',
            'currency': 'EUR',
            'rate_date': '2026-12-15',
            'message': 'FX required',
          },
        },
      ),
    );
    expect(ApiErrorText.of(const AppLocalizationsEn(), fxErr), contains('FX rate'));
    expect(ApiErrorText.of(const AppLocalizationsAr(), fxErr), contains('سعر الصرف'));
  });

  testWidgets('Allowed transitions & post-arrival alert banner in CargoInsuranceScreen (AR)', (tester) async {
    tester.view.physicalSize = const Size(1920, 1080);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(() => tester.view.resetPhysicalSize());

    final dio = Dio();
    dio.httpClientAdapter = _MockAdapter((_) => ResponseBody.fromString('[]', 200));

    final certs = [
      _cert(10, 'DRAFT'),
      _cert(20, 'DEFERRED', arrived: true, alertSent: true),
      _cert(30, 'ISSUED'),
      _cert(40, 'CANCELLED'),
    ];

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          dioProvider.overrideWithValue(dio),
          cargoInsuranceProvider.overrideWith((_) => _FakeInsuranceNotifier(dio, certs)),
          importFilesProvider.overrideWith((_) => _StubImportFiles()),
          partnersProvider.overrideWith((_) => _StubPartners()),
          importCompaniesProvider.overrideWith((_) => _StubCompanies()),
          currenciesProvider.overrideWith((_) => _StubCurrencies()),
          freightBookingProvider.overrideWith((_) => _StubFreight()),
          cargoShippingProvider.overrideWith((_) => _StubShipping()),
          purchaseOrdersProvider.overrideWith((_) => _StubPO()),
          currentPermissionsProvider.overrideWith(
            (_) async => const PermissionSet({'cargo_insurance.view', 'cargo_insurance.manage'}, 'MANAGER'),
          ),
          localeProvider.overrideWith((_) => _StubLocale(const Locale('ar'))),
        ],
        child: const MaterialApp(
          locale: Locale('ar'),
          localizationsDelegates: [
            GlobalMaterialLocalizations.delegate,
            GlobalWidgetsLocalizations.delegate,
            GlobalCupertinoLocalizations.delegate,
          ],
          supportedLocales: [Locale('ar'), Locale('en')],
          home: Directionality(
            textDirection: TextDirection.rtl,
            child: AppLocalizationsProvider(
              locale: Locale('ar'),
              child: CargoInsuranceScreen(),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('deferredArrivalAlertBanner')), findsOneWidget);
    expect(find.byKey(const Key('arrivalAlertActivateBtn')), findsOneWidget);
    expect(find.byKey(const Key('arrivalAlertBadge_20')), findsOneWidget);

    expect(find.byKey(const Key('deferInsuranceBtn_10')), findsOneWidget);
    expect(find.byKey(const Key('activateInsuranceBtn_10')), findsNothing);

    expect(find.byKey(const Key('deferInsuranceBtn_20')), findsNothing);
    expect(find.byKey(const Key('activateInsuranceBtn_20')), findsOneWidget);

    expect(find.byKey(const Key('deferInsuranceBtn_30')), findsNothing);
    expect(find.byKey(const Key('activateInsuranceBtn_30')), findsNothing);
    expect(find.byKey(const Key('deferInsuranceBtn_40')), findsNothing);
    expect(find.byKey(const Key('activateInsuranceBtn_40')), findsNothing);
  });

  testWidgets('Defer & Activate dialogs display CIF, send payload & surface 403/FX error in AR/EN', (tester) async {
    tester.view.physicalSize = const Size(1440, 1000);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(() => tester.view.resetPhysicalSize());

    final captured = <Map<String, dynamic>>[];
    var errorStatus = 0;

    final dio = Dio();
    dio.httpClientAdapter = _MockAdapter((opts) {
      if (opts.path.contains('/shipment-cif/')) {
        return ResponseBody.fromString(
          jsonEncode({
            'import_file_id': 720,
            'import_file_code': 'IMP-2026-0720',
            'invoice_value_fc': 80000.0,
            'invoice_currency': 'USD',
            'freight_cost_fc': 4000.0,
            'freight_currency': 'USD',
            'cif_value_target': 84000.0,
            'target_currency': 'USD',
            'cif_value_egp': 4200000.0,
          }),
          200,
          headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
        );
      }
      if (opts.path.endsWith('/defer') || opts.path.endsWith('/activate')) {
        if (errorStatus == 400) {
          return ResponseBody.fromString(
            jsonEncode({
              'detail': {
                'error_code': 'INS_FX_RATE_MISSING',
                'currency': 'EUR',
                'rate_date': '2026-12-15',
                'message': 'FX missing',
              },
            }),
            400,
            headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
          );
        }
        if (errorStatus == 403) {
          return ResponseBody.fromString(
            jsonEncode({'detail': 'Forbidden'}),
            403,
            headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
          );
        }
        captured.add(Map<String, dynamic>.from(opts.data as Map));
        return ResponseBody.fromString(
          jsonEncode(_cert(20, opts.path.endsWith('/activate') ? 'ISSUED' : 'DEFERRED').toJson()),
          200,
          headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
        );
      }
      return ResponseBody.fromString('[]', 200);
    });

    final deferredCert = _cert(20, 'DEFERRED', arrived: true, alertSent: true);

    Widget buildHost(Locale locale, {CargoInsuranceModel? cert, required bool isActivate}) {
      return ProviderScope(
        key: UniqueKey(),
        overrides: [
          dioProvider.overrideWithValue(dio),
          cargoInsuranceProvider.overrideWith((_) => _FakeInsuranceNotifier(dio, [deferredCert])),
          importFilesProvider.overrideWith((_) => _StubImportFiles()),
          partnersProvider.overrideWith((_) => _StubPartners()),
          currenciesProvider.overrideWith((_) => _StubCurrencies()),
          localeProvider.overrideWith((_) => _StubLocale(locale)),
        ],
        child: AppLocalizationsProvider(
          locale: locale,
          child: MaterialApp(
            locale: locale,
            localizationsDelegates: const [
              GlobalMaterialLocalizations.delegate,
              GlobalWidgetsLocalizations.delegate,
              GlobalCupertinoLocalizations.delegate,
            ],
            supportedLocales: const [Locale('ar'), Locale('en')],
            home: Scaffold(
              body: Builder(
                builder: (ctx) => ElevatedButton(
                  key: const Key('openTestDialogBtn'),
                  onPressed: () => InsuranceDeferActivateDialog.show(
                    ctx,
                    certificate: cert,
                    isActivate: isActivate,
                  ),
                  child: const Text('open'),
                ),
              ),
            ),
          ),
        ),
      );
    }

    // 1) Defer flow in English (LTR): displays CIF summary and sends defer payload
    await tester.pumpWidget(buildHost(
      const Locale('en'),
      cert: _cert(10, 'DRAFT'),
      isActivate: false,
    ));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('openTestDialogBtn')));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('deferredCifSummaryCard')), findsOneWidget);
    await tester.enterText(find.byKey(const Key('deferredReasonField')), 'Vessel still at sea');
    await tester.tap(find.byKey(const Key('confirmDeferInsuranceBtn')));
    await tester.pumpAndSettle();

    expect(captured.length, 1);
    expect(captured.first['deferral_reason'], 'Vessel still at sea');
    expect(captured.first['expected_issuance_date'], isNotNull);

    // 2) Activate flow in Arabic (RTL): displays FX 400 & 403 permission banner cleanly
    errorStatus = 400;
    await tester.pumpWidget(buildHost(
      const Locale('ar'),
      cert: deferredCert,
      isActivate: true,
    ));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('openTestDialogBtn')));
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('confirmActivateDeferredInsuranceBtn')));
    await tester.pumpAndSettle();

    expect(
      find.descendant(
        of: find.byKey(const Key('deferredInsuranceErrorBanner')),
        matching: find.textContaining('سعر الصرف'),
      ),
      findsOneWidget,
    );

    errorStatus = 403;
    await tester.tap(find.byKey(const Key('confirmActivateDeferredInsuranceBtn')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('deferredInsuranceErrorBanner')), findsOneWidget);
  });
}

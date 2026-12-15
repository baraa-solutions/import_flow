import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/locale_provider.dart';
import 'package:frontend/core/network/api_client.dart';
import 'package:frontend/features/auth/models/user_model.dart';
import 'package:frontend/features/auth/providers/auth_provider.dart';
import 'package:frontend/features/auth/providers/current_permissions_provider.dart';
import 'package:frontend/features/import_documentation/widgets/bank_form4/bank_package_checklist_section.dart';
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

class _FakeInsuranceNotifier extends CargoInsuranceNotifier {
  _FakeInsuranceNotifier(super.dio, [List<CargoInsuranceModel> initial = const []]) {
    state = AsyncValue.data(initial);
  }

  @override
  Future<void> fetchCertificates({int? importFileId, String? status, String? search}) async {}
}

class _StubImportFiles extends StateNotifier<AsyncValue<List<ImportFileModel>>> implements ImportFilesNotifier {
  _StubImportFiles() : super(const AsyncValue.data([]));
  @override
  dynamic noSuchMethod(Invocation i) => Future<void>.value();
}

class _StubPartners extends StateNotifier<AsyncValue<List<PartnerModel>>> implements PartnersNotifier {
  _StubPartners() : super(const AsyncValue.data([]));
  @override
  dynamic noSuchMethod(Invocation i) => Future<void>.value();
}

class _StubCurrencies extends StateNotifier<AsyncValue<List<CurrencyModel>>> implements CurrenciesNotifier {
  _StubCurrencies() : super(const AsyncValue.data([]));
  @override
  dynamic noSuchMethod(Invocation i) => Future<void>.value();
}

class _StubLocale extends LocaleNotifier {
  _StubLocale(Locale initial) {
    state = initial;
  }
}

class _StubCompanies extends StateNotifier<AsyncValue<List<ImportCompanyModel>>> implements ImportCompaniesNotifier {
  _StubCompanies() : super(const AsyncValue.data([]));
  @override
  dynamic noSuchMethod(Invocation i) => Future<void>.value();
}

class _StubShipping extends StateNotifier<AsyncValue<List<CargoShippingModel>>> implements CargoShippingNotifier {
  _StubShipping() : super(const AsyncValue.data([]));
  @override
  dynamic noSuchMethod(Invocation i) => Future<void>.value();
}

class _StubFreight extends StateNotifier<AsyncValue<List<ShipmentBookingModel>>> implements FreightBookingNotifier {
  _StubFreight() : super(const AsyncValue.data([]));
  @override
  dynamic noSuchMethod(Invocation i) => Future<void>.value();
}

class _StubPO extends StateNotifier<PurchaseOrdersState> implements PurchaseOrdersNotifier {
  _StubPO() : super(PurchaseOrdersState(purchaseOrders: []));
  @override
  dynamic noSuchMethod(Invocation i) => Future<void>.value();
}

class _StubAuthNotifier extends StateNotifier<AuthState> implements AuthNotifier {
  _StubAuthNotifier(super.state);
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

CargoInsuranceModel _insCert(int id, String status) => CargoInsuranceModel.fromJson({
      'certificate_id': id,
      'certificate_code': 'INS-2026-000$id',
      'import_file_id': 800 + id,
      'insurance_company_name': 'Misr Insurance',
      'insured_entity_name': 'Sorour Logistics',
      'transport_mode': 'OCEAN',
      'port_of_loading': 'Shanghai',
      'port_of_discharge': 'Alexandria',
      'currency': 'USD',
      'status': status,
      'is_deferred': status == 'DEFERRED',
      'arrival_alert_sent_at': status == 'DEFERRED' ? '2026-12-15T10:00:00Z' : null,
    });

void main() {
  testWidgets('Defer dialog rejects missing import_file_id locally in AR & EN without API call', (tester) async {
    tester.view.physicalSize = const Size(1440, 1000);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(() => tester.view.resetPhysicalSize());

    var deferCalls = 0;
    final dio = Dio();
    dio.httpClientAdapter = _MockAdapter((opts) {
      if (opts.path.contains('/defer')) deferCalls++;
      return ResponseBody.fromString(jsonEncode({}), 200);
    });

    Widget buildHost(Locale locale) {
      return ProviderScope(
        key: UniqueKey(),
        overrides: [
          dioProvider.overrideWithValue(dio),
          cargoInsuranceProvider.overrideWith((_) => _FakeInsuranceNotifier(dio)),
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
                  key: const Key('openNewDeferDialogBtn'),
                  onPressed: () => InsuranceDeferActivateDialog.show(ctx, isActivate: false),
                  child: const Text('open'),
                ),
              ),
            ),
          ),
        ),
      );
    }

    // 1) Arabic RTL
    await tester.pumpWidget(buildHost(const Locale('ar')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('openNewDeferDialogBtn')));
    await tester.pumpAndSettle();

    await tester.enterText(find.byKey(const Key('deferredInsurerNameField')), 'شركة مصر للتأمين');
    await tester.enterText(find.byKey(const Key('deferredPremiumField')), '500');
    await tester.tap(find.byKey(const Key('confirmDeferInsuranceBtn')));
    await tester.pumpAndSettle();

    expect(deferCalls, 0);
    expect(find.textContaining('ملف الشحنة مطلوب'), findsWidgets);

    // 2) English LTR
    await tester.pumpWidget(buildHost(const Locale('en')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('openNewDeferDialogBtn')));
    await tester.pumpAndSettle();

    await tester.enterText(find.byKey(const Key('deferredInsurerNameField')), 'Misr Insurance');
    await tester.enterText(find.byKey(const Key('deferredPremiumField')), '500');
    await tester.tap(find.byKey(const Key('confirmDeferInsuranceBtn')));
    await tester.pumpAndSettle();

    expect(deferCalls, 0);
    expect(find.textContaining('Import file is required'), findsWidgets);
  });

  testWidgets('Defer & Activate buttons hidden for cargo_insurance.view only and visible with manage', (tester) async {
    tester.view.physicalSize = const Size(1920, 1080);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(() => tester.view.resetPhysicalSize());

    final dio = Dio();
    dio.httpClientAdapter = _MockAdapter((_) => ResponseBody.fromString('[]', 200));
    final certs = [_insCert(10, 'DRAFT'), _insCert(20, 'DEFERRED')];

    Widget buildScreen(PermissionSet perms) => ProviderScope(
          key: UniqueKey(),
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
            currentPermissionsProvider.overrideWith((_) async => perms),
            localeProvider.overrideWith((_) => _StubLocale(const Locale('ar'))),
          ],
          child: const AppLocalizationsProvider(
            locale: Locale('ar'),
            child: MaterialApp(
              locale: Locale('ar'),
              localizationsDelegates: [
                GlobalMaterialLocalizations.delegate,
                GlobalWidgetsLocalizations.delegate,
                GlobalCupertinoLocalizations.delegate,
              ],
              supportedLocales: [Locale('ar'), Locale('en')],
              home: Directionality(textDirection: TextDirection.rtl, child: CargoInsuranceScreen()),
            ),
          ),
        );

    await tester.pumpWidget(buildScreen(const PermissionSet({'cargo_insurance.view'}, 'ACCOUNTANT')));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('toolbarDeferInsuranceBtn')), findsNothing);
    expect(find.byKey(const Key('deferInsuranceBtn_10')), findsNothing);
    expect(find.byKey(const Key('activateInsuranceBtn_20')), findsNothing);
    expect(find.byKey(const Key('arrivalAlertActivateBtn')), findsNothing);

    await tester.pumpWidget(buildScreen(const PermissionSet({'cargo_insurance.view', 'cargo_insurance.manage'}, 'MANAGER')));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('toolbarDeferInsuranceBtn')), findsOneWidget);
    expect(find.byKey(const Key('deferInsuranceBtn_10')), findsOneWidget);
    expect(find.byKey(const Key('activateInsuranceBtn_20')), findsOneWidget);
    expect(find.byKey(const Key('arrivalAlertActivateBtn')), findsOneWidget);
  });

  testWidgets('BankPackageChecklistSection skips GET without bank_form4.view & gates override by bank_form4.manage',
      (tester) async {
    tester.view.physicalSize = const Size(1440, 1000);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(() => tester.view.resetPhysicalSize());

    var checklistGets = 0;
    final dio = Dio();
    dio.httpClientAdapter = _MockAdapter((opts) {
      if (opts.path.contains('/bank-package/')) checklistGets++;
      return ResponseBody.fromString(
        jsonEncode({
          'import_file_id': 55,
          'import_file_code': 'IMP-2026-0055',
          'status': 'INCOMPLETE',
          'is_complete': false,
          'can_advance_form4': false,
          'swift_compliant': true,
          'missing_items': ['BILL_OF_LADING'],
          'failed_items': [],
          'blocking_reasons': ['BL missing'],
          'package_fingerprint': 'fp-1',
          'items': [
            {'item_code': 'BILL_OF_LADING', 'label_en': 'Bill of Lading', 'status': 'MISSING'},
          ],
        }),
        200,
        headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
      );
    });

    Widget buildSection(PermissionSet perms, Locale locale) => ProviderScope(
          key: UniqueKey(),
          overrides: [
            dioProvider.overrideWithValue(dio),
            currentPermissionsProvider.overrideWith((_) async => perms),
            authProvider.overrideWith((_) => _StubAuthNotifier(AuthState(
                  isAuthenticated: true,
                  token: 'tok',
                  user: UserModel(
                    userId: 1,
                    username: 'mgr',
                    email: 'm@s.com',
                    fullName: 'Mgr',
                    role: perms.roleCode ?? 'OPERATIONS_MANAGER',
                    isActive: true,
                  ),
                ))),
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
              home: const Scaffold(body: SingleChildScrollView(child: BankPackageChecklistSection(importFileId: 55))),
            ),
          ),
        );

    // 1) Missing bank_form4.view => zero GET calls & no-view-permission notice
    await tester.pumpWidget(buildSection(const PermissionSet({'import_documentation.view'}, 'LOGISTICS_OPERATOR'), const Locale('ar')));
    await tester.pumpAndSettle();
    expect(checklistGets, 0);
    expect(find.byKey(const Key('bankPackageNoViewPermissionBanner')), findsOneWidget);
    expect(find.textContaining('لا صلاحية لعرض الحزمة'), findsOneWidget);

    await tester.pumpWidget(buildSection(const PermissionSet({'import_documentation.view'}, 'LOGISTICS_OPERATOR'), const Locale('en')));
    await tester.pumpAndSettle();
    expect(checklistGets, 0);
    expect(find.textContaining('No permission to view bank package'), findsOneWidget);

    // 2) bank_form4.view + canApproveMaterialException WITHOUT bank_form4.manage => GET runs, override button hidden
    await tester.pumpWidget(buildSection(
      const PermissionSet({'bank_form4.view', 'import_documentation.approve', 'smart_checklists.override'}, 'OPERATIONS_MANAGER'),
      const Locale('ar'),
    ));
    await tester.pumpAndSettle();
    expect(checklistGets, 1);
    expect(find.byKey(const Key('bankPackageItem_BILL_OF_LADING')), findsOneWidget);
    expect(find.byKey(const Key('openMaterialExceptionDialogBtn')), findsNothing);

    // 3) Adding bank_form4.manage reveals override button
    await tester.pumpWidget(buildSection(
      const PermissionSet(
        {'bank_form4.view', 'bank_form4.manage', 'import_documentation.approve', 'smart_checklists.override'},
        'OPERATIONS_MANAGER',
      ),
      const Locale('ar'),
    ));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('openMaterialExceptionDialogBtn')), findsOneWidget);
  });
}

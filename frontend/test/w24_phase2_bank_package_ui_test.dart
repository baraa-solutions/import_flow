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
import 'package:frontend/core/network/api_client.dart';
import 'package:frontend/features/auth/models/user_model.dart';
import 'package:frontend/features/auth/providers/auth_provider.dart';
import 'package:frontend/features/auth/providers/current_permissions_provider.dart';
import 'package:frontend/features/import_documentation/models/bank_package_model.dart';
import 'package:frontend/features/import_documentation/models/import_documentation_model.dart';
import 'package:frontend/features/import_documentation/providers/import_documentation_provider.dart';
import 'package:frontend/features/import_documentation/widgets/bank_form4/bank_package_checklist_section.dart';
import 'package:frontend/features/import_documentation/widgets/receive_bank_doc_dialog.dart';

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

class _FakeAuthNotifier extends StateNotifier<AuthState> implements AuthNotifier {
  _FakeAuthNotifier(super.state);

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeBankingDocsNotifier extends BankingDocumentsNotifier {
  _FakeBankingDocsNotifier(super.dio, [super.ref]) {
    state = const AsyncValue.data([]);
  }

  @override
  Future<void> fetchBankingDocuments() async {}
}

Map<String, dynamic> _checklistJson({bool overridden = false}) => {
      'import_file_id': 55,
      'import_file_code': 'IMP-2026-0055',
      'status': overridden ? 'OVERRIDDEN' : 'INCOMPLETE',
      'is_complete': false,
      'can_advance_form4': overridden,
      'swift_compliant': true,
      'missing_items': ['BILL_OF_LADING', 'CERTIFICATE_OF_ORIGIN'],
      'failed_items': ['COMMERCIAL_INVOICE'],
      'blocking_reasons': ['Commercial Invoice total variance 500 USD'],
      'package_fingerprint': 'fp-abc-123',
      'override_info': overridden
          ? {'approved_by': 'ops_mgr', 'reason': 'Urgent bank submission approved'}
          : null,
      'items': [
        {
          'item_code': 'COMMERCIAL_INVOICE',
          'label_en': 'Commercial Invoice',
          'status': 'FAILED',
          'current_version_number': 2,
          'blocking_reason': 'Commercial Invoice total variance 500 USD',
        },
        {
          'item_code': 'BILL_OF_LADING',
          'label_en': 'Bill of Lading',
          'status': 'MISSING',
        },
        {
          'item_code': 'CERTIFICATE_OF_ORIGIN',
          'label_en': 'Certificate of Origin (COO / EUR.1)',
          'status': 'VERSION_STALE',
          'current_version_number': 1,
        },
        {
          'item_code': 'PACKING_LIST',
          'label_en': 'Packing List',
          'status': 'PASSED',
          'current_version_number': 1,
        },
        {
          'item_code': 'SWIFT_COMPLIANCE',
          'label_en': 'SWIFT / Bank Link Readiness',
          'status': 'PASSED',
        },
      ],
    };

Widget _wrap({
  required Widget child,
  required Dio dio,
  required String role,
  required PermissionSet perms,
  Locale locale = const Locale('ar'),
  bool scrollable = true,
}) {
  final dir = locale.languageCode == 'ar' ? TextDirection.rtl : TextDirection.ltr;
  return ProviderScope(
    key: UniqueKey(),
    overrides: [
      dioProvider.overrideWithValue(dio),
      bankingDocumentsProvider.overrideWith((ref) => _FakeBankingDocsNotifier(dio, ref)),
      authProvider.overrideWith(
        (_) => _FakeAuthNotifier(
          AuthState(
            isAuthenticated: true,
            token: 'test-token',
            user: UserModel(
              userId: 1,
              username: 'tester',
              email: 'tester@sorour.com',
              fullName: 'Test User',
              role: role,
              isActive: true,
            ),
          ),
        ),
      ),
      currentPermissionsProvider.overrideWith((_) async => perms),
    ],
    child: MaterialApp(
      locale: locale,
      localizationsDelegates: const [
        GlobalMaterialLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
      ],
      supportedLocales: const [Locale('ar'), Locale('en')],
      home: Scaffold(
        body: Directionality(
          textDirection: dir,
          child: AppLocalizationsProvider(
            locale: locale,
            child: scrollable ? SingleChildScrollView(child: child) : child,
          ),
        ),
      ),
    ),
  );
}

void main() {
  test('localizeBankPackageItemCode handles all backend item_codes, COO_EUR1, and unknown codes', () {
    const ar = AppLocalizationsAr();
    const en = AppLocalizationsEn();

    expect(localizeBankPackageItemCode(ar, 'COMMERCIAL_INVOICE'), ar.bankPackageItemCommercialInvoice);
    expect(localizeBankPackageItemCode(ar, 'BILL_OF_LADING'), ar.bankPackageItemBillOfLading);
    expect(localizeBankPackageItemCode(ar, 'CERTIFICATE_OF_ORIGIN'), ar.bankPackageItemCooEur1);
    expect(localizeBankPackageItemCode(ar, 'COO_EUR1'), ar.bankPackageItemCooEur1);
    expect(localizeBankPackageItemCode(ar, 'PACKING_LIST'), ar.bankPackageItemPackingList);
    expect(localizeBankPackageItemCode(ar, 'SWIFT_COMPLIANCE'), ar.bankPackageItemSwiftCompliance);

    expect(localizeBankPackageItemCode(en, 'CERTIFICATE_OF_ORIGIN'), en.bankPackageItemCooEur1);
    expect(localizeBankPackageItemCode(en, 'COO_EUR1'), en.bankPackageItemCooEur1);
    expect(localizeBankPackageItemCode(ar, 'CUSTOM_INSPECTION_REPORT'), 'Custom Inspection Report');
    expect(localizeBankPackageItemCode(en, '  extra_doc_check  '), 'Extra Doc Check');
    expect(localizeBankPackageItemCode(ar, ''), '-');
  });

  test('BankPackageIncompleteDetail parses backend error_code and localizes AR/EN', () {
    final err = DioException(
      requestOptions: RequestOptions(path: '/bank-form4/55/advance'),
      response: Response(
        requestOptions: RequestOptions(path: '/bank-form4/55/advance'),
        statusCode: 400,
        data: {
          'detail': {
            'error_code': 'BANK_PACKAGE_INCOMPLETE',
            'missing_items': ['BILL_OF_LADING', 'CERTIFICATE_OF_ORIGIN'],
            'failed_items': ['COMMERCIAL_INVOICE'],
            'blocking_reasons': ['Missing BL', 'Invoice mismatch'],
          },
        },
      ),
    );

    final parsed = BankPackageIncompleteDetail.tryParse(err);
    expect(parsed, isNotNull);
    expect(parsed!.missingItems, ['BILL_OF_LADING', 'CERTIFICATE_OF_ORIGIN']);
    expect(parsed.failedItems, ['COMMERCIAL_INVOICE']);
    expect(ApiErrorText.of(const AppLocalizationsEn(), err), contains('incomplete'));
    expect(ApiErrorText.of(const AppLocalizationsAr(), err), contains('حزمة'));
  });

  testWidgets('Permission show/hide, AR+EN rendering, empty reason guard, success & 403', (tester) async {
    tester.view.physicalSize = const Size(1440, 1000);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(() => tester.view.resetPhysicalSize());

    var overrideApproved = false;
    var overrideStatusCode = 200;
    var overrideCalls = 0;

    final dio = Dio();
    dio.httpClientAdapter = _MockAdapter((opts) {
      if (opts.path.endsWith('/bank-package/55')) {
        return ResponseBody.fromString(
          jsonEncode(_checklistJson(overridden: overrideApproved)),
          200,
          headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
        );
      }
      if (opts.path.endsWith('/bank-package/55/override')) {
        overrideCalls++;
        if (overrideStatusCode == 403) {
          return ResponseBody.fromString(
            jsonEncode({'detail': 'Manager override requires higher authority'}),
            403,
            headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
          );
        }
        overrideApproved = true;
        return ResponseBody.fromString(
          jsonEncode(_checklistJson(overridden: true)),
          200,
          headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
        );
      }
      return ResponseBody.fromString('{}', 200);
    });

    // 1) Unauthorized user (LOGISTICS_OPERATOR) cannot see exception button
    await tester.pumpWidget(_wrap(
      dio: dio,
      role: 'LOGISTICS_OPERATOR',
      perms: const PermissionSet({'bank_form4.view', 'bank_form4.manage'}, 'LOGISTICS_OPERATOR'),
      child: const BankPackageChecklistSection(importFileId: 55),
    ));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('bankPackageItem_COMMERCIAL_INVOICE')), findsOneWidget);
    expect(find.byKey(const Key('bankPackageItem_BILL_OF_LADING')), findsOneWidget);
    expect(find.byKey(const Key('openMaterialExceptionDialogBtn')), findsNothing);
    expect(find.byKey(const Key('materialExceptionNoAuthorityHint')), findsOneWidget);

    // 2) Authorized OPERATIONS_MANAGER in English (LTR): empty reason blocked -> then 403 error
    overrideStatusCode = 403;
    await tester.pumpWidget(_wrap(
      dio: dio,
      role: 'OPERATIONS_MANAGER',
      perms: const PermissionSet(
        {'bank_form4.view', 'bank_form4.manage', 'import_documentation.approve', 'smart_checklists.override'},
        'OPERATIONS_MANAGER',
      ),
      locale: const Locale('en'),
      child: const BankPackageChecklistSection(importFileId: 55),
    ));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('openMaterialExceptionDialogBtn')), findsOneWidget);
    await tester.tap(find.byKey(const Key('openMaterialExceptionDialogBtn')));
    await tester.pumpAndSettle();

    // Empty reason must NOT submit
    await tester.tap(find.byKey(const Key('materialExceptionSubmitBtn')));
    await tester.pumpAndSettle();
    expect(overrideCalls, 0);

    // Non-empty reason with 403 shows error banner inside MaterialExceptionDialog
    await tester.enterText(find.byKey(const Key('materialExceptionReasonField')), 'Urgent override');
    await tester.tap(find.byKey(const Key('materialExceptionSubmitBtn')));
    await tester.pumpAndSettle();
    expect(overrideCalls, 1);
    expect(find.byKey(const Key('materialExceptionErrorBanner')), findsOneWidget);

    // 3) Success override transitions checklist to OVERRIDDEN banner in Arabic
    overrideStatusCode = 200;
    await tester.tap(find.byKey(const Key('materialExceptionSubmitBtn')));
    await tester.pumpAndSettle();
    expect(overrideCalls, 2);
    expect(find.byKey(const Key('materialExceptionApprovedBanner')), findsOneWidget);
    expect(find.textContaining('ops_mgr'), findsOneWidget);
  });

  testWidgets('ReceiveBankDocDialog displays BANK_PACKAGE_INCOMPLETE missing items cleanly', (tester) async {
    tester.view.physicalSize = const Size(1440, 1000);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(() => tester.view.resetPhysicalSize());

    final dio = Dio();
    dio.httpClientAdapter = _MockAdapter((opts) {
      if (opts.path.endsWith('/bank-package/55')) {
        return ResponseBody.fromString(
          jsonEncode(_checklistJson()),
          200,
          headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
        );
      }
      if (opts.path.contains('/banking-documents/9/receive')) {
        return ResponseBody.fromString(
          jsonEncode({
            'detail': {
              'error_code': 'BANK_PACKAGE_INCOMPLETE',
              'message': 'Bank package incomplete for Form 4 advance',
              'missing_items': ['BILL_OF_LADING', 'CERTIFICATE_OF_ORIGIN'],
              'failed_items': ['COMMERCIAL_INVOICE'],
              'blocking_reasons': ['Bill of Lading is missing'],
            },
          }),
          400,
          headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
        );
      }
      return ResponseBody.fromString('{}', 200);
    });

    final doc = BankingDocumentModel(
      bankDocId: 9,
      bankDocCode: 'F4-2026-0009',
      docType: 'Form 4',
      importFileId: 55,
      bankName: 'National Bank of Egypt',
      docReferenceNumber: 'REF-55',
      amount: 50000,
      issueDate: '2026-12-10',
      status: 'Requested',
      createdAt: '2026-12-10T10:00:00Z',
      updatedAt: '2026-12-10T10:00:00Z',
    );

    await tester.pumpWidget(_wrap(
      dio: dio,
      role: 'OPERATIONS_MANAGER',
      perms: const PermissionSet(
        {'bank_form4.view', 'bank_form4.manage', 'import_documentation.approve', 'smart_checklists.override'},
        'OPERATIONS_MANAGER',
      ),
      scrollable: false,
      child: ReceiveBankDocDialog(doc: doc, onSubmitted: () {}),
    ));
    await tester.pumpAndSettle();

    await tester.tap(find.text('توثيق وربط بالشحنة'));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('bankPackageIncompletePanel')), findsOneWidget);
    expect(find.byKey(const Key('bankPackageMissingItemsText')), findsOneWidget);
    expect(find.byKey(const Key('bankPackageFailedItemsText')), findsOneWidget);
    expect(find.byKey(const Key('openMaterialExceptionDialogBtn')), findsOneWidget);
  });
}

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/locale_provider.dart';
import 'package:frontend/core/services/file_save_helper.dart';
import 'package:frontend/features/auth/providers/current_permissions_provider.dart';
import 'package:frontend/features/document_validity/models/document_validity_models.dart';
import 'package:frontend/features/document_validity/providers/document_validity_provider.dart';
import 'package:frontend/features/document_validity/screens/document_validity_report_screen.dart';
import 'package:frontend/features/document_validity/screens/document_validity_rules_screen.dart';
import 'package:frontend/features/document_validity/services/document_validity_service.dart';

class _FakeLocaleNotifier extends StateNotifier<Locale> implements LocaleNotifier {
  _FakeLocaleNotifier(super.state);

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeDocumentValidityService extends DocumentValidityService {
  _FakeDocumentValidityService() : super(Dio());

  @override
  Future<List<DocumentValidityRuleModel>> getRules({
    bool includeInactive = false,
    CancelToken? cancelToken,
  }) async {
    return const [
      DocumentValidityRuleModel(
        ruleId: 1,
        ruleCode: 'ACID_VALIDITY',
        documentType: 'ACID',
        ruleNameAr: 'صلاحية رقم ACID',
        ruleNameEn: 'ACID Validity',
        validityMonths: 6,
        warningDaysBefore: 14,
        sourceReference: 'Nafeza Portal',
        effectiveDate: null,
        verificationStatus: 'TEMPORARY',
      ),
      DocumentValidityRuleModel(
        ruleId: 2,
        ruleCode: 'COO_GAFTA',
        documentType: 'COO',
        ruleNameAr: 'شهادة المنشأ جافتا',
        ruleNameEn: 'GAFTA CoO',
        validityDays: 90,
        warningDaysBefore: 15,
        sourceReference: 'GAFTA Official Circular',
        effectiveDate: '2025-01-01',
        verificationStatus: 'CONFIRMED',
      ),
    ];
  }

  @override
  Future<List<GaftaMemberCountryModel>> getGaftaMembers({
    bool includeInactive = false,
    CancelToken? cancelToken,
  }) async {
    return const [
      GaftaMemberCountryModel(id: 1, countryCode: 'JO', countryNameAr: 'الأردن', countryNameEn: 'Jordan', applicationStatus: 'APPLIED', effectiveDate: '2005-01-01', source: 'Ministry Decree', ruleStatus: 'CONFIRMED'),
      GaftaMemberCountryModel(id: 2, countryCode: 'SY', countryNameAr: 'سوريا', countryNameEn: 'Syria', applicationStatus: 'APPLIED', source: 'News Report', sourceTag: 'المصدر خبري', ruleStatus: 'TEMPORARY'),
      GaftaMemberCountryModel(id: 3, countryCode: 'DZ', countryNameAr: 'الجزائر', countryNameEn: 'Algeria', applicationStatus: 'APPLIED', source: 'Press Notice', sourceTag: 'المصدر خبري', ruleStatus: 'TEMPORARY'),
      GaftaMemberCountryModel(id: 4, countryCode: 'PS', countryNameAr: 'فلسطين', countryNameEn: 'Palestine', applicationStatus: 'SPECIAL_TREATMENT', ruleStatus: 'TEMPORARY'),
      GaftaMemberCountryModel(id: 5, countryCode: 'MR', countryNameAr: 'موريتانيا', countryNameEn: 'Mauritania', applicationStatus: 'NOT_APPLIED', ruleStatus: 'TEMPORARY'),
    ];
  }

  @override
  Future<DocumentValidityReportModel> getReport({
    String? status,
    String? documentType,
    String? search,
    CancelToken? cancelToken,
  }) async {
    return const DocumentValidityReportModel(
      summary: DocumentValidityReportSummaryModel(
        total: 10,
        valid: 4,
        expiringSoon: 2,
        expired: 1,
        missingDate: 2,
        unspecifiedLegacyInspection: 1,
      ),
      items: [
        DocumentValidityReportItemModel(
          importFileId: 1,
          importFileCode: 'IMP-2026-001',
          documentType: 'COO',
          documentNumber: 'EUR1-998',
          stageCode: 'STEP_08_COO',
          referenceDate: '2026-06-10',
          expiryDate: '2026-10-10',
          daysRemaining: 7,
          validityStatus: 'EXPIRING_SOON',
          originatingRequestCode: null,
          isLegacyUnlinkedInspection: false,
          verificationStatus: 'CONFIRMED',
          warnings: [],
        ),
        DocumentValidityReportItemModel(
          importFileId: 2,
          importFileCode: 'IMP-2026-002',
          documentType: 'INSPECTION',
          documentNumber: 'INS-OLD-01',
          stageCode: 'STEP_11_INSPECTION',
          referenceDate: null,
          expiryDate: null,
          daysRemaining: null,
          validityStatus: 'MISSING_DATE',
          originatingRequestCode: 'غير محدد',
          isLegacyUnlinkedInspection: true,
          verificationStatus: null,
          warnings: ['جلسة فحص قديمة غير مرتبطة بطلب فحص أصلي (غير محدد).'],
        ),
      ],
    );
  }

  @override
  Future<List<int>> exportReportBytes({
    String? status,
    String? documentType,
    String? search,
  }) async =>
      const [80, 75, 3, 4];
}

Widget _wrapScreen({
  required Widget child,
  required PermissionSet perms,
  Locale locale = const Locale('ar'),
}) {
  return ProviderScope(
    overrides: [
      documentValidityServiceProvider.overrideWithValue(_FakeDocumentValidityService()),
      currentPermissionsProvider.overrideWith((ref) async => perms),
      localeProvider.overrideWith((ref) => _FakeLocaleNotifier(locale)),
    ],
    child: MaterialApp(
      locale: locale,
      home: AppLocalizationsProvider(
        locale: locale,
        child: child,
      ),
    ),
  );
}

void main() {
  test('Export filename matches standard format "Document Validity - ALL.xlsx"', () {
    final name = FileSaveHelper.buildExportFileName(
      stageName: 'Document Validity',
      importFileNameOrCode: 'ALL',
      extension: 'xlsx',
    );
    expect(name, 'Document Validity - ALL.xlsx');
  });

  testWidgets('Screen 91 shows Rules & GAFTA tabs, badges, null dates, and gates edits',
      (tester) async {
    tester.view.physicalSize = const Size(1366, 768);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    // Without master_data.edit: Add button is hidden
    await tester.pumpWidget(
      _wrapScreen(
        child: const DocumentValidityRulesScreen(),
        perms: const PermissionSet({'master_data.view'}),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('ACID_VALIDITY'), findsOneWidget);
    expect(find.text('TEMPORARY'), findsOneWidget);
    expect(find.text('CONFIRMED'), findsOneWidget);
    expect(find.text('—'), findsOneWidget);
    expect(find.text('إضافة قاعدة'), findsNothing);

    // Switch to GAFTA tab
    await tester.tap(find.text('دول اتفاقية جافتا'));
    await tester.pumpAndSettle();

    expect(find.text('APPLIED'), findsNWidgets(3));
    expect(find.text('SPECIAL_TREATMENT'), findsOneWidget);
    expect(find.text('NOT_APPLIED'), findsOneWidget);
    // SY & DZ both show "المصدر خبري" from sourceTag (matching backend seed)
    expect(find.text('المصدر خبري'), findsNWidgets(2));
    expect(find.text('CoO+RoO'), findsWidgets);
    expect(find.textContaining('تحذير المناطق الحرة'), findsOneWidget);
    expect(find.text('—'), findsWidgets);
  });

  testWidgets('Screen 91 shows Add Rule button when master_data.edit granted',
      (tester) async {
    tester.view.physicalSize = const Size(1366, 768);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      _wrapScreen(
        child: const DocumentValidityRulesScreen(),
        perms: const PermissionSet({'master_data.view', 'master_data.edit'}),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('إضافة قاعدة'), findsOneWidget);
  });

  testWidgets('Screen 92 shows KPI strip, "غير محدد" legacy label, and hides export without permission',
      (tester) async {
    tester.view.physicalSize = const Size(1366, 768);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      _wrapScreen(
        child: const DocumentValidityReportScreen(),
        perms: const PermissionSet({'reports.view'}),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('10'), findsOneWidget);
    expect(find.text('4'), findsOneWidget);
    expect(find.text('EUR1-998'), findsOneWidget);
    expect(find.text('2026-06-10'), findsOneWidget);
    expect(find.text('STEP_11_INSPECTION'), findsOneWidget);
    expect(find.text('غير محدد'), findsWidgets);
    expect(find.text('TEMPORARY'), findsNothing);
    expect(find.text('1 تنبيه'), findsOneWidget);
    expect(find.text('تصدير إكسل'), findsNothing);

    // Open status dropdown and verify dead UNSPECIFIED option is removed
    await tester.tap(find.text('ALL'));
    await tester.pumpAndSettle();
    expect(find.text('UNSPECIFIED'), findsNothing);
    expect(find.text('MISSING_DATE'), findsWidgets);
    expect(find.text('EXPIRING_SOON'), findsWidgets);
    expect(find.text('EXPIRED'), findsWidgets);
    expect(find.text('VALID'), findsWidgets);
  });

  test('DocumentValidityReportItemModel.fromJson strictly matches backend contract', () {
    final linked = DocumentValidityReportItemModel.fromJson({
      'import_file_id': 1,
      'import_file_code': 'IF-DV-001',
      'document_type': 'INSPECTION',
      'document_number': 'INSP-001',
      'stage_code': 'STEP_11_INSPECTION',
      'reference_date': '2026-06-10',
      'expiry_date': '2026-10-10',
      'days_remaining': 7,
      'validity_status': 'EXPIRING_SOON',
      'originating_request_code': 'IR-DV-2026-01',
      'is_legacy_unlinked_inspection': false,
      'verification_status': 'CONFIRMED',
      'warnings': ['warn one', 'warn two'],
    });
    expect(linked.importFileId, 1);
    expect(linked.importFileCode, 'IF-DV-001');
    expect(linked.documentType, 'INSPECTION');
    expect(linked.documentNumber, 'INSP-001');
    expect(linked.stageCode, 'STEP_11_INSPECTION');
    expect(linked.referenceDate, '2026-06-10');
    expect(linked.referenceDateDisplay, '2026-06-10');
    expect(linked.expiryDate, '2026-10-10');
    expect(linked.daysRemaining, 7);
    expect(linked.validityStatus, 'EXPIRING_SOON');
    expect(linked.originatingRequestCode, 'IR-DV-2026-01');
    expect(linked.isLegacyUnlinkedInspection, isFalse);
    expect(linked.verificationStatus, 'CONFIRMED');
    expect(linked.warnings, ['warn one', 'warn two']);

    // Legacy unlinked inspection with stage_code populated and null verification_status
    final legacy = DocumentValidityReportItemModel.fromJson({
      'import_file_id': 2,
      'import_file_code': 'IF-DV-002',
      'document_type': 'INSPECTION',
      'document_number': 'INSP-OLD',
      'stage_code': 'STEP_11_INSPECTION',
      'reference_date': null,
      'expiry_date': null,
      'days_remaining': null,
      'validity_status': 'MISSING_DATE',
      'originating_request_code': 'غير محدد',
      'is_legacy_unlinked_inspection': true,
      'verification_status': null,
      'warnings': ['جلسة فحص قديمة غير مرتبطة بطلب فحص أصلي (غير محدد).'],
    });
    expect(legacy.stageDisplay, 'STEP_11_INSPECTION');
    expect(legacy.isLegacyUnlinkedInspection, isTrue);
    expect(legacy.originatingRequestDisplay, 'غير محدد');
    expect(legacy.verificationStatus, isNull);
    expect(legacy.verificationStatusDisplay, '—');
    expect(legacy.referenceDate, isNull);
    expect(legacy.warnings, hasLength(1));

    // stage_code null must NOT infer isLegacyUnlinkedInspection; issue_date must NOT map to referenceDate
    final nonLegacyNoStage = DocumentValidityReportItemModel.fromJson({
      'document_type': 'COO',
      'stage_code': null,
      'issue_date': '2026-01-01',
      'validity_status': 'MISSING_DATE',
      'is_legacy_unlinked_inspection': false,
      'verification_status': null,
    });
    expect(nonLegacyNoStage.isLegacyUnlinkedInspection, isFalse);
    expect(nonLegacyNoStage.referenceDate, isNull);
    expect(nonLegacyNoStage.referenceDateDisplay, '—');
    expect(nonLegacyNoStage.verificationStatus, isNull);
    expect(nonLegacyNoStage.verificationStatusDisplay, '—');
    expect(nonLegacyNoStage.stageDisplay, '—');
  });

  test('GaftaMemberCountryModel.isNewsSource depends solely on sourceTag', () {
    Map<String, dynamic> gaftaJson(int id, String code, String ar, String en,
            String? sourceTag, String ruleStatus) =>
        {
          'id': id,
          'country_code': code,
          'country_name_ar': ar,
          'country_name_en': en,
          'application_status': 'APPLIED',
          'source_tag': sourceTag,
          'rule_status': ruleStatus,
        };
    final syWithNewsTag = GaftaMemberCountryModel.fromJson(
        gaftaJson(1, 'SY', 'سوريا', 'Syria', 'المصدر خبري', 'TEMPORARY'));
    final dzWithNewsTag = GaftaMemberCountryModel.fromJson(
        gaftaJson(2, 'DZ', 'الجزائر', 'Algeria', 'المصدر خبري', 'TEMPORARY'));
    final syVerified = GaftaMemberCountryModel.fromJson(
        gaftaJson(1, 'SY', 'سوريا', 'Syria', null, 'CONFIRMED'));
    final dzVerified = GaftaMemberCountryModel.fromJson(
        gaftaJson(2, 'DZ', 'الجزائر', 'Algeria', null, 'CONFIRMED'));
    expect(syWithNewsTag.isNewsSource, isTrue);
    expect(dzWithNewsTag.isNewsSource, isTrue);
    expect(syVerified.isNewsSource, isFalse);
    expect(dzVerified.isNewsSource, isFalse);
  });

  testWidgets('Screen 92 shows Export Excel button when reports.export granted',
      (tester) async {
    tester.view.physicalSize = const Size(1366, 768);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      _wrapScreen(
        child: const DocumentValidityReportScreen(),
        perms: const PermissionSet({'reports.view', 'reports.export'}),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('تصدير إكسل'), findsOneWidget);
  });
}

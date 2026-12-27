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
      GaftaMemberCountryModel(
        id: 1,
        countryCode: 'JO',
        countryNameAr: 'الأردن',
        countryNameEn: 'Jordan',
        applicationStatus: 'APPLIED',
        effectiveDate: '2005-01-01',
        source: 'Ministry Decree',
        ruleStatus: 'CONFIRMED',
        freeZoneWarning: true,
        requiresArabCooAndRoo: true,
      ),
      GaftaMemberCountryModel(
        id: 2,
        countryCode: 'SY',
        countryNameAr: 'سوريا',
        countryNameEn: 'Syria',
        applicationStatus: 'SPECIAL_TREATMENT',
        effectiveDate: null,
        source: 'News Report',
        sourceTag: 'المصدر خبري',
        ruleStatus: 'TEMPORARY',
        freeZoneWarning: true,
        requiresArabCooAndRoo: true,
      ),
      GaftaMemberCountryModel(
        id: 3,
        countryCode: 'DZ',
        countryNameAr: 'الجزائر',
        countryNameEn: 'Algeria',
        applicationStatus: 'NOT_APPLIED',
        effectiveDate: null,
        source: 'Press Notice',
        ruleStatus: 'TEMPORARY',
        freeZoneWarning: true,
        requiresArabCooAndRoo: true,
      ),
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
          itemKey: 'doc_1',
          documentType: 'ACID',
          documentNumber: '1234567890123456789',
          title: 'ACID Request #1',
          importFileCode: 'IMP-2026-001',
          stageCode: 'PHASE_2',
          issueDate: '2026-01-01',
          expiryDate: '2026-07-01',
          daysRemaining: 45,
          validityStatus: 'VALID',
          verificationStatus: 'CONFIRMED',
        ),
        DocumentValidityReportItemModel(
          itemKey: 'ins_legacy_1',
          documentType: 'INSPECTION',
          documentNumber: 'INS-OLD-01',
          title: 'Legacy Inspection Record',
          importFileCode: null,
          stageCode: null,
          issueDate: null,
          expiryDate: null,
          daysRemaining: null,
          validityStatus: 'UNSPECIFIED',
          verificationStatus: 'TEMPORARY',
          isLegacyUnlinkedInspection: true,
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

    expect(find.text('APPLIED'), findsOneWidget);
    expect(find.text('SPECIAL_TREATMENT'), findsOneWidget);
    expect(find.text('NOT_APPLIED'), findsOneWidget);
    // SY & DZ both show "المصدر خبري"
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
    expect(find.text('غير محدد'), findsWidgets);
    expect(find.text('تصدير إكسل'), findsNothing);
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

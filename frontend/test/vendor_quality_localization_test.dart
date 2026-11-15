import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/app_localizations_ar.dart';
import 'package:frontend/core/localization/app_localizations_en.dart';
import 'package:frontend/features/vendor_quality/vendor_quality_provider.dart';
import 'package:frontend/features/vendor_quality/vendor_quality_screen.dart';
import 'package:frontend/features/vendor_quality/widgets/new_vendor_assessment_dialog.dart';

void main() {
  group('Vendor Quality Localization & Anti-Stacking Parity', () {
    const ar = AppLocalizationsAr();
    const en = AppLocalizationsEn();

    test('AR getters must contain non-empty strings and no English stacking parentheses', () {
      expect(ar.vendorQualityTitle, 'فحص ما قبل الشحن وتقييم أداء الموردين');
      expect(ar.vendorQualitySubtitle, isNotEmpty);
      expect(ar.vendorQualityTabScorecards, 'بطاقات تقييم أداء الموردين');
      expect(ar.vendorQualityTabPsi, 'تقارير فحص ما قبل الشحن');
      expect(ar.vendorQualityTabHistoricalRanking, 'التصنيف التاريخي للموردين');
      expect(ar.vendorQualityTabPrecedents, 'سجل السوابق الجمركية والمطابقة');
      expect(ar.vendorQualityGateTitle, 'نتيجة الفحص الآلي لإلزامية التفتيش');
      expect(ar.vendorQualityNewAssessmentBtn, 'تسجيل تقرير فحص جديد');
      expect(ar.vendorQualityRefreshBtn, 'تحديث');

      // Check anti-stacking: AR must not contain bilingual stacking like (SGS) or (Pre-Shipment)
      expect(ar.vendorAssessmentAgencySgs.contains('SGS'), isFalse);
      expect(ar.vendorAssessmentAgencyBureauVeritas.contains('Bureau'), isFalse);
      expect(ar.vendorAssessmentAgencyCotecna.contains('Cotecna'), isFalse);
      expect(ar.vendorAssessmentAgencyTuv.contains('TUV'), isFalse);
      expect(ar.vendorAssessmentAgencyIntertek.contains('Intertek'), isFalse);
      expect(ar.vendorAssessmentAgencyInternalQa.contains('Internal'), isFalse);
    });

    test('EN getters must contain pure English strings and Title Case where appropriate', () {
      expect(en.vendorQualityTitle, 'Pre-Shipment Inspection & Vendor Quality');
      expect(en.vendorQualitySubtitle, isNotEmpty);
      expect(en.vendorQualityTabScorecards, 'Vendor Scorecards');
      expect(en.vendorQualityTabPsi, 'Pre-Shipment Inspection Reports');
      expect(en.vendorQualityTabHistoricalRanking, 'Historical Vendor Ranking');
      expect(en.vendorQualityTabPrecedents, 'Import Precedents Hub');
      expect(en.vendorQualityGateTitle, 'Automated Inspection Feasibility Gate');
      expect(en.vendorQualityNewAssessmentBtn, 'New Assessment Report');
      expect(en.vendorQualityRefreshBtn, 'Refresh');

      // Pure English check: No Arabic characters in English translations
      final arabicRegex = RegExp(r'[\u0600-\u06FF]');
      expect(arabicRegex.hasMatch(en.vendorQualityTitle), isFalse);
      expect(arabicRegex.hasMatch(en.vendorQualitySubtitle), isFalse);
      expect(arabicRegex.hasMatch(en.vendorQualityTabScorecards), isFalse);
      expect(arabicRegex.hasMatch(en.vendorQualityTabPsi), isFalse);
      expect(arabicRegex.hasMatch(en.vendorQualityTabHistoricalRanking), isFalse);
      expect(arabicRegex.hasMatch(en.vendorAssessmentAgencySgs), isFalse);
      expect(arabicRegex.hasMatch(en.vendorAssessmentSubmitBtn), isFalse);
      expect(arabicRegex.hasMatch(en.psiUploadDialogTitle), isFalse);
      expect(arabicRegex.hasMatch(en.vendorRankingEmpty), isFalse);
      expect(arabicRegex.hasMatch(en.vendorScorecardPillarQuality), isFalse);
    });
  });

  group('Vendor Quality Widget Rendering', () {
    Widget createTestApp(Locale locale, Widget child) {
      return ProviderScope(
        overrides: [
          vendorQualityProvider.overrideWith((ref) async => <VendorQualityModel>[
            const VendorQualityModel(
              id: 1,
              assessmentCode: 'VQA-2026-001',
              vendorName: 'Global Glass Co',
              inspectionAgency: 'SGS',
              overallVendorRating: 92.5,
              ratingGrade: 'A',
              qualityScore: 95.0,
              deliveryTimelinessScore: 90.0,
              documentationAccuracyScore: 95.0,
              complianceScore: 90.0,
              psiResult: 'PASSED',
              psiCertificateNumber: 'CERT-998877',
              inspectionDate: '2026-11-01',
              defectsCount: 0,
              criticalDefectsCount: 0,
              correctiveActionRequired: false,
              createdAt: '2026-11-01T10:00:00Z',
            ),
          ]),
          vendorRankingsProvider.overrideWith((ref) async => <VendorRankingModel>[
            const VendorRankingModel(
              vendorName: 'Global Glass Co',
              inspectionsCount: 5,
              passedCount: 5,
              failedCount: 0,
              avgQualityScore: 94.0,
              avgDeliveryTimeliness: 91.0,
              avgDocumentationAccuracy: 93.0,
              avgCompliance: 92.0,
              avgOverallRating: 93.0,
              currentGrade: 'A',
            ),
          ]),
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

    testWidgets('VendorQualityScreen renders in Arabic', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(createTestApp(const Locale('ar'), const VendorQualityScreen()));
      await tester.pumpAndSettle();

      expect(find.text('فحص ما قبل الشحن وتقييم أداء الموردين'), findsOneWidget);
      expect(find.text('بطاقات تقييم أداء الموردين'), findsOneWidget);
      expect(find.text('تقارير فحص ما قبل الشحن'), findsOneWidget);
      expect(find.text('التصنيف التاريخي للموردين'), findsOneWidget);
      expect(find.text('سجل السوابق الجمركية والمطابقة'), findsOneWidget);
    });

    testWidgets('VendorQualityScreen renders in English', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(createTestApp(const Locale('en'), const VendorQualityScreen()));
      await tester.pumpAndSettle();

      expect(find.text('Pre-Shipment Inspection & Vendor Quality'), findsOneWidget);
      expect(find.text('Vendor Scorecards'), findsOneWidget);
      expect(find.text('Pre-Shipment Inspection Reports'), findsOneWidget);
      expect(find.text('Historical Vendor Ranking'), findsOneWidget);
      expect(find.text('Import Precedents Hub'), findsOneWidget);
    });

    testWidgets('NewVendorAssessmentDialog renders properly in English', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(createTestApp(const Locale('en'), const Scaffold(body: NewVendorAssessmentDialog())));
      await tester.pumpAndSettle();

      expect(find.text('New Quality Assessment & PSI'), findsOneWidget);
      expect(find.text('Vendor / Foreign Factory Name'), findsOneWidget);
      expect(find.text('Calculate & Approve Scorecard'), findsOneWidget);
    });
  });
}

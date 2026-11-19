import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/features/import_companies/models/import_company_model.dart';
import 'package:frontend/features/import_companies/widgets/details/goeic_registration_tracker_drawer.dart';
import 'package:frontend/features/import_companies/widgets/details/goeic_status_pills_header.dart';
import 'package:frontend/features/import_companies/widgets/details/import_company_details_certs_section.dart';
import 'package:frontend/features/import_files/widgets/compliance_pre_acid_alert_banner.dart';

import 'helpers/localized_app.dart';

void main() {
  group('ImportCompanyModel & GOEIC Certifications Model Tests', () {
    test('Parses entity_type and allows optional Egyptian registration fields', () {
      final foreignJson = {
        'company_id': 99,
        'importer_name': 'Global Tech Exports Ltd',
        'address': 'Berlin, Germany',
        'country': 'Germany',
        'entity_type': 'FOREIGN_EXPORTER',
        'is_active': true,
      };

      final company = ImportCompanyModel.fromJson(foreignJson);
      expect(company.entityType, 'FOREIGN_EXPORTER');
      expect(company.isForeignExporter, isTrue);
      expect(company.isLocalImporter, isFalse);
      expect(company.importerId, isNull);
      expect(company.vatId, isNull);
      expect(company.registrationNumber, isNull);
      expect(company.daysUntilImporterIdExpiry, 0);
    });

    test('Computes effective Decree 43 Expiry accurately based on controlling certificate', () {
      final futureDateISO = DateTime.now().add(const Duration(days: 45));
      final futureDateDec43 = DateTime.now().add(const Duration(days: 120));

      final company = ImportCompanyModel(
        companyId: 10,
        importerName: 'ACME Appliances China',
        address: 'Shenzhen',
        country: 'China',
        entityType: 'FOREIGN_EXPORTER',
        certifications: CompanyCertificationsModel(
          hasIso: true,
          isoExpiry: futureDateISO,
          registeredDecree43: true,
          decree43Expiry: futureDateDec43,
          decree43Status: 'VALID',
        ),
      );

      expect(company.effectiveDecree43Expiry, futureDateISO);
      expect(company.effectiveDecree43ControllingCertificate, contains('ISO 9001'));
      expect(company.effectiveDecree43DaysRemaining, inInclusiveRange(44, 46));
    });
  });

  group('GoeicStatusPillsHeader Widget Tests', () {
    testWidgets('Renders all 5 status pills with correct color resolutions', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final company = ImportCompanyModel(
        importerName: 'Al-Amal Foreign Supplier',
        address: 'Shanghai',
        country: 'China',
        entityType: 'FOREIGN_EXPORTER',
        certifications: CompanyCertificationsModel(
          registeredDecree43: true,
          decree43Expiry: DateTime.now().add(const Duration(days: 40)),
          decree43DaysToRenew: 40,
          whiteListRegistered: true,
          whiteListExpiry: DateTime.now().add(const Duration(days: 15)),
          whiteListDaysToRenew: 15,
          hasIso: true,
          isoExpiry: DateTime.now().subtract(const Duration(days: 5)),
          isoDaysToRenew: -5,
          hasWipo: false,
          hasEuipo: true,
          euipoExpiry: DateTime.now().add(const Duration(days: 90)),
          euipoDaysToRenew: 90,
        ),
      );

      String? tappedPill;
      await tester.pumpWidget(
        localizedApp(
          home: Scaffold(
            body: GoeicStatusPillsHeader(
              company: company,
              onPillTap: (pill) => tappedPill = pill,
            ),
          ),
          locale: AppLocales.arabic,
        ),
      );
      await tester.pumpAndSettle();

      expect(find.byType(GoeicStatusPillsHeader), findsOneWidget);
      expect(find.text('القرار 43'), findsOneWidget);
      expect(find.text('القائمة البيضاء'), findsOneWidget);
      expect(find.text('ISO 9001'), findsOneWidget);
      expect(find.text('WIPO Madrid'), findsOneWidget);
      expect(find.text('EUIPO'), findsOneWidget);

      expect(GoeicStatusPillsHeader.resolveStatus(isRegistered: true, status: 'VALID', daysRemaining: 40), GoeicPillStatus.valid);
      expect(GoeicStatusPillsHeader.resolveStatus(isRegistered: true, status: 'VALID', daysRemaining: 15), GoeicPillStatus.grace);
      expect(GoeicStatusPillsHeader.resolveStatus(isRegistered: true, status: 'VALID', daysRemaining: -5), GoeicPillStatus.expired);
      expect(GoeicStatusPillsHeader.resolveStatus(isRegistered: true, status: 'IN_PROGRESS', daysRemaining: null), GoeicPillStatus.inProgress);
      expect(GoeicStatusPillsHeader.resolveStatus(isRegistered: false, status: null, daysRemaining: null), GoeicPillStatus.inactive);

      await tester.tap(find.text('القرار 43'));
      await tester.pumpAndSettle();
      expect(tappedPill, 'decree_43');
    });
  });

  group('ImportCompanyDetailsCertsSection Widget Tests', () {
    testWidgets('Renders unified ISO and Effective Decree 43 card with tracker launcher', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final company = ImportCompanyModel(
        importerName: 'Euro Factory SAS',
        address: 'Lyon, France',
        country: 'France',
        entityType: 'FOREIGN_EXPORTER',
        certifications: CompanyCertificationsModel(
          hasIso: true,
          isoNumber: 'ISO-9001-FR-889',
          isoExpiry: DateTime.now().add(const Duration(days: 60)),
          registeredDecree43: true,
          decree43Expiry: DateTime.now().add(const Duration(days: 60)),
          decree43Status: 'IN_PROGRESS',
        ),
      );

      await tester.pumpWidget(
        localizedApp(
          home: Scaffold(
            body: SingleChildScrollView(
              child: ImportCompanyDetailsCertsSection(company: company),
            ),
          ),
          locale: AppLocales.arabic,
        ),
      );
      await tester.pumpAndSettle();

      expect(find.byType(ImportCompanyDetailsCertsSection), findsOneWidget);
      expect(find.textContaining('صلاحية القيد الفعلية بالقرار 43'), findsOneWidget);
      expect(find.textContaining('ISO-9001-FR-889'), findsOneWidget);
      expect(find.text('متابعة مسار التسجيل (GOEIC Tracker)'), findsOneWidget);
    });
  });

  group('GoeicRegistrationTrackerDrawer Widget Tests', () {
    testWidgets('Shows 5 steps progress and supports uploading official decree PDF', (tester) async {
      tester.view.physicalSize = const Size(1366, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final company = ImportCompanyModel(
        importerName: 'Global Appliances Co.',
        address: 'Istanbul, Turkey',
        country: 'Turkey',
        entityType: 'FOREIGN_EXPORTER',
      );

      await tester.pumpWidget(
        localizedApp(
          home: Scaffold(
            body: GoeicRegistrationTrackerDrawer(company: company),
          ),
          locale: AppLocales.arabic,
        ),
      );
      await tester.pumpAndSettle();

      expect(find.byType(GoeicRegistrationTrackerDrawer), findsOneWidget);
      expect(find.textContaining('القرار 43'), findsWidgets);
      expect(find.textContaining('القائمة البيضاء'), findsWidgets);
      expect(find.textContaining('4 / 5 مكتمل'), findsOneWidget);

      final uploadBtn = find.text('رفع PDF القرار الوزاري الرسمي');
      expect(uploadBtn, findsOneWidget);

      await tester.ensureVisible(uploadBtn);
      await tester.pumpAndSettle();
      await tester.tap(uploadBtn);
      await tester.pumpAndSettle();

      expect(find.textContaining('5 / 5 مكتمل'), findsOneWidget);
      expect(find.textContaining('decree_43_official_ministerial_resolution.pdf'), findsOneWidget);
    });
  });

  group('CompliancePreAcidAlertBanner Widget Tests', () {
    testWidgets('Renders all 4 Pre-ACID compliance states properly', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      // 1. Compliant state
      await tester.pumpWidget(
        localizedApp(
          home: const Scaffold(
            body: CompliancePreAcidAlertBanner(
              status: PreAcidComplianceStatus.compliant,
              decreeNumber: 'ق-43/2016-550',
              whiteListNumber: 'WL-102',
              factoryName: 'Bosch Factory Stuttgart',
            ),
          ),
          locale: AppLocales.arabic,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.textContaining('مستوفي لاشتراطات القرار 43 لسنة 2016'), findsOneWidget);
      expect(find.textContaining('ق-43/2016-550'), findsOneWidget);
      expect(find.textContaining('WL-102'), findsOneWidget);

      // 2. Blocked state
      await tester.pumpWidget(
        localizedApp(
          home: const Scaffold(
            body: CompliancePreAcidAlertBanner(
              status: PreAcidComplianceStatus.blocked,
              hsCode: '84151000',
              foreignExporterName: 'Unregistered Vendor X',
            ),
          ),
          locale: AppLocales.arabic,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.textContaining('محظور: بند مقيد والمورد غير مسجل'), findsOneWidget);
      expect(find.textContaining('يُحظر تماماً استخراج رقم القيد الجمركي المبدئي (ACID)'), findsOneWidget);
      expect(find.textContaining('84151000'), findsOneWidget);

      // 3. Grace period state
      await tester.pumpWidget(
        localizedApp(
          home: const Scaffold(
            body: CompliancePreAcidAlertBanner(
              status: PreAcidComplianceStatus.gracePeriod,
              daysRemaining: 12,
            ),
          ),
          locale: AppLocales.arabic,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.textContaining('مهلة سماح قانونية لتوفيق الأوضاع'), findsOneWidget);
      expect(find.textContaining('متبقي 12 يوماً'), findsOneWidget);

      // 4. White list benefit state
      await tester.pumpWidget(
        localizedApp(
          home: const Scaffold(
            body: CompliancePreAcidAlertBanner(
              status: PreAcidComplianceStatus.whiteListBenefit,
              whiteListNumber: 'WL-9988',
            ),
          ),
          locale: AppLocales.arabic,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.textContaining('ميزة القائمة البيضاء بهيئة الرقابة'), findsOneWidget);
      expect(find.textContaining('فحص ظاهري فقط دون سحب عينات معملية'), findsOneWidget);
      expect(find.textContaining('WL-9988'), findsOneWidget);
    });
  });
}

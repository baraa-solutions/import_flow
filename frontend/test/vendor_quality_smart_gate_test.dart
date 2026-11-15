import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/import_files/providers/import_files_provider.dart';
import 'package:frontend/features/vendor_quality/models/inspection_gate_model.dart';
import 'package:frontend/features/vendor_quality/vendor_quality_provider.dart';
import 'package:frontend/features/vendor_quality/widgets/import_precedents_table.dart';
import 'package:frontend/features/vendor_quality/widgets/inspection_feasibility_banner.dart';
import 'package:frontend/features/vendor_quality/widgets/inspection_shipment_selector.dart';

void main() {
  const testPrecedent = CustomsPrecedentModel(
    importFileId: 101,
    importFileCode: 'IMP-2025-0088',
    supplierName: 'Shanghai Plastics Ltd',
    hsCode: '3907.61.00.00',
    declaration46No: 'DEC-46-2025-9988',
    declaration46Date: '2025-11-15',
    psiAgency: 'SGS',
    psiCertificateNumber: 'GOEIC-EGY-7766',
    psiResult: 'PASSED',
    isSampleDrawn: true,
    samplingRecordNo: 'SMP-2025-01',
    sampleTestStatus: 'Approved',
    releaseDate: '2025-11-20',
  );

  const testGateResult = InspectionGateResultModel(
    decision: 'EXEMPT_WHITE_LIST',
    decisionBadge: 'WHITE_LIST',
    action: 'ALLOW_MANUFACTURER_CERT',
    reasonAr: 'المورد مسجل رسمياً بالقرار 43 بهيئة الرقابة - يُكتفى بشهادة جودة المصنع للاعتماد المسبق.',
    reasonEn: 'Supplier is registered under Decree 43 - Manufacturer Certificate of Conformity is sufficient.',
    importFileId: 101,
    importFileCode: 'IMP-2026-0001',
    supplierId: 5,
    supplierName: 'Shanghai Plastics Ltd',
    isDecree43: true,
    isWhiteList: true,
    hasIso: true,
    isoNumber: 'ISO-9001-2026-SH',
    hsCodes: ['3907.61.00.00'],
    requiresPsiRegulatory: true,
    regulatoryAgency: 'GOEIC',
    regulatoryNotes: 'خاضع لرقابة الهيئة العامة للرقابة على الصادرات والواردات (GOEIC)',
    precedentFound: true,
    precedentDetails: testPrecedent,
    precedentsCount: 1,
  );

  Widget createTestApp({required Widget child, Locale locale = const Locale('ar')}) {
    return ProviderScope(
      overrides: [
        activeInspectionGateProvider.overrideWith((ref) async => testGateResult),
        customsPrecedentsProvider.overrideWith((ref) async => [testPrecedent]),
        importFilesProvider.overrideWith((ref) {
          final notifier = ImportFilesNotifier(null as dynamic);
          notifier.state = AsyncValue.data([
            ImportFileModel(
              importFileId: 101,
              importFileCode: 'IMP-2026-0001',
              companyName: 'Egyptian Plastics Corp',
              supplierId: 5,
              supplierName: 'Shanghai Plastics Ltd',
              shipmentMode: 'SEA_FCL',
              hsCode: '3907.61.00.00',
              status: 'Open',
              currentModule: 'BP-001 Receive Purchase Order',
              currentStage: 'Phase 1 - Planning & Feasibility',
              nextAction: 'Review Inspection Requirement',
              owner: 'Kamal',
              createdAt: '2026-11-01',
              updatedAt: '2026-11-01',
              invoicesData: [],
              packingListsData: [],
              projectIds: [],
            ),
          ]);
          return notifier;
        }),
      ],
      child: MaterialApp(
        locale: locale,
        home: AppLocalizationsProvider(
          locale: locale,
          child: Scaffold(
            body: SingleChildScrollView(child: child),
          ),
        ),
      ),
    );
  }

  testWidgets('InspectionFeasibilityBanner renders smart decision gate in Arabic', (tester) async {
    tester.view.physicalSize = const Size(1366, 768);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(() => tester.view.resetPhysicalSize());

    await tester.pumpWidget(createTestApp(
      child: InspectionFeasibilityBanner(onViewPrecedents: () {}),
      locale: const Locale('ar'),
    ));
    await tester.pumpAndSettle();

    expect(find.text('نتيجة الفحص الآلي لإلزامية التفتيش'), findsOneWidget);
    expect(find.text('WHITE_LIST'), findsOneWidget);
    expect(find.text('اعتماد الإعفاء وتخطي الخطوة في البورد'), findsOneWidget);
    expect(find.text('استعراض سابقة الإفراج السابقة'), findsOneWidget);
    expect(find.text('المورد مسجل رسمياً بالقرار 43 بهيئة الرقابة - يُكتفى بشهادة جودة المصنع للاعتماد المسبق.'), findsOneWidget);
  });

  testWidgets('InspectionFeasibilityBanner renders smart decision gate in English', (tester) async {
    tester.view.physicalSize = const Size(1366, 768);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(() => tester.view.resetPhysicalSize());

    await tester.pumpWidget(createTestApp(
      child: const InspectionFeasibilityBanner(),
      locale: const Locale('en'),
    ));
    await tester.pumpAndSettle();

    expect(find.text('Automated Inspection Feasibility Gate'), findsOneWidget);
    expect(find.text('WHITE_LIST'), findsOneWidget);
    expect(find.text('Approve Exemption & Skip Step'), findsOneWidget);
    expect(find.text('Supplier is registered under Decree 43 - Manufacturer Certificate of Conformity is sufficient.'), findsOneWidget);
  });

  testWidgets('ImportPrecedentsTable renders precedent cards with release details', (tester) async {
    tester.view.physicalSize = const Size(1366, 768);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(() => tester.view.resetPhysicalSize());

    await tester.pumpWidget(createTestApp(
      child: const SizedBox(
        height: 600,
        child: ImportPrecedentsTable(),
      ),
      locale: const Locale('ar'),
    ));
    await tester.pumpAndSettle();

    expect(find.text('IMP-2025-0088'), findsOneWidget);
    expect(find.text('Shanghai Plastics Ltd'), findsOneWidget);
    expect(find.text('Approved'), findsOneWidget);
    expect(find.text('البند الجمركي: 3907.61.00.00'), findsOneWidget);
    expect(find.text('شهادة 46 وسحب العينات: DEC-46-2025-9988'), findsOneWidget);
  });
}

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/widgets/buttons/app_button.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/operational_dashboard/widgets/cockpit/cockpit_lifecycle_gps_ribbon.dart';
import 'package:frontend/features/operational_dashboard/widgets/cockpit/cockpit_scope_selector_bar.dart';

Widget _buildTestable(Widget child) {
  return ProviderScope(
    child: MaterialApp(
      home: AppLocalizationsProvider(
        locale: const Locale('ar'),
        child: Directionality(
          textDirection: TextDirection.rtl,
          child: Scaffold(
            body: SingleChildScrollView(child: child),
          ),
        ),
      ),
    ),
  );
}

void main() {
  group('Cockpit Scope Selector Bar & GPS Ribbon Tests', () {
    late ImportFileModel testShipment;

    setUp(() {
      testShipment = ImportFileModel(
        importFileId: 701,
        importFileCode: 'IMP-2026-0701',
        customFileNumber: 'شحنة الاختبار',
        companyName: 'الشركة المصرية الدولية',
        supplierName: 'Global Supplier Ltd',
        blNumber: 'MEDU998877665',
        poNumber: 'PO-9900',
        currentModule: 'STEP_07',
        nextAction: 'سداد الضرائب والرسوم الجمركية',
        currentPhaseId: 5,
        currentStage: 'PHASE_5',
        status: 'Active',
        priority: 'High',
        progressPercent: 50.0,
        createdAt: '2026-11-01',
        updatedAt: '2026-11-10',
      );
    });

    testWidgets('CockpitScopeSelectorBar renders 3 scope buttons and refresh button', (tester) async {
      await tester.pumpWidget(_buildTestable(const CockpitScopeSelectorBar()));
      await tester.pumpAndSettle();

      expect(find.text('أسطول العمليات الشامل'), findsOneWidget);
      expect(find.text('حسب المشروع'), findsOneWidget);
      expect(find.text('كابينة الشحنة الفردية'), findsOneWidget);
      expect(find.text('تحديث فوري'), findsOneWidget);
      expect(find.byType(AppButton), findsWidgets);
    });

    testWidgets('CockpitLifecycleGpsRibbon renders 9 canonical lifecycle phases', (tester) async {
      await tester.pumpWidget(_buildTestable(const CockpitLifecycleGpsRibbon()));
      await tester.pumpAndSettle();

      expect(find.text('مسار دورة حياة الشحنة (9 مراحل و 37 خطوة)'), findsOneWidget);
      expect(find.text('P1'), findsOneWidget);
      expect(find.textContaining('التخطيط ودراسة الشحن'), findsOneWidget);
      expect(find.text('P2'), findsOneWidget);
      expect(find.textContaining('الاعتماد والتعاقد المالي'), findsOneWidget);
      expect(find.text('P3'), findsOneWidget);
      expect(find.textContaining('التسجيل المسبق والتصاريح'), findsOneWidget);
      expect(find.text('P4'), findsOneWidget);
      expect(find.textContaining('حجز الشحن والخط الملاحي'), findsOneWidget);
      expect(find.text('P5'), findsOneWidget);
      expect(find.textContaining('التتبع والإبحار المباشر'), findsOneWidget);
      expect(find.text('P6'), findsOneWidget);
      expect(find.textContaining('مراجعة وتدقيق المستندات'), findsOneWidget);
      expect(find.text('P7'), findsOneWidget);
      expect(find.textContaining('التوثيق والاعتماد البنكي'), findsOneWidget);
      expect(find.text('P8'), findsOneWidget);
      expect(find.textContaining('العمليات والتخليص الجمركي'), findsOneWidget);
      expect(find.text('P9'), findsOneWidget);
      expect(find.textContaining('النقل الداخلي وإغلاق الملف'), findsOneWidget);
    });

    testWidgets('CockpitLifecycleGpsRibbon in focused shipment mode highlights completed, active and upcoming phases', (tester) async {
      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            cockpitScopeProvider.overrideWith((ref) => CockpitScope.focusedShipment),
            cockpitFocusedShipmentProvider.overrideWith((ref) => testShipment),
          ],
          child: const MaterialApp(
            home: AppLocalizationsProvider(
              locale: Locale('ar'),
              child: Directionality(
                textDirection: TextDirection.rtl,
                child: Scaffold(
                  body: CockpitLifecycleGpsRibbon(),
                ),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.textContaining('كابينة الشحنة: IMP-2026-0701'), findsOneWidget);
      expect(find.text('نشطة حالياً'), findsOneWidget);
      expect(find.text('مكتملة'), findsWidgets);
      expect(find.text('قادمة'), findsWidgets);
    });
  });
}

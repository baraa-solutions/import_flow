import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/operational_dashboard/widgets/cockpit/cockpit.dart';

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

String _isoDate(DateTime date) => date.toIso8601String().split('T').first;

void main() {
  group('Cockpit 4-Pillar Mission Control Card Tests', () {
    late ImportFileModel testShipment;

    setUp(() {
      final now = DateTime.now();
      testShipment = ImportFileModel(
        importFileId: 501,
        importFileCode: 'IMP-2026-0501',
        customFileNumber: 'شحنة خامات البلاستيك',
        companyName: 'الشركة الدولية',
        supplierName: 'Shanghai Petrochemical',
        portOfLoading: 'Shanghai Port (CN)',
        portOfDischarge: 'Alexandria Port (EG)',
        poNumber: 'PO-2026-888',
        blNumber: 'MSCU123456789',
        vesselName: 'MSC ANNA',
        requiredEta: _isoDate(now.add(const Duration(days: 10))),
        fileOpeningDate: _isoDate(now.subtract(const Duration(days: 9))),
        targetFreeDays: 14,
        acidNumber: 'ACID-99887766',
        acidExpiryDate: _isoDate(now.add(const Duration(days: 35))),
        form46Status: 'PENDING',
        deliveryOrderNo: 'DO-5544',
        isCustomsReleased: false,
        currentModule: 'STEP_07',
        currentStage: 'Customs Form 46',
        nextAction: 'سداد الضرائب والرسوم الجمركية',
        status: 'Active',
        priority: 'High',
        progressPercent: 60.0,
        createdAt: _isoDate(now.subtract(const Duration(days: 9))),
        updatedAt: _isoDate(now),
      );
    });

    testWidgets('CockpitOriginPillar renders supplier, POL, PO/BL, and milestones', (tester) async {
      await tester.pumpWidget(
        _buildTestable(
          CockpitOriginPillar(shipment: testShipment, isArabic: true),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('من أين؟'), findsOneWidget);
      expect(find.text('Shanghai Petrochemical'), findsOneWidget);
      expect(find.text('Shanghai Port (CN)'), findsOneWidget);
      expect(find.text('PO-2026-888'), findsOneWidget);
      expect(find.text('MSCU123456789'), findsOneWidget);
      expect(find.text('6 / 10 مكتملة'), findsOneWidget);
    });

    testWidgets('CockpitTimingPillar renders demurrage, ACID countdown, vessel, and SLA', (tester) async {
      await tester.pumpWidget(
        _buildTestable(
          CockpitTimingPillar(shipment: testShipment, isArabic: true),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('متى؟'), findsOneWidget);
      expect(find.textContaining('يوم سماح'), findsOneWidget);
      expect(find.textContaining('صلاحية نافذة'), findsOneWidget);
      expect(find.textContaining('MSC ANNA'), findsOneWidget);
      expect(find.textContaining('الالتزام الزمني للمرحلة'), findsOneWidget);
    });

    testWidgets('CockpitDestinationPillar renders stage, POD, checklist, and impact feed', (tester) async {
      await tester.pumpWidget(
        _buildTestable(
          CockpitDestinationPillar(shipment: testShipment, isArabic: true),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('إلى أين؟'), findsOneWidget);
      expect(find.text('Alexandria Port (EG)'), findsOneWidget);
      expect(find.text('شروط فتح المرحلة القادمة:'), findsOneWidget);
      expect(find.textContaining('محرك تكلفة الاستيراد'), findsOneWidget);
    });

    testWidgets('CockpitActionPillar renders primary action and dossier report buttons', (tester) async {
      bool primaryTapped = false;
      bool skipTapped = false;
      bool stopTapped = false;

      await tester.pumpWidget(
        _buildTestable(
          CockpitActionPillar(
            shipment: testShipment,
            isArabic: true,
            onPrimaryAction: () => primaryTapped = true,
            onSkipStep: () => skipTapped = true,
            onStopShipment: () => stopTapped = true,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('كيف يتحرك؟'), findsOneWidget);
      // Primary Action (resolved from nextAction / currentStage)
      expect(find.textContaining('الإقرار الجمركي رقم 46'), findsOneWidget);
      // Critical Dossier Report
      expect(find.text('تقرير ملف الشحنة الشامل'), findsOneWidget);
      // Secondary actions
      expect(find.text('تخطي الخطوة'), findsOneWidget);
      expect(find.text('إيقاف مؤقت'), findsOneWidget);

      await tester.tap(find.textContaining('الإقرار الجمركي رقم 46'));
      await tester.pump();
      expect(primaryTapped, isTrue);

      await tester.tap(find.text('تخطي الخطوة'));
      await tester.pump();
      expect(skipTapped, isTrue);

      await tester.tap(find.text('إيقاف مؤقت'));
      await tester.pump();
      expect(stopTapped, isTrue);
    });

    testWidgets('ShipmentLifecycleCockpitCard renders master container and SelectionArea', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      bool changeTapped = false;

      await tester.pumpWidget(
        _buildTestable(
          ShipmentLifecycleCockpitCard(
            shipment: testShipment,
            isArabic: true,
            isFocused: true,
            onChangeShipment: () => changeTapped = true,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Wrapped in SelectionArea
      expect(find.byType(SelectionArea), findsOneWidget);

      // Card Header
      expect(find.textContaining('شحنة خامات البلاستيك'), findsOneWidget);
      expect(find.text('مركز التحكم الميداني الرباعي لمسار الشحنة'), findsOneWidget);

      // 4 Pillars present
      expect(find.byType(CockpitOriginPillar), findsOneWidget);
      expect(find.byType(CockpitTimingPillar), findsOneWidget);
      expect(find.byType(CockpitDestinationPillar), findsOneWidget);
      expect(find.byType(CockpitActionPillar), findsOneWidget);

      // Change button
      expect(find.text('تغيير الشحنة'), findsOneWidget);
      await tester.tap(find.text('تغيير الشحنة'));
      await tester.pump();
      expect(changeTapped, isTrue);
    });
  });
}

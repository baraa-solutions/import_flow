import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/import_files/widgets/shipment_milestone_tracker.dart';
import 'package:frontend/features/lifecycle_board/models/lifecycle_board_model.dart';
import 'package:frontend/features/operational_dashboard/widgets/operational_lifecycle_board_summary_card.dart';

Widget _buildTestBoilerplate({
  required Widget child,
  Locale locale = const Locale('ar'),
}) {
  return MaterialApp(
    theme: AppTheme.lightTheme,
    locale: locale,
    supportedLocales: AppLocales.supportedLocales,
    localizationsDelegates: AppLocales.localizationsDelegates,
    home: AppLocalizationsProvider(
      locale: locale,
      child: Directionality(
        textDirection: locale.languageCode == 'ar' ? TextDirection.rtl : TextDirection.ltr,
        child: Scaffold(
          body: SingleChildScrollView(child: child),
        ),
      ),
    ),
  );
}

ImportFileModel _createMockFile({
  String currentStage = 'Draft',
  String currentModule = 'Lifecycle',
  String nextAction = 'STEP_06',
  String status = 'Active',
  double progressPercent = 30.0,
  String? acidNumber,
}) {
  return ImportFileModel(
    importFileId: 101,
    importFileCode: 'IMP-2026-TEST',
    companyId: 1,
    companyName: 'Al-Sorour Logistics',
    supplierId: 2,
    supplierName: 'Global Supplier Co.',
    shipmentMode: 'Sea FCL',
    incotermCode: 'FOB',
    priority: 'Normal',
    shipmentCategory: 'Commercial',
    status: status,
    owner: 'Admin',
    progressPercent: progressPercent,
    estimatedCost: 50000.0,
    estimatedCostCurrency: 'USD',
    currentModule: currentModule,
    currentStage: currentStage,
    nextAction: nextAction,
    acidNumber: acidNumber,
    invoicesData: [],
    packingListsData: [],
    projectIds: [],
    skippedStages: [],
    createdAt: '2026-11-01T00:00:00Z',
    updatedAt: '2026-11-01T00:00:00Z',
  );
}

void main() {
  group('9-Phase / 25-Step Canonical Lifecycle Architecture Alignment', () {
    test('kLifecyclePhases has exactly 9 phases and 25 total steps across them', () {
      expect(kLifecyclePhases.length, equals(9));

      int totalSteps = 0;
      final stepCodes = <String>{};

      for (int i = 0; i < kLifecyclePhases.length; i++) {
        final phase = kLifecyclePhases[i];
        expect(phase['phase_id'], equals(i + 1));
        expect(phase['name_ar'], isNotEmpty);
        expect(phase['name_en'], isNotEmpty);
        expect(phase['color'], isA<Color>());

        final steps = phase['steps'] as List;
        expect(steps, isNotEmpty);
        totalSteps += steps.length;

        for (final step in steps) {
          final code = step['code'] as String;
          expect(stepCodes.contains(code), isFalse, reason: 'Duplicate step code: $code');
          stepCodes.add(code);
          expect(step['name_ar'], isNotEmpty);
          expect(step['name_en'], isNotEmpty);
        }
      }

      expect(totalSteps, equals(25));
      expect(stepCodes.length, equals(25));
    });

    test('Phase 4 is Freight Booking (STEP_06)', () {
      final phase4 = kLifecyclePhases[3];
      expect(phase4['phase_id'], equals(4));
      expect(phase4['name_en'], contains('Freight Booking'));

      final steps = phase4['steps'] as List;
      expect(steps.length, equals(1));
      expect(steps.first['code'], equals('STEP_06'));
      expect(steps.first['name_en'], equals('Freight Booking'));
    });

    test('Phase 5 contains STEP_07 (Cargo Shipping & In-Transit Tracking)', () {
      final phase5 = kLifecyclePhases[4];
      expect(phase5['phase_id'], equals(5));
      expect(phase5['name_en'], contains('Active Tracking'));

      final steps = phase5['steps'] as List;
      expect(steps.length, equals(1));
      expect(steps.first['code'], equals('STEP_07'));
      expect(steps.first['name_en'], equals('Cargo Shipping & In-Transit Tracking'));
    });

    test('Phase 6 contains 6 document review steps (STEP_08_PO to STEP_09)', () {
      final phase6 = kLifecyclePhases[5];
      expect(phase6['phase_id'], equals(6));
      expect(phase6['name_en'], contains('Document Review Hub'));

      final steps = (phase6['steps'] as List).map((s) => s['code']).toList();
      expect(
        steps,
        equals(['STEP_08_PO', 'STEP_08_BL', 'STEP_08_MATCH', 'STEP_08_COO', 'STEP_08_COC', 'STEP_09']),
      );
    });

    test('Phase 7, 8, 9 match canonical step groupings', () {
      final p7Steps = (kLifecyclePhases[6]['steps'] as List).map((s) => s['code']).toList();
      expect(p7Steps, equals(['STEP_10', 'STEP_11', 'STEP_12']));

      final p8Steps = (kLifecyclePhases[7]['steps'] as List).map((s) => s['code']).toList();
      expect(p8Steps, equals(['STEP_13', 'STEP_14', 'STEP_15', 'STEP_16', 'STEP_17', 'STEP_18']));

      final p9Steps = (kLifecyclePhases[8]['steps'] as List).map((s) => s['code']).toList();
      expect(p9Steps, equals(['STEP_19', 'STEP_20', 'STEP_21']));
    });
  });

  group('ShipmentMilestoneTracker 9-Phase Step Mapping Tests', () {
    testWidgets('STEP_06 correctly maps to Phase 4 (index 3: Shipment Booking)', (tester) async {
      final file = _createMockFile(nextAction: 'STEP_06: Freight Booking');
      await tester.pumpWidget(_buildTestBoilerplate(child: ShipmentMilestoneTracker(importFile: file)));
      await tester.pumpAndSettle();

      expect(find.textContaining('حجز الشحنة'), findsWidgets);
    });

    testWidgets('STEP_07 correctly maps to Phase 5 (index 4: CargoX & Shipping)', (tester) async {
      final file = _createMockFile(nextAction: 'STEP_07: Container Allocation & Tracking');
      await tester.pumpWidget(_buildTestBoilerplate(child: ShipmentMilestoneTracker(importFile: file)));
      await tester.pumpAndSettle();

      expect(find.textContaining('الشحن و CargoX'), findsWidgets);
    });

    testWidgets('STEP_08 and STEP_12 map to Phase 5 (index 4)', (tester) async {
      final file08 = _createMockFile(nextAction: 'STEP_08_BL: Draft B/L Review');
      await tester.pumpWidget(_buildTestBoilerplate(child: ShipmentMilestoneTracker(importFile: file08)));
      await tester.pumpAndSettle();
      expect(find.textContaining('الشحن و CargoX'), findsWidgets);

      final file12 = _createMockFile(nextAction: 'STEP_12: Bank Form 4');
      await tester.pumpWidget(_buildTestBoilerplate(child: ShipmentMilestoneTracker(importFile: file12)));
      await tester.pumpAndSettle();
      expect(find.textContaining('الشحن و CargoX'), findsWidgets);
    });

    testWidgets('Fallback text matching for canonical 9-phase titles', (tester) async {
      final fileP8 = _createMockFile(currentStage: 'Port Operations & Customs Clearance', nextAction: 'Inspection');
      await tester.pumpWidget(_buildTestBoilerplate(child: ShipmentMilestoneTracker(importFile: fileP8)));
      await tester.pumpAndSettle();
      expect(find.textContaining('التخليص والسداد'), findsWidgets);
    });
  });

  group('OperationalLifecycleBoardSummaryCard Widget Tests', () {
    testWidgets('Renders in loading state with skeleton without errors', (tester) async {
      await tester.pumpWidget(
        _buildTestBoilerplate(
          child: const OperationalLifecycleBoardSummaryCard(
            isLoading: true,
          ),
        ),
      );
      await tester.pump();
      expect(find.byType(OperationalLifecycleBoardSummaryCard), findsOneWidget);
    });

    testWidgets('Renders all 9 phases and allows phase / step toggling', (tester) async {
      final dummyPhases = List.generate(
        9,
        (i) => PhaseSummaryModel(
          phaseId: i + 1,
          titleEn: 'Phase ${i + 1}',
          titleAr: 'المرحلة ${i + 1}',
          colorHex: '#3498DB',
          stepCodes: (kLifecyclePhases[i]['steps'] as List).map((s) => s['code'] as String).toList(),
          totalActiveShipments: i + 2,
          stepCounts: {for (var s in kLifecyclePhases[i]['steps'] as List) s['code'] as String: 1},
        ),
      );

      final boardData = LifecycleBoardSummaryModel(
        phases: dummyPhases,
        totalActiveFiles: 35,
        allShipments: [],
      );

      String? toggled;
      await tester.pumpWidget(
        _buildTestBoilerplate(
          child: OperationalLifecycleBoardSummaryCard(
            boardData: boardData,
            isLoading: false,
            onTogglePhase: (val) => toggled = val,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.byType(OperationalLifecycleBoardSummaryCard), findsOneWidget);

      // Verify all 9 phase titles are rendered in Arabic
      for (final p in kLifecyclePhases) {
        expect(find.text(p['name_ar']), findsOneWidget);
      }

      // Tap Phase 4 header and verify callback
      final phase4Finder = find.text(kLifecyclePhases[3]['name_ar']);
      expect(phase4Finder, findsOneWidget);
      await tester.tap(phase4Finder);
      await tester.pumpAndSettle();
      expect(toggled, equals('Phase 4'));

      // Tap STEP_07 and verify callback
      final step07Name = (kLifecyclePhases[4]['steps'] as List).first['name_ar'] as String;
      final step07Finder = find.text(step07Name);
      expect(step07Finder, findsOneWidget);
      await tester.tap(step07Finder);
      await tester.pumpAndSettle();
      expect(toggled, equals('STEP_07'));
    });
  });
}

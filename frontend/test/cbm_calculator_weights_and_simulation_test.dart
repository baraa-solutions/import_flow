import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/utils/container_requirement_engine.dart';
import 'package:frontend/core/widgets/cargo_load_planner/cargo_load_planner_header.dart';
import 'package:frontend/core/widgets/cargo_load_planner/cargo_load_planner_metrics_strip.dart';
import 'package:frontend/core/widgets/cargo_load_planner/cargo_load_planner_scenario_bar.dart';
import 'package:frontend/core/widgets/cargo_load_planner/cargo_load_planner_table.dart';
import 'package:frontend/core/widgets/cargo_load_planner/cargo_load_planner_viewport.dart';
import 'package:frontend/core/widgets/container_load_plan_painter.dart';
import 'package:frontend/features/cbm_calculator/models/cbm_calculator_model.dart';
import 'package:frontend/features/cbm_calculator/widgets/cbm_results_summary_header.dart';

void main() {
  group('CBM Calculator Net & Gross Weight Enhancements', () {
    test('CBMItemModel serializes and deserializes Net & Gross weights accurately', () {
      final item = CBMItemModel(
        packageType: 'Custom Pallet',
        quantity: 4,
        length: 775,
        width: 775,
        height: 2160,
        unit: 'mm',
        grossWeightPerUnitKg: 35.0,
        netWeightPerUnitKg: 30.0,
        isStackable: false,
      );

      final json = item.toJson();
      expect(json['gross_weight_per_unit_kg'], equals(35.0));
      expect(json['net_weight_per_unit_kg'], equals(30.0));
      expect(json['is_stackable'], isFalse);

      final fromJson = CBMItemModel.fromJson(json);
      expect(fromJson.grossWeightPerUnitKg, equals(35.0));
      expect(fromJson.netWeightPerUnitKg, equals(30.0));
      expect(fromJson.quantity, equals(4));
      expect(fromJson.unit, equals('mm'));
    });

    test('ContainerRequirementEngine calculates Net and Gross weights per line', () {
      final out = ContainerRequirementEngine.calculateCargoLineOutputs(
        lengthM: 1.0,
        widthM: 0.8,
        heightM: 0.6,
        quantity: 5,
        grossWeightPerUnitKg: 25.0,
        netWeightPerUnitKg: 20.0,
        isStackable: true,
        shipmentMode: 'sea',
      );

      expect(out.grossWeight, equals(125.0)); // 5 * 25.0
      expect(out.netWeight, equals(100.0));   // 5 * 20.0
      expect(out.physicalCbm, closeTo(2.4, 0.001));
    });

    test('ContainerPackingResult computes totalNetWeight across placed packages', () {
      final items = [
        CargoItem(
          itemId: '1',
          length: 120,
          width: 80,
          height: 100,
          weight: 50.0,
          netWeight: 42.0,
        ),
        CargoItem(
          itemId: '2',
          length: 120,
          width: 80,
          height: 100,
          weight: 60.0,
          netWeight: 55.0,
        ),
      ];

      final plan = ContainerRequirementEngine.planShipment(items);
      expect(plan.isNotEmpty, isTrue);
      expect(plan.first.totalWeight, equals(110.0));
      expect(plan.first.totalNetWeight, equals(97.0)); // 42 + 55
    });
  });

  group('Container Load Simulation Viewport & Modular Components UI', () {
    Widget buildTestHarness(Widget child, {Locale locale = const Locale('en')}) {
      return MaterialApp(
        home: AppLocalizationsProvider(
          locale: locale,
          child: Directionality(
            textDirection: locale.languageCode == 'ar' ? TextDirection.rtl : TextDirection.ltr,
            child: Scaffold(body: SelectionArea(child: child)),
          ),
        ),
      );
    }

    testWidgets('CbmResultsSummaryHeader displays Net Weight & Gross Weight cards', (tester) async {
      final items = [
        CBMItemModel(
          packageType: 'Carton',
          quantity: 10,
          length: 100,
          width: 50,
          height: 40,
          unit: 'cm',
          grossWeightPerUnitKg: 15.0,
          netWeightPerUnitKg: 12.0,
        ),
      ];

      await tester.pumpWidget(
        buildTestHarness(
          CbmResultsSummaryHeader(
            items: items,
            shipmentMode: 'sea',
            isStackable: true,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Net Weight: 10 * 12 = 120.0 KG, Gross Weight: 10 * 15 = 150.0 KG
      expect(find.text('120.0 KG'), findsOneWidget);
      expect(find.text('150.0 KG'), findsOneWidget);
      expect(find.text('Net Weight'), findsOneWidget);
      expect(find.text('Gross Weight'), findsOneWidget);
    });

    testWidgets('CargoLoadPlannerHeader renders export buttons (PNG & PDF) and fleet badge', (tester) async {
      bool exportedImage = false;
      bool exportedPdf = false;
      bool closed = false;

      await tester.pumpWidget(
        buildTestHarness(
          CargoLoadPlannerHeader(
            title: 'Visual Container Load Plan',
            fleetSummaryText: '1 x 20GP',
            planCount: 1,
            onExportImage: () => exportedImage = true,
            onExportPdf: () => exportedPdf = true,
            onClose: () => closed = true,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Visual Container Load Plan'), findsOneWidget);
      expect(find.textContaining('1 x 20GP'), findsOneWidget);

      // Verify PNG and PDF download icons
      final imageBtn = find.byIcon(Icons.image_outlined);
      final pdfBtn = find.byIcon(Icons.picture_as_pdf_outlined);
      final closeBtn = find.byIcon(Icons.close);

      expect(imageBtn, findsOneWidget);
      expect(pdfBtn, findsOneWidget);
      expect(closeBtn, findsOneWidget);

      await tester.tap(imageBtn);
      expect(exportedImage, isTrue);

      await tester.tap(pdfBtn);
      expect(exportedPdf, isTrue);

      await tester.tap(closeBtn);
      expect(closed, isTrue);
    });

    testWidgets('CargoLoadPlannerMetricsStrip displays both Net & Gross weights', (tester) async {
      await tester.pumpWidget(
        buildTestHarness(
          const CargoLoadPlannerMetricsStrip(
            totalPkgs: 8,
            totalPlanNetWeight: 110.0,
            totalPlanGrossWeight: 140.0,
            totalPlanVolume: 12.65,
            stackableCount: 8,
            nonStackableCount: 0,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('110 kg'), findsOneWidget);
      expect(find.text('140 kg'), findsOneWidget);
      expect(find.text('12.650 m³'), findsOneWidget);
      expect(find.text('8'), findsNWidgets(2)); // Qty and Stackable
    });

    testWidgets('CargoLoadPlannerTable renders table headers including Net Weight & Gross Weight', (tester) async {
      final items = [
        CargoItem(
          itemId: '1',
          length: 120,
          width: 80,
          height: 100,
          weight: 50.0,
          netWeight: 40.0,
        ),
      ];
      final plan = ContainerRequirementEngine.planShipment(items);

      await tester.pumpWidget(
        buildTestHarness(
          CargoLoadPlannerTable(plan: plan),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Net Weight'), findsOneWidget);
      expect(find.text('Gross Weight'), findsOneWidget);
      expect(find.text('40 kg'), findsOneWidget);
      expect(find.text('50 kg'), findsOneWidget);
    });

    testWidgets('CargoLoadPlannerViewport renders enlarged ContainerLoadPlanPainter canvases', (tester) async {
      tester.view.physicalSize = const Size(1920, 1080);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      final items = [
        CargoItem(
          itemId: '1',
          length: 120,
          width: 80,
          height: 100,
          weight: 50.0,
          netWeight: 40.0,
        ),
      ];
      final plan = ContainerRequirementEngine.planShipment(items);
      final key = GlobalKey();

      await tester.pumpWidget(
        buildTestHarness(
          SizedBox(
            height: 700,
            width: 1000,
            child: CargoLoadPlannerViewport(
              plan: plan,
              viewProjection: 'both',
              simulationRepaintKey: key,
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      // In 'both' projection: Both Side View and Top View painters are present
      expect(find.byType(CustomPaint), findsWidgets);
      expect(find.textContaining('(20GP)'), findsOneWidget);
    });
  });

  group('Architectural Rule Enforcement (400-Line Limit)', () {
    test('All modified files in CBM Calculator and Load Planner are strictly under 400 lines', () {
      final filesToCheck = [
        'lib/features/cbm_calculator/models/cbm_calculator_model.dart',
        'lib/features/cbm_calculator/screens/cbm_calculator_screen.dart',
        'lib/features/cbm_calculator/widgets/cbm_results_summary_header.dart',
        'lib/features/cbm_calculator/widgets/cbm_quick_calculator_tab.dart',
        'lib/features/cbm_calculator/widgets/items_table/cbm_table_header_row.dart',
        'lib/features/cbm_calculator/widgets/items_table/cbm_table_item_row.dart',
        'lib/features/cbm_calculator/widgets/items_table/rows/cbm_row_dimension_inputs_cell.dart',
        'lib/features/cbm_calculator/widgets/items_table/rows/cbm_row_computed_badge_cell.dart',
        'lib/features/cbm_calculator/utils/cbm_export_helper.dart',
        'lib/core/widgets/cargo_load_planner_dialog.dart',
        'lib/core/widgets/container_load_plan_painter.dart',
        'lib/core/services/container_load_plan_export_service.dart',
        'lib/core/services/container_load_plan_pdf_widgets.dart',
        'lib/core/widgets/cargo_load_planner/cargo_load_planner_header.dart',
        'lib/core/widgets/cargo_load_planner/cargo_load_planner_scenario_bar.dart',
        'lib/core/widgets/cargo_load_planner/cargo_load_planner_metrics_strip.dart',
        'lib/core/widgets/cargo_load_planner/cargo_load_planner_table.dart',
        'lib/core/widgets/cargo_load_planner/cargo_load_planner_viewport.dart',
      ];

      for (final relPath in filesToCheck) {
        final file = File(relPath);
        if (file.existsSync()) {
          final lines = file.readAsLinesSync().length;
          expect(lines, lessThanOrEqualTo(400), reason: '$relPath has $lines lines (exceeds 400-line limit)');
        }
      }
    });
  });
}

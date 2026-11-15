import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/core/theme/density_provider.dart';
import 'package:frontend/features/lifecycle_board/models/lifecycle_board_model.dart';
import 'package:frontend/features/lifecycle_board/widgets/split_tier_phase_card.dart';
import 'package:frontend/features/lifecycle_board/widgets/stacked_dual_phase_card.dart';
import 'package:frontend/features/lifecycle_board/widgets/standard_phase_card.dart';

class _TestDensityNotifier extends DisplayDensityNotifier {
  _TestDensityNotifier(DisplayDensityMode initial) : super() {
    state = initial;
  }
}

Widget _buildTestApp({
  required Widget child,
  Locale locale = const Locale('ar'),
  DisplayDensityMode density = DisplayDensityMode.compact,
}) {
  return ProviderScope(
    overrides: [
      displayDensityProvider.overrideWith((ref) => _TestDensityNotifier(density)),
    ],
    child: MaterialApp(
      theme: AppTheme.lightTheme,
      locale: locale,
      supportedLocales: AppLocales.supportedLocales,
      localizationsDelegates: AppLocales.localizationsDelegates,
      home: AppLocalizationsProvider(
        locale: locale,
        child: Directionality(
          textDirection: locale.languageCode == 'ar' ? TextDirection.rtl : TextDirection.ltr,
          child: Scaffold(
            body: Center(child: child),
          ),
        ),
      ),
    ),
  );
}

void main() {
  final phase1 = PhaseSummaryModel(
    phaseId: 1,
    titleEn: '1. Pre-Planning & Studies',
    titleAr: 'المرحلة الأولى: التخطيط والدراسات المسبقة',
    colorHex: '#3498DB',
    stepCodes: ['STEP_01', 'STEP_02', 'STEP_03'],
    totalActiveShipments: 5,
    stepCounts: {'STEP_01': 2, 'STEP_02': 1, 'STEP_03': 2},
  );

  final phase2 = PhaseSummaryModel(
    phaseId: 2,
    titleEn: '2. Shipment Initiation',
    titleAr: 'المرحلة الثانية: بداية الشحنة',
    colorHex: '#27AE60',
    stepCodes: ['STEP_04'],
    totalActiveShipments: 3,
    stepCounts: {'STEP_04': 3},
  );

  final phase3 = PhaseSummaryModel(
    phaseId: 3,
    titleEn: '3. Booking & Doc Prep',
    titleAr: 'المرحلة الثالثة: حجز الشحن والتدقيق المستندي المبدئي',
    colorHex: '#F39C12',
    stepCodes: ['STEP_05'],
    totalActiveShipments: 2,
    stepCounts: {'STEP_05': 2},
  );

  final phase6 = PhaseSummaryModel(
    phaseId: 6,
    titleEn: '6. Inbound & Final Closure',
    titleAr: 'المرحلة السادسة: الاستلام المخزني والتسوية المالية',
    colorHex: '#9B59B6',
    stepCodes: ['STEP_06', 'STEP_07', 'STEP_08', 'STEP_08_PO', 'STEP_08_BL', 'STEP_09'],
    totalActiveShipments: 8,
    stepCounts: {
      'STEP_06': 1,
      'STEP_07': 2,
      'STEP_08': 1,
      'STEP_08_PO': 2,
      'STEP_08_BL': 1,
      'STEP_09': 1,
    },
  );

  group('Capped 3-Step Symmetrical Matrix Phase Cards', () {
    testWidgets('StandardPhaseCard renders correctly and handles selection', (tester) async {
      int? selectedPhase;
      String? selectedStep;

      await tester.pumpWidget(
        _buildTestApp(
          child: StandardPhaseCard(
            phase: phase1,
            isPhaseSelected: false,
            selectedStepCode: null,
            onSelectPhase: (id) => selectedPhase = id,
            onSelectStep: (id, code) {
              selectedPhase = id;
              selectedStep = code;
            },
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Verify phase title & badge
      expect(find.text('دراسات الشحن والجمارك'), findsOneWidget);
      expect(find.text('5'), findsOneWidget);

      // Tap on phase header
      await tester.tap(find.text('دراسات الشحن والجمارك'));
      expect(selectedPhase, equals(1));

      // Tap on a step
      await tester.tap(find.byType(InkWell).at(2)); // step row
      expect(selectedPhase, equals(1));
      expect(selectedStep, isNotNull);
    });

    testWidgets('StackedDualPhaseCard renders top & bottom phases with 2 steps total', (tester) async {
      int? selectedPhase;
      String? selectedStep;

      await tester.pumpWidget(
        _buildTestApp(
          child: StackedDualPhaseCard(
            topPhase: phase2,
            bottomPhase: phase3,
            onSelectPhase: (id) => selectedPhase = id,
            onSelectStep: (id, code) {
              selectedPhase = id;
              selectedStep = code;
            },
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Verify both phase headers exist
      expect(find.text('اعتماد الميزانية وإجراءات التسجيل'), findsOneWidget);
      expect(find.text('الحجز الملاحي ومراجعة المسودات'), findsOneWidget);

      // Tap top phase header
      await tester.tap(find.text('اعتماد الميزانية وإجراءات التسجيل'));
      expect(selectedPhase, equals(2));

      // Tap bottom phase header
      await tester.tap(find.text('الحجز الملاحي ومراجعة المسودات'));
      expect(selectedPhase, equals(3));

      // Tap top phase step
      await tester.tap(find.byType(InkWell).at(1));
      expect(selectedStep, equals('STEP_04'));
    });

    testWidgets('SplitTierPhaseCard splits into dual 3-step sub-columns', (tester) async {
      int? selectedPhase;
      String? selectedStep;

      await tester.pumpWidget(
        _buildTestApp(
          child: SplitTierPhaseCard(
            phase: phase6,
            tierALabelEn: 'Tier A: Commercial',
            tierALabelAr: 'المستوى أ: تجاري',
            tierAStepCodes: const ['STEP_06', 'STEP_07', 'STEP_08'],
            tierBLabelEn: 'Tier B: Regulatory',
            tierBLabelAr: 'المستوى ب: إجرائي',
            tierBStepCodes: const ['STEP_08_PO', 'STEP_08_BL', 'STEP_09'],
            isPhaseSelected: false,
            selectedStepCode: null,
            onSelectPhase: (id) => selectedPhase = id,
            onSelectStep: (id, code) {
              selectedPhase = id;
              selectedStep = code;
            },
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Verify unified header & sub-tier labels
      expect(find.text('الاستلام المخزني والتكلفة الإجمالية'), findsOneWidget);
      expect(find.text('المستوى أ: تجاري'), findsOneWidget);
      expect(find.text('المستوى ب: إجرائي'), findsOneWidget);

      // Tap unified header
      await tester.tap(find.text('الاستلام المخزني والتكلفة الإجمالية'));
      expect(selectedPhase, equals(6));

      // Tap a sub-column step
      await tester.tap(find.byType(InkWell).at(1));
      expect(selectedStep, isNotNull);
    });

    testWidgets('Exact Height Parity: all 3 cards share identical vertical dimensions in compact mode', (tester) async {
      final standardKey = GlobalKey();
      final stackedKey = GlobalKey();
      final splitKey = GlobalKey();

      await tester.pumpWidget(
        _buildTestApp(
          density: DisplayDensityMode.compact,
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              StandardPhaseCard(
                key: standardKey,
                phase: phase1,
                isPhaseSelected: false,
                selectedStepCode: null,
                onSelectPhase: (_) {},
                onSelectStep: (_, __) {},
              ),
              StackedDualPhaseCard(
                key: stackedKey,
                topPhase: phase2,
                bottomPhase: phase3,
                onSelectPhase: (_) {},
                onSelectStep: (_, __) {},
              ),
              SplitTierPhaseCard(
                key: splitKey,
                phase: phase6,
                tierALabelEn: 'Tier A',
                tierALabelAr: 'المستوى أ',
                tierAStepCodes: const ['STEP_06', 'STEP_07', 'STEP_08'],
                tierBLabelEn: 'Tier B',
                tierBLabelAr: 'المستوى ب',
                tierBStepCodes: const ['STEP_08_PO', 'STEP_08_BL', 'STEP_09'],
                isPhaseSelected: false,
                selectedStepCode: null,
                onSelectPhase: (_) {},
                onSelectStep: (_, __) {},
              ),
            ],
          ),
        ),
      );
      await tester.pumpAndSettle();

      final standardSize = tester.getSize(find.byKey(standardKey));
      final stackedSize = tester.getSize(find.byKey(stackedKey));
      final splitSize = tester.getSize(find.byKey(splitKey));

      // All 3 heights must match EXACTLY!
      expect(standardSize.height, equals(128.0));
      expect(stackedSize.height, equals(128.0));
      expect(splitSize.height, equals(128.0));
      expect(standardSize.height, equals(stackedSize.height));
      expect(stackedSize.height, equals(splitSize.height));
    });

    testWidgets('Exact Height Parity: all 3 cards share identical vertical dimensions in comfortable mode', (tester) async {
      final standardKey = GlobalKey();
      final stackedKey = GlobalKey();
      final splitKey = GlobalKey();

      await tester.pumpWidget(
        _buildTestApp(
          density: DisplayDensityMode.comfortable,
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              StandardPhaseCard(
                key: standardKey,
                phase: phase1,
                isPhaseSelected: false,
                selectedStepCode: null,
                onSelectPhase: (_) {},
                onSelectStep: (_, __) {},
              ),
              StackedDualPhaseCard(
                key: stackedKey,
                topPhase: phase2,
                bottomPhase: phase3,
                onSelectPhase: (_) {},
                onSelectStep: (_, __) {},
              ),
              SplitTierPhaseCard(
                key: splitKey,
                phase: phase6,
                tierALabelEn: 'Tier A',
                tierALabelAr: 'المستوى أ',
                tierAStepCodes: const ['STEP_06', 'STEP_07', 'STEP_08'],
                tierBLabelEn: 'Tier B',
                tierBLabelAr: 'المستوى ب',
                tierBStepCodes: const ['STEP_08_PO', 'STEP_08_BL', 'STEP_09'],
                isPhaseSelected: false,
                selectedStepCode: null,
                onSelectPhase: (_) {},
                onSelectStep: (_, __) {},
              ),
            ],
          ),
        ),
      );
      await tester.pumpAndSettle();

      final standardSize = tester.getSize(find.byKey(standardKey));
      final stackedSize = tester.getSize(find.byKey(stackedKey));
      final splitSize = tester.getSize(find.byKey(splitKey));

      // All 3 heights must match EXACTLY in comfortable mode as well!
      expect(standardSize.height, equals(132.0));
      expect(stackedSize.height, equals(132.0));
      expect(splitSize.height, equals(132.0));
    });
  });
}

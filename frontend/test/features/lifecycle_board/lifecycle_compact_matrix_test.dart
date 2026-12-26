import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/core/widgets/ltr_text.dart';
import 'package:frontend/features/import_files/providers/import_files_provider.dart';
import 'package:frontend/features/lifecycle_board/models/lifecycle_board_model.dart';
import 'package:frontend/features/lifecycle_board/providers/lifecycle_board_provider.dart';
import 'package:frontend/features/lifecycle_board/providers/live_polling_provider.dart';
import 'package:frontend/features/lifecycle_board/widgets/kanban_phases_view.dart';
import 'package:frontend/features/lifecycle_board/widgets/lifecycle_compact_matrix.dart';
import 'package:frontend/features/lifecycle_board/widgets/matrix/lifecycle_phase_matrix.dart';
import 'package:frontend/features/lifecycle_board/widgets/split_tier_phase_card.dart';
import 'package:frontend/features/lifecycle_board/widgets/stacked_dual_phase_card.dart';
import 'package:frontend/features/lifecycle_board/widgets/standard_phase_card.dart';
import 'package:shared_preferences/shared_preferences.dart';

Widget _buildTestApp({
  required Widget child,
  List<Override> overrides = const [],
  Locale locale = const Locale('ar'),
}) {
  return ProviderScope(
    overrides: overrides,
    child: MaterialApp(
      theme: AppTheme.lightTheme,
      locale: locale,
      supportedLocales: AppLocales.supportedLocales,
      localizationsDelegates: AppLocales.localizationsDelegates,
      home: AppLocalizationsProvider(
        locale: locale,
        child: Directionality(
          textDirection: locale.languageCode == 'ar' ? TextDirection.rtl : TextDirection.ltr,
          child: Scaffold(body: child),
        ),
      ),
    ),
  );
}

class _MockImportFilesNotifier extends ImportFilesNotifier {
  _MockImportFilesNotifier() : super(Dio()) {
    state = const AsyncValue.data([]);
  }

  @override
  Future<void> fetchImportFiles({
    bool includeInactive = false,
    String? search,
    int? companyId,
    int? supplierId,
    String? status,
    String? owner,
  }) async {}
}

final _mockRadar = LiveLogisticsSummaryModel(
  totalActiveShipments: 0,
  inTransitCount: 0,
  inPortCount: 0,
  highRiskDemurrageCount: 0,
  underSampleTestingCount: 0,
  incompleteDocumentsCount: 0,
  items: const [],
);

PhaseSummaryModel _p(int id, String en, String ar, String hex, List<String> steps, int total, Map<String, int> counts) =>
    PhaseSummaryModel(phaseId: id, titleEn: en, titleAr: ar, colorHex: hex, stepCodes: steps, totalActiveShipments: total, stepCounts: counts);

List<PhaseSummaryModel> _createMockPhases() => [
  _p(1, 'Shipping & Customs Planning', 'دراسات الشحن والجمارك', '#3498DB', const ['STEP_01', 'STEP_02', 'STEP_03'], 3, const {'STEP_01': 1, 'STEP_02': 1, 'STEP_03': 1}),
  _p(2, 'Budgeting & ACID Operations', 'اعتماد الميزانية وإجراءات التسجيل', '#27AE60', const ['STEP_04'], 1, const {'STEP_04': 1}),
  _p(3, 'Booking & Draft Docs', 'الحجز الملاحي ومراجعة المسودات', '#F39C12', const ['STEP_05'], 1, const {'STEP_05': 1}),
  _p(4, 'Digital Transfer & Banking', 'التحويل الرقمي والإجراءات البنكية', '#2980B9', const ['STEP_06'], 1, const {'STEP_06': 1}),
  _p(5, 'Customs Clearance & Valuation', 'التخليص الجمركي والكشف والتثمين', '#16A085', const ['STEP_07'], 1, const {'STEP_07': 1}),
  _p(6, 'Inbound Logistics & Landed Cost', 'الاستلام المخزني والتكلفة الإجمالية', '#8E44AD', const ['STEP_08_PO', 'STEP_08_BL', 'STEP_08_MATCH', 'STEP_08_COO', 'STEP_08_COC', 'STEP_09'], 6, const {'STEP_08_PO': 1, 'STEP_08_BL': 1, 'STEP_08_MATCH': 1, 'STEP_08_COO': 1, 'STEP_08_COC': 1, 'STEP_09': 1}),
  _p(7, 'Digital Finalization', 'التوثيق الرقمي والاعتماد البنكي النهائي', '#D35400', const ['STEP_10', 'STEP_11', 'STEP_12'], 3, const {'STEP_10': 1, 'STEP_11': 1, 'STEP_12': 1}),
  _p(8, 'Customs Clearance', 'الميناء والتخليص الجمركي', '#C0392B', const ['STEP_13', 'STEP_14', 'STEP_15', 'STEP_16', 'STEP_17', 'STEP_18'], 6, const {'STEP_13': 1, 'STEP_14': 1, 'STEP_15': 1, 'STEP_16': 1, 'STEP_17': 1, 'STEP_18': 1}),
  _p(9, 'File Closure', 'الاستلام المخزني والتسوية المالية والإغلاق', '#2C3E50', const ['STEP_19', 'STEP_20', 'STEP_21'], 3, const {'STEP_19': 1, 'STEP_20': 1, 'STEP_21': 1}),
];

List<ShipmentStageCardModel> _createMockShipments() => [
  ShipmentStageCardModel(
    importFileCode: 'IMP-2026-001', companyName: 'Al-Sorour Logistics',
    supplierName: 'Global Supplier Co', stepCode: 'STEP_01',
    stepNameEn: 'Freight Study', stepNameAr: 'دراسة الشحن', status: 'In-Progress',
  ),
  ShipmentStageCardModel(
    importFileCode: 'IMP-2026-002', companyName: 'Al-Sorour Logistics',
    supplierName: 'Atlas Trading Ltd', stepCode: 'STEP_04',
    stepNameEn: 'Budget Lock', stepNameAr: 'الحجز المالي', status: 'In-Progress',
  ),
  ShipmentStageCardModel(
    importFileCode: 'IMP-2026-003', companyName: 'Al-Sorour Logistics',
    supplierName: 'Mediterranean Cargo', stepCode: 'STEP_08_PO',
    stepNameEn: 'PO Review', stepNameAr: 'مراجعة أمر الشراء', status: 'In-Progress',
  ),
];

void main() {
  setUp(() async {
    SharedPreferences.setMockInitialValues({});
  });

  group('1. StackedDualPhaseCard Tests', () {
    testWidgets('renders top phase and bottom phase with exactly 2 steps rendered', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      final phases = _createMockPhases();
      final p2 = phases[1];
      final p3 = phases[2];
      int? tappedPhase;
      String? tappedStep;

      await tester.pumpWidget(
        _buildTestApp(
          child: StackedDualPhaseCard(
            topPhase: p2,
            bottomPhase: p3,
            selectedPhaseId: null,
            selectedStepCode: null,
            onSelectPhase: (id) => tappedPhase = id,
            onSelectStep: (id, code) {
              tappedPhase = id;
              tappedStep = code;
            },
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text(p2.titleAr), findsOneWidget);
      expect(find.text(p3.titleAr), findsOneWidget);
      expect(find.byType(InkWell), findsNWidgets(4));

      await tester.tap(find.text(p2.titleAr));
      expect(tappedPhase, equals(2));

      await tester.tap(find.text(p3.titleAr));
      expect(tappedPhase, equals(3));

      await tester.tap(find.byType(InkWell).at(1));
      expect(tappedPhase, equals(2));
      expect(tappedStep, equals('STEP_04'));

      final size = tester.getSize(find.byType(StackedDualPhaseCard));
      expect(size.height, lessThanOrEqualTo(135.0));
      expect(size.height, greaterThanOrEqualTo(125.0));
    });
  });

  group('2. SplitTierPhaseCard Tests', () {
    testWidgets('renders unified header with active count and side-by-side sub-tiers capped at 3 steps', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      final phases = _createMockPhases();
      final p6 = phases[5];
      int? tappedPhase;
      String? tappedStep;

      await tester.pumpWidget(
        _buildTestApp(
          child: SplitTierPhaseCard(
            phase: p6,
            tierALabelEn: '6A: PO & Match',
            tierALabelAr: '6A: أمر الشراء والمطابقة',
            tierAStepCodes: const ['STEP_08_PO', 'STEP_08_BL', 'STEP_08_MATCH'],
            tierBLabelEn: '6B: Origin & Approvals',
            tierBLabelAr: '6B: المنشأ والاعتماد',
            tierBStepCodes: const ['STEP_08_COO', 'STEP_08_COC', 'STEP_09'],
            isPhaseSelected: false,
            selectedStepCode: null,
            onSelectPhase: (id) => tappedPhase = id,
            onSelectStep: (id, code) {
              tappedPhase = id;
              tappedStep = code;
            },
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text(p6.titleAr), findsOneWidget);
      expect(find.text('${p6.totalActiveShipments}'), findsWidgets);
      expect(find.text('6A: أمر الشراء والمطابقة'), findsOneWidget);
      expect(find.text('6B: المنشأ والاعتماد'), findsOneWidget);

      await tester.tap(find.text(p6.titleAr));
      expect(tappedPhase, equals(6));

      await tester.tap(find.byType(InkWell).at(1));
      expect(tappedPhase, equals(6));
      expect(tappedStep, equals('STEP_08_PO'));

      await tester.tap(find.byType(InkWell).at(4));
      expect(tappedPhase, equals(6));
      expect(tappedStep, equals('STEP_08_COO'));

      final size = tester.getSize(find.byType(SplitTierPhaseCard));
      expect(size.height, lessThanOrEqualTo(135.0));
      expect(size.height, greaterThanOrEqualTo(125.0));
    });
  });

  group('3. LifecycleCompactMatrix Tests', () {
    testWidgets('renders 7 symmetrical columns + All Shipments reset card and triggers onSelectAll', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      final phases = _createMockPhases();
      bool resetCalled = false;

      await tester.pumpWidget(
        _buildTestApp(
          child: LifecycleCompactMatrix(
            phases: phases,
            totalActiveFiles: 26,
            selectedPhaseId: null,
            selectedStepCode: null,
            onSelectPhase: (_) {},
            onSelectStep: (_, __) {},
            onSelectAll: () => resetCalled = true,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.byType(StandardPhaseCard), findsNWidgets(3));
      expect(find.byType(StackedDualPhaseCard), findsNWidgets(2));
      expect(find.byType(SplitTierPhaseCard), findsNWidgets(2));
      expect(find.byIcon(Icons.all_inclusive), findsOneWidget);
      expect(find.text('26'), findsWidgets);

      await tester.ensureVisible(find.byIcon(Icons.all_inclusive));
      await tester.tap(find.byIcon(Icons.all_inclusive));
      expect(resetCalled, isTrue);
    });
  });

  group('4. KanbanPhasesView Integration Tests', () {
    testWidgets('filters shipments list in execution table and renders at 1366x768 without overflow', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      final phases = _createMockPhases();
      final shipments = _createMockShipments();
      final summary = LifecycleBoardSummaryModel(
        phases: phases,
        totalActiveFiles: shipments.length,
        allShipments: shipments,
      );

      await tester.pumpWidget(
        _buildTestApp(
          overrides: [
            lifecycleBoardSummaryProvider.overrideWith((ref) => summary),
            importFilesProvider.overrideWith((ref) => _MockImportFilesNotifier()),
            livePollingProvider.overrideWith((ref) => Stream.value(_mockRadar)),
            liveLogisticsTrackingProvider.overrideWith((ref) => _mockRadar),
          ],
          child: KanbanPhasesView(onRefresh: () {}),
        ),
      );
      await tester.pumpAndSettle();

      expect(tester.takeException(), isNull);
      expect(find.byType(LifecyclePhaseMatrix), findsOneWidget);
      expect(find.widgetWithText(LtrText, 'IMP-2026-001'), findsOneWidget);
      expect(find.widgetWithText(LtrText, 'IMP-2026-002'), findsOneWidget);
      expect(find.widgetWithText(LtrText, 'IMP-2026-003'), findsOneWidget);

      await tester.ensureVisible(find.byKey(const ValueKey('matrix-phase-header-1')));
      await tester.tap(find.byKey(const ValueKey('matrix-phase-header-1')));
      await tester.pumpAndSettle();

      expect(find.widgetWithText(LtrText, 'IMP-2026-001'), findsOneWidget);
      expect(find.widgetWithText(LtrText, 'IMP-2026-002'), findsNothing);
      expect(find.widgetWithText(LtrText, 'IMP-2026-003'), findsNothing);

      await tester.ensureVisible(find.byKey(const ValueKey('matrix-show-all')));
      await tester.tap(find.byKey(const ValueKey('matrix-show-all')));
      await tester.pumpAndSettle();

      expect(find.widgetWithText(LtrText, 'IMP-2026-001'), findsOneWidget);
      expect(find.widgetWithText(LtrText, 'IMP-2026-002'), findsOneWidget);
      expect(find.widgetWithText(LtrText, 'IMP-2026-003'), findsOneWidget);

      await tester.ensureVisible(find.byKey(const ValueKey('matrix-phase-header-2')));
      await tester.tap(find.byKey(const ValueKey('matrix-phase-header-2')));
      await tester.pumpAndSettle();

      expect(find.widgetWithText(LtrText, 'IMP-2026-001'), findsNothing);
      expect(find.widgetWithText(LtrText, 'IMP-2026-002'), findsOneWidget);
      expect(find.widgetWithText(LtrText, 'IMP-2026-003'), findsNothing);
    });
  });
}

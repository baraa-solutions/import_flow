import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/widgets/buttons/app_button.dart';
import 'package:frontend/features/vessel_tracking/models/vessel_tracking_model.dart';
import 'package:frontend/features/vessel_tracking/providers/vessel_tracking_provider.dart';
import 'package:frontend/features/vessel_tracking/screens/vessel_tracking_radar_screen.dart';
import 'package:frontend/features/vessel_tracking/widgets/periodic_shipment_tracking_table.dart';
import 'package:frontend/features/vessel_tracking/widgets/sliding_telemetry_drawer.dart';

void main() {
  ShipmentTrackingModel createTestShipment({
    int id = 101,
    String code = 'IMP-2026-0001',
    String bl = 'MEDU1298412',
    String line = 'MSC',
    DateTime? lastFollowUp,
    DateTime? nextFollowUp,
  }) {
    final now = DateTime.now();
    return ShipmentTrackingModel(
      trackingId: 1,
      trackingCode: 'TRK-2026-0001',
      importFileId: id,
      importFileCode: code,
      blNumber: bl,
      projectName: 'مشروع محطة الطاقة',
      vesselId: 5,
      vesselName: 'MSC OSCAR',
      shippingLineName: line,
      polPortCode: 'CNSHA',
      polPortName: 'Shanghai Port',
      podPortCode: 'EGALY',
      podPortName: 'Alexandria Port',
      trackingMilestone: 'In Transit',
      currentLocationStatus: 'غادرت ميناء المنشأ',
      handlingFacility: 'محطة تحيا مصر',
      latestMove: 'تحركت باتجاه باب المندب',
      voyageProgressPct: 65.0,
      delayHours: 0.0,
      delaySeverity: 'ON_TIME',
      routeWaypoints: [],
      lastFollowUpDate: lastFollowUp ?? now.subtract(const Duration(hours: 12)),
      nextFollowUpDate: nextFollowUp ?? now.add(const Duration(hours: 60)),
      baselinePodEta: DateTime(2026, 12, 1),
      estimatedArrival: DateTime(2026, 12, 1),
      legs: TransshipmentLegModel.sampleDirectRoute(),
    );
  }

  group('SlidingTelemetryDrawer Widget Tests', () {
    testWidgets('Renders all drawer components cleanly and triggers 1-click on-schedule reset', (tester) async {
      tester.view.physicalSize = const Size(1400, 1000);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      bool closed = false;
      int? confirmedId;
      int? savedId;
      String? savedStatus;

      final shipment = createTestShipment();

      await tester.pumpWidget(
        MaterialApp(
          locale: AppLocales.arabic,
          supportedLocales: AppLocales.supportedLocales,
          localizationsDelegates: AppLocales.localizationsDelegates,
          home: Scaffold(
            body: SingleChildScrollView(
              child: SizedBox(
                width: 460,
                child: SlidingTelemetryDrawer(
                  shipment: shipment,
                  onClose: () => closed = true,
                  onConfirmOnSchedule: (id) async => confirmedId = id,
                  onSaveFollowUp: ({
                    required importFileId,
                    required currentLocationStatus,
                    handlingFacility,
                    latestMove,
                    updatedPodEta,
                    notes,
                    updatedLegs,
                  }) async {
                    savedId = importFileId;
                    savedStatus = currentLocationStatus;
                  },
                ),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      // 1. Verify SelectionArea wraps drawer
      expect(find.byType(SelectionArea), findsWidgets);

      // 2. Header and shipment info
      expect(find.text('لوحة تدقيق ومتابعة الشحنة'), findsOneWidget);
      expect(find.text('IMP-2026-0001'), findsOneWidget);
      expect(find.text('MEDU1298412'), findsOneWidget);
      expect(find.text('MSC'), findsOneWidget);
      expect(find.text('تتبع الخط الملاحي'), findsOneWidget);

      // 3. Quick 1-Click Action: Confirm On-Schedule
      final quickConfirmBtn = find.widgetWithText(AppButton, 'تأكيد الالتزام بالموعد');
      expect(quickConfirmBtn, findsOneWidget);
      await tester.tap(quickConfirmBtn);
      await tester.pumpAndSettle();
      expect(confirmedId, 101);

      // 4. Form inputs, Multi-leg editor, and Egyptian Site Delivery formula box
      expect(find.text('موقع الشحنة الحالي'), findsOneWidget);
      expect(find.text('اسم المحطة أو الرصيف'), findsOneWidget);
      expect(find.text('آخر تحرك مسجل'), findsOneWidget);
      expect(find.text('تدقيق وتأكيد مراحل الترانزيت الميدانية'), findsOneWidget);
      expect(find.text('تاريخ وصول الميناء المتوقع المحدث'), findsOneWidget);
      expect(find.textContaining('موعد الوصول التقديري لموقع المشروع: 14/12/2026'), findsOneWidget);
      expect(find.text('ملاحظات وتفاصيل إضافية'), findsOneWidget);

      // 5. Detailed Save button
      final saveBtn = find.widgetWithText(AppButton, 'حفظ التحديث التفصيلي');
      expect(saveBtn, findsOneWidget);
      await tester.ensureVisible(saveBtn);
      await tester.tap(saveBtn);
      await tester.pumpAndSettle();
      expect(savedId, 101);
      expect(savedStatus, 'غادرت ميناء المنشأ');

      // 6. Close button
      final closeBtn = find.byIcon(Icons.close);
      expect(closeBtn, findsOneWidget);
      await tester.ensureVisible(closeBtn);
      await tester.tap(closeBtn);
      expect(closed, isTrue);
    });
  });

  group('Unified Tracking Cockpit Split Layout & Table Integration Tests', () {
    testWidgets('Opens 460px Drawer side-by-side with table on update tap, highlights row, and resets SLA', (tester) async {
      tester.view.physicalSize = const Size(1600, 1000);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      final shipment1 = createTestShipment(id: 101, code: 'IMP-2026-0001');
      final shipment2 = createTestShipment(id: 102, code: 'IMP-2026-0002', bl: 'COSU9998887', line: 'COSCO');

      final overview = LiveRadarOverviewModel(
        totalActiveShipments: 2,
        underwayCount: 2,
        approachingPortCount: 0,
        inPortCount: 0,
        delayedCount: 0,
        onTimeCount: 2,
        shipments: [shipment1, shipment2],
      );

      final fakeNotifier = _MockRadarNotifier(overview);

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            vesselTrackingRadarProvider.overrideWith((ref) => fakeNotifier),
          ],
          child: const MaterialApp(
            locale: AppLocales.arabic,
            supportedLocales: AppLocales.supportedLocales,
            localizationsDelegates: AppLocales.localizationsDelegates,
            home: VesselTrackingRadarScreen(),
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Table is rendered, drawer is initially not open
      expect(find.byType(PeriodicShipmentTrackingTable), findsOneWidget);
      expect(find.byType(SlidingTelemetryDrawer), findsNothing);

      // 1-Click "تأكيد فوري" button in table row
      final quickActionBtns = find.widgetWithText(AppButton, 'تأكيد فوري');
      expect(quickActionBtns, findsNWidgets(2));
      await tester.ensureVisible(quickActionBtns.first);
      await tester.tap(quickActionBtns.first);
      await tester.pumpAndSettle();
      expect(fakeNotifier.confirmedIds, contains(101));

      // Click "تسجيل تحديث" on shipment 1 -> Opens SlidingTelemetryDrawer side-by-side!
      final updateBtns = find.widgetWithText(AppButton, 'تسجيل تحديث');
      expect(updateBtns, findsNWidgets(2));
      await tester.ensureVisible(updateBtns.first);
      await tester.tap(updateBtns.first);
      await tester.pumpAndSettle();

      // Drawer is now open!
      expect(find.byType(SlidingTelemetryDrawer), findsOneWidget);
      expect(find.text('IMP-2026-0001'), findsWidgets);

      // Close drawer via (X)
      final closeIcon = find.byIcon(Icons.close);
      await tester.tap(closeIcon);
      await tester.pumpAndSettle();

      // Drawer closed, table remains intact without modal context loss
      expect(find.byType(SlidingTelemetryDrawer), findsNothing);
      expect(find.byType(PeriodicShipmentTrackingTable), findsOneWidget);
    });
  });
}

class _MockRadarNotifier extends StateNotifier<AsyncValue<LiveRadarOverviewModel>>
    implements VesselTrackingRadarNotifier {
  final List<int> confirmedIds = [];

  _MockRadarNotifier(LiveRadarOverviewModel data) : super(AsyncValue.data(data));

  @override
  Future<void> fetchRadarOverview() async {}

  @override
  Future<void> confirmOnSchedule({required int importFileId}) async {
    confirmedIds.add(importFileId);
  }

  @override
  Future<ShipmentTrackingModel?> recordFollowUp({
    required int importFileId,
    required String currentLocationStatus,
    String? handlingFacility,
    String? latestMove,
    DateTime? updatedPodEta,
    String? notes,
    List<TransshipmentLegModel>? updatedLegs,
  }) async {
    return null;
  }

  @override
  Future<ShipmentTrackingModel?> simulateStep({required int importFileId, double hoursAdvance = 4.0}) async {
    return null;
  }

  @override
  Future<ShipmentTrackingModel?> confirmArrival({required int importFileId, DateTime? actualArrivalDate}) async {
    return null;
  }

  @override
  Future<ShipmentTrackingModel?> syncDemurrageClock({required int importFileId}) async {
    return null;
  }
}

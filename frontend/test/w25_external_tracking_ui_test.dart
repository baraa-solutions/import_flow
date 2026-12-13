import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/features/vessel_tracking/models/vessel_tracking_model.dart';
import 'package:frontend/features/vessel_tracking/providers/vessel_tracking_provider.dart';
import 'package:frontend/features/vessel_tracking/screens/vessel_tracking_radar_screen.dart';
import 'package:frontend/features/vessel_tracking/widgets/periodic_shipment_tracking_table.dart';
import 'package:frontend/features/vessel_tracking/widgets/tracking_source_status_banner.dart';

class _FakeRadarNotifier extends StateNotifier<AsyncValue<LiveRadarOverviewModel>>
    implements VesselTrackingRadarNotifier {
  _FakeRadarNotifier(LiveRadarOverviewModel data) : super(AsyncValue.data(data));

  @override
  Future<void> fetchRadarOverview() async {}

  @override
  Future<void> confirmOnSchedule({required int importFileId}) async {}

  @override
  Future<ShipmentTrackingModel?> recordFollowUp({
    required int importFileId,
    required String currentLocationStatus,
    String? handlingFacility,
    String? latestMove,
    DateTime? updatedPodEta,
    String? notes,
    List<TransshipmentLegModel>? updatedLegs,
  }) async =>
      null;

  @override
  Future<ShipmentTrackingModel?> simulateStep({required int importFileId, double hoursAdvance = 4.0}) async => null;

  @override
  Future<ShipmentTrackingModel?> confirmArrival({required int importFileId, DateTime? actualArrivalDate}) async => null;

  @override
  Future<ShipmentTrackingModel?> syncDemurrageClock({required int importFileId}) async => null;
}

ShipmentTrackingModel _sampleShipment({
  String mode = 'MOCK',
  bool isLive = false,
  String syncStatus = 'MOCK',
  DateTime? lastSyncAt,
  String? syncError,
}) {
  return ShipmentTrackingModel(
    trackingId: 1,
    trackingCode: 'TRK-W25-001',
    importFileId: 101,
    importFileCode: 'IMP-W25-001',
    blNumber: 'MEDUW250001',
    projectName: 'مشروع المحطة',
    vesselId: 5,
    vesselName: 'MSC ALEXANDRIA',
    shippingLineName: 'MSC',
    polPortCode: 'CNSHA',
    polPortName: 'Shanghai',
    podPortCode: 'EGALY',
    podPortName: 'Alexandria',
    trackingMilestone: 'In Transit',
    currentLocationStatus: 'غادرت ميناء المنشأ',
    voyageProgressPct: 55.0,
    delayHours: 0.0,
    delaySeverity: 'ON_TIME',
    routeWaypoints: [],
    estimatedArrival: DateTime(2026, 12, 10),
    trackingSourceMode: mode,
    isLiveTracking: isLive,
    lastSyncStatus: syncStatus,
    lastSyncAt: lastSyncAt,
    syncError: syncError,
    legs: TransshipmentLegModel.sampleDirectRoute(),
  );
}

Widget _wrapRadar(LiveRadarOverviewModel overview, {Locale locale = AppLocales.arabic}) {
  return ProviderScope(
    overrides: [
      vesselTrackingRadarProvider.overrideWith((ref) => _FakeRadarNotifier(overview)),
    ],
    child: MaterialApp(
      locale: locale,
      supportedLocales: AppLocales.supportedLocales,
      localizationsDelegates: AppLocales.localizationsDelegates,
      home: const VesselTrackingRadarScreen(),
    ),
  );
}

void main() {
  testWidgets('Displays MOCK source badge and non-fabricated sync timestamp by default', (tester) async {
    tester.view.physicalSize = const Size(1400, 900);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);

    final overview = LiveRadarOverviewModel(
      totalActiveShipments: 1,
      underwayCount: 1,
      approachingPortCount: 0,
      inPortCount: 0,
      delayedCount: 0,
      onTimeCount: 1,
      trackingSourceMode: 'MOCK',
      isLiveTracking: false,
      lastSyncStatus: 'MOCK',
      shipments: [_sampleShipment()],
    );

    await tester.pumpWidget(_wrapRadar(overview));
    await tester.pumpAndSettle();

    expect(find.byType(TrackingSourceStatusBanner), findsOneWidget);
    expect(find.text('مصدر تجريبي (MOCK)'), findsOneWidget);
    expect(find.textContaining('وضع المحاكاة الافتراضي'), findsOneWidget);
    expect(find.textContaining('غير متاح'), findsWidgets);
    expect(find.byType(PeriodicShipmentTrackingTable), findsOneWidget);
  });

  testWidgets('Displays LIVE source badge and last sync timestamp when active', (tester) async {
    tester.view.physicalSize = const Size(1400, 900);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);

    final syncTime = DateTime(2026, 12, 13, 10, 30);
    final overview = LiveRadarOverviewModel(
      totalActiveShipments: 1,
      underwayCount: 1,
      approachingPortCount: 0,
      inPortCount: 0,
      delayedCount: 0,
      onTimeCount: 1,
      trackingSourceMode: 'LIVE',
      isLiveTracking: true,
      lastSyncAt: syncTime,
      lastSyncStatus: 'OK',
      shipments: [_sampleShipment(mode: 'LIVE', isLive: true, syncStatus: 'OK', lastSyncAt: syncTime)],
    );

    await tester.pumpWidget(_wrapRadar(overview));
    await tester.pumpAndSettle();

    expect(find.text('مصدر حقيقي (LIVE)'), findsOneWidget);
    expect(find.textContaining('مزامنة ناجحة'), findsOneWidget);
    expect(find.textContaining('2026-12-13'), findsWidgets);
  });

  testWidgets('Displays clear TIMEOUT error alert while keeping table intact', (tester) async {
    tester.view.physicalSize = const Size(1400, 900);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);

    final syncTime = DateTime(2026, 12, 13, 11, 0);
    final overview = LiveRadarOverviewModel(
      totalActiveShipments: 1,
      underwayCount: 1,
      approachingPortCount: 0,
      inPortCount: 0,
      delayedCount: 0,
      onTimeCount: 1,
      trackingSourceMode: 'LIVE',
      isLiveTracking: true,
      lastSyncAt: syncTime,
      lastSyncStatus: 'TIMEOUT',
      syncError: 'External tracking timeout after 3 attempts',
      shipments: [
        _sampleShipment(
          mode: 'LIVE',
          isLive: true,
          syncStatus: 'TIMEOUT',
          lastSyncAt: syncTime,
          syncError: 'External tracking timeout after 3 attempts',
        ),
      ],
    );

    await tester.pumpWidget(_wrapRadar(overview));
    await tester.pumpAndSettle();

    expect(find.text('مصدر حقيقي (LIVE)'), findsOneWidget);
    expect(find.textContaining('انتهت مهلة المصدر الخارجي'), findsOneWidget);
    expect(find.text('External tracking timeout after 3 attempts'), findsOneWidget);
    // Table remains usable despite external error
    expect(find.byType(PeriodicShipmentTrackingTable), findsOneWidget);
    expect(find.text('IMP-W25-001'), findsOneWidget);
  });
}

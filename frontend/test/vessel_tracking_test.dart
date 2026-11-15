import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/widgets/buttons/app_button.dart';
import 'package:frontend/features/vessel_tracking/models/vessel_tracking_model.dart';
import 'package:frontend/features/vessel_tracking/providers/vessel_tracking_provider.dart';
import 'package:frontend/features/vessel_tracking/screens/vessel_tracking_radar_screen.dart';
import 'package:frontend/features/vessel_tracking/services/carrier_deep_link_resolver.dart';
import 'package:frontend/features/vessel_tracking/widgets/periodic_shipment_tracking_table.dart';
import 'package:frontend/features/vessel_tracking/widgets/route_type_badge.dart';

void main() {
  group('Carrier Deep Link Resolver Tests', () {
    test('Resolves Maersk URL correctly', () {
      final url = CarrierDeepLinkResolver.resolveTrackingUrl('Maersk Line', 'MSKU0123456');
      expect(url, 'https://www.maersk.com/tracking/MSKU0123456');
    });

    test('Resolves MSC URL correctly', () {
      final url = CarrierDeepLinkResolver.resolveTrackingUrl('MSC', 'MEDU1298412');
      expect(url, 'https://www.msc.com/en/track-a-shipment?trackingNumber=MEDU1298412');
    });

    test('Resolves CMA CGM URL correctly', () {
      final url = CarrierDeepLinkResolver.resolveTrackingUrl('CMA CGM', 'CMAU9876543');
      expect(url, 'https://www.cma-cgm.com/ebusiness/tracking/search?SearchBy=BL&Reference=CMAU9876543');
    });

    test('Resolves Hapag-Lloyd URL correctly', () {
      final url = CarrierDeepLinkResolver.resolveTrackingUrl('Hapag-Lloyd', 'HLCU1234567');
      expect(url, 'https://www.hapag-lloyd.com/en/online-business/track/track-by-booking-solution.html?blno=HLCU1234567');
    });

    test('Resolves ONE URL correctly', () {
      final url = CarrierDeepLinkResolver.resolveTrackingUrl('Ocean Network Express', 'ONEU1234567');
      expect(url, 'https://ecomm.one-line.com/one-ecom/manage-shipment/cargo-tracking?query=ONEU1234567');
    });

    test('Resolves COSCO URL correctly', () {
      final url = CarrierDeepLinkResolver.resolveTrackingUrl('COSCO Shipping', 'COSU1234567');
      expect(url, 'https://elines.coscoshipping.com/ebusiness/cargoTracking?trackingType=BL&number=COSU1234567');
    });

    test('Resolves Evergreen URL correctly', () {
      final url = CarrierDeepLinkResolver.resolveTrackingUrl('Evergreen Marine', 'EGLV1234567');
      expect(url, 'https://ct.shipmentlink.com/servlet/TTrnS_Seach?ct_no=EGLV1234567');
    });
  });

  group('72-Hour Periodic Review SLA & Shipment Tracking Model Tests', () {
    test('Calculates Next Follow-up and SLA statuses correctly', () {
      final now = DateTime.now();

      // 1. Up to date (last follow-up 6 hours ago)
      final upToDateShipment = ShipmentTrackingModel(
        trackingId: 1,
        trackingCode: 'TRK-001',
        importFileId: 10,
        importFileCode: 'IMP-2026-0001',
        blNumber: 'MEDU1298412',
        projectName: 'مشروع التوريدات',
        vesselId: 2,
        polPortCode: 'CNSHA',
        polPortName: 'Shanghai',
        podPortCode: 'EGALY',
        podPortName: 'Alexandria',
        trackingMilestone: 'In Transit',
        voyageProgressPct: 50.0,
        delayHours: 0,
        delaySeverity: 'ON_TIME',
        routeWaypoints: [],
        lastFollowUpDate: now.subtract(const Duration(hours: 6)),
        nextFollowUpDate: now.add(const Duration(hours: 66)),
        estimatedArrival: DateTime(2026, 12, 1),
      );

      expect(upToDateShipment.slaStatus, TrackingSlaStatus.upToDate);
      expect(upToDateShipment.effectiveShipmentCode, 'IMP-2026-0001');
      expect(upToDateShipment.effectiveBlNumber, 'MEDU1298412');
      expect(upToDateShipment.effectiveSiteDelivery, DateTime(2026, 12, 14));

      // 2. Due today (next follow-up in 10 hours)
      final dueTodayShipment = upToDateShipment.copyWithFollowUp(
        nextFollowUpDate: now.add(const Duration(hours: 10)),
      );
      expect(dueTodayShipment.slaStatus, TrackingSlaStatus.dueToday);

      // 3. Overdue (next follow-up was 2 hours ago)
      final overdueShipment = upToDateShipment.copyWithFollowUp(
        nextFollowUpDate: now.subtract(const Duration(hours: 2)),
      );
      expect(overdueShipment.slaStatus, TrackingSlaStatus.overdue);
    });
  });

  group('Multi-Leg Transshipment Sync & Delay Variance Engine Tests', () {
    test('Computes multi-leg baseline, dwell windows, delay variances, and cascading ripple', () {
      final specimenLegs = TransshipmentLegModel.sampleMultiLegRoute();
      expect(specimenLegs.length, 3);

      // Leg 1: Antwerp -> Piraeus (7 days)
      final leg1 = specimenLegs[0];
      expect(leg1.fromPortCode, 'BEANR');
      expect(leg1.toPortCode, 'GRPIR');
      expect(leg1.vesselName, 'TRAIGUEN');
      expect(leg1.serviceName, 'EMX');
      expect(leg1.plannedTransitDays, 7);
      expect(leg1.dwellWindowDays, 10);
      expect(leg1.delayDays, 0);
      expect(leg1.severity, LegDelaySeverity.onSchedule);

      // Leg 2: Piraeus -> Port Said (1 day, dwell 4 days)
      final leg2 = specimenLegs[1];
      expect(leg2.fromPortCode, 'GRPIR');
      expect(leg2.toPortCode, 'EGPSD');
      expect(leg2.vesselName, 'MAERSK WAKAYAMA');
      expect(leg2.serviceName, 'EM1');
      expect(leg2.plannedTransitDays, 1);
      expect(leg2.dwellWindowDays, 4);

      // Leg 3 (Feeder): Port Said -> Alexandria (1 day)
      final leg3 = specimenLegs[2];
      expect(leg3.isFeeder, isTrue);
      expect(leg3.toPortCode, 'EGALY');
      expect(leg3.vesselName, 'PAN GG');

      // Test Minor Delay (+2 days)
      final delayedLeg2 = leg2.copyWith(
        actualAtd: DateTime(2026, 12, 11), // 2 days late
        actualAta: DateTime(2026, 12, 12), // 2 days late
        containerState: TransshipmentContainerState.transshipmentDischarged,
        delayReason: 'port congestion',
      );
      expect(delayedLeg2.delayDays, 2);
      expect(delayedLeg2.severity, LegDelaySeverity.minorDelay);

      // Test Critical Rollover (+4 days)
      final criticalLeg2 = leg2.copyWith(
        actualAtd: DateTime(2026, 12, 13),
        actualAta: DateTime(2026, 12, 14), // 4 days late
        delayReason: 'feeder connection missed',
      );
      expect(criticalLeg2.delayDays, 4);
      expect(criticalLeg2.severity, LegDelaySeverity.criticalRollover);

      // Test Cascading Ripple on ShipmentTrackingModel
      final multiLegShipment = ShipmentTrackingModel(
        trackingId: 101,
        trackingCode: 'TRK-2026-MULTI',
        importFileId: 50,
        polPortCode: 'BEANR',
        polPortName: 'Antwerp',
        podPortCode: 'EGALY',
        podPortName: 'Alexandria',
        vesselId: 10,
        trackingMilestone: 'In Transit',
        voyageProgressPct: 50.0,
        delayHours: 0,
        delaySeverity: 'ON_TIME',
        routeWaypoints: [],
        baselinePodEta: DateTime(2026, 12, 15),
        legs: [leg1, criticalLeg2, leg3],
      );

      expect(multiLegShipment.isDirectRoute, isFalse);
      expect(multiLegShipment.transshipmentCount, 2);
      expect(multiLegShipment.transshipmentHubNames, ['Piraeus', 'Port Said']);
      expect(multiLegShipment.totalDelayDays, 4);
      // Cascaded POD ETA = 2026-12-15 + 4 days = 2026-12-19
      expect(multiLegShipment.effectivePodEta, DateTime(2026, 12, 19));
      // Cascaded Site Delivery = 2026-12-19 + 13 days = 2027-01-01
      expect(multiLegShipment.effectiveSiteDelivery, DateTime(2027, 1, 1));
    });
  });

  group('VesselTrackingRadarScreen & Table Tests', () {
    testWidgets('Renders SLA Hub, Search Bar, and Periodic Table', (tester) async {
      tester.view.physicalSize = const Size(1400, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      final now = DateTime.now();
      final dummyOverview = LiveRadarOverviewModel(
        totalActiveShipments: 1,
        underwayCount: 1,
        approachingPortCount: 0,
        inPortCount: 0,
        delayedCount: 0,
        onTimeCount: 1,
        shipments: [
          ShipmentTrackingModel(
            trackingId: 1,
            trackingCode: 'TRK-2026-0001',
            importFileId: 101,
            importFileCode: 'IMP-2026-0001',
            blNumber: 'MEDU1298412',
            projectName: 'مشروع محطة الطاقة',
            vesselId: 5,
            vesselName: 'MSC OSCAR',
            shippingLineName: 'MSC',
            polPortCode: 'CNSHA',
            polPortName: 'Shanghai Port',
            podPortCode: 'EGALY',
            podPortName: 'Alexandria Port',
            trackingMilestone: 'In Transit',
            currentLocationStatus: 'غادرت ميناء المنشأ',
            voyageProgressPct: 65.0,
            delayHours: 0.0,
            delaySeverity: 'ON_TIME',
            routeWaypoints: [],
            lastFollowUpDate: now.subtract(const Duration(hours: 12)),
            nextFollowUpDate: now.add(const Duration(hours: 60)),
            estimatedArrival: DateTime(2026, 12, 5),
            legs: TransshipmentLegModel.sampleDirectRoute(),
          ),
        ],
      );

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            vesselTrackingRadarProvider.overrideWith((ref) => _FakeRadarNotifier(dummyOverview)),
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

      // 1. Verify SelectionArea wraps the screen for mouse selection
      expect(find.byType(SelectionArea), findsWidgets);

      // 2. Verify PageHeader
      expect(find.text('مركز متابعة الشحنات الدورية ورادار التتبع'), findsOneWidget);

      // 3. Verify SLA Hub KPI metrics
      expect(find.text('إجمالي الشحنات النشطة'), findsOneWidget);
      expect(find.text('متابعة دورية محدثة'), findsOneWidget);
      expect(find.text('تستحق المتابعة اليوم'), findsOneWidget);
      expect(find.text('متأخرة عن 72 ساعة'), findsOneWidget);
      expect(find.text('رست على الرصيف'), findsOneWidget);

      // 4. Verify Periodic Tracking Table renders row data & Route Type Badge
      expect(find.byType(PeriodicShipmentTrackingTable), findsOneWidget);
      expect(find.byType(RouteTypeBadge), findsOneWidget);
      expect(find.text('شحنة مباشرة (Direct)'), findsOneWidget);
      expect(find.text('IMP-2026-0001'), findsOneWidget);
      expect(find.text('MEDU1298412'), findsOneWidget);
      expect(find.text('مشروع محطة الطاقة'), findsOneWidget);
      expect(find.text('فتح تتبع الخط الملاحي'), findsOneWidget);
      expect(find.widgetWithText(AppButton, 'تسجيل تحديث'), findsOneWidget);
      expect(find.widgetWithText(AppButton, 'تأكيد رسو السفينة'), findsOneWidget);
    });
  });
}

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

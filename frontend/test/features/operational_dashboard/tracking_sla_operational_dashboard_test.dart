import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/locale_provider.dart';
import 'package:frontend/core/providers/navigation_provider.dart';
import 'package:frontend/features/operational_dashboard/widgets/operational_dashboard_widgets.dart';
import 'package:frontend/features/vessel_tracking/models/vessel_tracking_model.dart';
import 'package:frontend/features/vessel_tracking/providers/vessel_tracking_provider.dart';

class FakeVesselTrackingRadarNotifier extends VesselTrackingRadarNotifier {
  FakeVesselTrackingRadarNotifier(LiveRadarOverviewModel overview)
      : super(Dio()) {
    state = AsyncValue.data(overview);
  }

  @override
  Future<void> fetchRadarOverview() async {}
}

class FakeArabicLocaleNotifier extends LocaleNotifier {
  FakeArabicLocaleNotifier() : super() {
    state = const Locale('ar');
  }
}

Widget _buildTestable(Widget child, {List<Override> overrides = const []}) {
  return ProviderScope(
    overrides: [
      localeProvider.overrideWith((ref) => FakeArabicLocaleNotifier()),
      ...overrides,
    ],
    child: MaterialApp(
      locale: const Locale('ar'),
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
  group('Operational Dashboard Unified Tracking SLA Radar & Badges Tests', () {
    final testShipmentDirect = ShipmentTrackingModel(
      trackingId: 1,
      trackingCode: 'TRK-2026-001',
      importFileId: 501,
      vesselId: 10,
      vesselName: 'CMA CGM ALEXANDER',
      polPortCode: 'CNSHA',
      polPortName: 'Shanghai',
      podPortCode: 'EGALY',
      podPortName: 'Alexandria Port',
      trackingMilestone: 'Underway at Sea',
      voyageProgressPct: 65.0,
      delayHours: 0.0,
      delaySeverity: 'Normal',
      routeWaypoints: const [],
      importFileCode: 'IMP-2026-0501',
      lastFollowUpDate: DateTime.now().subtract(const Duration(hours: 10)),
      nextFollowUpDate: DateTime.now().add(const Duration(hours: 48)),
      estimatedArrival: DateTime(2026, 12, 10),
      legs: const [],
    );

    final testShipmentOverdueTransit = ShipmentTrackingModel(
      trackingId: 2,
      trackingCode: 'TRK-2026-002',
      importFileId: 502,
      vesselId: 20,
      vesselName: 'MSC OSCAR',
      polPortCode: 'CNNGB',
      polPortName: 'Ningbo',
      podPortCode: 'EGPSD',
      podPortName: 'Port Said',
      trackingMilestone: 'Approaching Port',
      voyageProgressPct: 92.0,
      delayHours: 48.0,
      delaySeverity: 'High',
      routeWaypoints: const [],
      importFileCode: 'IMP-2026-0502',
      lastFollowUpDate: DateTime.now().subtract(const Duration(days: 4)),
      nextFollowUpDate: DateTime.now().subtract(const Duration(days: 1)),
      estimatedArrival: DateTime(2026, 12, 5),
      legs: [
        TransshipmentLegModel(
          legOrder: 1,
          legName: 'Leg 1',
          fromPortCode: 'CNNGB',
          fromPortName: 'Ningbo',
          toPortCode: 'SGSIN',
          toPortName: 'Singapore',
          vesselName: 'MSC FEBE',
          serviceName: 'Silk Service',
          plannedEtd: DateTime(2026, 11, 10),
          plannedEta: DateTime(2026, 11, 20),
          actualAta: DateTime(2026, 11, 22),
          containerState: TransshipmentContainerState.transshipmentDischarged,
        ),
        TransshipmentLegModel(
          legOrder: 2,
          legName: 'Leg 2',
          fromPortCode: 'SGSIN',
          fromPortName: 'Singapore',
          toPortCode: 'EGPSD',
          toPortName: 'Port Said',
          vesselName: 'MSC OSCAR',
          serviceName: 'Dragon Service',
          plannedEtd: DateTime(2026, 11, 24),
          plannedEta: DateTime(2026, 12, 5),
          containerState: TransshipmentContainerState.inTransit,
        ),
      ],
    );

    final testOverview = LiveRadarOverviewModel(
      totalActiveShipments: 2,
      underwayCount: 1,
      approachingPortCount: 1,
      inPortCount: 0,
      delayedCount: 1,
      onTimeCount: 1,
      shipments: [testShipmentDirect, testShipmentOverdueTransit],
    );

    testWidgets('TrackingSlaRadarCard renders executive banner and metrics', (tester) async {
      await tester.pumpWidget(
        _buildTestable(
          const TrackingSlaRadarCard(),
          overrides: [
            vesselTrackingRadarProvider.overrideWith(
              (ref) => FakeVesselTrackingRadarNotifier(testOverview),
            ),
          ],
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('رادار المتابعة البحرية والـ SLA الملاحي'), findsOneWidget);
      expect(find.text('في عرض البحر'), findsOneWidget);
      expect(find.text('تقترب من الميناء'), findsOneWidget);
      expect(find.text('متأخرة التدقيق'), findsOneWidget);
      expect(find.text('أقرب وصول للموقع'), findsOneWidget);
      expect(find.text('فتح رادار التتبع الملاحي'), findsOneWidget);

      // Verify urgent follow-up shipment chip is displayed
      expect(find.text('IMP-2026-0502'), findsOneWidget);
      expect(find.text('متأخرة'), findsOneWidget);
    });

    testWidgets('TrackingSlaRadarCard action button opens screen 71', (tester) async {
      int navigatedIndex = 0;
      final container = ProviderContainer(
        overrides: [
          localeProvider.overrideWith((ref) => FakeArabicLocaleNotifier()),
          vesselTrackingRadarProvider.overrideWith(
            (ref) => FakeVesselTrackingRadarNotifier(testOverview),
          ),
        ],
      );
      addTearDown(container.dispose);

      container.listen(navigationIndexProvider, (prev, next) {
        navigatedIndex = next;
      });

      await tester.pumpWidget(
        UncontrolledProviderScope(
          container: container,
          child: const MaterialApp(
            locale: Locale('ar'),
            home: AppLocalizationsProvider(
              locale: Locale('ar'),
              child: Directionality(
                textDirection: TextDirection.rtl,
                child: Scaffold(
                  body: TrackingSlaRadarCard(),
                ),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.text('فتح رادار التتبع الملاحي'));
      await tester.pumpAndSettle();

      expect(navigatedIndex, equals(71));
    });

    testWidgets('OperationalSlaKpiBadge renders 72h SLA count and navigates', (tester) async {
      bool tapped = false;
      await tester.pumpWidget(
        _buildTestable(
          OperationalSlaKpiBadge(
            onTap: () => tapped = true,
          ),
          overrides: [
            vesselTrackingRadarProvider.overrideWith(
              (ref) => FakeVesselTrackingRadarNotifier(testOverview),
            ),
          ],
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('متابعة الـ 72 ساعة'), findsOneWidget);
      expect(find.textContaining('متأخرة'), findsOneWidget);

      await tester.tap(find.text('متابعة الـ 72 ساعة'));
      await tester.pumpAndSettle();

      expect(tapped, isTrue);
    });

    testWidgets('OperationalShipmentCardTrackingBadge displays direct and transit badges', (tester) async {
      // Direct Route test
      await tester.pumpWidget(
        _buildTestable(
          OperationalShipmentCardTrackingBadge(
            tracking: testShipmentDirect,
            isArabic: true,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('مسار مباشر'), findsOneWidget);
      expect(find.text('متابعة محدثة'), findsOneWidget);
      expect(find.text('وصول الموقع الميداني:'), findsOneWidget);
      // POD ETA (2026-12-10) + 13 days = 2026-12-23
      expect(find.text('2026-12-23'), findsOneWidget);

      // Multi-Leg Transit test
      await tester.pumpWidget(
        _buildTestable(
          OperationalShipmentCardTrackingBadge(
            tracking: testShipmentOverdueTransit,
            isArabic: true,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('ترانزيت 1'), findsOneWidget);
      expect(find.text('متأخرة التدقيق'), findsOneWidget);
      // POD ETA (2026-12-05) + 13 days = 2026-12-18
      expect(find.text('2026-12-18'), findsOneWidget);
    });
  });
}

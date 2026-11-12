import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/locale_provider.dart';
import 'package:frontend/core/theme/density_provider.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/import_files/widgets/sections/import_files_tracking_columns.dart';
import 'package:frontend/features/vessel_tracking/models/vessel_tracking_model.dart';
import 'package:frontend/features/vessel_tracking/providers/vessel_tracking_provider.dart';

class _FakeRadarNotifier extends VesselTrackingRadarNotifier {
  _FakeRadarNotifier(LiveRadarOverviewModel model) : super(Dio()) {
    state = AsyncValue.data(model);
  }

  @override
  Future<void> fetchRadarOverview() async {}
}

ImportFileModel _createFile({
  required int id,
  required String code,
  String? bookingNo,
  String? requiredEta,
}) {
  return ImportFileModel(
    importFileId: id,
    importFileCode: code,
    companyName: 'Test Company',
    supplierName: 'Test Supplier',
    shipmentMode: 'Sea FCL',
    incotermCode: 'CIF',
    priority: 'Normal',
    currentModule: 'Phase 3',
    currentStage: 'Stage 7',
    progressPercent: 40.0,
    nextAction: 'Review documents',
    bookingNo: bookingNo,
    requiredEta: requiredEta,
    status: 'In Progress',
    createdAt: '2026-01-01T00:00:00',
    updatedAt: '2026-01-01T00:00:00',
  );
}

ShipmentTrackingModel _createTracking({
  required int trackingId,
  required int importFileId,
  int? bookingId,
  List<TransshipmentLegModel> legs = const [],
  DateTime? lastFollowUpDate,
  DateTime? nextFollowUpDate,
  DateTime? estimatedArrival,
}) {
  return ShipmentTrackingModel(
    trackingId: trackingId,
    trackingCode: 'TRK-$trackingId',
    importFileId: importFileId,
    bookingId: bookingId,
    vesselId: 101,
    vesselName: 'CMA CGM Palais',
    shippingLineName: 'CMA CGM',
    polPortCode: 'CNSHA',
    polPortName: 'Shanghai',
    podPortCode: 'EGALY',
    podPortName: 'Alexandria',
    trackingMilestone: 'At Sea',
    voyageProgressPct: 65.0,
    delayHours: 0,
    delaySeverity: 'LOW',
    routeWaypoints: const [],
    legs: legs,
    lastFollowUpDate: lastFollowUpDate,
    nextFollowUpDate: nextFollowUpDate,
    estimatedArrival: estimatedArrival,
  );
}

void main() {
  final now = DateTime.now();

  final fileDirect = _createFile(
    id: 1,
    code: 'IMP-2026-0001',
    bookingNo: 'WANHAI-7788',
    requiredEta: '2026-11-10',
  );

  final fileTransit = _createFile(
    id: 2,
    code: 'IMP-2026-0002',
    bookingNo: null,
    requiredEta: '2026-12-01',
  );

  final fileDueToday = _createFile(
    id: 3,
    code: 'IMP-2026-0003',
    bookingNo: null,
    requiredEta: '2026-10-05',
  );

  final trackingDirect = _createTracking(
    trackingId: 10,
    importFileId: 1,
    legs: const [],
    lastFollowUpDate: now.subtract(const Duration(hours: 10)),
    nextFollowUpDate: now.add(const Duration(days: 2)), // Up to date
    estimatedArrival: DateTime(2026, 11, 10),
  );

  final trackingTransit = _createTracking(
    trackingId: 20,
    importFileId: 2,
    bookingId: 8842,
    legs: [
      TransshipmentLegModel(
        legOrder: 1,
        legName: 'Leg 1',
        fromPortCode: 'CNSHA',
        fromPortName: 'Shanghai',
        toPortCode: 'SGSIN',
        toPortName: 'Singapore',
        vesselName: 'Feeder 1',
        serviceName: 'FeedLink',
        plannedEtd: DateTime(2026, 11, 10),
        plannedEta: DateTime(2026, 11, 20),
      ),
      TransshipmentLegModel(
        legOrder: 2,
        legName: 'Leg 2',
        fromPortCode: 'SGSIN',
        fromPortName: 'Singapore',
        toPortCode: 'EGALY',
        toPortName: 'Alexandria',
        vesselName: 'Main 1',
        serviceName: 'AsiaMed',
        plannedEtd: DateTime(2026, 11, 21),
        plannedEta: DateTime(2026, 12, 1),
      ),
    ],
    lastFollowUpDate: now.subtract(const Duration(days: 4)),
    nextFollowUpDate: now.subtract(const Duration(hours: 5)), // Overdue
    estimatedArrival: DateTime(2026, 12, 1),
  );

  final trackingDueToday = _createTracking(
    trackingId: 30,
    importFileId: 3,
    legs: const [],
    lastFollowUpDate: now.subtract(const Duration(hours: 48)),
    nextFollowUpDate: now.add(const Duration(hours: 12)), // Due today (<= 24h)
    estimatedArrival: DateTime(2026, 10, 5),
  );

  final radarModel = LiveRadarOverviewModel(
    totalActiveShipments: 3,
    underwayCount: 2,
    approachingPortCount: 1,
    inPortCount: 0,
    delayedCount: 1,
    onTimeCount: 2,
    shipments: [trackingDirect, trackingTransit, trackingDueToday],
  );

  testWidgets('buildImportFilesTrackingColumns creates route_booking and tracking_pulse columns', (tester) async {
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          vesselTrackingRadarProvider.overrideWith((ref) => _FakeRadarNotifier(radarModel)),
          localeProvider.overrideWith((ref) {
            final n = LocaleNotifier();
            n.setLocale(const Locale('ar'));
            return n;
          }),
        ],
        child: Consumer(
          builder: (context, ref, _) {
            final density = ref.watch(displayDensityProvider);
            final columns = buildImportFilesTrackingColumns(
              ref: ref,
              isDark: false,
              isAr: true,
              density: density,
            );

            expect(columns.length, 2);
            expect(columns[0].id, 'route_booking');
            expect(columns[0].title, 'المسار ورقم الحجز');
            expect(columns[0].width, 140.0);

            expect(columns[1].id, 'tracking_pulse');
            expect(columns[1].title, 'نبض التتبع والموقع');
            expect(columns[1].width, 150.0);

            return MaterialApp(
              locale: const Locale('ar'),
              home: AppLocalizationsProvider(
                locale: const Locale('ar'),
                child: Scaffold(
                  body: Column(
                    children: [
                      // Cell 1: Direct route with booking WANHAI-7788
                      columns[0].cellBuilder(context, fileDirect, 0),
                      // Cell 2: Transit route with BK-8842
                      columns[0].cellBuilder(context, fileTransit, 1),
                      // Cell 3: SLA Up to date + Site Delivery (2026-11-10 + 13 = 2026-11-23)
                      columns[1].cellBuilder(context, fileDirect, 0),
                      // Cell 4: SLA Overdue + Site Delivery (2026-12-01 + 13 = 2026-12-14)
                      columns[1].cellBuilder(context, fileTransit, 1),
                      // Cell 5: SLA Due Today + Site Delivery (2026-10-05 + 13 = 2026-10-18)
                      columns[1].cellBuilder(context, fileDueToday, 2),
                    ],
                  ),
                ),
              ),
            );
          },
        ),
      ),
    );

    await tester.pumpAndSettle();

    // Verify Route badges
    expect(find.text('مباشر'), findsOneWidget);
    expect(find.text('ترانزيت'), findsOneWidget);

    // Verify Booking numbers
    expect(find.text('WANHAI-7788'), findsOneWidget);
    expect(find.text('BK-8842'), findsOneWidget);

    // Verify 72h SLA review badges
    expect(find.text('محدثة'), findsOneWidget);
    expect(find.text('متأخرة'), findsOneWidget);
    expect(find.text('تستحق اليوم'), findsOneWidget);

    // Verify Calculated Site Delivery Dates (POD ETA + 13 days)
    expect(find.text('2026-11-23'), findsOneWidget);
    expect(find.text('2026-12-14'), findsOneWidget);
    expect(find.text('2026-10-18'), findsOneWidget);
  });

  testWidgets('English localization titles and badges render correctly', (tester) async {
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          vesselTrackingRadarProvider.overrideWith((ref) => _FakeRadarNotifier(radarModel)),
          localeProvider.overrideWith((ref) {
            final n = LocaleNotifier();
            n.setLocale(const Locale('en'));
            return n;
          }),
        ],
        child: Consumer(
          builder: (context, ref, _) {
            final density = ref.watch(displayDensityProvider);
            final columns = buildImportFilesTrackingColumns(
              ref: ref,
              isDark: false,
              isAr: false,
              density: density,
            );

            expect(columns[0].title, 'Route & Booking No');
            expect(columns[1].title, '72h Tracking & Site Delivery');

            return MaterialApp(
              locale: const Locale('en'),
              home: AppLocalizationsProvider(
                locale: const Locale('en'),
                child: Scaffold(
                  body: Column(
                    children: [
                      columns[0].cellBuilder(context, fileDirect, 0),
                      columns[0].cellBuilder(context, fileTransit, 1),
                      columns[1].cellBuilder(context, fileDirect, 0),
                      columns[1].cellBuilder(context, fileTransit, 1),
                      columns[1].cellBuilder(context, fileDueToday, 2),
                    ],
                  ),
                ),
              ),
            );
          },
        ),
      ),
    );

    await tester.pumpAndSettle();

    // English route badges
    expect(find.text('Direct'), findsOneWidget);
    expect(find.text('Transit'), findsOneWidget);

    // English SLA badges
    expect(find.text('Up to Date'), findsOneWidget);
    expect(find.text('Overdue'), findsOneWidget);
    expect(find.text('Due Today'), findsOneWidget);
  });
}

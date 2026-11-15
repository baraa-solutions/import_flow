import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/widgets/buttons/app_button.dart';
import 'package:frontend/features/vessel_tracking/models/vessel_tracking_model.dart';
import 'package:frontend/features/vessel_tracking/widgets/container_track_trace_summary_card.dart';
import 'package:frontend/features/vessel_tracking/widgets/route_type_badge.dart';

void main() {
  group('ContainerTrackTraceSummaryCard Widget Tests', () {
    testWidgets('Renders all 4 sections with Egyptian Site Delivery formula correctly', (tester) async {
      tester.view.physicalSize = const Size(1400, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      bool fileTapped = false;
      bool arrivalConfirmed = false;
      bool carrierTrackerOpened = false;

      await tester.pumpWidget(
        MaterialApp(
          locale: AppLocales.arabic,
          supportedLocales: AppLocales.supportedLocales,
          localizationsDelegates: AppLocales.localizationsDelegates,
          home: Scaffold(
            body: SingleChildScrollView(
              child: ContainerTrackTraceSummaryCard(
                podEta: DateTime(2026, 10, 25),
                onTapImportFile: () => fileTapped = true,
                onConfirmArrival: () => arrivalConfirmed = true,
                onOpenCarrierTracker: () => carrierTrackerOpened = true,
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      // 1. Wrapped in SelectionArea
      expect(find.byType(SelectionArea), findsWidgets);

      // 2. Section A: Multi-Entity Header Row & Direct Route Badge
      expect(find.text('شحنة مباشرة (Direct Route)'), findsOneWidget);
      expect(find.textContaining('ملف الشحنة: IMP-2026-0001 (PET RESIN)'), findsOneWidget);
      expect(find.textContaining('المشروع: مشروع أبراج العاصمة الإدارية (Cost Center #104)'), findsOneWidget);
      expect(find.textContaining('الشركة المستوردة: الشركة المصرية للصناعات'), findsOneWidget);
      expect(find.textContaining('الخط الملاحي: MSC Mediterranean Shipping (B/L: MEDU1298412)'), findsOneWidget);

      // 3. Section B: Container Specs Bar
      expect(find.text('MSNU7490569'), findsOneWidget);
      expect(find.text("40' HIGH CUBE"), findsOneWidget);
      expect(find.text('ANTWERP, BE'), findsOneWidget);
      expect(find.textContaining('وصول الميناء (ETA): 25/10/2026'), findsOneWidget);

      // 4. Section C: Egyptian Site Delivery Calculation Formula Box (POD ETA + 13 days)
      expect(find.textContaining('موعد الوصول التقديري لموقع المشروع: 07/11/2026'), findsOneWidget);
      expect(find.text('حسبة وصول الموقع: ETA + 13 يوم'), findsOneWidget);

      // Stepper Breakdown Pills
      expect(find.text('رسو: 25/10'), findsOneWidget);
      expect(find.text('نموذج 4: +5 أيام (30/10)'), findsOneWidget);
      expect(find.text('تخليص: +7 أيام (06/11)'), findsOneWidget);
      expect(find.text('موقع: +1 يوم (07/11)'), findsOneWidget);

      // Early Warning Indicator Badge
      expect(
        find.textContaining('تنبيه توريدات الموقع: جاهزية الرافعات وأطقم التعتيق مطلوبة يوم 07/11/2026'),
        findsOneWidget,
      );

      // 5. Section D: Procedural Actions
      final confirmBtn = find.widgetWithText(AppButton, 'تأكيد رسو وتفريغ السفينة');
      final carrierBtn = find.widgetWithText(AppButton, 'تتبع الحاوية لدى الخط الملاحي');
      expect(confirmBtn, findsOneWidget);
      expect(carrierBtn, findsOneWidget);

      // Trigger buttons
      await tester.tap(confirmBtn);
      await tester.pumpAndSettle();
      expect(arrivalConfirmed, isTrue);

      await tester.tap(carrierBtn);
      await tester.pumpAndSettle();
      expect(carrierTrackerOpened, isTrue);

      // Tap import file badge
      await tester.tap(find.textContaining('ملف الشحنة: IMP-2026-0001 (PET RESIN)'));
      await tester.pumpAndSettle();
      expect(fileTapped, isTrue);
    });

    testWidgets('Renders Multi-Leg Transshipment Sync, Delay Variance & Cascading Site Delivery Ripple', (tester) async {
      tester.view.physicalSize = const Size(1400, 1100);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      final multiLegs = [
        TransshipmentLegModel(
          legOrder: 1,
          legName: 'Leg 1: Ocean',
          fromPortCode: 'BEANR',
          fromPortName: 'Antwerp',
          toPortCode: 'GRPIR',
          toPortName: 'Piraeus',
          vesselName: 'TRAIGUEN',
          serviceName: 'EMX',
          plannedEtd: DateTime(2026, 11, 21),
          plannedEta: DateTime(2026, 11, 28),
          actualAtd: DateTime(2026, 11, 21),
          actualAta: DateTime(2026, 11, 28),
          dwellWindowDays: 10,
          containerState: TransshipmentContainerState.transshipmentDischarged,
        ),
        TransshipmentLegModel(
          legOrder: 2,
          legName: 'Leg 2: Connecting Ocean',
          fromPortCode: 'GRPIR',
          fromPortName: 'Piraeus',
          toPortCode: 'EGPSD',
          toPortName: 'Port Said',
          vesselName: 'MAERSK WAKAYAMA',
          serviceName: 'EM1',
          plannedEtd: DateTime(2026, 12, 9),
          plannedEta: DateTime(2026, 12, 10),
          actualAtd: DateTime(2026, 12, 12), // 3 days departure delay
          actualAta: DateTime(2026, 12, 13), // 3 days arrival delay
          dwellWindowDays: 4,
          containerState: TransshipmentContainerState.transshipmentDischarged,
          delayReason: 'port congestion at Piraeus',
        ),
        TransshipmentLegModel(
          legOrder: 3,
          legName: 'Leg 3 (Feeder)',
          fromPortCode: 'EGPSD',
          fromPortName: 'Port Said',
          toPortCode: 'EGALY',
          toPortName: 'Alexandria',
          vesselName: 'PAN GG',
          serviceName: 'FEEDER-NORTH',
          plannedEtd: DateTime(2026, 12, 14),
          plannedEta: DateTime(2026, 12, 15),
          containerState: TransshipmentContainerState.transshipmentLoaded,
          isFeeder: true,
        ),
      ];

      final shipment = ShipmentTrackingModel(
        trackingId: 10,
        trackingCode: 'TRK-2026-ML',
        importFileId: 55,
        importFileCode: 'IMP-2026-MULTI',
        blNumber: 'MSCU881920',
        projectName: 'مشروع محطة الرياح',
        vesselId: 1,
        vesselName: 'TRAIGUEN',
        shippingLineName: 'Maersk Line',
        polPortCode: 'BEANR',
        polPortName: 'Antwerp',
        podPortCode: 'EGALY',
        podPortName: 'Alexandria',
        trackingMilestone: 'Full Transshipment Loaded',
        voyageProgressPct: 75.0,
        delayHours: 72.0,
        delaySeverity: 'DELAYED',
        routeWaypoints: [],
        baselinePodEta: DateTime(2026, 12, 15),
        legs: multiLegs,
      );

      // Verify model calculations
      expect(shipment.isDirectRoute, isFalse);
      expect(shipment.transshipmentCount, 2);
      expect(shipment.transshipmentHubNames, ['Piraeus', 'Port Said']);
      expect(shipment.totalDelayDays, 3);
      expect(shipment.effectiveBaselinePodEta, DateTime(2026, 12, 15));
      expect(shipment.effectivePodEta, DateTime(2026, 12, 18));
      // Site Delivery = 2026-12-18 + 13 days = 2026-12-31
      expect(shipment.effectiveSiteDelivery, DateTime(2026, 12, 31));

      await tester.pumpWidget(
        MaterialApp(
          locale: AppLocales.arabic,
          supportedLocales: AppLocales.supportedLocales,
          localizationsDelegates: AppLocales.localizationsDelegates,
          home: Scaffold(
            body: SingleChildScrollView(
              child: ContainerTrackTraceSummaryCard.fromShipment(
                shipment: shipment,
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      // 1. Verify Indirect Route Badge with 2 Transshipments (found in summary header & legs card)
      expect(
        find.text('ترانزيت متعدد المراحل (Indirect • 2 Transshipments: Piraeus, Port Said)'),
        findsWidgets,
      );
      expect(find.byType(RouteTypeBadge), findsNWidgets(2));

      // 2. Verify Cascading Site Delivery Ripple (2026-12-31)
      expect(find.textContaining('موعد الوصول التقديري لموقع المشروع: 31/12/2026'), findsOneWidget);
      expect(find.text('ترحيل متتالي (Ripple +3 يوم)'), findsOneWidget);
      expect(find.text('رسو: 18/12'), findsOneWidget);
      expect(find.text('موقع: +1 يوم (31/12)'), findsOneWidget);

      // 3. Verify Transshipment Legs Breakdown Card is rendered
      expect(find.text('مراحل الترانزيت والجدول الأساسي (Multi-Leg Baseline)'), findsOneWidget);
      expect(find.textContaining('موعد الوصول المخطط (Baseline): 2026-12-15 (24 يوم ترانزيت)'), findsOneWidget);
      expect(find.textContaining('الموعد المحدث مع الترحيل: 2026-12-18 (+3 يوم)'), findsOneWidget);

      // 4. Verify Legs rendering
      expect(find.text('Leg 1: Ocean'), findsOneWidget);
      expect(find.text('Antwerp (BEANR) ➔ Piraeus (GRPIR)'), findsOneWidget);
      expect(find.text('Leg 2: Connecting Ocean'), findsOneWidget);
      expect(find.text('Piraeus (GRPIR) ➔ Port Said (EGPSD)'), findsOneWidget);
      expect(find.text('Leg 3 (Feeder)'), findsOneWidget);
      expect(find.text('Port Said (EGPSD) ➔ Alexandria (EGALY)'), findsOneWidget);

      // 5. Verify Dwell Windows
      expect(
        find.textContaining('محطة الترانزيت 1 (Piraeus): فترة المكوث بالرصيف (Dwell Window)'),
        findsOneWidget,
      );
      expect(
        find.textContaining('محطة الترانزيت 2 (Port Said): فترة المكوث بالرصيف (Dwell Window)'),
        findsOneWidget,
      );

      // 6. Verify Delay Badges
      expect(find.text('منتظمة (On Schedule)'), findsWidgets);
      expect(find.text('ترحيل حرج (+3 يوم)'), findsOneWidget);
      expect(find.text('port congestion at Piraeus'), findsOneWidget);

      // 7. Verify Container State Badges
      expect(find.text('حالة الحاوية: تفريغ ترانزيت (Full Transshipment Discharged)'), findsWidgets);
      expect(find.text('حالة الحاوية: شحن ترانزيت (Full Transshipment Loaded)'), findsOneWidget);
    });
  });
}

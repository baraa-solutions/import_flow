import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/features/comprehensive_report/models/carrier_booking_dossier_model.dart';
import 'package:frontend/features/comprehensive_report/models/comprehensive_dossier_model.dart';
import 'package:frontend/features/comprehensive_report/widgets/carrier_tracking/confirmed_booking_details_card.dart';
import 'package:frontend/features/comprehensive_report/widgets/carrier_tracking/multi_leg_schedule_table.dart';
import 'package:frontend/features/comprehensive_report/widgets/carrier_tracking/periodic_tracking_pulse_card.dart';
import 'package:frontend/features/comprehensive_report/widgets/carrier_tracking/report_carrier_booking_and_tracking_card.dart';
import 'package:frontend/features/comprehensive_report/widgets/carrier_tracking/site_delivery_engine_card.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  Widget wrapWithTheme(Widget child, {Locale locale = const Locale('ar')}) {
    return MaterialApp(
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

  group('Confirmed Carrier Booking & Tracking Hub Models', () {
    test('OriginAgentModel serialization & properties', () {
      final model = OriginAgentModel.fromJson({
        'company_name': 'Sinotrans Global',
        'contact_person': 'Mr. Liu',
        'email': 'liu@sinotrans.com',
        'phone': '+86 21 1234 5678',
        'empty_pickup_depot': 'Depot 5',
      });

      expect(model.companyName, 'Sinotrans Global');
      expect(model.contactPerson, 'Mr. Liu');
      expect(model.email, 'liu@sinotrans.com');
      expect(model.isNotEmpty, isTrue);

      final json = model.toJson();
      expect(json['company_name'], 'Sinotrans Global');
      expect(json['empty_pickup_depot'], 'Depot 5');
    });

    test('CutOffDatesModel serialization', () {
      final model = CutOffDatesModel.fromJson({
        'doc_cutoff_date': '2026-10-25 18:00',
        'vgm_cutoff_date': '2026-10-26 12:00',
        'cargo_cutoff_date': '2026-10-27 23:59',
        'earliest_gate_in_date': '2026-10-20 08:00',
        'pol_terminal_name': 'Yangshan IV',
        'pod_terminal_name': 'Dekheila DCT',
      });

      expect(model.docCutoffDate, '2026-10-25 18:00');
      expect(model.vgmCutoffDate, '2026-10-26 12:00');
      expect(model.polTerminalName, 'Yangshan IV');
    });

    test('MultiLegScheduleItemModel delay & schedule calculations', () {
      final onScheduleLeg = MultiLegScheduleItemModel.fromJson({
        'leg_sequence': 1,
        'vessel_name': 'MSC OSCAR',
        'origin_port': 'Antwerp',
        'destination_port': 'Piraeus',
        'delay_variance_days': 0,
      });

      expect(onScheduleLeg.isOnSchedule, isTrue);
      expect(onScheduleLeg.isDelayed, isFalse);

      final delayedLeg = MultiLegScheduleItemModel.fromJson({
        'leg_sequence': 2,
        'vessel_name': 'MSC LILY',
        'origin_port': 'Piraeus',
        'destination_port': 'El Dekheila',
        'delay_variance_days': 4,
      });

      expect(delayedLeg.isOnSchedule, isFalse);
      expect(delayedLeg.isDelayed, isTrue);
      expect(delayedLeg.delayVarianceDays, 4);
    });

    test('PeriodicTrackingSummaryModel 72-hour pulse review states', () {
      const upToDate = PeriodicTrackingSummaryModel(
        reviewStatus: 'UP_TO_DATE',
        hoursSinceLastAudit: 24,
      );
      expect(upToDate.isUpToDate, isTrue);
      expect(upToDate.isOverdue, isFalse);

      const dueToday = PeriodicTrackingSummaryModel(
        reviewStatus: 'DUE_TODAY',
        hoursSinceLastAudit: 50,
      );
      expect(dueToday.isDueToday, isTrue);

      const overdue = PeriodicTrackingSummaryModel(
        reviewStatus: 'OVERDUE',
        hoursSinceLastAudit: 80,
      );
      expect(overdue.isOverdue, isTrue);
    });

    test('SiteDeliveryEngineModel Egyptian calculation: ETA + 5 + 7 + 1 = ETA + 13 days', () {
      final delivery = SiteDeliveryEngineModel.calculate(
        podEtaStr: '2026-11-01',
        plannedDateStr: '2026-11-12',
      );

      expect(delivery.totalLeadTimeDays, 13);
      expect(delivery.form4Days, 5);
      expect(delivery.customsDays, 7);
      expect(delivery.inlandDays, 1);
      // 2026-11-01 + 13 days = 2026-11-14
      expect(delivery.calculatedSiteArrivalDate, '2026-11-14');
      // Planned date was 2026-11-12, calculated is 2026-11-14 -> drift = +2 days
      expect(delivery.varianceDriftDays, 2);
      expect(delivery.isDriftWarning, isTrue);
      expect(delivery.driftSeverity, 'WARNING');
    });
  });

  group('Confirmed Carrier Booking UI Widgets Tests', () {
    final sampleBooking = CarrierBookingDossierModel(
      bookingConfirmationNo: 'BK-MSC-2026-991',
      carrierLine: 'Mediterranean Shipping Company (MSC)',
      forwarderAgentEgypt: 'Sorour Logistics Egypt',
      isDirectRoute: false,
      originAgent: const OriginAgentModel(
        companyName: 'Cosco Logistics China',
        contactPerson: 'Mr. Zhang Wei',
        email: 'ops@cosco.cn',
        phone: '+86 21 8888 9999',
        emptyPickupDepot: 'Yangshan Depot 3',
      ),
      cutOffDates: const CutOffDatesModel(
        docCutoffDate: '2026-10-25 18:00',
        vgmCutoffDate: '2026-10-26 12:00',
        cargoCutoffDate: '2026-10-27 23:59',
        earliestGateInDate: '2026-10-20 08:00',
        polTerminalName: 'Yangshan Terminal',
        podTerminalName: 'Dekheila DCT',
      ),
      multiLegSchedule: const [
        MultiLegScheduleItemModel(
          legSequence: 1,
          legType: 'MAIN_CARRIAGE',
          originPort: 'Shanghai Port',
          destinationPort: 'Piraeus Port',
          vesselName: 'MSC DIANA',
          voyageNumber: '2441W',
          delayVarianceDays: 0,
        ),
      ],
      periodicTracking: const PeriodicTrackingSummaryModel(
        reviewStatus: 'UP_TO_DATE',
        lastAuditTimestamp: '2026-11-09 10:00',
        lastAuditedBy: 'م. أحمد إبراهيم',
        containerNumber: 'MSCU-9081234',
        currentLocationStatus: 'مبحرة نحو ميناء بيريوس',
      ),
      siteDelivery: const SiteDeliveryEngineModel(
        podEta: '2026-11-10',
        calculatedSiteArrivalDate: '2026-11-23',
        plannedSiteArrivalDate: '2026-11-23',
        varianceDriftDays: 0,
        driftSeverity: 'NORMAL',
      ),
    );

    testWidgets('ConfirmedBookingDetailsCard renders booking details & route badge', (tester) async {
      tester.view.physicalSize = const Size(1920, 1080);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      await tester.pumpWidget(wrapWithTheme(ConfirmedBookingDetailsCard(booking: sampleBooking)));
      await tester.pumpAndSettle();

      expect(find.text('BK-MSC-2026-991'), findsOneWidget);
      expect(find.text('Mediterranean Shipping Company (MSC)'), findsOneWidget);
      expect(find.text('ترانزيت متعدد الموانئ'), findsOneWidget);
      expect(find.text('Cosco Logistics China'), findsOneWidget);
      expect(find.text('Mr. Zhang Wei'), findsOneWidget);
    });

    testWidgets('MultiLegScheduleTable renders leg sequence and route info', (tester) async {
      tester.view.physicalSize = const Size(1920, 1080);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      await tester.pumpWidget(wrapWithTheme(MultiLegScheduleTable(legs: sampleBooking.multiLegSchedule)));
      await tester.pumpAndSettle();

      expect(find.text('MSC DIANA (2441W)'), findsOneWidget);
      expect(find.text('Shanghai Port → Piraeus Port'), findsOneWidget);
      expect(find.text('في الموعد المحدد'), findsOneWidget);
    });

    testWidgets('PeriodicTrackingPulseCard renders SLA pulse & carrier deep link button', (tester) async {
      tester.view.physicalSize = const Size(1920, 1080);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      await tester.pumpWidget(wrapWithTheme(PeriodicTrackingPulseCard(tracking: sampleBooking.periodicTracking)));
      await tester.pumpAndSettle();

      expect(find.text('محدث'), findsOneWidget);
      expect(find.text('MSCU-9081234'), findsOneWidget);
      expect(find.text('رابط تتبع الناقل'), findsOneWidget);
    });

    testWidgets('SiteDeliveryEngineCard renders calculated date and 13-day lead time breakdown', (tester) async {
      tester.view.physicalSize = const Size(1920, 1080);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      await tester.pumpWidget(wrapWithTheme(SiteDeliveryEngineCard(delivery: sampleBooking.siteDelivery)));
      await tester.pumpAndSettle();

      expect(find.text('2026-11-23'), findsWidgets);
      expect(find.text('5 أيام'), findsOneWidget);
      expect(find.text('7 أيام'), findsOneWidget);
      expect(find.text('يوم واحد'), findsOneWidget);
      expect(find.text('13 يوماً'), findsOneWidget);
    });

    testWidgets('Executive ReportCarrierBookingAndTrackingCard renders all sub-cards', (tester) async {
      tester.view.physicalSize = const Size(1920, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      final file = ImportFileModel(
        importFileId: 105,
        importFileCode: 'IMP-2026-0005',
        companyName: 'SCAS For Construction',
        supplierName: 'Suzhou Yuheng',
        status: 'In Progress',
        currentStage: 'Phase 5: International Cargo Shipping',
        currentModule: 'P5',
        currentPhaseId: 5,
        progressPercent: 50.0,
        nextAction: 'Cargo Arrival',
        shipmentMode: 'Sea FCL',
        incotermCode: 'EXW',
        shipmentCategory: 'Standard Commercial',
        priority: 'High',
        owner: 'Operations Team',
        createdAt: '2026-10-01T10:00:00Z',
        updatedAt: '2026-10-25T14:30:00Z',
      );

      final dossier = ComprehensiveShipmentDossierModel(
        importFileId: 105,
        importFileCode: 'IMP-2026-0005',
        status: 'In Progress',
        currentStage: 'Phase 5',
        currentModule: 'P5',
        progressPercent: 50.0,
        nextAction: 'Cargo Arrival',
        companyName: 'SCAS For Construction',
        supplierName: 'Suzhou Yuheng',
        shipmentMode: 'Sea FCL',
        incotermCode: 'EXW',
        shipmentCategory: 'Standard Commercial',
        priority: 'High',
        createdAt: '2026-10-01',
        updatedAt: '2026-10-25',
        carrierBooking: sampleBooking,
      );

      await tester.pumpWidget(wrapWithTheme(ReportCarrierBookingAndTrackingCard(file: file, dossier: dossier)));
      await tester.pumpAndSettle();

      expect(find.text('الحجز الملاحي المعتمد والتتبع الدوري للشحنة'), findsOneWidget);
      expect(find.text('BK-MSC-2026-991'), findsOneWidget);
      expect(find.text('MSCU-9081234'), findsOneWidget);
      expect(find.text('2026-11-23'), findsWidgets);
    });
  });
}

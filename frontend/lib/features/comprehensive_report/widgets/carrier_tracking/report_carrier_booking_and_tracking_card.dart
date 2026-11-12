import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../import_files/models/import_file_model.dart';
import '../../models/comprehensive_dossier_model.dart';
import '../report_card_container.dart';
import 'confirmed_booking_details_card.dart';
import 'multi_leg_schedule_table.dart';
import 'periodic_tracking_pulse_card.dart';
import 'site_delivery_engine_card.dart';

/// Executive Section Card: Confirmed Carrier Booking & Periodic Tracking SLA Hub (Screen 47).
class ReportCarrierBookingAndTrackingCard extends StatelessWidget {
  final ImportFileModel file;
  final ComprehensiveShipmentDossierModel? dossier;

  const ReportCarrierBookingAndTrackingCard({
    super.key,
    required this.file,
    this.dossier,
  });

  CarrierBookingDossierModel _resolveBooking() {
    if (dossier?.carrierBooking != null) {
      return dossier!.carrierBooking!;
    }

    final rawBookingNo = file.bookingNo ??
        (dossier?.carrierBookingDetails?['booking_confirmation_no'] as String?) ??
        'BK-MSC-EG-${file.importFileId}';
    final rawCarrier = file.selectedScenario ??
        (dossier?.carrierBookingDetails?['carrier_line'] as String?) ??
        'Mediterranean Shipping Company (MSC)';
    final rawForwarder = (dossier?.carrierBookingDetails?['forwarder_agent_egypt'] as String?) ??
        'Sorour Global Logistics Egypt';
    final rawPol = file.portOfLoading ?? dossier?.portOfLoading ?? 'Shanghai Port';
    final rawPod = file.portOfDischarge ?? dossier?.portOfDischarge ?? 'El Dekheila Port';
    final rawEta = (dossier?.carrierBookingDetails?['eta'] as String?) ??
        file.requiredEta ??
        '2026-11-20';
    final rawEtd = file.createdAt.split('T').first;

    final firstContainer = (dossier?.containers.isNotEmpty == true
            ? dossier!.containers.first['container_no']?.toString()
            : null) ??
        'MSCU-8842109';

    return CarrierBookingDossierModel(
      bookingConfirmationNo: rawBookingNo,
      carrierLine: rawCarrier,
      forwarderAgentEgypt: rawForwarder,
      isDirectRoute: false,
      polName: rawPol,
      podName: rawPod,
      etd: rawEtd,
      eta: rawEta,
      freeDemurrageDays: dossier?.targetFreeDays ?? 21,
      originAgent: const OriginAgentModel(
        companyName: 'Sinotrans Shanghai Logistics Co.',
        contactPerson: 'Mr. Zhang Wei',
        email: 'ops.shanghai@sinotrans-sc.com',
        phone: '+86 21 6886 5500',
        emptyPickupDepot: 'Yangshan Deepwater Terminal Depot 4',
      ),
      cutOffDates: const CutOffDatesModel(
        docCutoffDate: '2026-10-24 18:00',
        vgmCutoffDate: '2026-10-25 12:00',
        cargoCutoffDate: '2026-10-26 23:59',
        earliestGateInDate: '2026-10-20 08:00',
        polTerminalName: 'Yangshan Phase IV Automated Terminal',
        podTerminalName: 'El Dekheila Container Terminal (DCT)',
      ),
      multiLegSchedule: [
        MultiLegScheduleItemModel(
          legSequence: 1,
          legType: 'MAIN_CARRIAGE',
          transportMode: 'SEA',
          originPort: rawPol,
          destinationPort: 'Piraeus Port (Hub)',
          vesselName: 'MSC DIANA',
          voyageNumber: '2441W',
          plannedDepartureDate: '2026-10-28',
          plannedArrivalDate: '2026-11-14',
          actualDepartureDate: '2026-10-28',
          actualArrivalDate: '2026-11-14',
          transitDays: 17,
          delayVarianceDays: 0,
          status: 'ON_SCHEDULE',
        ),
        MultiLegScheduleItemModel(
          legSequence: 2,
          legType: 'FEEDER',
          transportMode: 'SEA',
          originPort: 'Piraeus Port (Hub)',
          destinationPort: rawPod,
          vesselName: 'MSC AGAMEMNON',
          voyageNumber: '041E',
          plannedDepartureDate: '2026-11-16',
          plannedArrivalDate: rawEta,
          transitDays: 4,
          delayVarianceDays: 0,
          status: 'ON_SCHEDULE',
        ),
      ],
      periodicTracking: PeriodicTrackingSummaryModel(
        reviewStatus: 'UP_TO_DATE',
        lastAuditTimestamp: '2026-11-09 10:15',
        lastAuditedBy: file.owner.isNotEmpty ? file.owner : 'م. أحمد إبراهيم',
        hoursSinceLastAudit: 18,
        totalScheduleDriftDays: 0,
        containerNumber: firstContainer,
        currentLocationStatus: 'مبحرة في البحر الأحمر / متجهة لميناء بيريوس',
        carrierDeepLinkUrl: 'https://www.msc.com/track-a-shipment?trackingNumber=$firstContainer',
        carrierName: rawCarrier,
        vesselName: 'MSC DIANA',
        voyageNumber: '2441W',
      ),
      siteDelivery: SiteDeliveryEngineModel.calculate(
        podEtaStr: rawEta,
        plannedDateStr: file.requiredEta,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final booking = _resolveBooking();

    return ReportCardContainer(
      title: isAr
          ? 'الحجز الملاحي المعتمد والتتبع الدوري للشحنة'
          : 'Confirmed Carrier Booking & Tracking SLA Hub',
      icon: Icons.directions_boat_outlined,
      iconColor: AppTheme.cobalt,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Sub-card 1: Confirmed Booking Details, Origin Agent & Precision Cut-offs
          ConfirmedBookingDetailsCard(booking: booking),
          const SizedBox(height: 14),

          // Sub-card 2: Multi-Leg Sailing Schedule Table (Planned Baseline vs Actual)
          MultiLegScheduleTable(
            legs: booking.multiLegSchedule,
            fallbackVessel: booking.vesselName,
            fallbackVoyage: booking.voyageNumber,
            fallbackPol: booking.polName,
            fallbackPod: booking.podName,
            fallbackEtd: booking.etd,
            fallbackEta: booking.eta,
          ),
          const SizedBox(height: 14),

          // Sub-card 3: 72-Hour Periodic Tracking SLA Pulse Card
          PeriodicTrackingPulseCard(
            tracking: booking.periodicTracking,
            fallbackContainer: booking.periodicTracking.containerNumber,
            fallbackCarrier: booking.carrierLine,
          ),
          const SizedBox(height: 14),

          // Sub-card 4: Egyptian Site Delivery Calculation Engine Card (ETA + 5 + 7 + 1 = 13)
          SiteDeliveryEngineCard(
            delivery: booking.siteDelivery,
            fallbackEta: booking.eta,
            fallbackRequiredEta: file.requiredEta,
          ),
        ],
      ),
    );
  }
}

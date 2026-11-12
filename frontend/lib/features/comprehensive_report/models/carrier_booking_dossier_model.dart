library carrier_booking_dossier_model;

export 'site_delivery_engine_model.dart';
export 'periodic_tracking_summary_model.dart';
export 'multi_leg_schedule_item_model.dart';

import 'site_delivery_engine_model.dart';
import 'periodic_tracking_summary_model.dart';
import 'multi_leg_schedule_item_model.dart';

class OriginAgentModel {
  final String companyName;
  final String contactPerson;
  final String email;
  final String phone;
  final String emptyPickupDepot;
  final String? agentDataSentToSupplierDate;
  final String? agentDataReceivedDate;

  const OriginAgentModel({
    this.companyName = '',
    this.contactPerson = '',
    this.email = '',
    this.phone = '',
    this.emptyPickupDepot = '',
    this.agentDataSentToSupplierDate,
    this.agentDataReceivedDate,
  });

  bool get isEmpty =>
      companyName.isEmpty &&
      contactPerson.isEmpty &&
      email.isEmpty &&
      phone.isEmpty &&
      emptyPickupDepot.isEmpty;

  bool get isNotEmpty => !isEmpty;

  factory OriginAgentModel.fromJson(Map<String, dynamic> json) {
    return OriginAgentModel(
      companyName: json['company_name']?.toString() ??
          json['origin_agent_name']?.toString() ??
          '',
      contactPerson: json['contact_person']?.toString() ??
          json['origin_agent_contact_person']?.toString() ??
          '',
      email: json['email']?.toString() ??
          json['origin_agent_email']?.toString() ??
          '',
      phone: json['phone']?.toString() ??
          json['origin_agent_phone']?.toString() ??
          '',
      emptyPickupDepot: json['empty_pickup_depot']?.toString() ?? '',
      agentDataSentToSupplierDate:
          json['agent_data_sent_to_supplier_date']?.toString(),
      agentDataReceivedDate: json['agent_data_received_date']?.toString(),
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'company_name': companyName,
      'contact_person': contactPerson,
      'email': email,
      'phone': phone,
      'empty_pickup_depot': emptyPickupDepot,
      if (agentDataSentToSupplierDate != null)
        'agent_data_sent_to_supplier_date': agentDataSentToSupplierDate,
      if (agentDataReceivedDate != null)
        'agent_data_received_date': agentDataReceivedDate,
    };
  }
}

class CutOffDatesModel {
  final String? docCutoffDate;
  final String? vgmCutoffDate;
  final String? cargoCutoffDate;
  final String? earliestGateInDate;
  final String? fclCutoffDate;
  final String? dgCutoffDate;
  final String? siCutoffDate;
  final String? polTerminalName;
  final String? podTerminalName;

  const CutOffDatesModel({
    this.docCutoffDate,
    this.vgmCutoffDate,
    this.cargoCutoffDate,
    this.earliestGateInDate,
    this.fclCutoffDate,
    this.dgCutoffDate,
    this.siCutoffDate,
    this.polTerminalName,
    this.podTerminalName,
  });

  factory CutOffDatesModel.fromJson(Map<String, dynamic> json) {
    return CutOffDatesModel(
      docCutoffDate: json['doc_cutoff_date']?.toString(),
      vgmCutoffDate: json['vgm_cutoff_date']?.toString(),
      cargoCutoffDate: json['cargo_cutoff_date']?.toString() ??
          json['cargo_gate_in_cutoff_date']?.toString() ??
          json['fcl_cutoff_date']?.toString(),
      earliestGateInDate: json['earliest_gate_in_date']?.toString(),
      fclCutoffDate: json['fcl_cutoff_date']?.toString(),
      dgCutoffDate: json['dg_cutoff_date']?.toString(),
      siCutoffDate: json['si_cutoff_date']?.toString(),
      polTerminalName: json['pol_terminal_name']?.toString() ??
          json['pol_terminal']?.toString(),
      podTerminalName: json['pod_terminal_name']?.toString() ??
          json['pod_terminal']?.toString(),
    );
  }

  Map<String, dynamic> toJson() {
    return {
      if (docCutoffDate != null) 'doc_cutoff_date': docCutoffDate,
      if (vgmCutoffDate != null) 'vgm_cutoff_date': vgmCutoffDate,
      if (cargoCutoffDate != null) 'cargo_cutoff_date': cargoCutoffDate,
      if (earliestGateInDate != null)
        'earliest_gate_in_date': earliestGateInDate,
      if (fclCutoffDate != null) 'fcl_cutoff_date': fclCutoffDate,
      if (dgCutoffDate != null) 'dg_cutoff_date': dgCutoffDate,
      if (siCutoffDate != null) 'si_cutoff_date': siCutoffDate,
      if (polTerminalName != null) 'pol_terminal_name': polTerminalName,
      if (podTerminalName != null) 'pod_terminal_name': podTerminalName,
    };
  }
}

class CarrierBookingDossierModel {
  final String? bookingConfirmationNo;
  final String? carrierLine;
  final String? forwarderAgentEgypt;
  final String? blNumber;
  final String? vesselName;
  final String? voyageNumber;
  final String? polName;
  final String? podName;
  final String? etd;
  final String? eta;
  final String? atd;
  final String? ata;
  final bool isDirectRoute;
  final int totalTransitDays;
  final int freeDemurrageDays;
  final OriginAgentModel originAgent;
  final CutOffDatesModel cutOffDates;
  final List<MultiLegScheduleItemModel> multiLegSchedule;
  final PeriodicTrackingSummaryModel periodicTracking;
  final SiteDeliveryEngineModel siteDelivery;

  const CarrierBookingDossierModel({
    this.bookingConfirmationNo,
    this.carrierLine,
    this.forwarderAgentEgypt,
    this.blNumber,
    this.vesselName,
    this.voyageNumber,
    this.polName,
    this.podName,
    this.etd,
    this.eta,
    this.atd,
    this.ata,
    this.isDirectRoute = true,
    this.totalTransitDays = 0,
    this.freeDemurrageDays = 21,
    this.originAgent = const OriginAgentModel(),
    this.cutOffDates = const CutOffDatesModel(),
    this.multiLegSchedule = const [],
    this.periodicTracking = const PeriodicTrackingSummaryModel(),
    this.siteDelivery = const SiteDeliveryEngineModel(),
  });

  factory CarrierBookingDossierModel.fromJson(Map<String, dynamic> json) {
    final rawLegs = json['multi_leg_schedule'] as List<dynamic>? ??
        json['routing_legs_data'] as List<dynamic>? ??
        [];
    final parsedLegs = rawLegs
        .map((l) => MultiLegScheduleItemModel.fromJson(l as Map<String, dynamic>))
        .toList();

    final rawAgent = json['origin_agent'] as Map<String, dynamic>?;
    final parsedAgent = rawAgent != null
        ? OriginAgentModel.fromJson(rawAgent)
        : OriginAgentModel.fromJson(json);

    final rawCutoffs = json['cut_off_dates'] as Map<String, dynamic>?;
    final parsedCutoffs = rawCutoffs != null
        ? CutOffDatesModel.fromJson(rawCutoffs)
        : CutOffDatesModel.fromJson(json);

    final rawTracking = json['periodic_tracking'] as Map<String, dynamic>?;
    final parsedTracking = rawTracking != null
        ? PeriodicTrackingSummaryModel.fromJson(rawTracking)
        : PeriodicTrackingSummaryModel.fromJson(json);

    final rawDelivery = json['site_delivery'] as Map<String, dynamic>?;
    final parsedDelivery = rawDelivery != null
        ? SiteDeliveryEngineModel.fromJson(rawDelivery)
        : SiteDeliveryEngineModel.calculate(
            podEtaStr: json['eta']?.toString(),
            plannedDateStr: json['required_eta']?.toString(),
          );

    return CarrierBookingDossierModel(
      bookingConfirmationNo: json['booking_confirmation_no']?.toString() ??
          json['booking_no']?.toString(),
      carrierLine: json['carrier_line']?.toString() ??
          json['shipping_line_name']?.toString() ??
          json['carrier_name']?.toString(),
      forwarderAgentEgypt: json['forwarder_agent_egypt']?.toString() ??
          json['freight_forwarder_name']?.toString() ??
          json['forwarder_name']?.toString(),
      blNumber: json['bl_number']?.toString(),
      vesselName: json['vessel_name']?.toString(),
      voyageNumber: json['voyage_number']?.toString(),
      polName: json['pol_name']?.toString() ?? json['port_of_loading']?.toString(),
      podName: json['pod_name']?.toString() ?? json['port_of_discharge']?.toString(),
      etd: json['etd']?.toString(),
      eta: json['eta']?.toString(),
      atd: json['atd']?.toString(),
      ata: json['ata']?.toString(),
      isDirectRoute: json['is_direct_route'] as bool? ??
          (parsedLegs.length <= 1),
      totalTransitDays: (json['total_transit_days'] as num?)?.toInt() ?? 0,
      freeDemurrageDays: (json['free_demurrage_days'] as num?)?.toInt() ??
          (json['target_free_days'] as num?)?.toInt() ??
          21,
      originAgent: parsedAgent,
      cutOffDates: parsedCutoffs,
      multiLegSchedule: parsedLegs,
      periodicTracking: parsedTracking,
      siteDelivery: parsedDelivery,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      if (bookingConfirmationNo != null)
        'booking_confirmation_no': bookingConfirmationNo,
      if (carrierLine != null) 'carrier_line': carrierLine,
      if (forwarderAgentEgypt != null)
        'forwarder_agent_egypt': forwarderAgentEgypt,
      if (blNumber != null) 'bl_number': blNumber,
      if (vesselName != null) 'vessel_name': vesselName,
      if (voyageNumber != null) 'voyage_number': voyageNumber,
      if (polName != null) 'pol_name': polName,
      if (podName != null) 'pod_name': podName,
      if (etd != null) 'etd': etd,
      if (eta != null) 'eta': eta,
      if (atd != null) 'atd': atd,
      if (ata != null) 'ata': ata,
      'is_direct_route': isDirectRoute,
      'total_transit_days': totalTransitDays,
      'free_demurrage_days': freeDemurrageDays,
      'origin_agent': originAgent.toJson(),
      'cut_off_dates': cutOffDates.toJson(),
      'multi_leg_schedule': multiLegSchedule.map((l) => l.toJson()).toList(),
      'periodic_tracking': periodicTracking.toJson(),
      'site_delivery': siteDelivery.toJson(),
    };
  }
}

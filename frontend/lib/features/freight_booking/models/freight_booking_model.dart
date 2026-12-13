export 'booking_charge_model.dart';
export 'container_allocation_model.dart';
export 'transshipment_leg_model.dart';

import 'booking_charge_model.dart';
import 'container_allocation_model.dart';

/// Full domain model for a Freight Booking (carrier & forwarder allocation).
class ShipmentBookingModel {
  final int bookingId;
  final String bookingCode;
  final String? bookingConfirmationNo;
  final String? billOfLadingNo;
  final int? importFileId;
  final int? rfqRequestId;
  final int? scenarioSessionId;
  final int? scenarioItemId;
  final String? scenarioProviderName;
  final int? freightForwarderId;
  final String? freightForwarderName;
  final int? shippingLineId;
  final String? shippingLineName;
  final String shipmentType;
  final String transportMode;
  final String? masterAirWaybill;
  final String? houseAirWaybill;
  final String? flightNumber;
  final String? airlineCode;
  final String? airportTerminalName;
  final String? cfsTerminalName;
  final double? strippingFeesEgp;
  final double? chargeableWeightKg;

  // Multi-Leg Transshipment Routing
  final bool isDirectRoute;
  final List<Map<String, dynamic>> routingLegsData;
  final int totalTransitDays;

  // Origin Agent Suite
  final String? originAgentName;
  final String? originAgentContactPerson;
  final String? originAgentEmail;
  final String? originAgentPhone;
  final String? emptyPickupDepot;

  // Precision Cut-off Suite with Time (HH:mm) and Terminals/Ramps
  final String? vgmCutoffDate;
  final String? docCutoffDate;
  final String? fclCutoffDate;
  final String? dgCutoffDate;
  final String? earliestGateInDate;
  final String? polTerminalName;
  final String? podTerminalName;
  final String? agentDataSentToSupplierDate;
  final String? agentDataReceivedDate;

  final int? polLocationId;
  final String? polName;
  final int? podLocationId;
  final String? podName;
  final String? bookingRequestDate;
  final String? bookingConfirmationDate;
  final String? etd;
  final String? eta;
  final String? etaSource;
  final String? atd;
  final String? ata;
  final bool isAtaConfirmed;
  final int departureDelayDays;
  final int expectedWarehouseDays;
  final String? expectedWarehouseArrivalDate;
  final int transitTimeDays;
  final int? freeDemurrageDays;
  final String? cargoCutoffDate;
  final String? siCutoffDate;
  final String? vesselName;
  final String? voyageNumber;
  final String? containerReleaseOrderNo;
  final String freightTerms;
  final String? containerMismatchReason;
  final List<ContainerAllocationModel> containersData;
  final List<BookingChargeModel> costChargesData;
  final Map<String, dynamic> quotationDetailsData;
  final double? totalFreightCostUsd;
  final double originalFreightCostUsd;
  final double costSavingsUsd;
  final double costVarianceUsd;
  final String? savingsNotes;
  final String status;
  final String owner;
  final String? notes;
  final bool isActive;
  final String createdAt;
  final String updatedAt;
  final String? createdBy;
  final String? updatedBy;
  final String? importFileCode;

  bool get hasSavings => costSavingsUsd > 0.0;
  bool get hasCostIncrease => costVarianceUsd < 0.0 && originalFreightCostUsd > 0.0;
  double get savingsPercent => originalFreightCostUsd > 0.0 ? (costSavingsUsd / originalFreightCostUsd) * 100.0 : 0.0;
  bool get isAirFreight => transportMode == 'AIR_FREIGHT' || shipmentType.toLowerCase().contains('air');
  bool get isSeaLcl => transportMode == 'SEA_LCL' || shipmentType.toLowerCase().contains('lcl');
  bool get isSeaFcl => transportMode == 'SEA_FCL' || (!isAirFreight && !isSeaLcl);

  ShipmentBookingModel({
    required this.bookingId,
    required this.bookingCode,
    this.bookingConfirmationNo,
    this.billOfLadingNo,
    this.importFileId,
    this.rfqRequestId,
    this.scenarioSessionId,
    this.scenarioItemId,
    this.scenarioProviderName,
    this.freightForwarderId,
    this.freightForwarderName,
    this.shippingLineId,
    this.shippingLineName,
    this.shipmentType = 'Ocean FCL',
    this.transportMode = 'SEA_FCL',
    this.masterAirWaybill,
    this.houseAirWaybill,
    this.flightNumber,
    this.airlineCode,
    this.airportTerminalName,
    this.cfsTerminalName,
    this.strippingFeesEgp = 0.0,
    this.chargeableWeightKg = 0.0,
    this.isDirectRoute = true,
    this.routingLegsData = const [],
    this.totalTransitDays = 0,
    this.originAgentName,
    this.originAgentContactPerson,
    this.originAgentEmail,
    this.originAgentPhone,
    this.emptyPickupDepot,
    this.vgmCutoffDate,
    this.docCutoffDate,
    this.fclCutoffDate,
    this.dgCutoffDate,
    this.earliestGateInDate,
    this.polTerminalName,
    this.podTerminalName,
    this.agentDataSentToSupplierDate,
    this.agentDataReceivedDate,
    this.polLocationId,
    this.polName,
    this.podLocationId,
    this.podName,
    this.bookingRequestDate,
    this.bookingConfirmationDate,
    this.etd,
    this.eta,
    this.etaSource,
    this.atd,
    this.ata,
    this.isAtaConfirmed = false,
    this.departureDelayDays = 0,
    this.expectedWarehouseDays = 7,
    this.expectedWarehouseArrivalDate,
    this.transitTimeDays = 0,
    this.freeDemurrageDays,
    this.cargoCutoffDate,
    this.siCutoffDate,
    this.vesselName,
    this.voyageNumber,
    this.containerReleaseOrderNo,
    this.freightTerms = 'Collect',
    this.containerMismatchReason,
    this.containersData = const [],
    this.costChargesData = const [],
    this.quotationDetailsData = const {},
    this.totalFreightCostUsd,
    this.originalFreightCostUsd = 0.0,
    this.costSavingsUsd = 0.0,
    this.costVarianceUsd = 0.0,
    this.savingsNotes,
    this.status = 'Draft',
    this.owner = '',
    this.notes,
    this.isActive = true,
    required this.createdAt,
    required this.updatedAt,
    this.createdBy,
    this.updatedBy,
    this.importFileCode,
  });

  factory ShipmentBookingModel.fromJson(Map<String, dynamic> json) {
    final rawCont = json['containers_data'] as List<dynamic>? ?? [];
    final rawCost = json['cost_charges_data'] as List<dynamic>? ?? [];
    final rawQuote = json['quotation_details_data'] as Map<String, dynamic>? ?? {};
    final rawLegs = json['routing_legs_data'] as List<dynamic>? ?? [];

    return ShipmentBookingModel(
      bookingId: json['booking_id'],
      bookingCode: json['booking_code'] ?? '',
      bookingConfirmationNo: json['booking_confirmation_no'],
      billOfLadingNo: json['bill_of_lading_no'],
      importFileId: json['import_file_id'],
      rfqRequestId: json['rfq_request_id'],
      scenarioSessionId: json['scenario_session_id'],
      scenarioItemId: json['scenario_item_id'],
      scenarioProviderName: json['scenario_provider_name'],
      freightForwarderId: json['freight_forwarder_id'],
      freightForwarderName: json['freight_forwarder_name'],
      shippingLineId: json['shipping_line_id'],
      shippingLineName: json['shipping_line_name'],
      shipmentType: json['shipment_type'] ?? 'Ocean FCL',
      transportMode: json['transport_mode'] ?? 'SEA_FCL',
      masterAirWaybill: json['master_air_waybill'],
      houseAirWaybill: json['house_air_waybill'],
      flightNumber: json['flight_number'],
      airlineCode: json['airline_code'],
      airportTerminalName: json['airport_terminal_name'],
      cfsTerminalName: json['cfs_terminal_name'],
      strippingFeesEgp: (json['stripping_fees_egp'] as num?)?.toDouble() ?? 0.0,
      chargeableWeightKg: (json['chargeable_weight_kg'] as num?)?.toDouble() ?? 0.0,
      isDirectRoute: json['is_direct_route'] as bool? ?? true,
      routingLegsData: rawLegs.map((e) => Map<String, dynamic>.from(e as Map)).toList(),
      totalTransitDays: json['total_transit_days'] as int? ?? 0,
      originAgentName: json['origin_agent_name'] as String?,
      originAgentContactPerson: json['origin_agent_contact_person'] as String?,
      originAgentEmail: json['origin_agent_email'] as String?,
      originAgentPhone: json['origin_agent_phone'] as String?,
      emptyPickupDepot: json['empty_pickup_depot'] as String?,
      vgmCutoffDate: json['vgm_cutoff_date'] as String?,
      docCutoffDate: json['doc_cutoff_date'] as String?,
      fclCutoffDate: json['fcl_cutoff_date'] as String?,
      dgCutoffDate: json['dg_cutoff_date'] as String?,
      earliestGateInDate: json['earliest_gate_in_date'] as String?,
      polTerminalName: json['pol_terminal_name'] as String?,
      podTerminalName: json['pod_terminal_name'] as String?,
      agentDataSentToSupplierDate: json['agent_data_sent_to_supplier_date'] as String?,
      agentDataReceivedDate: json['agent_data_received_date'] as String?,
      polLocationId: json['pol_location_id'],
      polName: json['pol_name'],
      podLocationId: json['pod_location_id'],
      podName: json['pod_name'],
      bookingRequestDate: json['booking_request_date'],
      bookingConfirmationDate: json['booking_confirmation_date'],
      etd: json['etd'],
      eta: json['eta'],
      etaSource: json['eta_source'],
      atd: json['atd'],
      ata: json['ata'],
      isAtaConfirmed: json['is_ata_confirmed'] ?? false,
      departureDelayDays: json['departure_delay_days'] ?? 0,
      expectedWarehouseDays: json['expected_warehouse_days'] ?? 7,
      expectedWarehouseArrivalDate: json['expected_warehouse_arrival_date'],
      transitTimeDays: json['transit_time_days'] ?? 0,
      freeDemurrageDays: json['free_demurrage_days'] != null ? (json['free_demurrage_days'] as num).toInt() : null,
      cargoCutoffDate: json['cargo_cutoff_date'],
      siCutoffDate: json['si_cutoff_date'],
      vesselName: json['vessel_name'],
      voyageNumber: json['voyage_number'],
      containerReleaseOrderNo: json['container_release_order_no'],
      freightTerms: json['freight_terms'] ?? 'Collect',
      containerMismatchReason: json['container_mismatch_reason'],
      containersData: rawCont.map((c) => ContainerAllocationModel.fromJson(c)).toList(),
      costChargesData: rawCost.map((c) => BookingChargeModel.fromJson(c)).toList(),
      quotationDetailsData: rawQuote,
      totalFreightCostUsd: (json['total_freight_cost_usd'] as num?)?.toDouble(),
      originalFreightCostUsd: (json['original_freight_cost_usd'] as num?)?.toDouble() ?? (rawQuote['original_quote_total_usd'] as num?)?.toDouble() ?? 0.0,
      costSavingsUsd: (json['cost_savings_usd'] as num?)?.toDouble() ?? (rawQuote['cost_savings_usd'] as num?)?.toDouble() ?? 0.0,
      costVarianceUsd: (json['cost_variance_usd'] as num?)?.toDouble() ?? (rawQuote['cost_variance_usd'] as num?)?.toDouble() ?? 0.0,
      savingsNotes: json['savings_notes'],
      status: json['status'] ?? 'Draft',
      owner: json['owner'] ?? '',
      notes: json['notes'],
      isActive: json['is_active'] ?? true,
      createdAt: json['created_at'] ?? '',
      updatedAt: json['updated_at'] ?? '',
      createdBy: json['created_by'],
      updatedBy: json['updated_by'],
      importFileCode: json['import_file_code'],
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'booking_id': bookingId,
      'booking_code': bookingCode,
      'booking_confirmation_no': bookingConfirmationNo,
      'bill_of_lading_no': billOfLadingNo,
      'import_file_id': importFileId,
      'rfq_request_id': rfqRequestId,
      'scenario_session_id': scenarioSessionId,
      'scenario_item_id': scenarioItemId,
      'scenario_provider_name': scenarioProviderName,
      'freight_forwarder_id': freightForwarderId,
      'freight_forwarder_name': freightForwarderName,
      'shipping_line_id': shippingLineId,
      'shipping_line_name': shippingLineName,
      'shipment_type': shipmentType,
      'transport_mode': transportMode,
      'master_air_waybill': masterAirWaybill,
      'house_air_waybill': houseAirWaybill,
      'flight_number': flightNumber,
      'airline_code': airlineCode,
      'airport_terminal_name': airportTerminalName,
      'cfs_terminal_name': cfsTerminalName,
      'stripping_fees_egp': strippingFeesEgp,
      'chargeable_weight_kg': chargeableWeightKg,
      'is_direct_route': isDirectRoute,
      'routing_legs_data': routingLegsData,
      'total_transit_days': totalTransitDays,
      'origin_agent_name': originAgentName,
      'origin_agent_contact_person': originAgentContactPerson,
      'origin_agent_email': originAgentEmail,
      'origin_agent_phone': originAgentPhone,
      'empty_pickup_depot': emptyPickupDepot,
      'vgm_cutoff_date': vgmCutoffDate,
      'doc_cutoff_date': docCutoffDate,
      'fcl_cutoff_date': fclCutoffDate,
      'dg_cutoff_date': dgCutoffDate,
      'earliest_gate_in_date': earliestGateInDate,
      'pol_terminal_name': polTerminalName,
      'pod_terminal_name': podTerminalName,
      'agent_data_sent_to_supplier_date': agentDataSentToSupplierDate,
      'agent_data_received_date': agentDataReceivedDate,
      'pol_location_id': polLocationId,
      'pol_name': polName,
      'pod_location_id': podLocationId,
      'pod_name': podName,
      'etd': etd,
      'eta': eta,
      'eta_source': etaSource,
      'atd': atd,
      'ata': ata,
      'is_ata_confirmed': isAtaConfirmed,
      'departure_delay_days': departureDelayDays,
      'expected_warehouse_days': expectedWarehouseDays,
      'expected_warehouse_arrival_date': expectedWarehouseArrivalDate,
      'free_demurrage_days': freeDemurrageDays,
      'cargo_cutoff_date': cargoCutoffDate,
      'si_cutoff_date': siCutoffDate,
      'vessel_name': vesselName,
      'voyage_number': voyageNumber,
      'container_release_order_no': containerReleaseOrderNo,
      'freight_terms': freightTerms,
      'container_mismatch_reason': containerMismatchReason,
      'containers_data': containersData.map((c) => c.toJson()).toList(),
      'cost_charges_data': costChargesData.map((c) => c.toJson()).toList(),
      'quotation_details_data': quotationDetailsData,
      'total_freight_cost_usd': totalFreightCostUsd,
      'original_freight_cost_usd': originalFreightCostUsd,
      'cost_savings_usd': costSavingsUsd,
      'cost_variance_usd': costVarianceUsd,
      'savings_notes': savingsNotes,
      'status': status,
      'owner': owner,
      'created_by': createdBy,
      'updated_by': updatedBy,
      'notes': notes,
    };
  }
}

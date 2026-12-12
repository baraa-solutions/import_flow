import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/utils/container_requirement_engine.dart';
import '../../../shipping_scenarios/models/shipping_scenario_model.dart';
import '../../models/freight_booking_model.dart';
import '../../services/booking_charge_builder.dart';
import 'booking_cargo_metrics_calculator.dart';
import 'booking_form_date_time_helper.dart';
import 'booking_quote_form_data.dart';

/// Form controller that manages state, controllers, and payload assembly for [FreightBookingFormDialog].
class BookingFormController {
  late final TextEditingController bookingConfirmNo;
  late final TextEditingController pol;
  late final TextEditingController pod;
  late final TextEditingController vesselName;
  late final TextEditingController voyageNo;
  late final TextEditingController releaseOrderNo;
  late final TextEditingController freeDemurrage;
  late final TextEditingController expectedWhDays;
  late final TextEditingController transitDays;
  late final TextEditingController owner;
  late final TextEditingController notes;

  // Route Type & Multi-Leg Transshipment
  bool isDirectRoute = true;
  List<TransshipmentLegModel> transshipmentLegs = [];

  // Origin Agent Details Suite
  late final TextEditingController originAgentName;
  late final TextEditingController originAgentContact;
  late final TextEditingController originAgentEmail;
  late final TextEditingController originAgentPhone;
  late final TextEditingController emptyPickupDepot;
  DateTime? agentDataSentToSupplierDate;

  // Precision Cut-off Suite with Time (HH:mm) and Terminals/Ramps
  DateTime? docCutoffDate;
  late final TextEditingController docCutoffTime;
  DateTime? vgmCutoffDate;
  late final TextEditingController vgmCutoffTime;
  DateTime? fclCutoffDate;
  late final TextEditingController fclCutoffTime;
  DateTime? dgCutoffDate;
  late final TextEditingController dgCutoffTime;
  DateTime? earliestGateInDate;
  late final TextEditingController polTerminalName;
  late final TextEditingController podTerminalName;

  int? selectedImportFileId;
  int? selectedScenarioSessionId;
  int? selectedScenarioItemId;
  String? selectedScenarioProviderName;

  String shipmentType = 'Ocean FCL';
  String freightTerms = 'Collect';
  String status = 'Draft';
  String? shippingLineName;
  int? shippingLineId;
  String? freightForwarderName;
  int? freightForwarderId;
  int? polLocationId;
  int? podLocationId;
  int? rfqRequestId;

  DateTime? etd;
  DateTime? eta;
  String? etaSource;
  DateTime? atd;
  String? containerMismatchReason;

  List<ContainerAllocationModel> containers = [];
  List<BookingChargeModel> charges = [];
  int quoteRevision = 0;
  bool has40ftMismatch = false;
  bool has20ftMismatch = false;

  final quoteData = BookingQuoteFormData();

  bool get hasQuoteMismatch => has40ftMismatch || has20ftMismatch;
  FbkQuoteState get currentQuoteState => quoteData.toQuoteState();

  int get totalTransitDays =>
      transshipmentLegs.fold(0, (sum, l) => sum + l.transitDays + l.dwellWindowDays);

  void init(ShipmentBookingModel? b, bool isClone) {
    bookingConfirmNo = TextEditingController(text: isClone ? "" : (b?.bookingConfirmationNo ?? ""));
    pol = TextEditingController(text: b?.polName ?? '');
    pod = TextEditingController(text: b?.podName ?? '');
    vesselName = TextEditingController(text: isClone ? "" : (b?.vesselName ?? ""));
    voyageNo = TextEditingController(text: isClone ? "" : (b?.voyageNumber ?? ""));
    releaseOrderNo = TextEditingController(text: isClone ? "" : (b?.containerReleaseOrderNo ?? ""));
    freeDemurrage = TextEditingController(text: b?.freeDemurrageDays != null ? b!.freeDemurrageDays.toString() : '');
    expectedWhDays = TextEditingController(text: (b?.expectedWarehouseDays ?? 7).toString());
    transitDays = TextEditingController(text: (b != null && b.transitTimeDays > 0) ? b.transitTimeDays.toString() : '');
    owner = TextEditingController(text: isClone ? '' : (b?.owner ?? ''));
    notes = TextEditingController(text: b?.notes ?? '');

    isDirectRoute = b?.isDirectRoute ?? true;
    transshipmentLegs = (b?.routingLegsData != null && b!.routingLegsData.isNotEmpty)
        ? b.routingLegsData.map((e) => TransshipmentLegModel.fromJson(e)).toList()
        : [];

    originAgentName = TextEditingController(text: b?.originAgentName ?? '');
    originAgentContact = TextEditingController(text: b?.originAgentContactPerson ?? '');
    originAgentEmail = TextEditingController(text: b?.originAgentEmail ?? '');
    originAgentPhone = TextEditingController(text: b?.originAgentPhone ?? '');
    emptyPickupDepot = TextEditingController(text: b?.emptyPickupDepot ?? '');
    if (b?.agentDataSentToSupplierDate != null) {
      agentDataSentToSupplierDate = DateTime.tryParse(b!.agentDataSentToSupplierDate!);
    }

    final rawDoc = b?.docCutoffDate ?? b?.siCutoffDate;
    if (rawDoc != null) docCutoffDate = DateTime.tryParse(rawDoc);
    docCutoffTime = TextEditingController(text: BookingFormDateTimeHelper.extractTime(rawDoc));

    final rawVgm = b?.vgmCutoffDate;
    if (rawVgm != null) vgmCutoffDate = DateTime.tryParse(rawVgm);
    vgmCutoffTime = TextEditingController(text: BookingFormDateTimeHelper.extractTime(rawVgm));

    final rawFcl = b?.fclCutoffDate ?? b?.cargoCutoffDate;
    if (rawFcl != null) fclCutoffDate = DateTime.tryParse(rawFcl);
    fclCutoffTime = TextEditingController(text: BookingFormDateTimeHelper.extractTime(rawFcl));

    final rawDg = b?.dgCutoffDate;
    if (rawDg != null) dgCutoffDate = DateTime.tryParse(rawDg);
    dgCutoffTime = TextEditingController(text: BookingFormDateTimeHelper.extractTime(rawDg));

    if (b?.earliestGateInDate != null) earliestGateInDate = DateTime.tryParse(b!.earliestGateInDate!);
    polTerminalName = TextEditingController(text: b?.polTerminalName ?? '');
    podTerminalName = TextEditingController(text: b?.podTerminalName ?? '');

    selectedImportFileId = b?.importFileId;
    selectedScenarioSessionId = b?.scenarioSessionId;
    selectedScenarioItemId = b?.scenarioItemId;
    selectedScenarioProviderName = b?.scenarioProviderName;
    containerMismatchReason = b?.containerMismatchReason;

    shipmentType = b?.shipmentType ?? 'Ocean FCL';
    freightTerms = b?.freightTerms ?? 'Collect';
    status = isClone ? 'Draft' : (b?.status ?? 'Draft');
    shippingLineName = b?.shippingLineName;
    shippingLineId = b?.shippingLineId;
    freightForwarderName = b?.freightForwarderName;
    freightForwarderId = b?.freightForwarderId;
    polLocationId = b?.polLocationId;
    podLocationId = b?.podLocationId;
    rfqRequestId = b?.rfqRequestId;

    if (b?.etd != null) etd = DateTime.tryParse(b!.etd!);
    if (b?.eta != null) eta = DateTime.tryParse(b!.eta!);
    etaSource = isClone ? null : b?.etaSource;
    if (!isClone && b?.atd != null) atd = DateTime.tryParse(b!.atd!);

    if (b?.containersData != null && b!.containersData.isNotEmpty) containers = List.from(b.containersData);
    if (b?.costChargesData != null && b!.costChargesData.isNotEmpty) charges = List.from(b.costChargesData);
    if (b?.quotationDetailsData != null && b!.quotationDetailsData.isNotEmpty) {
      quoteData.loadFromMap(b.quotationDetailsData, fallbackOriginalQuoteTotalUsd: b.originalFreightCostUsd);
    }
  }

  void dispose() {
    bookingConfirmNo.dispose();
    pol.dispose();
    pod.dispose();
    vesselName.dispose();
    voyageNo.dispose();
    releaseOrderNo.dispose();
    freeDemurrage.dispose();
    expectedWhDays.dispose();
    transitDays.dispose();
    owner.dispose();
    notes.dispose();

    originAgentName.dispose();
    originAgentContact.dispose();
    originAgentEmail.dispose();
    originAgentPhone.dispose();
    emptyPickupDepot.dispose();

    docCutoffTime.dispose();
    vgmCutoffTime.dispose();
    fclCutoffTime.dispose();
    dgCutoffTime.dispose();
    polTerminalName.dispose();
    podTerminalName.dispose();
  }

  void reset() {
    selectedImportFileId = null;
    selectedScenarioSessionId = null;
    selectedScenarioItemId = null;
    selectedScenarioProviderName = null;
    bookingConfirmNo.clear();
    vesselName.clear();
    voyageNo.clear();
    notes.clear();
    releaseOrderNo.clear();
    shippingLineName = null;
    shippingLineId = null;
    freightForwarderName = null;
    freightForwarderId = null;
    polLocationId = null;
    pol.clear();
    podLocationId = null;
    pod.clear();
    etd = null;
    eta = null;
    etaSource = null;
    atd = null;
    freeDemurrage.text = '14';
    expectedWhDays.text = '7';
    transitDays.clear();
    status = 'Draft';
    containers = [];
    charges = [];
    quoteData.reset();

    isDirectRoute = true;
    transshipmentLegs = [];
    originAgentName.clear();
    originAgentContact.clear();
    originAgentEmail.clear();
    originAgentPhone.clear();
    emptyPickupDepot.clear();
    agentDataSentToSupplierDate = null;

    docCutoffDate = null;
    docCutoffTime.text = '18:00';
    vgmCutoffDate = null;
    vgmCutoffTime.text = '18:00';
    fclCutoffDate = null;
    fclCutoffTime.text = '18:00';
    dgCutoffDate = null;
    dgCutoffTime.text = '18:00';
    earliestGateInDate = null;
    polTerminalName.clear();
    podTerminalName.clear();
  }

  void applyScenarioQuote(ShippingEvaluationModel session, ShippingScenarioItemModel item) {
    quoteRevision++;
    selectedScenarioSessionId = session.sessionId;
    selectedScenarioItemId = item.itemId;
    selectedScenarioProviderName = item.providerName;
    shippingLineName = item.providerName;
    freightForwarderName = item.providerName;
    vesselName.text = item.vesselName;
    if (item.voyageNumber?.isNotEmpty == true) voyageNo.text = item.voyageNumber!;
    if (item.polName?.isNotEmpty == true) pol.text = item.polName!;
    if (item.podName?.isNotEmpty == true) pod.text = item.podName!;
    final pEtd = DateTime.tryParse(item.sailingDate);
    if (pEtd != null) etd = pEtd;
    final pEta = DateTime.tryParse(item.estimatedArrivalDate);
    if (pEta != null) {
      eta = pEta;
      etaSource = 'MANUAL';
    }
    if (etd != null && eta != null) {
      final diff = eta!.difference(etd!).inDays;
      transitDays.text = (diff > 0 ? diff : 0).toString();
    }
    freeDemurrage.text = item.freeTimeDays.toString();

    quoteData.applyScenarioItem(item);

    final newC = <ContainerAllocationModel>[];
    if (item.container40ftApplicable && item.container40ftQty > 0) {
      newC.add(ContainerAllocationModel(containerType: '40HC', quantity: item.container40ftQty));
    }
    if (item.container20ftApplicable && item.container20ftQty > 0) {
      newC.add(ContainerAllocationModel(containerType: '20GP', quantity: item.container20ftQty));
    }
    if (newC.isNotEmpty) {
      containers = newC;
      shipmentType = 'Ocean FCL';
    } else if (item.lclCbmApplicable && item.lclCbmQty > 0) {
      shipmentType = 'Ocean LCL';
    }
  }

  void updateEtd(DateTime d) {
    etd = d;
    final parsedDays = int.tryParse(transitDays.text.trim());
    if (parsedDays != null && parsedDays > 0 && (eta == null || etaSource == 'ESTIMATED')) {
      eta = d.add(Duration(days: parsedDays));
      etaSource = 'ESTIMATED';
    } else if (eta != null) {
      final diff = eta!.difference(d).inDays;
      if (diff >= 0) transitDays.text = diff.toString();
    }
  }

  void updateEta(DateTime d) {
    eta = d;
    etaSource = 'MANUAL';
    if (etd != null) {
      final diff = d.difference(etd!).inDays;
      if (diff >= 0) transitDays.text = diff.toString();
    }
  }

  void updateTransitDays(String raw) {
    final parsedDays = int.tryParse(raw.trim());
    final baseDate = atd ?? etd;
    if (parsedDays != null && parsedDays > 0 && baseDate != null) {
      eta = baseDate.add(Duration(days: parsedDays));
      etaSource = 'ESTIMATED';
    }
  }

  void updateContainerType(String val) {
    if (containers.isEmpty) {
      containers.add(ContainerAllocationModel(containerType: val, quantity: 1));
    } else {
      containers[0] = ContainerAllocationModel(
        containerType: val,
        quantity: containers[0].quantity,
        individualContainers: containers[0].individualContainers,
        vgmWeightKg: containers[0].vgmWeightKg,
      );
    }
  }

  void updateContainerQty(int q) {
    if (containers.isEmpty) {
      containers.add(ContainerAllocationModel(containerType: '40HC', quantity: q));
    } else {
      containers[0] = ContainerAllocationModel(
        containerType: containers[0].containerType,
        quantity: q,
        individualContainers: containers[0].individualContainers,
        vgmWeightKg: containers[0].vgmWeightKg,
      );
    }
  }

  String? getQuoteMismatchError(AppLocalizations l) {
    if (!hasQuoteMismatch) return null;
    if (has40ftMismatch && has20ftMismatch) return l.fbkQuoteEquipmentMismatchBoth;
    if (has40ftMismatch) return l.fbkQuoteEquipmentMismatch40ft;
    return l.fbkQuoteEquipmentMismatch20ft;
  }

  Map<String, dynamic> buildPayload({ShipmentBookingModel? bookingToEdit}) {
    final ownerText = owner.text.trim();
    final combinedDoc = BookingFormDateTimeHelper.combine(docCutoffDate, docCutoffTime.text);
    final combinedVgm = BookingFormDateTimeHelper.combine(vgmCutoffDate, vgmCutoffTime.text);
    final combinedFcl = BookingFormDateTimeHelper.combine(fclCutoffDate, fclCutoffTime.text);
    final combinedDg = BookingFormDateTimeHelper.combine(dgCutoffDate, dgCutoffTime.text);

    return {
      if (bookingConfirmNo.text.trim().isNotEmpty) 'booking_confirmation_no': bookingConfirmNo.text.trim(),
      'import_file_id': selectedImportFileId,
      if (rfqRequestId != null) 'rfq_request_id': rfqRequestId,
      'scenario_session_id': selectedScenarioSessionId,
      'scenario_item_id': selectedScenarioItemId,
      'scenario_provider_name': selectedScenarioProviderName,
      if (freightForwarderId != null) 'freight_forwarder_id': freightForwarderId,
      'freight_forwarder_name': freightForwarderName,
      if (shippingLineId != null) 'shipping_line_id': shippingLineId,
      'shipping_line_name': shippingLineName,
      'shipment_type': shipmentType,
      'transport_mode': shipmentType == 'Air' ? 'AIR_FREIGHT' : (shipmentType == 'Ocean LCL' ? 'SEA_LCL' : 'SEA_FCL'),
      if (bookingToEdit?.masterAirWaybill != null) 'master_air_waybill': bookingToEdit!.masterAirWaybill,
      if (bookingToEdit?.houseAirWaybill != null) 'house_air_waybill': bookingToEdit!.houseAirWaybill,
      if (bookingToEdit?.flightNumber != null) 'flight_number': bookingToEdit!.flightNumber,
      if (bookingToEdit?.airlineCode != null) 'airline_code': bookingToEdit!.airlineCode,
      if (bookingToEdit?.airportTerminalName != null) 'airport_terminal_name': bookingToEdit!.airportTerminalName,
      if (bookingToEdit?.cfsTerminalName != null) 'cfs_terminal_name': bookingToEdit!.cfsTerminalName,
      if (bookingToEdit?.strippingFeesEgp != null) 'stripping_fees_egp': bookingToEdit!.strippingFeesEgp,
      if (bookingToEdit?.chargeableWeightKg != null) 'chargeable_weight_kg': bookingToEdit!.chargeableWeightKg,
      if (polLocationId != null) 'pol_location_id': polLocationId,
      'pol_name': pol.text.trim(),
      if (podLocationId != null) 'pod_location_id': podLocationId,
      'pod_name': pod.text.trim(),
      'etd': etd?.toIso8601String(),
      'eta': eta?.toIso8601String(),
      if (etaSource != null) 'eta_source': etaSource,
      'atd': atd?.toIso8601String(),
      'free_demurrage_days': freeDemurrage.text.trim().isNotEmpty ? int.tryParse(freeDemurrage.text.trim()) : null,
      'expected_warehouse_days': int.parse(expectedWhDays.text.trim()),
      if (int.tryParse(transitDays.text.trim()) != null) 'transit_time_days': int.parse(transitDays.text.trim()),
      'vessel_name': vesselName.text.trim(),
      'voyage_number': voyageNo.text.trim(),
      'container_release_order_no': releaseOrderNo.text.trim(),
      'freight_terms': freightTerms,
      'container_mismatch_reason': containerMismatchReason,
      'containers_data': containers.map((c) => c.toJson()).toList(),
      'cost_charges_data': charges.map((c) => c.toJson()).toList(),
      'quotation_details_data': quoteData.toMap(),
      'original_freight_cost_usd': quoteData.originalQuoteTotalUsd,
      'status': status,
      if (ownerText.isNotEmpty) 'owner': ownerText,
      'notes': notes.text.trim(),

      // Overhaul Multi-Leg Routing
      'is_direct_route': isDirectRoute,
      'routing_legs_data': transshipmentLegs.map((l) => l.toJson()).toList(),
      'total_transit_days': totalTransitDays,

      // Origin Agent Suite
      'origin_agent_name': originAgentName.text.trim(),
      'origin_agent_contact_person': originAgentContact.text.trim(),
      'origin_agent_email': originAgentEmail.text.trim(),
      'origin_agent_phone': originAgentPhone.text.trim(),
      'empty_pickup_depot': emptyPickupDepot.text.trim(),
      if (agentDataSentToSupplierDate != null)
        'agent_data_sent_to_supplier_date': agentDataSentToSupplierDate!.toIso8601String(),

      // Precision Cut-offs Suite
      if (combinedDoc != null) 'doc_cutoff_date': combinedDoc.toIso8601String(),
      if (combinedDoc != null) 'si_cutoff_date': combinedDoc.toIso8601String(),
      if (combinedVgm != null) 'vgm_cutoff_date': combinedVgm.toIso8601String(),
      if (combinedFcl != null) 'fcl_cutoff_date': combinedFcl.toIso8601String(),
      if (combinedFcl != null) 'cargo_cutoff_date': combinedFcl.toIso8601String(),
      if (combinedDg != null) 'dg_cutoff_date': combinedDg.toIso8601String(),
      if (earliestGateInDate != null)
        'earliest_gate_in_date': earliestGateInDate!.toIso8601String(),
      'pol_terminal_name': polTerminalName.text.trim(),
      'pod_terminal_name': podTerminalName.text.trim(),
    };
  }

  static ContainerRecommendationResult? calculateCargoMetrics({
    required int? selectedImportFileId,
    required List<dynamic> importFiles,
    required List<dynamic> poList,
    required bool isStackable,
  }) =>
      BookingCargoMetricsCalculator.calculate(
        selectedImportFileId: selectedImportFileId,
        importFiles: importFiles,
        poList: poList,
        isStackable: isStackable,
      );
}

export 'dossier_section_summary_model.dart';
export 'dossier_export_confirm_model.dart';
export 'carrier_booking_dossier_model.dart';

import 'dossier_section_summary_model.dart';
import 'carrier_booking_dossier_model.dart';

/// Models for CLO-03 Comprehensive Shipment Dossier Export
class ComprehensiveShipmentDossierModel {
  final int importFileId;
  final String importFileCode;
  final String? customFileNumber;
  final String status, currentStage, currentModule, nextAction;
  final double progressPercent;
  final String? owner;
  final String createdAt, updatedAt;
  final String? dossierExportedAt, dossierExportedBy;

  final int? companyId;
  final String companyName;
  final int? supplierId;
  final String supplierName;
  final int? brokerId;
  final String? brokerName;

  final String shipmentMode, incotermCode, shipmentCategory, priority;
  final String? commodity, portOfLoading, portOfDischarge;
  final int totalPackages;
  final double grossWeightKg;
  final double? netWeightKg;
  final double totalCbm;
  final int targetFreeDays;

  final List<Map<String, dynamic>> purchaseOrders;
  final int posCount, invoicesCount, itemsCount;
  final Map<String, double> fobByCurrency;
  final double? totalFobFc, totalFobEgp;
  final String? fobCurrency, fobSource;
  final List<Map<String, dynamic>> itemsDetail;

  final String? acidNumber, acidIssueDate, acidExpiryDate;
  final String? form4No, form4Date, swiftNo;
  final String? form46No, form46Date, form46Status;
  final String? cargoxEnvelopeId, cargoxTransferredAt;

  final String? customsDeclarationNo, customsChannel, customsOffice;
  final double customsDutyAmount, vatAmount, scheduleTaxAmount, totalCustomsPaid;
  final String? customsReleasePermitNo, customsReleasedAt;

  final String? inlandCarrierName, inlandTruckPlateNo, inlandDriverName, inlandActualArrivalDate;
  final String? warehouseGrnCode, warehouseName;
  final int warehouseAcceptedQty, warehouseShortageQty, warehouseDamagedQty;
  final String? emptyContainersReturnedAt, emptyContainersEirNumbers;

  final String? financialSettlementStatus;
  final int financialSettlementInvoicesCount;
  final double financialSettlementTotalEgp, actualLandedCostTotalEgp;
  final double? actualLandedCostMarkupFactor;
  final double actualLandedCostVarianceEgp, actualLandedCostVariancePct;
  final String? actualLandedCostCalculatedAt;

  final List<DossierSectionSummaryModel> sections;
  final Map<String, bool> closureReadiness;
  final String? summaryNotes;

  final List<Map<String, dynamic>> containers;
  final Map<String, dynamic>? fxReconciliation;
  final List<Map<String, dynamic>> timelineEvents, etaRevisionsLog;
  final Map<String, dynamic>? cargoPhysicalSummary;
  final List<Map<String, dynamic>> similarPastShipments, recurringPatterns;
  final Map<String, dynamic>? institutionalKnowledge, smartReferenceCard;
  final String? smartRecommendation;
  final List<Map<String, dynamic>> packingLists;

  // Confirmed Carrier Booking & Periodic Tracking SLA Hub properties
  final CarrierBookingDossierModel? carrierBooking;
  final Map<String, dynamic>? carrierBookingDetails;
  final PeriodicTrackingSummaryModel? periodicTrackingSummary;
  final List<MultiLegScheduleItemModel> multiLegSchedule;
  final SiteDeliveryEngineModel? siteDeliveryCalculation;

  ComprehensiveShipmentDossierModel({
    required this.importFileId,
    required this.importFileCode,
    this.customFileNumber,
    required this.status,
    required this.currentStage,
    required this.currentModule,
    required this.progressPercent,
    required this.nextAction,
    this.owner,
    required this.createdAt,
    required this.updatedAt,
    this.dossierExportedAt,
    this.dossierExportedBy,
    this.companyId,
    required this.companyName,
    this.supplierId,
    required this.supplierName,
    this.brokerId,
    this.brokerName,
    required this.shipmentMode,
    required this.incotermCode,
    required this.shipmentCategory,
    required this.priority,
    this.commodity,
    this.portOfLoading,
    this.portOfDischarge,
    this.totalPackages = 0, this.grossWeightKg = 0.0, this.netWeightKg,
    this.totalCbm = 0.0, this.targetFreeDays = 21,
    this.purchaseOrders = const [], this.posCount = 0, this.invoicesCount = 0,
    this.fobByCurrency = const {}, this.totalFobFc, this.totalFobEgp,
    this.fobCurrency, this.fobSource, this.itemsCount = 0, this.itemsDetail = const [],
    this.acidNumber, this.acidIssueDate, this.acidExpiryDate,
    this.form4No, this.form4Date, this.swiftNo,
    this.form46No, this.form46Date, this.form46Status,
    this.cargoxEnvelopeId, this.cargoxTransferredAt,
    this.customsDeclarationNo, this.customsChannel, this.customsOffice,
    this.customsDutyAmount = 0.0, this.vatAmount = 0.0,
    this.scheduleTaxAmount = 0.0, this.totalCustomsPaid = 0.0,
    this.customsReleasePermitNo, this.customsReleasedAt,
    this.inlandCarrierName, this.inlandTruckPlateNo, this.inlandDriverName, this.inlandActualArrivalDate,
    this.warehouseGrnCode, this.warehouseName,
    this.warehouseAcceptedQty = 0, this.warehouseShortageQty = 0, this.warehouseDamagedQty = 0,
    this.emptyContainersReturnedAt, this.emptyContainersEirNumbers,
    this.financialSettlementStatus, this.financialSettlementInvoicesCount = 0,
    this.financialSettlementTotalEgp = 0.0, this.actualLandedCostTotalEgp = 0.0,
    this.actualLandedCostMarkupFactor, this.actualLandedCostVarianceEgp = 0.0,
    this.actualLandedCostVariancePct = 0.0, this.actualLandedCostCalculatedAt,
    this.sections = const [], this.closureReadiness = const {}, this.summaryNotes,
    this.containers = const [], this.fxReconciliation,
    this.timelineEvents = const [], this.etaRevisionsLog = const [],
    this.cargoPhysicalSummary, this.similarPastShipments = const [],
    this.recurringPatterns = const [], this.institutionalKnowledge,
    this.smartReferenceCard, this.smartRecommendation, this.packingLists = const [],
    this.carrierBooking, this.carrierBookingDetails,
    this.periodicTrackingSummary, this.multiLegSchedule = const [],
    this.siteDeliveryCalculation,
  });

  factory ComprehensiveShipmentDossierModel.fromJson(Map<String, dynamic> json) {
    var rawSections = json['sections'] as List<dynamic>? ?? [];
    var rawReadiness = json['closure_readiness'] as Map<String, dynamic>? ?? {};
    var rawPos = json['purchase_orders'] as List<dynamic>? ?? [];
    var rawItems = json['items_detail'] as List<dynamic>? ?? [];
    var rawContainers = json['containers'] as List<dynamic>? ?? [];
    var rawTimeline = json['timeline_events'] as List<dynamic>? ?? [];
    var rawEta = json['eta_revisions_log'] as List<dynamic>? ?? [];
    var rawSimilar = json['similar_past_shipments'] as List<dynamic>? ?? [];
    var rawPatterns = json['recurring_patterns'] as List<dynamic>? ?? [];
    var rawPackingLists = json['packing_lists'] as List<dynamic>? ?? [];
    var rawFx = json['fx_reconciliation'] as Map<String, dynamic>?;
    var rawFobByCurrency = json['fob_by_currency'] as Map<String, dynamic>? ?? {};
    Map<String, double> parsedFobByCurrency = rawFobByCurrency.map(
      (k, v) => MapEntry(k, (v as num?)?.toDouble() ?? 0.0),
    );

    // Parse Carrier Booking & Tracking Hub
    CarrierBookingDossierModel? parsedCarrierBooking;
    if (json['carrier_booking'] != null && json['carrier_booking'] is Map<String, dynamic>) {
      parsedCarrierBooking = CarrierBookingDossierModel.fromJson(json['carrier_booking'] as Map<String, dynamic>);
    } else if (json['carrier_booking_details'] != null && json['carrier_booking_details'] is Map<String, dynamic>) {
      parsedCarrierBooking = CarrierBookingDossierModel.fromJson(json['carrier_booking_details'] as Map<String, dynamic>);
    } else if (json['booking_confirmation_no'] != null || json['booking_no'] != null || json['shipping_line_name'] != null || json['carrier_name'] != null) {
      parsedCarrierBooking = CarrierBookingDossierModel.fromJson(json);
    }

    PeriodicTrackingSummaryModel? parsedTracking = parsedCarrierBooking?.periodicTracking;
    if (parsedTracking == null && json['periodic_tracking'] != null && json['periodic_tracking'] is Map<String, dynamic>) {
      parsedTracking = PeriodicTrackingSummaryModel.fromJson(json['periodic_tracking'] as Map<String, dynamic>);
    } else if (parsedTracking == null && json['periodic_tracking_summary'] != null && json['periodic_tracking_summary'] is Map<String, dynamic>) {
      parsedTracking = PeriodicTrackingSummaryModel.fromJson(json['periodic_tracking_summary'] as Map<String, dynamic>);
    }

    List<MultiLegScheduleItemModel> parsedLegs = parsedCarrierBooking?.multiLegSchedule ?? const [];
    if (parsedLegs.isEmpty && json['multi_leg_schedule'] is List<dynamic>) {
      parsedLegs = (json['multi_leg_schedule'] as List<dynamic>)
          .map((l) => MultiLegScheduleItemModel.fromJson(l as Map<String, dynamic>))
          .toList();
    }

    SiteDeliveryEngineModel? parsedDelivery = parsedCarrierBooking?.siteDelivery;
    if (parsedDelivery == null && json['site_delivery'] != null && json['site_delivery'] is Map<String, dynamic>) {
      parsedDelivery = SiteDeliveryEngineModel.fromJson(json['site_delivery'] as Map<String, dynamic>);
    } else if (parsedDelivery == null && json['site_delivery_calculation'] != null && json['site_delivery_calculation'] is Map<String, dynamic>) {
      parsedDelivery = SiteDeliveryEngineModel.fromJson(json['site_delivery_calculation'] as Map<String, dynamic>);
    }

    return ComprehensiveShipmentDossierModel(
      importFileId: json['import_file_id'] ?? 0,
      importFileCode: json['import_file_code'] ?? '',
      customFileNumber: json['custom_file_number'],
      status: json['status'] ?? 'Open',
      currentStage: json['current_stage'] ?? '',
      currentModule: json['current_module'] ?? '',
      progressPercent: (json['progress_percent'] as num?)?.toDouble() ?? 0.0,
      nextAction: json['next_action'] ?? '',
      owner: json['owner'],
      createdAt: json['created_at'] ?? '',
      updatedAt: json['updated_at'] ?? '',
      dossierExportedAt: json['dossier_exported_at'],
      dossierExportedBy: json['dossier_exported_by'],
      companyId: json['company_id'],
      companyName: json['company_name'] ?? '',
      supplierId: json['supplier_id'],
      supplierName: json['supplier_name'] ?? '',
      brokerId: json['broker_id'],
      brokerName: json['broker_name'],
      shipmentMode: json['shipment_mode'] ?? 'Sea FCL',
      incotermCode: json['incoterm_code'] ?? 'FOB',
      shipmentCategory: json['shipment_category'] ?? 'New Purchase',
      priority: json['priority'] ?? 'High',
      commodity: json['commodity'],
      portOfLoading: json['port_of_loading'],
      portOfDischarge: json['port_of_discharge'],
      totalPackages: json['total_packages'] as int? ?? 0,
      grossWeightKg: (json['gross_weight_kg'] as num?)?.toDouble() ?? 0.0,
      netWeightKg: (json['net_weight_kg'] as num?)?.toDouble(),
      totalCbm: (json['total_cbm'] as num?)?.toDouble() ?? 0.0,
      targetFreeDays: json['target_free_days'] as int? ?? 21,
      purchaseOrders: rawPos.map((p) => p as Map<String, dynamic>).toList(),
      posCount: json['pos_count'] as int? ?? (rawPos.isNotEmpty ? rawPos.length : 0),
      invoicesCount: json['invoices_count'] as int? ?? 0,
      fobByCurrency: parsedFobByCurrency,
      totalFobFc: (json['total_fob_fc'] as num?)?.toDouble(),
      totalFobEgp: (json['total_fob_egp'] as num?)?.toDouble(),
      fobCurrency: json['fob_currency'] as String?,
      fobSource: json['fob_source'] as String?,
      itemsCount: json['items_count'] as int? ?? 0,
      itemsDetail: rawItems.map((i) => i as Map<String, dynamic>).toList(),
      acidNumber: json['acid_number'],
      acidIssueDate: json['acid_issue_date'],
      acidExpiryDate: json['acid_expiry_date'],
      form4No: json['form4_no'],
      form4Date: json['form4_date'],
      swiftNo: json['swift_no'],
      form46No: json['form46_no'],
      form46Date: json['form46_date'],
      form46Status: json['form46_status'],
      cargoxEnvelopeId: json['cargox_envelope_id']?.toString(),
      cargoxTransferredAt: json['cargox_transferred_at'],
      customsDeclarationNo: json['customs_declaration_no'],
      customsChannel: json['customs_channel'],
      customsOffice: json['customs_office'],
      customsDutyAmount: (json['customs_duty_amount'] as num?)?.toDouble() ?? 0.0,
      vatAmount: (json['vat_amount'] as num?)?.toDouble() ?? 0.0,
      scheduleTaxAmount: (json['schedule_tax_amount'] as num?)?.toDouble() ?? 0.0,
      totalCustomsPaid: (json['total_customs_paid'] as num?)?.toDouble() ?? 0.0,
      customsReleasePermitNo: json['customs_release_permit_no'],
      customsReleasedAt: json['customs_released_at'],
      inlandCarrierName: json['inland_carrier_name'],
      inlandTruckPlateNo: json['inland_truck_plate_no'],
      inlandDriverName: json['inland_driver_name'],
      inlandActualArrivalDate: json['inland_actual_arrival_date'],
      warehouseGrnCode: json['warehouse_grn_code'],
      warehouseName: json['warehouse_name'],
      warehouseAcceptedQty: json['warehouse_accepted_qty'] as int? ?? 0,
      warehouseShortageQty: json['warehouse_shortage_qty'] as int? ?? 0,
      warehouseDamagedQty: json['warehouse_damaged_qty'] as int? ?? 0,
      emptyContainersReturnedAt: json['empty_containers_returned_at'],
      emptyContainersEirNumbers: json['empty_containers_eir_numbers'],
      financialSettlementStatus: json['financial_settlement_status'],
      financialSettlementInvoicesCount: json['financial_settlement_invoices_count'] as int? ?? 0,
      financialSettlementTotalEgp: (json['financial_settlement_total_egp'] as num?)?.toDouble() ?? 0.0,
      actualLandedCostTotalEgp: (json['actual_landed_cost_total_egp'] as num?)?.toDouble() ?? 0.0,
      actualLandedCostMarkupFactor: (json['actual_landed_cost_markup_factor'] as num?)?.toDouble(),
      actualLandedCostVarianceEgp: (json['actual_landed_cost_variance_egp'] as num?)?.toDouble() ?? 0.0,
      actualLandedCostVariancePct: (json['actual_landed_cost_variance_pct'] as num?)?.toDouble() ?? 0.0,
      actualLandedCostCalculatedAt: json['actual_landed_cost_calculated_at'],
      sections: rawSections.map((s) => DossierSectionSummaryModel.fromJson(s as Map<String, dynamic>)).toList(),
      closureReadiness: rawReadiness.map((k, v) => MapEntry(k, v == true)),
      summaryNotes: json['summary_notes'],
      containers: rawContainers.map((c) => c as Map<String, dynamic>).toList(),
      fxReconciliation: rawFx,
      timelineEvents: rawTimeline.map((t) => t as Map<String, dynamic>).toList(),
      etaRevisionsLog: rawEta.map((e) => e as Map<String, dynamic>).toList(),
      cargoPhysicalSummary: json['cargo_physical_summary'] as Map<String, dynamic>?,
      similarPastShipments: rawSimilar.map((s) => s as Map<String, dynamic>).toList(),
      recurringPatterns: rawPatterns.map((p) => p as Map<String, dynamic>).toList(),
      institutionalKnowledge: json['institutional_knowledge'] as Map<String, dynamic>?,
      smartReferenceCard: json['smart_reference_card'] as Map<String, dynamic>?,
      smartRecommendation: json['smart_recommendation'] as String?,
      packingLists: rawPackingLists.map((p) => p as Map<String, dynamic>).toList(),
      carrierBooking: parsedCarrierBooking,
      carrierBookingDetails: json['carrier_booking_details'] as Map<String, dynamic>? ?? parsedCarrierBooking?.toJson(),
      periodicTrackingSummary: parsedTracking,
      multiLegSchedule: parsedLegs,
      siteDeliveryCalculation: parsedDelivery,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'import_file_id': importFileId,
      'import_file_code': importFileCode,
      if (customFileNumber != null) 'custom_file_number': customFileNumber,
      'status': status,
      'current_stage': currentStage,
      'current_module': currentModule,
      'progress_percent': progressPercent,
      'next_action': nextAction,
      if (owner != null) 'owner': owner,
      'created_at': createdAt,
      'updated_at': updatedAt,
      if (dossierExportedAt != null) 'dossier_exported_at': dossierExportedAt,
      if (dossierExportedBy != null) 'dossier_exported_by': dossierExportedBy,
      if (companyId != null) 'company_id': companyId,
      'company_name': companyName,
      if (supplierId != null) 'supplier_id': supplierId,
      'supplier_name': supplierName,
      if (brokerId != null) 'broker_id': brokerId,
      if (brokerName != null) 'broker_name': brokerName,
      'shipment_mode': shipmentMode,
      'incoterm_code': incotermCode,
      'shipment_category': shipmentCategory,
      'priority': priority,
      if (commodity != null) 'commodity': commodity,
      if (portOfLoading != null) 'port_of_loading': portOfLoading,
      if (portOfDischarge != null) 'port_of_discharge': portOfDischarge,
      'total_packages': totalPackages,
      'gross_weight_kg': grossWeightKg,
      if (netWeightKg != null) 'net_weight_kg': netWeightKg,
      'total_cbm': totalCbm,
      'target_free_days': targetFreeDays,
      'purchase_orders': purchaseOrders,
      'pos_count': posCount,
      'invoices_count': invoicesCount,
      'fob_by_currency': fobByCurrency,
      if (totalFobFc != null) 'total_fob_fc': totalFobFc,
      if (totalFobEgp != null) 'total_fob_egp': totalFobEgp,
      if (fobCurrency != null) 'fob_currency': fobCurrency,
      if (fobSource != null) 'fob_source': fobSource,
      'items_count': itemsCount,
      'items_detail': itemsDetail,
      if (acidNumber != null) 'acid_number': acidNumber,
      if (form4No != null) 'form4_no': form4No,
      if (customsDeclarationNo != null) 'customs_declaration_no': customsDeclarationNo,
      if (warehouseGrnCode != null) 'warehouse_grn_code': warehouseGrnCode,
      if (emptyContainersEirNumbers != null) 'empty_containers_eir_numbers': emptyContainersEirNumbers,
      'actual_landed_cost_total_egp': actualLandedCostTotalEgp,
      if (actualLandedCostMarkupFactor != null) 'actual_landed_cost_markup_factor': actualLandedCostMarkupFactor,
      'actual_landed_cost_variance_egp': actualLandedCostVarianceEgp,
      'actual_landed_cost_variance_pct': actualLandedCostVariancePct,
      if (financialSettlementStatus != null) 'financial_settlement_status': financialSettlementStatus,
      'sections': sections.map((s) => s.toJson()).toList(),
      'closure_readiness': closureReadiness,
      if (summaryNotes != null) 'summary_notes': summaryNotes,
      'containers': containers,
      if (fxReconciliation != null) 'fx_reconciliation': fxReconciliation,
      'timeline_events': timelineEvents,
      'eta_revisions_log': etaRevisionsLog,
      if (cargoPhysicalSummary != null) 'cargo_physical_summary': cargoPhysicalSummary,
      'similar_past_shipments': similarPastShipments,
      'recurring_patterns': recurringPatterns,
      if (institutionalKnowledge != null) 'institutional_knowledge': institutionalKnowledge,
      if (smartReferenceCard != null) 'smart_reference_card': smartReferenceCard,
      if (smartRecommendation != null) 'smart_recommendation': smartRecommendation,
      'packing_lists': packingLists,
      if (carrierBooking != null) 'carrier_booking': carrierBooking!.toJson(),
      if (carrierBookingDetails != null) 'carrier_booking_details': carrierBookingDetails,
      if (periodicTrackingSummary != null) 'periodic_tracking_summary': periodicTrackingSummary!.toJson(),
      'multi_leg_schedule': multiLegSchedule.map((l) => l.toJson()).toList(),
      if (siteDeliveryCalculation != null) 'site_delivery_calculation': siteDeliveryCalculation!.toJson(),
    };
  }
}

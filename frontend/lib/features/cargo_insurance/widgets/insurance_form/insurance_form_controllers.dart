import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../freight_booking/providers/freight_booking_provider.dart';
import '../../../import_files/models/import_file_model.dart';
import '../../../purchase_orders/providers/purchase_orders_provider.dart';
import '../../models/cargo_insurance_model.dart';

class InsuranceFormControllers {
  String policyType = 'SPECIFIC';
  final TextEditingController insuredEntityCtrl = TextEditingController();
  final TextEditingController insuranceCompanyCtrl = TextEditingController();
  final TextEditingController policyNoCtrl = TextEditingController();

  String transportMode = 'OCEAN';
  final TextEditingController carrierCtrl = TextEditingController();
  final TextEditingController vesselFlightCtrl = TextEditingController();
  final TextEditingController voyageNoCtrl = TextEditingController();
  final TextEditingController trackingRefCtrl = TextEditingController();
  final TextEditingController polCtrl = TextEditingController();
  final TextEditingController podCtrl = TextEditingController();
  final TextEditingController finalDestCtrl = TextEditingController();

  String currency = 'USD';
  final TextEditingController exchangeRateCtrl = TextEditingController();
  final TextEditingController invoiceValueCtrl = TextEditingController(text: '0.0');
  final TextEditingController freightCostCtrl = TextEditingController(text: '0.0');
  final TextEditingController otherCostsCtrl = TextEditingController(text: '0.0');
  final TextEditingController markupCtrl = TextEditingController();

  // Egyptian Blueprint & Statutory Additions
  bool isUninsured = false;
  String? freightCurrency;
  final TextEditingController freightExchangeRateCtrl = TextEditingController();
  final TextEditingController customPremiumRateCtrl = TextEditingController();
  final TextEditingController netPremiumEgpCtrl = TextEditingController();

  String coverageClause = 'ICC_A';
  bool includeWarAndStrikes = true;
  final TextEditingController minPremiumCtrl = TextEditingController();
  final TextEditingController issuanceFeeCtrl = TextEditingController();
  final TextEditingController taxRateCtrl = TextEditingController();

  final TextEditingController goodsDescCtrl = TextEditingController();
  final TextEditingController packageCountCtrl = TextEditingController();
  final TextEditingController packageTypeCtrl = TextEditingController();
  final TextEditingController grossWeightCtrl = TextEditingController();
  final TextEditingController surveyAgentCtrl = TextEditingController();
  final TextEditingController claimsPayableAtCtrl = TextEditingController();
  final TextEditingController remarksCtrl = TextEditingController();

  void populateFromCertificate(CargoInsuranceModel c) {
    policyType = c.policyType;
    insuredEntityCtrl.text = c.insuredEntityName;
    insuranceCompanyCtrl.text = c.insuranceCompanyName ?? '';
    policyNoCtrl.text = c.policyNumber ?? '';
    transportMode = c.transportMode;
    carrierCtrl.text = c.carrierName ?? '';
    vesselFlightCtrl.text = c.vesselOrFlightNo ?? '';
    voyageNoCtrl.text = c.voyageNumber ?? '';
    trackingRefCtrl.text = c.trackingReference ?? '';
    polCtrl.text = c.portOfLoading;
    podCtrl.text = c.portOfDischarge;
    finalDestCtrl.text = c.finalDestination ?? '';
    currency = c.currency;
    exchangeRateCtrl.text = c.exchangeRate?.toString() ?? '';
    invoiceValueCtrl.text = c.invoiceValue.toString();
    freightCostCtrl.text = c.freightCost.toString();
    otherCostsCtrl.text = c.otherLogisticsCosts.toString();
    markupCtrl.text = c.markupPercentage.toString();
    isUninsured = c.isUninsured;
    freightCurrency = c.freightCurrency;
    freightExchangeRateCtrl.text = c.freightExchangeRate?.toString() ?? '';
    netPremiumEgpCtrl.text = c.netPremiumEgp > 0 ? c.netPremiumEgp.toString() : '';
    coverageClause = c.coverageClause;
    includeWarAndStrikes = c.includeWarAndStrikes;
    minPremiumCtrl.text = c.minimumPremium.toString();
    issuanceFeeCtrl.text = c.issuanceFee.toString();
    taxRateCtrl.text = c.taxRate.toString();
    goodsDescCtrl.text = c.goodsDescription ?? '';
    packageCountCtrl.text = c.packageCount?.toString() ?? '';
    packageTypeCtrl.text = c.packageType ?? '';
    grossWeightCtrl.text = c.grossWeightKg?.toString() ?? '';
    surveyAgentCtrl.text = c.surveyAgentInDestination ?? '';
    claimsPayableAtCtrl.text = c.claimsPayableAt ?? '';
    remarksCtrl.text = c.remarks ?? '';
  }

  void autoFillFromImportFile(WidgetRef ref, ImportFileModel file) {
    final bookings = ref.read(freightBookingProvider).value ?? [];
    final linkedBooking = bookings
        .where((b) => b.importFileId == file.importFileId && b.isActive)
        .firstOrNull;

    final purchaseOrders = ref.read(purchaseOrdersProvider).purchaseOrders;
    final linkedPOs = purchaseOrders
        .where((po) => po.importFileId == file.importFileId && po.isActive)
        .toList();

    String mode = 'OCEAN';
    final bookingMode = (linkedBooking?.shipmentType ?? '').toLowerCase();
    final fileMode = file.shipmentMode.toLowerCase();
    if (bookingMode.contains('air') || fileMode.contains('air') || fileMode.contains('جوي')) {
      mode = 'AIR';
    } else if (bookingMode.contains('land') || bookingMode.contains('road') || fileMode.contains('land') || fileMode.contains('road') || fileMode.contains('بري')) {
      mode = 'ROAD';
    }

    String pol = file.portOfLoading?.trim() ?? '';
    if (pol.isEmpty && linkedBooking != null && (linkedBooking.polName?.trim().isNotEmpty ?? false)) {
      pol = linkedBooking.polName!.trim();
    }
    String pod = file.portOfDischarge?.trim() ?? '';
    if (pod.isEmpty && linkedBooking != null && (linkedBooking.podName?.trim().isNotEmpty ?? false)) {
      pod = linkedBooking.podName!.trim();
    }

    String? carrier = linkedBooking?.shippingLineName;
    String? vessel = linkedBooking?.vesselName;
    String? voyage = linkedBooking?.voyageNumber;
    String? tracking = file.blNumber ?? linkedBooking?.billOfLadingNo ?? file.courierTrackingNo;

    double invVal = 0.0;
    String curr = 'USD';
    if (linkedPOs.isNotEmpty) {
      invVal = linkedPOs.fold<double>(0.0, (acc, po) => acc + po.totalAmountFob);
    } else if (file.invoicesData.isNotEmpty) {
      for (final inv in file.invoicesData) {
        invVal += inv.amount;
        if (inv.currency.isNotEmpty) {
          curr = inv.currency;
        }
      }
    } else if (file.estimatedCost > 0) {
      invVal = file.estimatedCost;
      curr = file.estimatedCostCurrency;
    }

    double freightCost = 0.0;
    if (file.inlandTransportCostEgp > 0) {
      freightCost = file.inlandTransportCostEgp;
    }

    int? pkgCount;
    double? grossWeight;
    String? goodsDesc;
    if (file.packingListsData.isNotEmpty) {
      pkgCount = file.packingListsData.fold<int>(0, (acc, pl) => acc + pl.totalPackages);
      grossWeight = file.packingListsData.fold<double>(0.0, (acc, pl) => acc + pl.grossWeightKg);
    }
    if (file.productCategory != null && file.productCategory!.isNotEmpty) {
      goodsDesc = file.productCategory;
      if (file.hsCode != null && file.hsCode!.isNotEmpty) {
        goodsDesc = '$goodsDesc (HS: ${file.hsCode})';
      }
    }

    insuredEntityCtrl.text = file.companyName.trim();
    transportMode = mode;
    polCtrl.text = pol;
    podCtrl.text = pod;
    isUninsured = file.isUninsured;
    if (carrier != null && carrier.isNotEmpty) carrierCtrl.text = carrier;
    if (vessel != null && vessel.isNotEmpty) vesselFlightCtrl.text = vessel;
    if (voyage != null && voyage.isNotEmpty) voyageNoCtrl.text = voyage;
    if (tracking != null && tracking.isNotEmpty) trackingRefCtrl.text = tracking;

    invoiceValueCtrl.text = invVal > 0.0 ? invVal.toStringAsFixed(2) : '0.0';
    freightCostCtrl.text = freightCost > 0.0 ? freightCost.toStringAsFixed(2) : '0.0';
    currency = curr;

    if (pkgCount != null) packageCountCtrl.text = pkgCount.toString();
    if (grossWeight != null) grossWeightCtrl.text = grossWeight.toStringAsFixed(1);
    if (goodsDesc != null && goodsDesc.isNotEmpty) goodsDescCtrl.text = goodsDesc;
  }

  double? _optionalNumber(TextEditingController c) => double.tryParse(c.text.trim());

  Map<String, dynamic> toCalculationPayload() {
    return {
      'invoice_value': double.tryParse(invoiceValueCtrl.text) ?? 0.0,
      'freight_cost': double.tryParse(freightCostCtrl.text) ?? 0.0,
      'other_costs': double.tryParse(otherCostsCtrl.text) ?? 0.0,
      'coverage_clause': coverageClause,
      'transport_mode': transportMode,
      'include_war_and_strikes': includeWarAndStrikes,
      'currency': currency,
      'is_uninsured': isUninsured,
      'is_egyptian_statutory': true,
      if (_optionalNumber(exchangeRateCtrl) != null) 'exchange_rate': _optionalNumber(exchangeRateCtrl),
      if (freightCurrency != null) 'freight_currency': freightCurrency,
      if (_optionalNumber(freightExchangeRateCtrl) != null) 'freight_exchange_rate': _optionalNumber(freightExchangeRateCtrl),
      if (_optionalNumber(customPremiumRateCtrl) != null) 'custom_premium_rate': _optionalNumber(customPremiumRateCtrl),
      if (_optionalNumber(netPremiumEgpCtrl) != null) 'net_premium_egp': _optionalNumber(netPremiumEgpCtrl),
      if (_optionalNumber(markupCtrl) != null) 'markup_percentage': _optionalNumber(markupCtrl),
      if (_optionalNumber(minPremiumCtrl) != null) 'minimum_premium': _optionalNumber(minPremiumCtrl),
      if (_optionalNumber(issuanceFeeCtrl) != null) 'issuance_fee': _optionalNumber(issuanceFeeCtrl),
      if (_optionalNumber(taxRateCtrl) != null) 'tax_rate': _optionalNumber(taxRateCtrl),
    };
  }

  Map<String, dynamic> toSavePayload(int? selectedImportFileId) {
    return {
      'import_file_id': selectedImportFileId,
      'policy_type': policyType,
      'insured_entity_name': insuredEntityCtrl.text.trim(),
      'insurance_company_name': insuranceCompanyCtrl.text.trim().isNotEmpty ? insuranceCompanyCtrl.text.trim() : null,
      'policy_number': policyNoCtrl.text.trim().isNotEmpty ? policyNoCtrl.text.trim() : null,
      'transport_mode': transportMode,
      'carrier_name': carrierCtrl.text.trim().isNotEmpty ? carrierCtrl.text.trim() : null,
      'vessel_or_flight_no': vesselFlightCtrl.text.trim().isNotEmpty ? vesselFlightCtrl.text.trim() : null,
      'voyage_number': voyageNoCtrl.text.trim().isNotEmpty ? voyageNoCtrl.text.trim() : null,
      'tracking_reference': trackingRefCtrl.text.trim().isNotEmpty ? trackingRefCtrl.text.trim() : null,
      'port_of_loading': polCtrl.text.trim(),
      'port_of_discharge': podCtrl.text.trim(),
      'final_destination': finalDestCtrl.text.trim().isNotEmpty ? finalDestCtrl.text.trim() : null,
      'currency': currency,
      'is_uninsured': isUninsured,
      if (_optionalNumber(exchangeRateCtrl) != null) 'exchange_rate': _optionalNumber(exchangeRateCtrl),
      if (freightCurrency != null) 'freight_currency': freightCurrency,
      if (_optionalNumber(freightExchangeRateCtrl) != null) 'freight_exchange_rate': _optionalNumber(freightExchangeRateCtrl),
      if (_optionalNumber(customPremiumRateCtrl) != null) 'custom_premium_rate': _optionalNumber(customPremiumRateCtrl),
      if (_optionalNumber(netPremiumEgpCtrl) != null) 'net_premium_egp': _optionalNumber(netPremiumEgpCtrl),
      'invoice_value': double.tryParse(invoiceValueCtrl.text) ?? 0.0,
      'freight_cost': double.tryParse(freightCostCtrl.text) ?? 0.0,
      'other_logistics_costs': double.tryParse(otherCostsCtrl.text) ?? 0.0,
      if (_optionalNumber(markupCtrl) != null) 'markup_percentage': _optionalNumber(markupCtrl),
      'coverage_clause': coverageClause,
      'include_war_and_strikes': includeWarAndStrikes,
      if (_optionalNumber(minPremiumCtrl) != null) 'minimum_premium': _optionalNumber(minPremiumCtrl),
      if (_optionalNumber(issuanceFeeCtrl) != null) 'issuance_fee': _optionalNumber(issuanceFeeCtrl),
      if (_optionalNumber(taxRateCtrl) != null) 'tax_rate': _optionalNumber(taxRateCtrl),
      'goods_description': goodsDescCtrl.text.trim().isNotEmpty ? goodsDescCtrl.text.trim() : null,
      'package_count': int.tryParse(packageCountCtrl.text),
      'package_type': packageTypeCtrl.text.trim().isNotEmpty ? packageTypeCtrl.text.trim() : null,
      'gross_weight_kg': double.tryParse(grossWeightCtrl.text),
      'survey_agent_in_destination': surveyAgentCtrl.text.trim().isNotEmpty ? surveyAgentCtrl.text.trim() : null,
      'claims_payable_at': claimsPayableAtCtrl.text.trim().isNotEmpty ? claimsPayableAtCtrl.text.trim() : null,
      'remarks': remarksCtrl.text.trim().isNotEmpty ? remarksCtrl.text.trim() : null,
    };
  }

  void dispose() {
    insuredEntityCtrl.dispose();
    insuranceCompanyCtrl.dispose();
    policyNoCtrl.dispose();
    carrierCtrl.dispose();
    vesselFlightCtrl.dispose();
    voyageNoCtrl.dispose();
    trackingRefCtrl.dispose();
    polCtrl.dispose();
    podCtrl.dispose();
    finalDestCtrl.dispose();
    exchangeRateCtrl.dispose();
    invoiceValueCtrl.dispose();
    freightCostCtrl.dispose();
    otherCostsCtrl.dispose();
    markupCtrl.dispose();
    freightExchangeRateCtrl.dispose();
    customPremiumRateCtrl.dispose();
    netPremiumEgpCtrl.dispose();
    minPremiumCtrl.dispose();
    issuanceFeeCtrl.dispose();
    taxRateCtrl.dispose();
    goodsDescCtrl.dispose();
    packageCountCtrl.dispose();
    packageTypeCtrl.dispose();
    grossWeightCtrl.dispose();
    surveyAgentCtrl.dispose();
    claimsPayableAtCtrl.dispose();
    remarksCtrl.dispose();
  }
}

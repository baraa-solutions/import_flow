import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../customs_tariff/models/customs_tariff_model.dart';
import '../../../customs_tariff/providers/customs_tariff_provider.dart';
import '../../services/customs_declaration46_calculator.dart';
import '../form46_variance_bar.dart';
import 'declaration46_form_controllers.dart';

class Form46RevisedEstimate {
  final double cif;
  final double duty;
  final double vat;
  final double other;
  final double total;
  final bool isLocalEstimate;

  const Form46RevisedEstimate({
    required this.cif,
    required this.duty,
    required this.vat,
    required this.other,
    required this.total,
    this.isLocalEstimate = false,
  });
}

class Declaration46CalculationHelper {
  static Form46RevisedEstimate calculateRevised({
    required double fobForeign,
    required double fxRate,
    required double freight,
    required double insurance,
    required double discharge,
    required double newFees,
    required double dutyRate,
    required double vatRate,
    required double devRate,
    required double serviceRate,
    required double scheduleTaxRate,
    required double importFeeRate,
  }) {
    double rnd(double v) => (v * 100).roundToDouble() / 100;
    // Unloading (discharge) belongs in CIF once, never in `other`.
    final cif = rnd((fobForeign * fxRate) + freight + insurance + discharge);
    final duty = rnd(cif * (dutyRate / 100.0));
    final vatBase = cif + duty;
    final vat = rnd(vatBase * (vatRate / 100.0));
    final scheduleTax = rnd(cif * (scheduleTaxRate / 100.0));
    final devFee = rnd(cif * (devRate / 100.0));
    final serviceFee = rnd(cif * (serviceRate / 100.0));
    final importFee = rnd(cif * (importFeeRate / 100.0));
    final other = rnd(scheduleTax + devFee + serviceFee + importFee + newFees);
    final total = rnd(duty + vat + other);

    return Form46RevisedEstimate(
      cif: cif,
      duty: duty,
      vat: vat,
      other: other,
      total: total,
      isLocalEstimate: true,
    );
  }

  /// Calls the central backend customs engine for Column B (Revised Estimate)
  /// so Form 46 never runs divergent parallel math when tariffs are available.
  static Future<Form46RevisedEstimate> resolveRevisedForForm({
    required WidgetRef ref,
    required Declaration46FormControllers controllers,
    required List<CustomsTariffModel> matchedTariffs,
    required DateTime declarationDate,
    required double fobForeign,
    required double fallbackFxRate,
    required double? appliedDutyRate,
  }) async {
    final fxRate = double.tryParse(controllers.revisedFxRateCtrl.text) ?? fallbackFxRate;
    final freight = double.tryParse(controllers.approvedFreightCtrl.text) ?? 0.0;
    final insurance = double.tryParse(controllers.actualInsuranceCtrl.text) ?? 0.0;
    final discharge = double.tryParse(controllers.dischargeExpensesCtrl.text) ?? 0.0;
    final newFees = double.tryParse(controllers.newCustomsFeesCtrl.text) ?? 0.0;

    if (matchedTariffs.isNotEmpty && fobForeign > 0 && fxRate > 0) {
      final engineRes = await calculateRevisedViaEngine(
        ref: ref,
        currency: 'USD',
        fobForeign: fobForeign,
        fxRate: fxRate,
        freightEgp: freight,
        insuranceEgp: insurance,
        unloadingEgp: discharge,
        newFeesEgp: newFees,
        matchedTariffs: matchedTariffs,
        estimateDate: declarationDate,
      );
      if (engineRes != null) return engineRes;
    }

    return calculateRevised(
      fobForeign: fobForeign,
      fxRate: fxRate,
      freight: freight,
      insurance: insurance,
      discharge: discharge,
      newFees: newFees,
      dutyRate: appliedDutyRate ?? matchedTariffs.firstOrNull?.customsDutyRate ?? 0.0,
      vatRate: matchedTariffs.firstOrNull?.vatRate ?? 14.0,
      devRate: matchedTariffs.firstOrNull?.developmentFeeRate ?? 0.0,
      serviceRate: matchedTariffs.firstOrNull?.customsServiceFeeRate ?? 0.0,
      scheduleTaxRate: matchedTariffs.firstOrNull?.scheduleTaxRate ?? 0.0,
      importFeeRate: matchedTariffs.firstOrNull?.importFeeRate ?? 0.0,
    );
  }

  static Future<Form46RevisedEstimate?> calculateRevisedViaEngine({
    required WidgetRef ref,
    required String currency,
    required double fobForeign,
    required double fxRate,
    required double freightEgp,
    required double insuranceEgp,
    required double unloadingEgp,
    required double newFeesEgp,
    required List<CustomsTariffModel> matchedTariffs,
    required DateTime estimateDate,
    String? originCountry,
  }) async {
    if (fobForeign <= 0 || fxRate <= 0 || matchedTariffs.isEmpty) return null;
    double? parseNum(dynamic val) {
      if (val == null) return null;
      if (val is num) return val.toDouble();
      if (val is String) return double.tryParse(val.trim());
      return null;
    }

    final primary = matchedTariffs.first;
    final dateStr =
        '${estimateDate.year.toString().padLeft(4, '0')}-${estimateDate.month.toString().padLeft(2, '0')}-${estimateDate.day.toString().padLeft(2, '0')}';

    final payload = <String, dynamic>{
      'currency': currency,
      'exchange_rate': fxRate,
      'freight_egp': freightEgp,
      'insurance_egp': insuranceEgp,
      'unloading_egp': unloadingEgp,
      'has_freight_document': true,
      'has_insurance_document': true,
      if (newFeesEgp > 0) 'additional_fees_egp': newFeesEgp,
      'estimate_date': dateStr,
      'lines': [
        {
          'line_no': 1,
          'hs_code': primary.hsCode,
          'value_fc': fobForeign,
          'qty': 1.0,
          if (originCountry != null && originCountry.trim().length == 2)
            'origin_country': originCountry.trim().toUpperCase(),
        },
      ],
    };

    try {
      final res = await ref
          .read(customsTariffProvider.notifier)
          .estimateMultiItemDuty(payload);
      if (res == null) return null;
      final cif = parseNum(res['cif_total_egp']) ?? 0.0;
      final duty = parseNum(res['total_duty_egp']) ?? 0.0;
      final vat = parseNum(res['total_vat_egp']) ?? 0.0;
      final sched = parseNum(res['total_schedule_tax_egp']) ?? 0.0;
      final dev = parseNum(res['total_development_fee_egp']) ?? 0.0;
      final impFee = parseNum(res['total_import_fee_egp']) ?? 0.0;
      final svc = parseNum(res['total_customs_service_fee_egp']) ?? 0.0;
      final remedy = parseNum(res['total_trade_remedy_duty_egp']) ?? 0.0;
      final insp = parseNum(res['total_inspection_fees_egp']) ?? 0.0;
      final addFees = parseNum(res['additional_fees_egp']) ?? newFeesEgp;
      final other = double.parse(
        (sched + dev + impFee + svc + remedy + insp + addFees).toStringAsFixed(2),
      );
      final total = parseNum(res['grand_total_payable_egp']) ??
          double.parse((duty + vat + other).toStringAsFixed(2));
      return Form46RevisedEstimate(
        cif: cif,
        duty: duty,
        vat: vat,
        other: other,
        total: total,
        isLocalEstimate: false,
      );
    } catch (_) {
      return null;
    }
  }

  static double? _parseNum(dynamic val) {
    if (val == null) return null;
    if (val is num) return val.toDouble();
    if (val is String) return double.tryParse(val.trim());
    return null;
  }

  /// Parses authoritative Column A (Study-Time Estimate) figures directly from
  /// a saved consultation `duty_breakdown_json` or engine response payload.
  static Form46Figures? figuresFromEngineBreakdown(
    Map<String, dynamic>? breakdown, {
    double? fallbackFobForeign,
    double? fallbackFxRate,
    double? dutyRate,
    double? vatRate,
    double? devRate,
    double? serviceRate,
    double? scheduleTaxRate,
    double? importFeeRate,
    bool hasExemption = false,
  }) {
    if (breakdown == null || breakdown.isEmpty) return null;
    double rnd2(double v) => double.parse(v.toStringAsFixed(2));

    final cif = _parseNum(breakdown['cif_total_egp']) ?? _parseNum(breakdown['total_cif_egp']);
    final duty = _parseNum(breakdown['total_duty_egp']);
    final vat = _parseNum(breakdown['total_vat_egp']);
    final feeBreakdown = breakdown['fee_codes_breakdown'];
    final grandFromFee = feeBreakdown is Map ? _parseNum(feeBreakdown['grand_total']) : null;
    final sched = _parseNum(breakdown['total_schedule_tax_egp']) ?? 0.0;
    final dev = _parseNum(breakdown['total_development_fee_egp']) ?? 0.0;
    final impFee = _parseNum(breakdown['total_import_fee_egp']) ?? 0.0;
    final svc = _parseNum(breakdown['total_customs_service_fee_egp']) ?? 0.0;
    final remedy = _parseNum(breakdown['total_trade_remedy_duty_egp']) ?? 0.0;
    final insp = _parseNum(breakdown['total_inspection_fees_egp']) ?? 0.0;
    final addFees = _parseNum(breakdown['additional_fees_egp']) ?? 0.0;

    if (cif == null || duty == null || vat == null) return null;

    final grand = _parseNum(breakdown['grand_total_payable_egp']) ??
        grandFromFee ??
        rnd2(duty + vat + sched + dev + impFee + svc + remedy + insp + addFees);
    final other = rnd2(grand - duty - vat);
    final fx = _parseNum(breakdown['exchange_rate']) ?? fallbackFxRate;
    final fobFc = _parseNum(breakdown['invoice_total_value_fc']) ?? fallbackFobForeign;
    final fobEgp = _parseNum(breakdown['fob_value_egp']) ??
        _parseNum(breakdown['total_fob_egp']) ??
        (fobFc != null && fx != null ? rnd2(fobFc * fx) : null);

    double? lineDutyRate = dutyRate;
    double? lineVatRate = vatRate;
    final rawLines = breakdown['lines'];
    if (rawLines is List && rawLines.isNotEmpty && rawLines.first is Map) {
      final firstLine = Map<String, dynamic>.from(rawLines.first as Map);
      lineDutyRate ??= _parseNum(firstLine['customs_duty_rate']);
      lineVatRate ??= _parseNum(firstLine['vat_rate']);
    }

    return Form46Figures(
      fobForeign: fobFc,
      exchangeRate: fx,
      fobEgp: fobEgp,
      cifEgp: cif,
      dutyRate: lineDutyRate,
      importDutyEgp: duty,
      devRate: devRate,
      devFeeEgp: dev,
      serviceRate: serviceRate,
      serviceFeeEgp: svc,
      otherFeesEgp: other,
      vatRate: lineVatRate,
      scheduleTaxRate: scheduleTaxRate,
      scheduleTaxEgp: sched,
      importFeeRate: importFeeRate,
      importFeeEgp: impFee,
      vatBaseEgp: rnd2(cif + duty + remedy),
      vatEgp: vat,
      totalDutiesEgp: grand,
      hasExemption: hasExemption,
      missing: const [],
      cifExcludesFreightInsurance: false,
    );
  }

  static bool isVarianceOver10({
    required double? studyTot,
    required double? revisedTot,
    required double? actualTot,
  }) {
    // When Column A has no study baseline (both consultation & engine failed),
    // variance against Column A is undefined and the over10 lock must not block saving.
    if (studyTot == null || studyTot <= 0) return false;
    final bVsA = Form46VarianceResult.compute(studyTot, revisedTot);
    final cVsA = Form46VarianceResult.compute(studyTot, actualTot);
    final cVsB = Form46VarianceResult.compute(revisedTot, actualTot);

    return (bVsA.diffPercentage?.abs() ?? 0) > 10.0 ||
        (cVsA.diffPercentage?.abs() ?? 0) > 10.0 ||
        (cVsB.diffPercentage?.abs() ?? 0) > 10.0;
  }

  static void applyNafezaExtractedData({
    required Map<String, dynamic> ext,
    required Declaration46FormControllers controllers,
  }) {
    double? parseNum(dynamic val) {
      if (val == null) return null;
      if (val is num) return val.toDouble();
      if (val is String) return double.tryParse(val.replaceAll(',', '').trim());
      return null;
    }

    if (ext['declaration_no'] != null && ext['declaration_no'].toString().isNotEmpty) {
      controllers.declaration46NoCtrl.text = ext['declaration_no'].toString();
    }
    final cifVal = ext['customs_value_egp'] ?? ext['customs_value'];
    if (cifVal != null) {
      final parsedCif = parseNum(cifVal);
      controllers.actualCifCtrl.text =
          parsedCif != null ? parsedCif.toStringAsFixed(2) : cifVal.toString();
    }
    final dutyVal = ext['import_duty_egp'] ?? ext['import_duty'];
    if (dutyVal != null) {
      final parsedDuty = parseNum(dutyVal);
      controllers.actualDutyCtrl.text =
          parsedDuty != null ? parsedDuty.toStringAsFixed(2) : dutyVal.toString();
    }
    final vatVal = ext['vat_egp'] ?? ext['vat_amount'];
    if (vatVal != null) {
      final parsedVat = parseNum(vatVal);
      controllers.actualVatCtrl.text =
          parsedVat != null ? parsedVat.toStringAsFixed(2) : vatVal.toString();
    }
    double other = 0.0;
    for (final key in [
      'schedule_tax',
      'development_fee',
      'ats_egp',
      'wht_amount',
      'lab_service_fees',
      'other_fees',
    ]) {
      final v = parseNum(ext[key]);
      if (v != null && v > 0) other += v;
    }
    if (other == 0.0) {
      final nafezaAdditional = parseNum(ext['total_additional_fees']);
      if (nafezaAdditional != null && nafezaAdditional > 0) {
        other = nafezaAdditional;
      }
    }
    if (other > 0) {
      controllers.actualOtherFeesCtrl.text = other.toStringAsFixed(2);
    }
    if (ext['nafeza_claim_number'] != null || ext['claim_number'] != null) {
      controllers.nafezaClaimNoCtrl.text = (ext['nafeza_claim_number'] ?? ext['claim_number']).toString();
    }
    if (ext['claim_date'] != null) {
      controllers.nafezaClaimDateCtrl.text = ext['claim_date'].toString();
    }

    final duty = double.tryParse(controllers.actualDutyCtrl.text) ?? 0.0;
    final vat = double.tryParse(controllers.actualVatCtrl.text) ?? 0.0;
    final otherFees = double.tryParse(controllers.actualOtherFeesCtrl.text) ?? 0.0;
    controllers.actualTotalDutiesCtrl.text = (duty + vat + otherFees).toStringAsFixed(2);
  }
}

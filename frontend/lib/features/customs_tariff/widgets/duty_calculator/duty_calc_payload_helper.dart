import 'package:flutter/material.dart';
import '../../../../core/utils/app_format.dart';
import 'duty_calc_sample_data.dart';
import 'duty_calculator_state.dart';

/// Helper methods to assemble payloads, apply backend calculation results, and reset state.
class DutyCalcPayloadHelper {
  static List<Map<String, dynamic>> buildLinesPayload(
      List<Map<String, dynamic>> multiLines) {
    return multiLines.asMap().entries.map((entry) {
      final i = entry.key;
      final m = entry.value;
      return {
        'line_no': i + 1,
        'hs_code': (m['hs'] as TextEditingController).text.trim(),
        'value_fc':
            double.tryParse((m['value'] as TextEditingController).text.trim()) ?? 0,
        'inspection_fee_egp': double.tryParse(
                (m['inspection'] as TextEditingController).text.trim()) ??
            0,
        'origin_country': m['origin'],
        'exemption_code': m['exemption'],
        'is_exemption_conditions_met': m['is_exemption_conditions_met'] as bool?,
      };
    }).toList();
  }

  static Map<String, dynamic> buildPayload({
    required String selectedCurrency,
    required double rate,
    required double actualIns,
    required double actualFrt,
    required String selectedFreightCurrency,
    required double freightForeignAmount,
    double? customFreightRate,
    required bool hasInsuranceDoc,
    required bool hasFreightDoc,
    required double additionalFees,
    double unloadingEgp = 0.0,
    double? declaredCif,
    required List<Map<String, dynamic>> linesData,
  }) {
    return {
      'currency': selectedCurrency,
      'exchange_rate': rate,
      'insurance_egp': actualIns,
      'freight_egp': actualFrt,
      'freight_currency': selectedFreightCurrency,
      'freight_foreign_amount': freightForeignAmount,
      if (customFreightRate != null && customFreightRate > 0)
        'freight_exchange_rate': customFreightRate,
      'has_insurance_document': hasInsuranceDoc,
      'has_freight_document': hasFreightDoc,
      'additional_fees_egp': additionalFees,
      if (unloadingEgp > 0) 'unloading_egp': unloadingEgp,
      if (declaredCif != null && declaredCif > 0)
        'cif_declared_total_egp': declaredCif,
      'lines': linesData,
    };
  }

  static void applyBackendResult({
    required Map<String, dynamic> res,
    required DutyCalculatorState state,
    required bool replaceLines,
  }) {
    state.multiResult = res;
    final currCode = res['currency_code'] ?? res['currency'];
    if (currCode != null) {
      state.selectedCurrency = currCode.toString();
    }
    if (res['exchange_rate'] != null) {
      state.exchangeRateCtrl.text =
          AppFormat.rateInput(numToDouble(res['exchange_rate']));
    }

    final breakdown = res['breakdown'] is Map<String, dynamic>
        ? res['breakdown'] as Map<String, dynamic>
        : null;

    final totalFc = res['invoice_total_value_fc'] ?? breakdown?['invoice_total_value_fc'];
    if (totalFc != null) {
      state.totalInvoiceFcCtrl.text = numToDouble(totalFc).toStringAsFixed(2);
    }

    final insEgp = res['insurance_egp'] ?? breakdown?['insurance_egp'];
    final insSource = (res['insurance_source'] ?? breakdown?['insurance_source'])
        ?.toString();
    if (insSource == 'deemed') {
      state.insuranceType = 'deemed';
      state.deemedInsuranceCtrl.text =
          insEgp != null ? numToDouble(insEgp).toStringAsFixed(2) : '';
      state.insuranceCtrl.clear();
    } else {
      state.insuranceType = 'actual';
      state.deemedInsuranceCtrl.clear();
      if (insEgp != null) {
        state.insuranceCtrl.text = numToDouble(insEgp).toStringAsFixed(2);
      }
    }

    final frtEgp = res['freight_egp'] ?? breakdown?['freight_egp'];
    final frtSource =
        (res['freight_source'] ?? breakdown?['freight_source'])?.toString();
    if (frtSource == 'deemed' || frtSource == 'deemed_2.0_percent') {
      state.freightType = 'deemed';
      state.deemedFreightCtrl.text =
          frtEgp != null ? numToDouble(frtEgp).toStringAsFixed(2) : '';
      state.multiFreightCtrl.clear();
    } else {
      state.freightType = 'actual';
      state.deemedFreightCtrl.clear();
      if (frtEgp != null) {
        state.multiFreightCtrl.text = numToDouble(frtEgp).toStringAsFixed(2);
      }
    }

    final cifEgp = res['cif_total_egp'] ??
        res['cif_base_egp'] ??
        breakdown?['cif_total_egp'] ??
        breakdown?['cif_base_egp'];
    if (cifEgp != null) {
      state.declaredCifCtrl.text = numToDouble(cifEgp).toStringAsFixed(2);
      state.declaredCifFromBackend = true;
    }

    final addFees = res['total_other_fees_egp'] ?? res['additional_fees_egp'];
    if (addFees != null) {
      state.additionalFeesCtrl.text = numToDouble(addFees).toStringAsFixed(2);
      state.additionalFeesFromBackend = true;
    }

    final unloading = res['unloading_egp'] ?? breakdown?['unloading_egp'];
    if (unloading != null && numToDouble(unloading) > 0) {
      state.unloadingEgpCtrl.text = numToDouble(unloading).toStringAsFixed(2);
    }

    if (replaceLines) {
      final resLines = (res['lines'] as List<dynamic>?) ?? [];
      if (resLines.isNotEmpty) {
        state.disposeCurrentLines();
        state.multiLines = resLines
            .map((l) => DutyCalcLineFactory.createFromSimulation(
                l as Map<String, dynamic>, numToDouble))
            .toList();
      }
    }
  }

  static void applySimulationResult({
    required Map<String, dynamic> res,
    required DutyCalculatorState state,
  }) {
    applyBackendResult(res: res, state: state, replaceLines: true);
  }

  static void applyEstimateResult({
    required Map<String, dynamic> res,
    required DutyCalculatorState state,
  }) {
    applyBackendResult(res: res, state: state, replaceLines: false);
  }

  static void clearInputs(DutyCalculatorState state) {
    state.exchangeRateCtrl.clear();
    state.totalInvoiceFcCtrl.clear();
    state.insuranceCtrl.clear();
    state.deemedInsuranceCtrl.clear();
    state.freightForeignCtrl.clear();
    state.freightExchangeRateCtrl.clear();
    state.multiFreightCtrl.clear();
    state.deemedFreightCtrl.clear();
    state.additionalFeesCtrl.clear();
    state.additionalFeesFromBackend = false;
    state.unloadingEgpCtrl.clear();
    state.declaredCifCtrl.clear();
    state.declaredCifFromBackend = false;
    state.multiResult = null;
    state.multiError = null;
    state.exchangeRateNotice = null;
    for (final line in state.multiLines) {
      (line['hs'] as TextEditingController?)?.clear();
      (line['value'] as TextEditingController?)?.clear();
      (line['inspection'] as TextEditingController?)?.clear();
    }
  }
}

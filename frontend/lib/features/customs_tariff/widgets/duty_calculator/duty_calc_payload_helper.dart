import 'package:flutter/material.dart';
import 'duty_calc_sample_data.dart';
import 'duty_calculator_state.dart';

/// Helper methods to assemble payloads, parse simulation results, and reset state.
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
        'is_exemption_conditions_met': m['is_exemption_conditions_met'] == true,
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
      if (declaredCif != null && declaredCif > 0)
        'cif_declared_total_egp': declaredCif,
      'lines': linesData,
    };
  }

  static void applySimulationResult({
    required Map<String, dynamic> res,
    required DutyCalculatorState state,
  }) {
    state.multiResult = res;
    if (res['currency_code'] != null) {
      state.selectedCurrency = res['currency_code'].toString();
    }
    if (res['exchange_rate'] != null) {
      state.exchangeRateCtrl.text =
          numToDouble(res['exchange_rate']).toStringAsFixed(4);
    }
    final breakdown = res['breakdown'] is Map<String, dynamic>
        ? res['breakdown'] as Map<String, dynamic>
        : null;
    final insEgp = res['insurance_egp'] ?? breakdown?['insurance_egp'];
    if (insEgp != null) {
      state.insuranceCtrl.text = numToDouble(insEgp).toStringAsFixed(2);
    }
    final insSource = (res['insurance_source'] ?? breakdown?['insurance_source'])
        ?.toString();
    if (insSource == 'deemed') {
      state.insuranceType = 'deemed';
      state.deemedInsuranceCtrl.text = state.insuranceCtrl.text;
      state.insuranceCtrl.text = '0.00';
    } else {
      state.insuranceType = 'actual';
    }
    final frtEgp = res['freight_egp'] ?? breakdown?['freight_egp'];
    if (frtEgp != null) {
      state.multiFreightCtrl.text = numToDouble(frtEgp).toStringAsFixed(2);
    }
    final frtSource =
        (res['freight_source'] ?? breakdown?['freight_source'])?.toString();
    if (frtSource == 'deemed' || frtSource == 'deemed_2.0_percent') {
      state.freightType = 'deemed';
      state.deemedFreightCtrl.text = state.multiFreightCtrl.text;
      state.multiFreightCtrl.text = '0.00';
    } else {
      state.freightType = 'actual';
    }
    if (res['cif_base_egp'] != null) {
      state.declaredCifCtrl.text =
          numToDouble(res['cif_base_egp']).toStringAsFixed(2);
    }
    if (res['total_other_fees_egp'] != null) {
      state.additionalFeesCtrl.text =
          numToDouble(res['total_other_fees_egp']).toStringAsFixed(2);
    }

    final resLines = (res['lines'] as List<dynamic>?) ?? [];
    if (resLines.isNotEmpty) {
      state.disposeCurrentLines();
      state.multiLines = resLines
          .map((l) => DutyCalcLineFactory.createFromSimulation(
              l as Map<String, dynamic>, numToDouble))
          .toList();
    }
    state.syncCalculatedFields();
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
    state.declaredCifCtrl.clear();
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

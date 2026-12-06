import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../currencies/providers/currencies_provider.dart';
import '../../providers/customs_tariff_provider.dart';
import 'duty_calc_payload_helper.dart';
import 'duty_calc_sample_data.dart';

/// Converts a dynamic value to a double with an optional fallback.
double numToDouble(dynamic val, [double fallback = 0.0]) {
  if (val == null) return fallback;
  if (val is num) return val.toDouble();
  if (val is String) return double.tryParse(val) ?? fallback;
  return fallback;
}

/// Reactive state holder and calculation engine for the Customs Duty Calculator.
class DutyCalculatorState extends ChangeNotifier {
  String selectedCurrency = 'USD';
  String selectedFreightCurrency = 'USD';
  DateTime declarationDate = DateTime.now();
  String? exchangeRateNotice;
  bool isLoadingRate = false;

  final exchangeRateCtrl = TextEditingController();
  final totalInvoiceFcCtrl = TextEditingController();
  final insuranceCtrl = TextEditingController();
  final deemedInsuranceCtrl = TextEditingController();
  final freightForeignCtrl = TextEditingController();
  final freightExchangeRateCtrl = TextEditingController();
  final multiFreightCtrl = TextEditingController();
  final deemedFreightCtrl = TextEditingController();
  final additionalFeesCtrl = TextEditingController();
  final declaredCifCtrl = TextEditingController();

  String insuranceType = 'actual';
  String freightType = 'actual';
  double? deemedInsurancePct;

  List<Map<String, dynamic>> multiLines = [];
  Map<String, dynamic>? multiResult;
  String? multiError;
  bool isMultiCalculating = false;
  bool didAutoSimulate = false;
  bool didInitialRateLoad = false;

  DutyCalculatorState({
    String? initialHsCode,
    String? initialCurrency,
    double? initialFreightAmount,
    double? initialInsuranceAmount,
    List<Map<String, dynamic>>? initialExtractedLines,
    this.deemedInsurancePct,
  }) {
    if (initialCurrency != null && initialCurrency.trim().isNotEmpty) {
      selectedCurrency = initialCurrency.trim().toUpperCase();
    }
    selectedFreightCurrency = selectedCurrency;

    if (initialExtractedLines != null && initialExtractedLines.isNotEmpty) {
      multiLines = DutyCalcLineFactory.createLinesFromExtracted(initialExtractedLines);
      final sumVal = computeTotalInvoiceFc();
      if (sumVal > 0) totalInvoiceFcCtrl.text = sumVal.toStringAsFixed(2);
      if (initialFreightAmount != null && initialFreightAmount > 0) {
        freightForeignCtrl.text = initialFreightAmount.toStringAsFixed(2);
      }
      if (initialInsuranceAmount != null && initialInsuranceAmount > 0) {
        insuranceCtrl.text = initialInsuranceAmount.toStringAsFixed(2);
      }
    } else {
      multiLines = [DutyCalcLineFactory.createDefaultLine(initialHsCode)];
    }
  }

  double computeTotalInvoiceFc() {
    double total = 0;
    for (final m in multiLines) {
      final val = double.tryParse(
              (m['value'] as TextEditingController).text.trim()) ??
          0;
      total += val;
    }
    return total;
  }

  double computeTotalFobEgp() {
    final rate = double.tryParse(exchangeRateCtrl.text.trim()) ?? 0.0;
    return computeTotalInvoiceFc() * rate;
  }

  void setDeemedInsurancePct(double? pct) {
    if (deemedInsurancePct == pct) return;
    deemedInsurancePct = pct;
    syncCalculatedFields();
  }

  void recalcDeemedInsurance() {
    if (insuranceType != 'deemed') return;
    insuranceCtrl.text = '';
    final pct = deemedInsurancePct;
    if (pct == null || pct < 0) {
      final resSource = multiResult?['insurance_source'] ??
          (multiResult?['breakdown'] is Map
              ? multiResult!['breakdown']['insurance_source']
              : null);
      final backendIns = resSource == 'deemed'
          ? numToDouble(multiResult?['insurance_egp'] ??
              (multiResult?['breakdown'] is Map
                  ? multiResult!['breakdown']['insurance_egp']
                  : null))
          : 0.0;
      deemedInsuranceCtrl.text =
          backendIns > 0 ? backendIns.toStringAsFixed(2) : '';
      return;
    }
    final rate = pct / 100.0;
    final baseEgp = computeTotalFobEgp() + effectiveFreight;
    final deemed = baseEgp * rate;
    deemedInsuranceCtrl.text = deemed > 0 ? deemed.toStringAsFixed(3) : '';
  }

  void recalcDeemedFreight() {
    if (freightType != 'deemed') return;
    final deemed = computeTotalFobEgp() * 0.020;
    deemedFreightCtrl.text = deemed > 0 ? deemed.toStringAsFixed(3) : '';
    multiFreightCtrl.text = '';
  }

  double get effectiveInsurance {
    final actual = double.tryParse(insuranceCtrl.text.trim()) ?? 0;
    final deemed = double.tryParse(deemedInsuranceCtrl.text.trim()) ?? 0;
    return insuranceType == 'deemed' ? deemed : actual;
  }

  double get effectiveFreight {
    final actual = double.tryParse(multiFreightCtrl.text.trim()) ?? 0;
    final deemed = double.tryParse(deemedFreightCtrl.text.trim()) ?? 0;
    return freightType == 'deemed' ? deemed : actual;
  }

  void syncCalculatedFields() {
    final totalFc = computeTotalInvoiceFc();
    final rate = double.tryParse(exchangeRateCtrl.text.trim()) ?? 0.0;
    final fobEgp = totalFc * rate;

    if (freightType == 'deemed') {
      recalcDeemedFreight();
    } else {
      final fAmt = double.tryParse(freightForeignCtrl.text.trim()) ?? 0;
      final customRate = double.tryParse(freightExchangeRateCtrl.text.trim());
      final fRate = selectedFreightCurrency == 'EGP'
          ? 1.0
          : (customRate ?? (selectedFreightCurrency == selectedCurrency ? rate : null));
      multiFreightCtrl.text =
          (fRate != null && fAmt > 0) ? (fAmt * fRate).toStringAsFixed(3) : '';
    }

    if (insuranceType == 'deemed') {
      recalcDeemedInsurance();
    }

    final calculatedCifEgp = fobEgp + effectiveInsurance + effectiveFreight;
    totalInvoiceFcCtrl.text = totalFc > 0 ? totalFc.toStringAsFixed(2) : '';
    declaredCifCtrl.text = calculatedCifEgp > 0 ? calculatedCifEgp.toStringAsFixed(2) : '';
    notifyListeners();
  }

  void setDeclarationDate(DateTime date, WidgetRef ref) {
    declarationDate = date;
    fetchAndApplyRate(ref);
  }

  /// Auto-fetches the official customs exchange rate as of declarationDate
  Future<void> fetchAndApplyRate(WidgetRef ref) async {
    if (selectedCurrency == 'EGP') {
      exchangeRateCtrl.text = '1.0000';
      exchangeRateNotice = 'العملة الأساسية (الجنيه المصري = 1.0000 ج.م)';
      syncCalculatedFields();
      notifyListeners();
      return;
    }

    isLoadingRate = true;
    notifyListeners();

    try {
      final res = await ref.read(currenciesProvider.notifier).fetchHistoricalRate(
            currencyCode: selectedCurrency,
            asOfDate: declarationDate,
            rateType: 'customs',
          );
      if (res != null && res.rate > 0) {
        exchangeRateCtrl.text = res.rate.toStringAsFixed(4);
        exchangeRateNotice = res.noteAr;
      } else {
        final dateStr =
            '${declarationDate.year}-${declarationDate.month.toString().padLeft(2, '0')}-${declarationDate.day.toString().padLeft(2, '0')}';
        exchangeRateNotice =
            '⚠️ لا يوجد سعر جمركي معلن للعملة $selectedCurrency في تاريخ $dateStr';
      }
    } catch (_) {
      // keep existing value
    } finally {
      isLoadingRate = false;
      syncCalculatedFields();
      notifyListeners();
    }
  }

  void setSelectedCurrency(String val, WidgetRef ref) {
    selectedCurrency = val;
    if (freightType == 'actual' && selectedFreightCurrency == 'USD') {
      selectedFreightCurrency = val;
    }
    fetchAndApplyRate(ref);
  }

  void setSelectedFreightCurrency(String val) {
    selectedFreightCurrency = val;
    freightExchangeRateCtrl.text = '';
    syncCalculatedFields();
  }

  void setInsuranceType(String type) {
    insuranceType = type;
    if (type == 'deemed') {
      insuranceCtrl.text = '';
      recalcDeemedInsurance();
    } else {
      deemedInsuranceCtrl.text = '';
    }
    syncCalculatedFields();
  }

  void setFreightType(String type) {
    freightType = type;
    if (type == 'deemed') {
      multiFreightCtrl.text = '';
      recalcDeemedFreight();
    } else {
      deemedFreightCtrl.text = '';
    }
    syncCalculatedFields();
  }

  void addLine() {
    multiLines.add(DutyCalcLineFactory.createDefaultLine());
    syncCalculatedFields();
  }

  void removeLine(int index) {
    if (index >= 0 && index < multiLines.length) {
      final m = multiLines.removeAt(index);
      (m['hs'] as TextEditingController?)?.dispose();
      (m['value'] as TextEditingController?)?.dispose();
      (m['inspection'] as TextEditingController?)?.dispose();
      syncCalculatedFields();
    }
  }

  void updateLineOrigin(int index, String? origin) {
    if (index >= 0 && index < multiLines.length) {
      multiLines[index]['origin'] = origin;
      notifyListeners();
    }
  }

  void updateLineExemption(int index, String? exemption) {
    if (index >= 0 && index < multiLines.length) {
      multiLines[index]['exemption'] = exemption;
      notifyListeners();
    }
  }

  void updateLineExemptionMet(int index, bool isMet) {
    if (index >= 0 && index < multiLines.length) {
      multiLines[index]['is_exemption_conditions_met'] = isMet;
      notifyListeners();
    }
  }

  void loadInitialRate(WidgetRef ref) {
    if (exchangeRateCtrl.text.isEmpty) {
      fetchAndApplyRate(ref);
    }
  }

  void disposeCurrentLines() {
    for (final m in multiLines) {
      (m['hs'] as TextEditingController?)?.dispose();
      (m['value'] as TextEditingController?)?.dispose();
      (m['inspection'] as TextEditingController?)?.dispose();
    }
  }

  Future<void> runImportFileSimulation(int fileId, WidgetRef ref) async {
    isMultiCalculating = true;
    multiError = null;
    notifyListeners();

    try {
      final res = await ref
          .read(customsTariffProvider.notifier)
          .simulateImportFileDuties(fileId);
      if (res != null) {
        DutyCalcPayloadHelper.applySimulationResult(res: res, state: this);
      }
    } catch (e) {
      multiError = e.toString().replaceAll('Exception: ', '');
      multiResult = null;
    } finally {
      isMultiCalculating = false;
      notifyListeners();
    }
  }

  /// Completely resets all form inputs, lines, and calculated outputs
  /// preventing stale cached data from polluting new calculation sessions (TASK-FORM-001).
  void clearAllInputs() {
    DutyCalcPayloadHelper.clearInputs(this);
    notifyListeners();
  }

  void loadNafezaSample(WidgetRef ref) {
    selectedCurrency = DutyCalcSampleData.currency;
    selectedFreightCurrency = DutyCalcSampleData.currency;
    fetchAndApplyRate(ref);
    insuranceCtrl.text = DutyCalcSampleData.insuranceAmount;
    deemedInsuranceCtrl.text = '0.00';
    insuranceType = 'actual';
    freightForeignCtrl.text = DutyCalcSampleData.freightForeignAmount;
    multiFreightCtrl.text = DutyCalcSampleData.freightEgpAmount;
    deemedFreightCtrl.text = '0.00';
    freightType = 'actual';
    additionalFeesCtrl.text = DutyCalcSampleData.additionalFeesAmount;

    disposeCurrentLines();
    multiLines = DutyCalcSampleData.buildSampleLines();
    syncCalculatedFields();
    notifyListeners();
  }

  Future<void> calculateDuties(WidgetRef ref, {required bool isArabic}) async {
    final rate = double.tryParse(exchangeRateCtrl.text.trim()) ?? 0.0;
    if (rate <= 0) {
      multiError = isArabic
          ? 'يرجى إدخال أو اختيار سعر تحويل صحيح للعملة أولاً'
          : 'Please enter or select a valid exchange rate first';
      notifyListeners();
      return;
    }

    final double actualIns = (insuranceType == 'deemed')
        ? 0.0
        : (double.tryParse(insuranceCtrl.text.trim()) ?? 0);
    final double actualFrt = (freightType == 'deemed')
        ? 0.0
        : (double.tryParse(multiFreightCtrl.text.trim()) ?? 0);
    final add = double.tryParse(additionalFeesCtrl.text.trim()) ?? 0;
    final decCif = double.tryParse(declaredCifCtrl.text.trim());

    final linesData = DutyCalcPayloadHelper.buildLinesPayload(multiLines);
    if (linesData.isEmpty ||
        linesData.any((l) =>
            (l['hs_code'] as String).isEmpty || (l['value_fc'] as double) <= 0)) {
      multiError = isArabic
          ? 'يرجى إدخال بند جمركي وقيمة صالحة أكبر من صفر لكل صنف'
          : 'Please enter a valid HS code and value greater than 0 for all items';
      notifyListeners();
      return;
    }

    isMultiCalculating = true;
    multiError = null;
    notifyListeners();

    try {
      final customRate = double.tryParse(freightExchangeRateCtrl.text.trim());
      final payload = DutyCalcPayloadHelper.buildPayload(
        selectedCurrency: selectedCurrency,
        rate: rate,
        actualIns: actualIns,
        actualFrt: actualFrt,
        selectedFreightCurrency: selectedFreightCurrency,
        freightForeignAmount:
            double.tryParse(freightForeignCtrl.text.trim()) ?? 0,
        customFreightRate: customRate,
        hasInsuranceDoc: insuranceType != 'deemed',
        hasFreightDoc: freightType != 'deemed',
        additionalFees: add,
        declaredCif: decCif,
        linesData: linesData,
      );
      multiResult = await ref
          .read(customsTariffProvider.notifier)
          .estimateMultiItemDuty(payload);
    } catch (e) {
      multiError = e.toString().replaceAll('Exception: ', '');
      multiResult = null;
    } finally {
      isMultiCalculating = false;
      notifyListeners();
    }
  }

  @override
  void dispose() {
    exchangeRateCtrl.dispose();
    totalInvoiceFcCtrl.dispose();
    insuranceCtrl.dispose();
    deemedInsuranceCtrl.dispose();
    freightForeignCtrl.dispose();
    freightExchangeRateCtrl.dispose();
    multiFreightCtrl.dispose();
    deemedFreightCtrl.dispose();
    additionalFeesCtrl.dispose();
    declaredCifCtrl.dispose();
    disposeCurrentLines();
    super.dispose();
  }
}

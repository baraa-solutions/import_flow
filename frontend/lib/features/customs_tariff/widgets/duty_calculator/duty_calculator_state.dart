import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../../core/localization/locale_provider.dart';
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

/// Reactive state holder for the Customs Duty Calculator.
///
/// All financial calculations are owned exclusively by the backend engine;
/// this state holds user inputs, display-only rate labels, and backend responses.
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
  final unloadingEgpCtrl = TextEditingController();
  final declaredCifCtrl = TextEditingController();

  String insuranceType = 'actual';
  String freightType = 'actual';
  double? deemedInsurancePct;
  double? deemedFreightPct;
  bool declaredCifFromBackend = false;
  bool additionalFeesFromBackend = false;

  double get manualAdditionalFeesInput => additionalFeesFromBackend
      ? 0.0
      : (double.tryParse(additionalFeesCtrl.text.trim()) ?? 0.0);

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
    this.deemedFreightPct,
  }) {
    if (initialCurrency != null && initialCurrency.trim().isNotEmpty) {
      selectedCurrency = initialCurrency.trim().toUpperCase();
    }
    selectedFreightCurrency = selectedCurrency;

    if (initialExtractedLines != null && initialExtractedLines.isNotEmpty) {
      multiLines = DutyCalcLineFactory.createLinesFromExtracted(initialExtractedLines);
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

  void setDeemedInsurancePct(double? pct) {
    if (deemedInsurancePct == pct) return;
    deemedInsurancePct = pct;
    notifyListeners();
  }

  void setDeemedFreightPct(double? pct) {
    if (deemedFreightPct == pct) return;
    deemedFreightPct = pct;
    notifyListeners();
  }

  void clearCalculatedPreview() {
    multiResult = null;
    totalInvoiceFcCtrl.clear();
    deemedInsuranceCtrl.clear();
    deemedFreightCtrl.clear();
    if (selectedFreightCurrency != 'EGP') {
      multiFreightCtrl.clear();
    }
    if (declaredCifFromBackend) {
      declaredCifCtrl.clear();
      declaredCifFromBackend = false;
    }
    if (additionalFeesFromBackend) {
      additionalFeesCtrl.clear();
      additionalFeesFromBackend = false;
    }
  }

  void onInputChanged() {
    clearCalculatedPreview();
    if (freightType == 'actual' && selectedFreightCurrency == 'EGP') {
      multiFreightCtrl.text = freightForeignCtrl.text.trim();
    }
    notifyListeners();
  }

  void setDeclarationDate(DateTime date, WidgetRef ref) {
    declarationDate = date;
    fetchAndApplyRate(ref);
  }

  /// Auto-fetches the official customs exchange rate as of declarationDate.
  Future<void> fetchAndApplyRate(WidgetRef ref) async {
    if (selectedCurrency == 'EGP') {
      exchangeRateCtrl.text = '1.0000';
      exchangeRateNotice = 'العملة الأساسية (الجنيه المصري = 1.0000 ج.م)';
      clearCalculatedPreview();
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
        final isAr = ref.read(localeProvider).languageCode == 'ar';
        final note = res.localizedNote(isAr);
        exchangeRateNotice = note.isNotEmpty ? note : null;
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
      clearCalculatedPreview();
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
    freightExchangeRateCtrl.clear();
    if (val != 'EGP') {
      multiFreightCtrl.clear();
    } else if (freightType == 'actual') {
      multiFreightCtrl.text = freightForeignCtrl.text.trim();
    }
    clearCalculatedPreview();
    notifyListeners();
  }

  void setInsuranceType(String type) {
    insuranceType = type;
    if (type == 'deemed') {
      insuranceCtrl.clear();
    } else {
      deemedInsuranceCtrl.clear();
    }
    clearCalculatedPreview();
    notifyListeners();
  }

  void setFreightType(String type) {
    freightType = type;
    if (type == 'deemed') {
      multiFreightCtrl.clear();
    } else {
      deemedFreightCtrl.clear();
      if (selectedFreightCurrency == 'EGP') {
        multiFreightCtrl.text = freightForeignCtrl.text.trim();
      }
    }
    clearCalculatedPreview();
    notifyListeners();
  }

  void addLine() {
    multiLines.add(DutyCalcLineFactory.createDefaultLine());
    clearCalculatedPreview();
    notifyListeners();
  }

  void removeLine(int index) {
    if (index >= 0 && index < multiLines.length) {
      final m = multiLines.removeAt(index);
      (m['hs'] as TextEditingController?)?.dispose();
      (m['value'] as TextEditingController?)?.dispose();
      (m['inspection'] as TextEditingController?)?.dispose();
      clearCalculatedPreview();
      notifyListeners();
    }
  }

  void updateLineOrigin(int index, String? origin) {
    if (index >= 0 && index < multiLines.length) {
      multiLines[index]['origin'] = origin;
      clearCalculatedPreview();
      notifyListeners();
    }
  }

  void updateLineExemption(int index, String? exemption) {
    if (index >= 0 && index < multiLines.length) {
      multiLines[index]['exemption'] = exemption;
      clearCalculatedPreview();
      notifyListeners();
    }
  }

  void updateLineExemptionMet(int index, bool isMet) {
    if (index >= 0 && index < multiLines.length) {
      multiLines[index]['is_exemption_conditions_met'] = isMet;
      clearCalculatedPreview();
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

  /// Completely resets all form inputs, lines, and calculated outputs.
  void clearAllInputs() {
    DutyCalcPayloadHelper.clearInputs(this);
    notifyListeners();
  }

  void loadNafezaSample(WidgetRef ref) {
    selectedCurrency = DutyCalcSampleData.currency;
    selectedFreightCurrency = DutyCalcSampleData.currency;
    fetchAndApplyRate(ref);
    insuranceCtrl.text = DutyCalcSampleData.insuranceAmount;
    deemedInsuranceCtrl.clear();
    insuranceType = 'actual';
    freightForeignCtrl.text = DutyCalcSampleData.freightForeignAmount;
    multiFreightCtrl.text = DutyCalcSampleData.freightEgpAmount;
    deemedFreightCtrl.clear();
    freightType = 'actual';
    additionalFeesCtrl.text = DutyCalcSampleData.additionalFeesAmount;
    additionalFeesFromBackend = false;
    totalInvoiceFcCtrl.clear();
    declaredCifCtrl.clear();
    declaredCifFromBackend = false;
    multiResult = null;

    disposeCurrentLines();
    multiLines = DutyCalcSampleData.buildSampleLines();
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
        : (selectedFreightCurrency == 'EGP'
            ? (double.tryParse(freightForeignCtrl.text.trim()) ?? 0)
            : (double.tryParse(multiFreightCtrl.text.trim()) ?? 0));
    final add = manualAdditionalFeesInput;
    final unloading = double.tryParse(unloadingEgpCtrl.text.trim()) ?? 0;
    final decCif = declaredCifFromBackend
        ? null
        : double.tryParse(declaredCifCtrl.text.trim());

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
        unloadingEgp: unloading,
        declaredCif: decCif,
        linesData: linesData,
      );
      final res = await ref
          .read(customsTariffProvider.notifier)
          .estimateMultiItemDuty(payload);
      if (res != null) {
        DutyCalcPayloadHelper.applyEstimateResult(res: res, state: this);
      }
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
    unloadingEgpCtrl.dispose();
    declaredCifCtrl.dispose();
    disposeCurrentLines();
    super.dispose();
  }
}

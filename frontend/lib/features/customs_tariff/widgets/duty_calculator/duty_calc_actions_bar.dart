import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/buttons/app_button.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../../../system_parameters/providers/system_parameters_provider.dart';
import '../../services/customs_pdf_service.dart';
import 'duty_calculator_state.dart';

/// Primary action bar for calculating duties and error message handling.
class DutyCalcPrimaryActionBar extends StatelessWidget {
  final DutyCalculatorState state;
  final bool isArabic;
  final WidgetRef ref;

  const DutyCalcPrimaryActionBar({
    super.key,
    required this.state,
    required this.isArabic,
    required this.ref,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Row(
          children: [
            Expanded(
              flex: 4,
              child: AppButton(
                label: isArabic
                    ? 'حساب إجمالي الجمارك والإقرار الرسمي'
                    : 'Calculate Nafeza Duties & Official Statement',
                icon: Icons.bolt,
                variant: AppButtonVariant.success,
                size: AppButtonSize.large,
                isLoading: state.isMultiCalculating,
                onPressed: state.isMultiCalculating
                    ? null
                    : () => state.calculateDuties(ref, isArabic: isArabic),
              ),
            ),
            const SizedBox(width: 8),
            AppButton(
              label: isArabic ? 'تصفير' : 'Reset',
              icon: Icons.refresh_rounded,
              variant: AppButtonVariant.secondary,
              size: AppButtonSize.large,
              onPressed: state.clearAllInputs,
            ),
          ],
        ),
        if (state.multiError != null)
          Padding(
            padding: const EdgeInsets.only(top: 12),
            child: Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: AppTheme.crimsonLight,
                borderRadius: BorderRadius.circular(6),
                border: Border.all(color: AppTheme.crimsonBorder),
              ),
              child: Row(
                children: [
                  const Icon(Icons.error_outline,
                      color: AppTheme.crimson, size: 20),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      state.multiError!,
                      style: const TextStyle(
                        color: AppTheme.crimson,
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
      ],
    );
  }
}

/// Export and sharing actions (Print Statement, Download PDF, Copy TSV for Excel).
class DutyCalcExportActionBar extends StatelessWidget {
  final DutyCalculatorState state;
  final bool isArabic;
  final double? deemedFreightPct;

  const DutyCalcExportActionBar({
    super.key,
    required this.state,
    required this.isArabic,
    this.deemedFreightPct,
  });

  Map<String, dynamic>? get _breakdown =>
      state.multiResult?['breakdown'] is Map<String, dynamic>
          ? state.multiResult!['breakdown'] as Map<String, dynamic>
          : null;

  double _getCalculatedRate() {
    return numToDouble(state.multiResult?['exchange_rate']) > 0
        ? numToDouble(state.multiResult?['exchange_rate'])
        : numToDouble(state.exchangeRateCtrl.text.trim());
  }

  double _getTotalFc() {
    return numToDouble(
      state.multiResult?['invoice_total_value_fc'] ??
          _breakdown?['invoice_total_value_fc'],
    );
  }

  double _getFobEgp() {
    return numToDouble(
      state.multiResult?['fob_value_egp'] ?? _breakdown?['fob_value_egp'],
    );
  }

  double _getInsEgp() {
    return numToDouble(
      state.multiResult?['insurance_egp'] ?? _breakdown?['insurance_egp'],
    );
  }

  double _getFrtEgp() {
    return numToDouble(
      state.multiResult?['freight_egp'] ?? _breakdown?['freight_egp'],
    );
  }

  double _getAddEgp() {
    return numToDouble(
      state.multiResult?['additional_fees_egp'] ??
          state.multiResult?['total_other_fees_egp'],
    );
  }

  double _getCifEgp() {
    return numToDouble(
      state.multiResult?['cif_total_egp'] ??
          state.multiResult?['cif_base_egp'] ??
          _breakdown?['cif_total_egp'] ??
          _breakdown?['cif_base_egp'],
    );
  }

  String _insuranceModeLabel(AppLocalizations l) {
    if (state.insuranceType != 'deemed') {
      return l.dutyCalcModeActual;
    }
    final pct = state.deemedInsurancePct;
    if (pct != null) {
      final label = '${formatDeemedRatePct(pct)}%';
      return l.dutyCalcModeDeemedWithRate(label);
    }
    return l.dutyCalcModeDeemed;
  }

  String _freightModeLabel(AppLocalizations l) {
    if (state.freightType != 'deemed') {
      return l.dutyCalcModeActual;
    }
    final pct = state.deemedFreightPct ?? deemedFreightPct;
    if (pct != null && pct > 0) {
      final label = '${formatDeemedRatePct(pct)}%';
      return l.dutyCalcModeDeemedWithRate(label);
    }
    return l.dutyCalcModeDeemed;
  }

  @override
  Widget build(BuildContext context) {
    if (state.multiResult == null) return const SizedBox.shrink();
    final l = context.l10n;

    return Row(
      children: [
        Expanded(
          child: AppButton(
            label: isArabic ? 'طباعة التقرير 🖨️' : 'Print Statement 🖨️',
            icon: Icons.print,
            variant: AppButtonVariant.secondary,
            size: AppButtonSize.medium,
            onPressed: () async {
              final rate = _getCalculatedRate();
              final totalFc = _getTotalFc();
              final fobEgp = _getFobEgp();
              final insEgp = _getInsEgp();
              final frtEgp = _getFrtEgp();
              final addEgp = _getAddEgp();
              final cifEgp = _getCifEgp();

              await CustomsPdfService.printStatement(
                currency: state.selectedCurrency,
                exchangeRate: rate,
                totalFobFc: totalFc,
                totalFobEgp: fobEgp,
                insuranceEgp: insEgp,
                freightEgp: frtEgp,
                additionalFeesEgp: addEgp,
                totalCifEgp: cifEgp,
                insuranceMode: _insuranceModeLabel(l),
                freightMode: _freightModeLabel(l),
                result: state.multiResult!,
              );
            },
          ),
        ),
        const SizedBox(width: 8),
        Expanded(
          child: AppButton(
            label: isArabic ? 'تنزيل PDF 📄' : 'Download PDF 📄',
            icon: Icons.picture_as_pdf,
            variant: AppButtonVariant.primary,
            size: AppButtonSize.medium,
            onPressed: () async {
              final rate = _getCalculatedRate();
              final totalFc = _getTotalFc();
              final fobEgp = _getFobEgp();
              final insEgp = _getInsEgp();
              final frtEgp = _getFrtEgp();
              final addEgp = _getAddEgp();
              final cifEgp = _getCifEgp();

              final savedPath = await CustomsPdfService.downloadPdf(
                currency: state.selectedCurrency,
                exchangeRate: rate,
                totalFobFc: totalFc,
                totalFobEgp: fobEgp,
                insuranceEgp: insEgp,
                freightEgp: frtEgp,
                additionalFeesEgp: addEgp,
                totalCifEgp: cifEgp,
                insuranceMode: _insuranceModeLabel(l),
                freightMode: _freightModeLabel(l),
                result: state.multiResult!,
              );

              if (savedPath != null && context.mounted) {
                ScaffoldMessenger.of(context).showSnackBar(
                  AppTheme.snackBar(
                    context,
                    isArabic
                        ? 'تم حفظ البيان بصيغة PDF بنجاح:\n$savedPath'
                        : 'Statement saved as PDF successfully:\n$savedPath',
                    severity: AppSeverity.success,
                  ),
                );
              }
            },
          ),
        ),
        const SizedBox(width: 8),
        Expanded(
          child: AppButton(
            label: isArabic
                ? 'نسخ البيان (Excel)'
                : 'Copy Statement (Excel)',
            icon: Icons.copy_rounded,
            variant: AppButtonVariant.success,
            size: AppButtonSize.medium,
            onPressed: () {
              final rate = _getCalculatedRate();
              final fobEgp = _getFobEgp();
              final insEgp = _getInsEgp();
              final frtEgp = _getFrtEgp();
              final addEgp = _getAddEgp();
              final cifEgp = _getCifEgp();

              copyDutyCalculatorStatement(
                context,
                multiLines: state.multiLines,
                result: state.multiResult!,
                currency: state.selectedCurrency,
                exchangeRate: rate,
                fobEgp: fobEgp,
                insEgp: insEgp,
                frtEgp: frtEgp,
                additionalFeesEgp: addEgp,
                cifEgp: cifEgp,
                isArabic: isArabic,
              );
            },
          ),
        ),
      ],
    );
  }
}

/// Formats and copies the complete customs declaration to clipboard in Excel-compatible TSV.
void copyDutyCalculatorStatement(
  BuildContext context, {
  required List<Map<String, dynamic>> multiLines,
  required Map<String, dynamic> result,
  required String currency,
  required double exchangeRate,
  required double fobEgp,
  required double insEgp,
  required double frtEgp,
  required double additionalFeesEgp,
  required double cifEgp,
  required bool isArabic,
}) {
  final buffer = StringBuffer();
  if (isArabic) {
    buffer.writeln('بيان احتساب الرسوم والضرائب الجمركية — منصة نافذة');
    buffer.writeln('العملة:\t$currency\tسعر الصرف:\t$exchangeRate');
    buffer.writeln('إجمالي فوب (ج.م):\t${fobEgp.toStringAsFixed(2)}');
    buffer.writeln('التأمين (ج.م):\t${insEgp.toStringAsFixed(2)}');
    buffer.writeln('النولون (ج.م):\t${frtEgp.toStringAsFixed(2)}');
    if (additionalFeesEgp > 0) {
      buffer.writeln('رسوم إضافية (ج.م):\t${additionalFeesEgp.toStringAsFixed(2)}');
    }
    buffer.writeln('القيمة الجمركية سيف (ج.م):\t${cifEgp.toStringAsFixed(2)}');
    buffer.writeln('');
    buffer.writeln('السطر\tبند التعريفة\tالقيمة سيف (ج.م)\tضريبة الوارد (ج.م)\tضريبة القيمة المضافة (ج.م)\tإجمالي البند (ج.م)');
  } else {
    buffer.writeln('Egyptian Customs Duty & Tax Statement — Nafeza Platform');
    buffer.writeln('Currency:\t$currency\tExchange Rate:\t$exchangeRate');
    buffer.writeln('Total FOB (EGP):\t${fobEgp.toStringAsFixed(2)}');
    buffer.writeln('Insurance (EGP):\t${insEgp.toStringAsFixed(2)}');
    buffer.writeln('Freight (EGP):\t${frtEgp.toStringAsFixed(2)}');
    if (additionalFeesEgp > 0) {
      buffer.writeln('Additional Fees (EGP):\t${additionalFeesEgp.toStringAsFixed(2)}');
    }
    buffer.writeln('Customs Value CIF (EGP):\t${cifEgp.toStringAsFixed(2)}');
    buffer.writeln('');
    buffer.writeln('Line\tHS Code\tCIF Value (EGP)\tImport Duty (EGP)\tVAT (EGP)\tLine Total (EGP)');
  }

  final items = (result['lines'] as List<dynamic>?) ??
      (result['items'] as List<dynamic>?) ??
      [];
  for (int i = 0; i < items.length; i++) {
    final item = items[i] as Map<String, dynamic>;
    final lineNum = item['line_no'] ?? (i + 1);
    final hs = item['hs_code'] ?? '';
    final itemCif = numToDouble(item['cif_value_egp'] ?? item['cif_egp'])
        .toStringAsFixed(2);
    final duty = numToDouble(item['duty_egp'] ?? item['customs_duty_egp'])
        .toStringAsFixed(2);
    final vat = numToDouble(item['vat_egp']).toStringAsFixed(2);
    final total = numToDouble(item['total_line_duties_egp'] ??
            item['total_item_taxes_egp'] ??
            item['total_duties_and_taxes_egp'])
        .toStringAsFixed(2);
    buffer.writeln('$lineNum\t$hs\t$itemCif\t$duty\t$vat\t$total');
  }

  final feeBreakdown = result['fee_codes_breakdown'] as Map<String, dynamic>?;
  if (feeBreakdown != null) {
    buffer.writeln('');
    buffer.writeln(isArabic ? 'تفاصيل بنود التحصيل:' : 'Fee Codes Breakdown:');
    final fees = feeBreakdown['fees'] as List<dynamic>?;
    if (fees != null) {
      for (final f in fees) {
        final fee = f as Map<String, dynamic>;
        final code = fee['code'] ?? '';
        final name = fee['name'] ?? '';
        final amt = numToDouble(fee['amount_egp']).toStringAsFixed(2);
        buffer.writeln('$code\t$name\t$amt');
      }
    }
    final grandTotal =
        numToDouble(feeBreakdown['grand_total']).toStringAsFixed(2);
    buffer.writeln('${isArabic ? "الإجمالي الكلي" : "Grand Total"}\t\t$grandTotal');
  } else if (result['total_duties_and_taxes_egp'] != null) {
    buffer.writeln('');
    final grandTotal =
        numToDouble(result['total_duties_and_taxes_egp']).toStringAsFixed(2);
    buffer.writeln(
        '${isArabic ? "الإجمالي الكلي للرسوم والضرائب (ج.م)" : "Grand Total Duties & Taxes (EGP)"}\t\t$grandTotal');
  }

  CopyHelper.copy(
    context,
    buffer.toString(),
    customMessage: isArabic
        ? 'تم نسخ بيان الرسوم الجمركية بنجاح بصيغة جدول Excel'
        : 'Customs duty statement copied successfully as Excel TSV',
  );
}

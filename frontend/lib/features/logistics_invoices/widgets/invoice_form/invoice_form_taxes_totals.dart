import 'package:flutter/material.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/wht_subject_field.dart';

class InvoiceFormTaxesTotals extends StatelessWidget {
  final bool isDark;
  final bool isArabic;
  final bool isForeignPartner;
  final bool whtSubject;
  final ValueChanged<bool> onWhtSubjectChanged;
  final bool vatIncluded;
  final ValueChanged<bool> onVatChanged;
  final TextEditingController? vatAmountController;
  final ValueChanged<double>? onVatAmountChanged;
  final bool whtDeducted;
  final ValueChanged<bool> onWhtChanged;
  final double subtotalFx;
  final double? subtotalEgp;
  final double? vatAmount;
  final double? whtAmount;
  final double? netPayableEgp;
  final String currency;
  final bool showBackendRateHint;

  const InvoiceFormTaxesTotals({
    super.key,
    required this.isDark,
    required this.isArabic,
    this.isForeignPartner = false,
    this.whtSubject = false,
    required this.onWhtSubjectChanged,
    required this.vatIncluded,
    required this.onVatChanged,
    this.vatAmountController,
    this.onVatAmountChanged,
    required this.whtDeducted,
    required this.onWhtChanged,
    required this.subtotalFx,
    required this.subtotalEgp,
    required this.vatAmount,
    required this.whtAmount,
    required this.netPayableEgp,
    required this.currency,
    this.showBackendRateHint = false,
  });

  /// Mirrors backend `modules/common/withholding_tax.py` & CL-05:
  /// - When [vatIncluded] is true: [subtotalEgp] already includes VAT, so
  ///   `taxableBase = subtotalEgp - vatAmount` and `netPayable = subtotalEgp - whtAmount`.
  /// - When [vatIncluded] is false: `taxableBase = subtotalEgp` and
  ///   `netPayable = subtotalEgp + vatAmount - whtAmount`.
  static ({double taxableBase, double netPayable}) computeTotals({
    required double subtotalEgp,
    required double vatAmount,
    required double whtAmount,
    required bool vatIncluded,
  }) {
    final base = vatIncluded ? (subtotalEgp - vatAmount) : subtotalEgp;
    final taxableBase = base < 0.0 ? 0.0 : base;
    final netPayable = vatIncluded
        ? (subtotalEgp - whtAmount)
        : (subtotalEgp + vatAmount - whtAmount);
    return (taxableBase: taxableBase, netPayable: netPayable);
  }

  Widget _summaryRow(String label, String value, {bool isBold = false, Color? color}) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Expanded(
            child: Text(
              label,
              style: TextStyle(
                fontSize: 12,
                fontWeight: isBold ? FontWeight.bold : FontWeight.normal,
              ),
            ),
          ),
          const SizedBox(width: 8),
          Text(
            value,
            style: TextStyle(
              fontSize: isBold ? 14 : 12,
              fontWeight: isBold ? FontWeight.bold : FontWeight.w600,
              color: color,
            ),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context);
    final effectiveSubject = !isForeignPartner && whtSubject;
    final effectiveWhtDeducted = effectiveSubject && whtDeducted;
    final taxableBase = subtotalEgp != null
        ? computeTotals(
            subtotalEgp: subtotalEgp!,
            vatAmount: vatAmount ?? 0.0,
            whtAmount: effectiveWhtDeducted ? (whtAmount ?? 0.0) : 0.0,
            vatIncluded: vatIncluded,
          ).taxableBase
        : null;

    return Material(
      color: isDark ? const Color(0xFF1A222D) : const Color(0xFFF8FAFC),
      borderRadius: BorderRadius.circular(8),
      child: Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(8),
          border: Border.all(color: Colors.grey.withValues(alpha: 0.2)),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // Tax Toggles
            Expanded(
              flex: 3,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  WhtSubjectField(
                    key: const Key('lsiWhtSubjectField'),
                    value: whtSubject,
                    isForeign: isForeignPartner,
                    onChanged: onWhtSubjectChanged,
                  ),
                  CheckboxListTile(
                    key: const Key('lsiVatIncludedCheckbox'),
                    title: Text(
                      l.ccVatCheckboxLabel,
                      style: const TextStyle(fontSize: 12),
                    ),
                    value: vatIncluded,
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    controlAffinity: ListTileControlAffinity.leading,
                    onChanged: (v) => onVatChanged(v ?? false),
                  ),
                  if (vatIncluded) ...[
                    const SizedBox(height: 6),
                    SizedBox(
                      width: 260,
                      child: TextFormField(
                        key: const Key('lsiVatAmountField'),
                        controller: vatAmountController,
                        textDirection: TextDirection.ltr,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: InputDecoration(
                          labelText: l.ccVatAmountLabel,
                          hintText: '0.00',
                          isDense: true,
                          border: const OutlineInputBorder(),
                        ),
                        validator: (val) {
                          final trimmed = val?.trim() ?? '';
                          final parsed = trimmed.isEmpty ? 0.0 : double.tryParse(trimmed);
                          if (parsed == null || !parsed.isFinite || parsed < 0.0) {
                            return l.ccExpTaxAmountInvalid;
                          }
                          if (effectiveSubject && (subtotalEgp ?? 0.0) > 0 && parsed <= 0.0) {
                            return l.whtVatRequiredError;
                          }
                          if (subtotalEgp != null && parsed > subtotalEgp!) {
                            return l.ccExpTaxAmountInvalid;
                          }
                          return null;
                        },
                        onChanged: (val) {
                          final parsed = double.tryParse(val.trim());
                          onVatAmountChanged?.call(
                            parsed != null && parsed.isFinite && parsed >= 0.0 ? parsed : 0.0,
                          );
                        },
                      ),
                    ),
                  ],
                  CheckboxListTile(
                    key: const Key('lsiWhtDeductedCheckbox'),
                    title: Text(
                      isArabic ? 'خصم أرباح تجارية وصناعية (نموذج 41)' : 'Deduct WHT Form 41',
                      style: const TextStyle(fontSize: 12),
                    ),
                    value: effectiveWhtDeducted,
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    controlAffinity: ListTileControlAffinity.leading,
                    onChanged: effectiveSubject ? (v) => onWhtChanged(v ?? false) : null,
                  ),
                ],
              ),
            ),
            const SizedBox(width: 24),
            // Totals summary
            Expanded(
              flex: 2,
              child: Column(
                children: [
                  _summaryRow(
                    isArabic ? 'المجموع الفرعي (عملة أجنبية):' : 'Subtotal (FX):',
                    '${subtotalFx.toStringAsFixed(2)} $currency',
                  ),
                  _summaryRow(
                    isArabic ? 'المجموع الفرعي (بالجنيه):' : 'Subtotal (EGP):',
                    subtotalEgp != null
                        ? '${subtotalEgp!.toStringAsFixed(2)} EGP'
                        : (isArabic ? 'غير متاح' : 'N/A'),
                  ),
                  if (vatIncluded)
                    _summaryRow(
                      isArabic ? 'ضريبة القيمة المضافة (مضمنة):' : 'VAT Amount (included):',
                      vatAmount != null
                          ? '${vatAmount!.toStringAsFixed(2)} EGP'
                          : (isArabic ? 'غير متاح' : 'N/A'),
                      color: AppTheme.cobalt,
                    )
                  else if ((vatAmount ?? 0.0) > 0)
                    _summaryRow(
                      isArabic ? 'قيمة ضريبة القيمة المضافة (+):' : 'VAT Amount (+):',
                      vatAmount != null
                          ? '${vatAmount!.toStringAsFixed(2)} EGP'
                          : (isArabic ? 'غير متاح' : 'N/A'),
                      color: AppTheme.cobalt,
                    ),
                  if (effectiveSubject && taxableBase != null && (subtotalEgp ?? 0.0) > 0)
                    _summaryRow(
                      l.whtBaseHint(''),
                      '${taxableBase.toStringAsFixed(2)} EGP',
                      color: AppTheme.textSecondaryOf(context),
                    ),
                  if (effectiveWhtDeducted)
                    showBackendRateHint
                        ? Padding(
                            padding: const EdgeInsets.symmetric(vertical: 2),
                            child: Text(
                              l.whtBackendRateHint,
                              key: const Key('lsiBackendRateHint'),
                              style: const TextStyle(fontSize: 11.5, color: AppTheme.orange),
                            ),
                          )
                        : _summaryRow(
                            isArabic ? 'خصم ضريبة المنبع (-):' : 'WHT Deducted (-):',
                            whtAmount != null
                                ? '${whtAmount!.toStringAsFixed(2)} EGP'
                                : (isArabic ? 'غير متاح' : 'N/A'),
                            color: AppTheme.orange,
                          ),
                  const Divider(height: 14),
                  _summaryRow(
                    isArabic ? 'صافي المبلغ المستحق (بالجنيه):' : 'Net Payable (EGP):',
                    netPayableEgp != null
                        ? '${netPayableEgp!.toStringAsFixed(2)} EGP'
                        : (isArabic ? 'غير متاح' : 'N/A'),
                    isBold: true,
                    color: netPayableEgp != null ? AppTheme.emerald : AppTheme.crimson,
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

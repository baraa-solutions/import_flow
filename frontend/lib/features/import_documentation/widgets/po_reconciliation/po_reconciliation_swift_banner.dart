import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../idoc_ui.dart';

/// Displays Final Invoice vs SWIFT comparison, variance (amount & %), and exception approval status (W1.1 / G-08, G-10, G-11).
class PoReconciliationSwiftBanner extends StatelessWidget {
  final Map<String, dynamic>? swiftComparison;
  final double liveInvoiceTotal;
  final String currency;
  final bool hasActiveSession;
  final Future<void> Function(String reason)? onApproveException;

  const PoReconciliationSwiftBanner({
    super.key,
    required this.swiftComparison,
    required this.liveInvoiceTotal,
    required this.currency,
    required this.hasActiveSession,
    this.onApproveException,
  });

  static Future<String?> promptExceptionReasonDialog(
    BuildContext context, {
    required double invoiceAmount,
    required double swiftAmount,
    required double diffAmount,
    required double diffPct,
    required String currency,
  }) async {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final ctrl = TextEditingController();
    final formKey = GlobalKey<FormState>();

    final res = await showDialog<String>(
      context: context,
      builder: (ctx) => SelectionArea(
        child: AlertDialog(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          title: Row(
            children: [
              const Icon(Icons.gpp_maybe_rounded, color: AppTheme.orange, size: 24),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  isAr
                      ? 'اعتماد استثناء فرق الفاتورة النهائية عن السويفت'
                      : 'Approve Final Invoice vs SWIFT Exception',
                  style: const TextStyle(fontSize: 15.5, fontWeight: FontWeight.bold),
                ),
              ),
            ],
          ),
          content: SizedBox(
            width: 480,
            child: Form(
              key: formKey,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: AppTheme.severityBackgroundOf(context, AppSeverity.warning),
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(color: AppTheme.orange.withValues(alpha: 0.4)),
                    ),
                    child: Text(
                      isAr
                          ? 'الفاتورة النهائية: ${invoiceAmount.toStringAsFixed(2)} $currency | إجمالي السويفت: ${swiftAmount.toStringAsFixed(2)} $currency\n'
                            'الفرق: ${diffAmount.toStringAsFixed(2)} $currency (${diffPct.toStringAsFixed(2)}%)'
                          : 'Final Invoice: ${invoiceAmount.toStringAsFixed(2)} $currency | SWIFT Total: ${swiftAmount.toStringAsFixed(2)} $currency\n'
                            'Variance: ${diffAmount.toStringAsFixed(2)} $currency (${diffPct.toStringAsFixed(2)}%)',
                      style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600),
                    ),
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: ctrl,
                    maxLines: 3,
                    decoration: InputDecoration(
                      labelText: isAr ? 'مبرر اعتماد الاستثناء *' : 'Exception Justification *',
                      hintText: isAr
                          ? 'أدخل سبب اعتماد الفرق (5 أحرف على الأقل)...'
                          : 'Enter reason for approving this difference (min 5 chars)...',
                      border: const OutlineInputBorder(),
                    ),
                    validator: (val) {
                      if (val == null || val.trim().length < 5) {
                        return isAr
                            ? 'يجب إدخال سبب واضح لا يقل عن 5 أحرف'
                            : 'Please enter at least 5 characters';
                      }
                      return null;
                    },
                  ),
                ],
              ),
            ),
          ),
          actions: [
            IdocUi.fit(AppButton(
              label: isAr ? 'إلغاء' : 'Cancel',
              variant: AppButtonVariant.ghost,
              onPressed: () => Navigator.pop(ctx),
            )),
            IdocUi.fit(AppButton(
              label: isAr ? 'اعتماد الاستثناء' : 'Approve Exception',
              icon: Icons.verified_user_outlined,
              variant: AppButtonVariant.warning,
              onPressed: () {
                if (formKey.currentState!.validate()) {
                  Navigator.pop(ctx, ctrl.text.trim());
                }
              },
            )),
          ],
        ),
      ),
    );
    ctrl.dispose();
    return res;
  }

  @override
  Widget build(BuildContext context) {
    final data = swiftComparison;
    if (data == null || data['has_swift_record'] != true) {
      return const SizedBox.shrink();
    }

    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final invAmt = (data['invoice_amount'] as num?)?.toDouble() ?? liveInvoiceTotal;
    final swiftAmt = (data['total_swift_transferred_amount'] as num?)?.toDouble() ?? 0.0;
    final diffAmt = (data['difference_amount'] as num?)?.toDouble() ?? (swiftAmt - invAmt);
    final diffPct = (data['difference_percentage'] as num?)?.toDouble() ?? 0.0;
    final ccy = (data['invoice_currency']?.toString().isNotEmpty == true)
        ? data['invoice_currency'].toString()
        : currency;
    final hasDiff = data['has_difference'] == true;
    final exceedsSwift = data['exceeds_swift'] == true;
    final ccyMismatch = data['currency_mismatch'] == true;
    final excApproved = data['exception_approved'] == true;
    final excApprover = data['exception_approver']?.toString();
    final excReason = data['exception_reason']?.toString();
    final excDate = data['exception_date']?.toString();

    final isBlocked = (hasDiff || ccyMismatch) && !excApproved;
    final Color accentColor = !hasDiff && !ccyMismatch
        ? AppTheme.emerald
        : (excApproved ? AppTheme.cobalt : (exceedsSwift || ccyMismatch ? AppTheme.crimson : AppTheme.orange));
    final Color bgColor = !hasDiff && !ccyMismatch
        ? AppTheme.severityBackgroundOf(context, AppSeverity.success)
        : (excApproved
            ? AppTheme.infoBackground
            : (exceedsSwift || ccyMismatch
                ? AppTheme.severityBackgroundOf(context, AppSeverity.danger)
                : AppTheme.severityBackgroundOf(context, AppSeverity.warning)));

    final String titleText;
    if (!hasDiff && !ccyMismatch) {
      titleText = isAr
          ? 'مطابقة الفاتورة النهائية مع السويفت: متطابق 100%'
          : 'Final Invoice vs SWIFT: 100% Matched';
    } else if (ccyMismatch) {
      titleText = isAr
          ? 'تحذير: اختلاف عملة الفاتورة النهائية عن السويفت دون سعر صرف'
          : 'Warning: Invoice currency differs from SWIFT without FX rate';
    } else if (exceedsSwift) {
      titleText = isAr
          ? 'تحذير حرج: الفاتورة النهائية تتجاوز إجمالي السويفت (عجز ${diffAmt.abs().toStringAsFixed(2)} $ccy / ${diffPct.toStringAsFixed(2)}%)'
          : 'Critical Warning: Invoice exceeds SWIFT total (Deficit ${diffAmt.abs().toStringAsFixed(2)} $ccy / ${diffPct.toStringAsFixed(2)}%)';
    } else {
      titleText = isAr
          ? 'تنبيه فائض سويفت: المحوّل أكبر من الفاتورة بمقدار ${diffAmt.toStringAsFixed(2)} $ccy (${diffPct.toStringAsFixed(2)}%) — ينشأ مرتجع مورد'
          : 'SWIFT Surplus Notice: Transferred exceeds invoice by ${diffAmt.toStringAsFixed(2)} $ccy (${diffPct.toStringAsFixed(2)}%) — Supplier refund applies';
    }

    return Container(
      margin: const EdgeInsets.only(bottom: 16),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: bgColor,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: accentColor.withValues(alpha: 0.45), width: 1.2),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(
                !hasDiff && !ccyMismatch
                    ? Icons.verified_rounded
                    : (excApproved ? Icons.verified_user_rounded : Icons.warning_amber_rounded),
                color: accentColor,
                size: 20,
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  titleText,
                  style: TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: accentColor),
                ),
              ),
              if (isBlocked && hasActiveSession && onApproveException != null)
                IdocUi.fit(AppButton(
                  label: isAr ? 'اعتماد استثناء' : 'Approve Exception',
                  icon: Icons.gpp_good_outlined,
                  variant: AppButtonVariant.warning,
                  size: AppButtonSize.small,
                  onPressed: () async {
                    final reason = await promptExceptionReasonDialog(
                      context,
                      invoiceAmount: invAmt,
                      swiftAmount: swiftAmt,
                      diffAmount: diffAmt,
                      diffPct: diffPct,
                      currency: ccy,
                    );
                    if (reason != null) {
                      await onApproveException!(reason);
                    }
                  },
                )),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            isAr
                ? 'الفاتورة النهائية: ${invAmt.toStringAsFixed(2)} $ccy  |  إجمالي السويفت: ${swiftAmt.toStringAsFixed(2)} $ccy  |  نسبة الفرق: ${diffPct.toStringAsFixed(2)}%'
                : 'Final Invoice: ${invAmt.toStringAsFixed(2)} $ccy  |  SWIFT Total: ${swiftAmt.toStringAsFixed(2)} $ccy  |  Variance: ${diffPct.toStringAsFixed(2)}%',
            style: const TextStyle(fontSize: 12),
          ),
          if (isBlocked) ...[
            const SizedBox(height: 4),
            Text(
              isAr
                  ? 'يُمنع الاعتماد النهائي لوجود فرق غير معتمد؛ يلزم اعتماد استثناء بمبرر من صاحب الصلاحية.'
                  : 'Approval is blocked due to unapproved difference; an authorized exception reason is required.',
              style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600, color: accentColor),
            ),
          ],
          if (excApproved) ...[
            const SizedBox(height: 6),
            Text(
              isAr
                  ? 'استثناء معتمد بواسطة: ${excApprover ?? "-"} (${excDate ?? "-"}) — السبب: ${excReason ?? "-"}'
                  : 'Exception Approved by: ${excApprover ?? "-"} (${excDate ?? "-"}) — Reason: ${excReason ?? "-"}',
              style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600, color: AppTheme.cobalt),
            ),
          ],
        ],
      ),
    );
  }
}

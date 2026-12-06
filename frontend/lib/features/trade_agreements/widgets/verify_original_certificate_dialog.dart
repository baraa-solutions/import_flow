import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../trade_agreements_provider.dart';

/// Verify Original Certificate & Escrow Refund Dialog
/// Decomposed from TradeAgreementsScreen to strictly enforce the 400-line limit.
class VerifyOriginalCertificateDialog extends ConsumerStatefulWidget {
  final TradeAgreementItem item;

  const VerifyOriginalCertificateDialog({
    super.key,
    required this.item,
  });

  static Future<bool?> show(BuildContext context, {required TradeAgreementItem item}) {
    return showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => SelectionArea(
        child: VerifyOriginalCertificateDialog(item: item),
      ),
    );
  }

  @override
  ConsumerState<VerifyOriginalCertificateDialog> createState() =>
      _VerifyOriginalCertificateDialogState();
}

class _VerifyOriginalCertificateDialogState
    extends ConsumerState<VerifyOriginalCertificateDialog> {
  late bool _refundEscrow;
  bool _isSubmitting = false;

  @override
  void initState() {
    super.initState();
    _refundEscrow = widget.item.provisionalEscrowRequired;
  }

  Future<void> _confirm() async {
    setState(() => _isSubmitting = true);
    final nowStr = DateTime.now().toIso8601String().substring(0, 10);

    try {
      final success = await ref
          .read(tradeAgreementsProvider.notifier)
          .verifyOriginal(widget.item.id, {
        'original_received_date': nowStr,
        'provisional_escrow_refunded': _refundEscrow,
        'refund_date': _refundEscrow ? nowStr : null,
      });

      if (mounted) {
        setState(() => _isSubmitting = false);
        if (success) {
          Navigator.of(context).pop(true);
        }
      }
    } catch (_) {
      if (mounted) {
        setState(() => _isSubmitting = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final isArabic = l10n.isArabic;
    final screenSize = MediaQuery.sizeOf(context);
    final maxDialogWidth = math.min(440.0, screenSize.width * 0.9);

    return AlertDialog(
      title: Row(
        children: [
          const Icon(Icons.assignment_turned_in_rounded, color: AppTheme.emerald, size: 22),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              // TODO(E-L10N): tradeAgreementsVerifyDialogTitle
              isArabic
                  ? 'إثبات استلام أصل الشهادة: ${widget.item.certificateNumber}'
                  : 'Verify Original Certificate: ${widget.item.certificateNumber}',
              style: TextStyle(
                fontWeight: FontWeight.bold,
                fontSize: DisplayDensityMode.clampFontSize(16),
              ),
            ),
          ),
        ],
      ),
      content: ConstrainedBox(
        constraints: BoxConstraints(
          maxWidth: maxDialogWidth,
          maxHeight: screenSize.height * 0.72,
        ),
        child: SizedBox(
          width: maxDialogWidth,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Container(
                  padding: density.cardPadding,
                  decoration: BoxDecoration(
                    color: AppTheme.emerald.withValues(alpha: 0.08),
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: AppTheme.emerald.withValues(alpha: 0.3)),
                  ),
                  child: Row(
                    children: [
                      const Icon(Icons.check_circle_outline, color: AppTheme.emerald, size: 20),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          // TODO(E-L10N): tradeAgreementsVerifyInspectionNote
                          isArabic
                              ? 'تم فحص أصل الشهادة الورقية ومطابقتها للأختام والبيانات المسجلة.'
                              : 'The physical certificate was inspected and validated against recorded stamps.',
                          style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(12.5)),
                        ),
                      ),
                    ],
                  ),
                ),
                if (widget.item.provisionalEscrowRequired) ...[
                  const SizedBox(height: 12),
                  Material(
                    type: MaterialType.transparency,
                    child: CheckboxListTile(
                      contentPadding: EdgeInsets.zero,
                      activeColor: AppTheme.emerald,
                      title: Text(
                        // TODO(E-L10N): tradeAgreementsVerifyEscrowRefundedTitle
                        isArabic
                            ? 'تم استرداد الأمانة النقدية المعلقة من الجمارك'
                            : 'Provisional cash escrow was refunded from Customs',
                        style: TextStyle(
                          fontSize: DisplayDensityMode.clampFontSize(13),
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      subtitle: Text(
                        // TODO(E-L10N): tradeAgreementsVerifyEscrowAmountLabel
                        isArabic
                            ? 'المبلغ المستحق: ${widget.item.provisionalEscrowAmount.toStringAsFixed(2)} ${l10n.egpCurrency}'
                            : 'Amount: ${widget.item.provisionalEscrowAmount.toStringAsFixed(2)} ${l10n.egpCurrency}',
                        style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(11)),
                      ),
                      value: _refundEscrow,
                      onChanged: (v) => setState(() => _refundEscrow = v ?? false),
                    ),
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
      actions: [
        AppButton(
          label: l10n.cancel,
          variant: AppButtonVariant.secondary,
          size: AppButtonSize.medium,
          onPressed: () => Navigator.of(context).pop(false),
        ),
        AppButton(
          // TODO(E-L10N): tradeAgreementsConfirmReceiptBtn
          label: isArabic ? 'تأكيد الاستلام' : 'Confirm Receipt',
          icon: Icons.check,
          variant: AppButtonVariant.primary,
          size: AppButtonSize.medium,
          isLoading: _isSubmitting,
          onPressed: _confirm,
        ),
      ],
    );
  }
}

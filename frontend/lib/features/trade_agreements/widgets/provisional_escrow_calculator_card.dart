import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../trade_agreements_provider.dart';

class ProvisionalEscrowCalculatorCard extends ConsumerWidget {
  final TradeAgreementItem item;
  final VoidCallback onRecordRefund;

  const ProvisionalEscrowCalculatorCard({
    super.key,
    required this.item,
    required this.onRecordRefund,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final isArabic = l10n.isArabic;

    if (!item.provisionalEscrowRequired) {
      return Card(
        elevation: 0,
        margin: EdgeInsetsDirectional.symmetric(
          horizontal: density.byDensity(12.0, 8.0, 6.0),
          vertical: density.byDensity(6.0, 4.0, 3.0),
        ),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(10),
          side: const BorderSide(color: AppTheme.border),
        ),
        child: Padding(
          padding: density.cardPadding,
          child: Row(
            children: [
              const Icon(Icons.info_outline, color: AppTheme.cobalt, size: 20),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  // TODO(E-L10N): tradeAgreementsEscrowNotRequiredNote
                  isArabic
                      ? 'لم يتم فرض أمانة جمركية مؤقتة على هذه الشهادة (أصل مستوفٍ فورياً)'
                      : 'No provisional customs escrow imposed on this certificate (original supplied immediately)',
                  style: TextStyle(
                    fontSize: DisplayDensityMode.clampFontSize(13),
                    color: AppTheme.textMuted,
                  ),
                ),
              ),
            ],
          ),
        ),
      );
    }

    Color bannerColor;
    String bannerTitle;
    final days = item.daysUntilEscrowDeadline;

    if (item.provisionalEscrowRefunded) {
      bannerColor = AppTheme.emerald;
      // TODO(E-L10N): tradeAgreementsEscrowRefundedBanner
      bannerTitle = isArabic
          ? 'تم استرداد مبلغ الأمانة المؤقتة بالكامل بعد تقديم الأصل'
          : 'Provisional escrow fully refunded after submitting original certificate';
    } else if (days == null) {
      bannerColor = AppTheme.orange;
      // TODO(E-L10N): tradeAgreementsEscrowPendingBanner
      bannerTitle = isArabic
          ? 'أمانة جمركية مؤقتة مسددة وبانتظار تقديم الأصل للاسترداد'
          : 'Provisional customs escrow paid, awaiting original certificate for refund';
    } else if (days < 0) {
      bannerColor = AppTheme.crimson;
      // TODO(E-L10N): tradeAgreementsEscrowExpiredBanner
      bannerTitle = isArabic
          ? 'انقضت المهلة القانونية لاسترداد الأمانة (خطر السقوط والتحويل النهائي)'
          : 'Legal deadline for escrow refund has expired (forfeiture risk)';
    } else if (days <= 15) {
      bannerColor = AppTheme.orange;
      // TODO(E-L10N): tradeAgreementsEscrowUrgentBanner
      bannerTitle = isArabic
          ? 'تنبيه عاجل: اقتراب انقضاء مهلة استرداد الأمانة الجمركية (متبقي $days يوم)'
          : 'Urgent alert: Escrow refund deadline approaching ($days days remaining)';
    } else {
      bannerColor = AppTheme.cobalt;
      // TODO(E-L10N): tradeAgreementsEscrowActiveBanner
      bannerTitle = isArabic
          ? 'مهلة تقديم الأصل واسترداد الأمانة سارية (متبقي $days يوم)'
          : 'Original submission & escrow refund deadline active ($days days remaining)';
    }

    return Card(
      elevation: 0,
      margin: EdgeInsetsDirectional.symmetric(
        horizontal: density.byDensity(12.0, 8.0, 6.0),
        vertical: density.byDensity(6.0, 4.0, 3.0),
      ),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(10),
        side: BorderSide(color: bannerColor, width: 1.5),
      ),
      child: Padding(
        padding: density.cardPadding,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(
                  item.provisionalEscrowRefunded ? Icons.check_circle_outline : Icons.monetization_on_outlined,
                  color: bannerColor,
                  size: 22,
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    bannerTitle,
                    style: TextStyle(
                      color: bannerColor,
                      fontWeight: FontWeight.bold,
                      fontSize: DisplayDensityMode.clampFontSize(14),
                    ),
                  ),
                ),
                if (!item.provisionalEscrowRefunded && item.hasOriginalReceived)
                  AppButton(
                    // TODO(E-L10N): tradeAgreementsRecordRefundBtn
                    label: isArabic ? 'إثبات استرداد الأمانة' : 'Record Escrow Refund',
                    icon: Icons.payments_outlined,
                    variant: AppButtonVariant.success,
                    size: AppButtonSize.small,
                    onPressed: onRecordRefund,
                  ),
              ],
            ),
            const Divider(height: 20),
            Row(
              children: [
                Expanded(
                  child: _buildTile(
                    // TODO(E-L10N): tradeAgreementsEscrowAmountTile
                    isArabic ? 'مبلغ الأمانة الجمركية المؤقتة' : 'Provisional Customs Escrow',
                    '${item.provisionalEscrowAmount.toStringAsFixed(2)} ${l10n.egpCurrency}',
                  ),
                ),
                Expanded(
                  child: _buildTile(
                    // TODO(E-L10N): tradeAgreementsEscrowReceiptTile
                    isArabic ? 'رقم قسيمة سداد الأمانة' : 'Escrow Receipt No.',
                    item.provisionalEscrowReceipt ?? l10n.logisticsExceptionsNotRegistered,
                  ),
                ),
                Expanded(
                  child: _buildTile(
                    // TODO(E-L10N): tradeAgreementsEscrowDeadlineTile
                    isArabic ? 'المهلة القانونية لتقديم الأصل' : 'Original Submission Deadline',
                    item.provisionalEscrowDeadline != null
                        ? item.provisionalEscrowDeadline!.toIso8601String().substring(0, 10)
                        : l10n.logisticsExceptionsNotRegistered,
                  ),
                ),
                Expanded(
                  child: _buildTile(
                    // TODO(E-L10N): tradeAgreementsEscrowStatusTile
                    isArabic ? 'حالة الاسترداد النقدي' : 'Cash Refund Status',
                    item.provisionalEscrowRefunded
                        // TODO(E-L10N): tradeAgreementsEscrowRefundedOnDate
                        ? (isArabic
                            ? 'مسترد في ${item.refundDate?.toIso8601String().substring(0, 10) ?? ""}'
                            : 'Refunded on ${item.refundDate?.toIso8601String().substring(0, 10) ?? ""}')
                        // TODO(E-L10N): tradeAgreementsEscrowPendingTreasury
                        : (isArabic ? 'معلق بالخزينة' : 'Pending in Treasury'),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildTile(String label, String value) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: TextStyle(
            fontSize: DisplayDensityMode.clampFontSize(11),
            color: AppTheme.textMuted,
          ),
        ),
        const SizedBox(height: 2),
        Text(
          value,
          style: TextStyle(
            fontSize: DisplayDensityMode.clampFontSize(13),
            fontWeight: FontWeight.bold,
            color: AppTheme.charcoal,
          ),
        ),
      ],
    );
  }
}

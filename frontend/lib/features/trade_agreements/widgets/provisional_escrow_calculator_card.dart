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
                  l10n.tradeAgreementsEscrowNotRequiredNote,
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
      bannerTitle = l10n.tradeAgreementsEscrowRefundedBanner;
    } else if (days == null) {
      bannerColor = AppTheme.orange;
      bannerTitle = l10n.tradeAgreementsEscrowPendingBanner;
    } else if (days < 0) {
      bannerColor = AppTheme.crimson;
      bannerTitle = l10n.tradeAgreementsEscrowExpiredBanner;
    } else if (days <= 15) {
      bannerColor = AppTheme.orange;
      bannerTitle = l10n.tradeAgreementsEscrowUrgentBanner(days);
    } else {
      bannerColor = AppTheme.cobalt;
      bannerTitle = l10n.tradeAgreementsEscrowActiveBanner(days);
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
                    label: l10n.tradeAgreementsRecordRefundBtn,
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
                    l10n.tradeAgreementsEscrowAmountTile,
                    '${item.provisionalEscrowAmount.toStringAsFixed(2)} ${l10n.egpCurrency}',
                  ),
                ),
                Expanded(
                  child: _buildTile(
                    l10n.tradeAgreementsEscrowReceiptTile,
                    item.provisionalEscrowReceipt ?? l10n.logisticsExceptionsNotRegistered,
                  ),
                ),
                Expanded(
                  child: _buildTile(
                    l10n.tradeAgreementsEscrowDeadlineTile,
                    item.provisionalEscrowDeadline != null
                        ? item.provisionalEscrowDeadline!.toIso8601String().substring(0, 10)
                        : l10n.logisticsExceptionsNotRegistered,
                  ),
                ),
                Expanded(
                  child: _buildTile(
                    l10n.tradeAgreementsEscrowStatusTile,
                    item.provisionalEscrowRefunded
                        ? l10n.tradeAgreementsEscrowRefundedOnDate(
                            item.refundDate?.toIso8601String().substring(0, 10) ?? '')
                        : l10n.tradeAgreementsEscrowPendingTreasury,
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

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/app_status_badge.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../trade_agreements_provider.dart';

class CertificateAuthenticityChecklist extends ConsumerWidget {
  final TradeAgreementItem item;
  final VoidCallback onVerifyOriginal;

  const CertificateAuthenticityChecklist({
    super.key,
    required this.item,
    required this.onVerifyOriginal,
  });

  String _formatAgreement(String name, AppLocalizations l10n) {
    switch (name.toUpperCase()) {
      case 'EUR1':
        return l10n.tradeAgreementEur1;
      case 'GAFTA':
        return l10n.tradeAgreementGafta;
      case 'AGADIR':
        return l10n.tradeAgreementAgadir;
      case 'COMESA':
        return l10n.tradeAgreementComesa;
      case 'EFTA':
        return l10n.tradeAgreementEfta;
      case 'TURKEY':
        return l10n.tradeAgreementTurkey;
      case 'MERCOSUR':
        return l10n.tradeAgreementMercosur;
      default:
        return l10n.tradeAgreementOther;
    }
  }

  String _formatCriterion(String? criterion, AppLocalizations l10n) {
    switch (criterion) {
      case 'WHOLLY_OBTAINED':
        return l10n.tradeOriginWhollyObtained;
      case 'VALUE_ADDED':
        return l10n.tradeOriginValueAdded;
      case 'SUFFICIENT_PROCESSING':
        return l10n.tradeOriginSufficientWorking;
      default:
        return l10n.tradeOriginNotSpecified;
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;

    return Card(
      elevation: 0,
      margin: EdgeInsetsDirectional.all(density.byDensity(12.0, 8.0, 6.0)),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(10),
        side: BorderSide(color: AppTheme.borderOf(context)),
      ),
      child: Padding(
        padding: density.cardPadding,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(Icons.verified_user_outlined, color: AppTheme.cobalt, size: 22),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    l10n.tradeAgreementsChecklistTitle(item.certificateNumber),
                    style: TextStyle(
                      fontWeight: FontWeight.bold,
                      fontSize: DisplayDensityMode.clampFontSize(15),
                      color: AppTheme.charcoal,
                    ),
                  ),
                ),
                AppStatusBadge.fromStatus(
                  status: item.submissionStatus,
                  label: item.hasOriginalReceived
                      ? l10n.tradeAgreementsOriginalReceived
                      : l10n.tradeAgreementsProvisionalCopy,
                ),
              ],
            ),
            const SizedBox(height: 8),
            Text(
              _formatAgreement(item.agreementName, l10n),
              style: TextStyle(
                fontSize: DisplayDensityMode.clampFontSize(13),
                color: AppTheme.cobalt,
                fontWeight: FontWeight.w600,
              ),
            ),
            const Divider(height: 24),
            _buildCheckItem(
              title: l10n.tradeAgreementsCheckOriginalTitle,
              subtitle: item.hasOriginalReceived
                  ? l10n.tradeAgreementsCheckOriginalVerifiedSub
                  : l10n.tradeAgreementsCheckOriginalCopySub,
              isChecked: item.hasOriginalReceived,
              trailing: !item.hasOriginalReceived
                  ? AppButton(
                      label: l10n.tradeAgreementsVerifyOriginalBtn,
                      icon: Icons.check,
                      variant: AppButtonVariant.primary,
                      size: AppButtonSize.small,
                      onPressed: onVerifyOriginal,
                    )
                  : null,
            ),
            const SizedBox(height: 8),
            _buildCheckItem(
              title: l10n.tradeAgreementsCheckDirectTransportTitle,
              subtitle: item.directTransportCompliant
                  ? l10n.tradeAgreementsCheckDirectTransportOkSub
                  : l10n.tradeAgreementsCheckDirectTransportFailSub,
              isChecked: item.directTransportCompliant,
            ),
            const SizedBox(height: 8),
            _buildCheckItem(
              title: l10n.tradeAgreementsCheckOriginRuleTitle,
              subtitle: _formatCriterion(item.rulesOfOriginCriterion, l10n),
              isChecked: item.rulesOfOriginCriterion != null,
            ),
            const SizedBox(height: 8),
            _buildCheckItem(
              title: l10n.tradeAgreementsCheckValidityTitle,
              subtitle: item.expiryDate != null
                  ? l10n.tradeAgreementsCheckValidityExpirySub(
                      item.expiryDate!.toIso8601String().substring(0, 10),
                      item.daysUntilExpiry ?? 0,
                    )
                  : l10n.tradeAgreementsCheckValidityUnspecifiedSub,
              isChecked: !item.isCertExpired,
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildCheckItem({
    required String title,
    required String subtitle,
    required bool isChecked,
    Widget? trailing,
  }) {
    return Container(
      padding: const EdgeInsetsDirectional.all(10),
      decoration: BoxDecoration(
        color: isChecked ? AppTheme.emerald.withValues(alpha: 0.05) : AppTheme.orange.withValues(alpha: 0.05),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(
          color: isChecked ? AppTheme.emerald.withValues(alpha: 0.3) : AppTheme.orange.withValues(alpha: 0.3),
        ),
      ),
      child: Row(
        children: [
          Icon(
            isChecked ? Icons.check_circle : Icons.warning_amber_rounded,
            color: isChecked ? AppTheme.emerald : AppTheme.orange,
            size: 20,
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: TextStyle(
                    fontWeight: FontWeight.bold,
                    fontSize: DisplayDensityMode.clampFontSize(13),
                    color: AppTheme.charcoal,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  subtitle,
                  style: TextStyle(
                    fontSize: DisplayDensityMode.clampFontSize(11),
                    color: AppTheme.textMuted,
                  ),
                ),
              ],
            ),
          ),
          if (trailing != null) trailing,
        ],
      ),
    );
  }
}

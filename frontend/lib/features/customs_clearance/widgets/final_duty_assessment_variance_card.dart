import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/ltr_text.dart';
import 'cc_dialog_shell.dart';
import 'customs_ui.dart';

/// Variance comparison card between estimated duties and actual calculated MTS claim
class FinalDutyAssessmentVarianceCard extends StatelessWidget {
  final double estimatedTotal;
  final double calculatedTotal;
  final double varianceAmount;
  final double variancePercentage;
  final String currency;
  final TextEditingController? varianceReasonController;

  const FinalDutyAssessmentVarianceCard({
    super.key,
    required this.estimatedTotal,
    required this.calculatedTotal,
    required this.varianceAmount,
    required this.variancePercentage,
    required this.currency,
    this.varianceReasonController,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final est = estimatedTotal;
    final act = calculatedTotal;
    final diff = varianceAmount;
    final pct = variancePercentage;

    AppSeverity severity;
    String badgeText;
    IconData badgeIcon;

    if (est == 0) {
      severity = AppSeverity.info;
      badgeText = l.ccAssessBadgeInitial;
      badgeIcon = Icons.info_outline;
    } else if (diff <= 0) {
      severity = AppSeverity.success;
      badgeText = l.ccAssessBadgeSaving((-pct).toStringAsFixed(1));
      badgeIcon = Icons.arrow_downward_rounded;
    } else if (pct <= 10) {
      severity = AppSeverity.warning;
      badgeText = l.ccAssessBadgeMinor(pct.toStringAsFixed(1));
      badgeIcon = Icons.arrow_upward_rounded;
    } else {
      severity = AppSeverity.danger;
      badgeText = l.ccAssessBadgeMajor(pct.toStringAsFixed(1));
      badgeIcon = Icons.warning_amber_rounded;
    }
    final badgeColor = AppTheme.severityForegroundOf(context, severity);

    return Container(
      padding: const EdgeInsetsDirectional.all(16),
      decoration: BoxDecoration(
        color: AppTheme.severityBackgroundOf(context, severity),
        borderRadius: BorderRadius.circular(AppTheme.radiusLg),
        border: Border.all(color: badgeColor.withValues(alpha: 0.4)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(badgeIcon, color: badgeColor, size: 22),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  l.ccAssessVarianceTitle,
                  style: TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.bold,
                    color: AppTheme.textPrimaryOf(context),
                  ),
                  overflow: TextOverflow.ellipsis,
                ),
              ),
              const SizedBox(width: 8),
              CcStatusChip(label: badgeText, severity: severity),
            ],
          ),
          const SizedBox(height: 14),
          CcFieldRow(
            gap: 12,
            children: [
              _buildMetricTile(
                context,
                l.ccAssessEstimatedTile,
                est > 0 ? '${CcFormat.money(est)} $currency' : l.ccAssessNotSet,
                Icons.receipt_outlined,
                AppTheme.textSecondaryOf(context),
              ),
              _buildMetricTile(
                context,
                l.ccAssessActualTile,
                '${CcFormat.money(act)} $currency',
                Icons.account_balance_outlined,
                AppTheme.cobalt,
              ),
              _buildMetricTile(
                context,
                l.ccAssessVarianceTile,
                est > 0 ? '${CcFormat.signedMoney(diff)} $currency' : '---',
                Icons.compare_arrows_rounded,
                badgeColor,
              ),
            ],
          ),
          if (est > 0 && pct.abs() > 5 && varianceReasonController != null) ...[
            const SizedBox(height: 14),
            TextFormField(
              controller: varianceReasonController,
              decoration: InputDecoration(
                labelText: l.ccAssessVarianceReason,
                hintText: l.ccAssessVarianceReasonHint,
                prefixIcon: const Icon(Icons.help_outline_rounded),
                border: const OutlineInputBorder(),
                filled: true,
                fillColor: AppTheme.surfaceOf(context),
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildMetricTile(BuildContext context, String label, String value, IconData icon, Color color) {
    return Container(
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: AppTheme.surfaceOf(context),
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(color: AppTheme.borderOf(context)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, size: 16, color: color),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  label,
                  style: TextStyle(fontSize: 11, color: AppTheme.textSecondaryOf(context)),
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          LtrText(
            value,
            style: TextStyle(fontSize: 14, fontWeight: FontWeight.bold, color: color),
          ),
        ],
      ),
    );
  }
}

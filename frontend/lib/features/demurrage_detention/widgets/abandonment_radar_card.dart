import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/customs_abandonment_model.dart';
import 'abandonment_letter_draft_dialog.dart';

/// Card item representation for Customs Abandonment Radar
class AbandonmentRadarCard extends StatelessWidget {
  final CustomsAbandonmentRadarModel item;
  final VoidCallback onRequestExtension;
  final VoidCallback onRecordTransfer;

  const AbandonmentRadarCard({
    super.key,
    required this.item,
    required this.onRequestExtension,
    required this.onRecordTransfer,
  });

  Color _riskColor(String risk) {
    switch (risk) {
      case 'CRITICAL_7_DAYS':
        return AppTheme.crimson;
      case 'WARNING_15_DAYS':
        return AppTheme.orange;
      case 'UNDER_ABANDONMENT_INVENTORY':
        return AppTheme.sorourNavy;
      case 'NORMAL':
      default:
        return AppTheme.emerald;
    }
  }

  String _riskLabel(BuildContext context, String risk) {
    switch (risk) {
      case 'CRITICAL_7_DAYS':
        return 'حرج (≤ 7 أيام)';
      case 'WARNING_15_DAYS':
        return 'إنذار (≤ 15 يوماً)';
      case 'UNDER_ABANDONMENT_INVENTORY':
        return context.l10n.estimatedPeriodExpired;
      case 'NORMAL':
      default:
        return context.l10n.customsFollowUp;
    }
  }

  AppSeverity _riskSeverity(String risk) {
    switch (risk) {
      case 'CRITICAL_7_DAYS':
      case 'UNDER_ABANDONMENT_INVENTORY':
        return AppSeverity.danger;
      case 'WARNING_15_DAYS':
        return AppSeverity.warning;
      case 'NORMAL':
      default:
        return AppSeverity.success;
    }
  }

  @override
  Widget build(BuildContext context) {
    final rColor = _riskColor(item.riskLevel);

    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppTheme.surface,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: rColor.withValues(alpha: 0.4), width: 1.5),
        boxShadow: [
          BoxShadow(
            color: AppTheme.charcoal.withValues(alpha: 0.03),
            blurRadius: 4,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          // Risk Indicator Column
          Container(
            width: 80,
            padding: const EdgeInsets.symmetric(vertical: 8),
            decoration: BoxDecoration(
              color: rColor.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(6),
            ),
            child: Column(
              children: [
                Text(
                  '${item.daysRemaining}',
                  style: TextStyle(fontSize: 22, fontWeight: FontWeight.bold, color: rColor),
                ),
                Text(
                  item.daysRemaining <= 0
                      ? context.l10n.estimatedPeriodExpired
                      : context.l10n.customsDaysLeft,
                  textAlign: TextAlign.center,
                  style: TextStyle(fontSize: 10, color: rColor, fontWeight: FontWeight.bold),
                ),
              ],
            ),
          ),
          const SizedBox(width: 14),

          // Main File Details
          Expanded(
            flex: 3,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Wrap(
                  spacing: 8,
                  runSpacing: 4,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Text(
                      item.importFileCode,
                      style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: AppTheme.cobalt),
                    ),
                    AppStatusBadge(
                      label: item.transferred
                          ? context.l10n.warehouseTransferred
                          : item.needsReview
                              ? context.l10n.abandonmentReview
                              : _riskLabel(context, item.riskLevel),
                      severity: _riskSeverity(item.riskLevel),
                    ),
                    if (item.abandonmentStatus == 'EXTENSION_PENDING' ||
                        (item.needsReview && item.extensionRequested && item.extensionGrantedUntil == null))
                      AppStatusBadge(
                        label: context.l10n.pendingExtensionReview,
                        severity: AppSeverity.warning,
                      ),
                  ],
                ),
                const SizedBox(height: 4),
                Text(
                  context.l10n.abandonmentEstimate(
                    item.portName ?? item.portType, item.arrivalDate,
                    item.daysInPort, item.maxLegalDays,
                  ),
                  style: const TextStyle(fontSize: 12, color: AppTheme.textSecondary),
                ),
                if (item.cargoDescription != null)
                  Text(
                    'البضاعة: ${item.cargoDescription}',
                    style: const TextStyle(fontSize: 11.5, color: AppTheme.textMuted),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
              ],
            ),
          ),

          // Action Buttons
          Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (item.canRecordTransfer) ...[
                if (item.importFileId != null)
                  AppButton(
                    label: context.l10n.warehouseTransfer,
                    icon: Icons.inventory_2_outlined,
                    variant: AppButtonVariant.secondary,
                    size: AppButtonSize.small,
                    onPressed: onRecordTransfer,
                  )
                else if (item.needsReview)
                  SizedBox(width: 170, child: Text(context.l10n.warehouseTransferUnavailable)),
                const SizedBox(height: 8),
                AppButton(
                  label: context.l10n.recordInternalExtension,
                  icon: Icons.more_time_rounded,
                  variant: AppButtonVariant.secondary,
                  size: AppButtonSize.small,
                  onPressed: onRequestExtension,
                ),
                const SizedBox(height: 8),
              ],
              const AbandonmentLetterHold(),
            ],
          ),
        ],
      ),
    );
  }
}

import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/customs_abandonment_model.dart';

/// Card item representation for Customs Abandonment Radar
class AbandonmentRadarCard extends StatelessWidget {
  final CustomsAbandonmentRadarModel item;
  final VoidCallback onRequestExtension;
  final VoidCallback onShowLetterDraft;

  const AbandonmentRadarCard({
    super.key,
    required this.item,
    required this.onRequestExtension,
    required this.onShowLetterDraft,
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

  String _riskLabel(String risk) {
    switch (risk) {
      case 'CRITICAL_7_DAYS':
        return 'حرج (≤ 7 أيام)';
      case 'WARNING_15_DAYS':
        return 'إنذار (≤ 15 يوماً)';
      case 'UNDER_ABANDONMENT_INVENTORY':
        return 'تحت حصر المهمل ⛔';
      case 'NORMAL':
      default:
        return 'طبيعي (> 20 يوماً)';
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
                  'يوم متبقي',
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
                Row(
                  children: [
                    Text(
                      item.importFileCode,
                      style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: AppTheme.cobalt),
                    ),
                    const SizedBox(width: 8),
                    AppStatusBadge(
                      label: _riskLabel(item.riskLevel),
                      severity: _riskSeverity(item.riskLevel),
                    ),
                    if (item.extensionRequested) ...[
                      const SizedBox(width: 6),
                      const AppStatusBadge(
                        label: 'طلب تمديد قيد الانتظار',
                        severity: AppSeverity.warning,
                      ),
                    ],
                  ],
                ),
                const SizedBox(height: 4),
                Text(
                  'الميناء: ${item.portName ?? item.portType} | تاريخ الوصول: ${item.arrivalDate} | بالدائرة الجمركية: ${item.daysInPort} يوم (حد أقصى ${item.maxLegalDays} يوم)',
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
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              AppButton(
                label: 'طلب مد مهلة',
                icon: Icons.more_time_rounded,
                variant: AppButtonVariant.secondary,
                size: AppButtonSize.small,
                onPressed: onRequestExtension,
              ),
              const SizedBox(width: 8),
              AppButton(
                label: 'مسودة الخطاب',
                icon: Icons.article_outlined,
                variant: AppButtonVariant.secondary,
                size: AppButtonSize.small,
                onPressed: onShowLetterDraft,
              ),
            ],
          ),
        ],
      ),
    );
  }
}

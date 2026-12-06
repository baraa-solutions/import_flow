import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../container_tracking_provider.dart';

/// Card/Dialog detailing individual container demurrage and free time calculation.
class DemurragePerContainerCard extends ConsumerWidget {
  final ContainerUnitData container;
  final VoidCallback onRecalculate;
  final VoidCallback onClose;

  const DemurragePerContainerCard({
    super.key,
    required this.container,
    required this.onRecalculate,
    required this.onClose,
  });

  String _formatDate(DateTime? dt, String fallback) {
    if (dt == null) return fallback;
    return '${dt.year}-${dt.month.toString().padLeft(2, '0')}-${dt.day.toString().padLeft(2, '0')}';
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final demurrage = container.demurrageCharges.isNotEmpty
        ? container.demurrageCharges.first
        : null;

    final freeDays = demurrage?.freeTimeDays ?? 14;
    final freeEndDate = demurrage?.freeTimeEndDate;
    final dailyRate = demurrage?.dailyDemurrageRate ?? 0.0;
    final overdueDays = demurrage?.daysOverdue ?? 0;
    final totalAmount = demurrage?.totalDemurrageAmount ?? 0.0;
    final currency = demurrage?.currency ?? 'USD';
    final pad = density.byDensity(24.0, 16.0, 12.0);
    final gap = density.byDensity(8.0, 6.0, 4.0);
    final labelSize = DisplayDensityMode.clampFontSize(density.inputFontSize);

    return SelectionArea(
      child: Dialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        child: ConstrainedBox(
          constraints: BoxConstraints(
            maxWidth: 540,
            maxHeight: MediaQuery.sizeOf(context).height * 0.85,
          ),
          child: SingleChildScrollView(
            padding: EdgeInsets.all(pad),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Expanded(
                      child: Row(
                        children: [
                          Icon(Icons.alarm, color: AppTheme.orange, size: density.headerIconSize),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              l10n.containerTrackingDemurrageCardTitle(container.containerNumber),
                              style: TextStyle(
                                fontWeight: FontWeight.bold,
                                fontSize: DisplayDensityMode.clampFontSize(density.headerTitleFontSize - 2),
                                color: AppTheme.charcoal,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                    IconButton(
                      icon: const Icon(Icons.close),
                      onPressed: onClose,
                    ),
                  ],
                ),
                const Divider(),
                SizedBox(height: density.byDensity(12.0, 8.0, 6.0)),

                // Metrics summary
                Container(
                  padding: density.contentPadding,
                  decoration: BoxDecoration(
                    color: totalAmount > 0 ? AppTheme.crimson.withValues(alpha: 0.08) : AppTheme.emerald.withValues(alpha: 0.08),
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(
                      color: totalAmount > 0 ? AppTheme.crimson.withValues(alpha: 0.3) : AppTheme.emerald.withValues(alpha: 0.3),
                    ),
                  ),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceAround,
                    children: [
                      Flexible(
                        child: Column(
                          children: [
                            Text(
                              l10n.containerTrackingOverdueDaysLabel,
                              style: TextStyle(color: AppTheme.textSecondary, fontSize: labelSize),
                            ),
                            const SizedBox(height: 4),
                            Text(
                              '$overdueDays ${l10n.logisticsExceptionsDaysSuffix}',
                              style: TextStyle(
                                fontSize: DisplayDensityMode.clampFontSize(density.headerTitleFontSize),
                                fontWeight: FontWeight.bold,
                                color: overdueDays > 0 ? AppTheme.crimson : AppTheme.emerald,
                              ),
                            ),
                          ],
                        ),
                      ),
                      Container(height: 36, width: 1, color: AppTheme.border),
                      Flexible(
                        child: Column(
                          children: [
                            Text(
                              l10n.containerTrackingTotalDemurrageLabel,
                              style: TextStyle(color: AppTheme.textSecondary, fontSize: labelSize),
                            ),
                            const SizedBox(height: 4),
                            Text(
                              '${totalAmount.toStringAsFixed(2)} $currency',
                              style: TextStyle(
                                fontSize: DisplayDensityMode.clampFontSize(density.headerTitleFontSize),
                                fontWeight: FontWeight.bold,
                                color: totalAmount > 0 ? AppTheme.crimson : AppTheme.emerald,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
                SizedBox(height: density.byDensity(16.0, 12.0, 8.0)),

                // Parameters breakdown
                _buildInfoRow(l10n.containerTrackingFreeTimeGranted, l10n.containerTrackingDaysCount(freeDays), labelSize),
                SizedBox(height: gap),
                _buildInfoRow(l10n.containerTrackingFreeTimeEndDate, _formatDate(freeEndDate, l10n.containerTrackingMilestoneNotSet), labelSize),
                SizedBox(height: gap),
                _buildInfoRow(l10n.containerTrackingDailyRate, '${dailyRate.toStringAsFixed(2)} $currency / ${l10n.containerTrackingPerDay}', labelSize),
                SizedBox(height: gap),
                _buildInfoRow(l10n.containerTrackingActualEmptyReturn, _formatDate(container.emptyReturnedDate, l10n.containerTrackingMilestoneNotSet), labelSize),
                SizedBox(height: gap),
                _buildInfoRow(l10n.containerTrackingNotesExemptions, demurrage?.notes ?? l10n.containerTrackingNoExemptions, labelSize),

                SizedBox(height: density.byDensity(24.0, 16.0, 12.0)),
                Align(
                  alignment: AlignmentDirectional.centerEnd,
                  child: Wrap(
                    alignment: WrapAlignment.end,
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      AppButton(
                        label: l10n.close,
                        variant: AppButtonVariant.secondary,
                        onPressed: onClose,
                      ),
                      AppButton(
                        label: l10n.containerTrackingRecalculateDemurrageBtn,
                        icon: Icons.refresh,
                        variant: AppButtonVariant.primary,
                        onPressed: onRecalculate,
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildInfoRow(String label, String value, double fontSize) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Flexible(
          child: Text(label, style: TextStyle(color: AppTheme.textSecondary, fontSize: fontSize)),
        ),
        const SizedBox(width: 12),
        Flexible(
          child: Text(
            value,
            textAlign: TextAlign.end,
            style: TextStyle(fontWeight: FontWeight.bold, color: AppTheme.charcoal, fontSize: fontSize),
          ),
        ),
      ],
    );
  }
}

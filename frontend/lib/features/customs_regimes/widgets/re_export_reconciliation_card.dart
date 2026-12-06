import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/buttons/app_button.dart';
import '../customs_regimes_provider.dart';

class ReExportReconciliationCard extends ConsumerWidget {
  final CustomsRegimeItem item;
  final VoidCallback onSettlePressed;

  const ReExportReconciliationCard({
    super.key,
    required this.item,
    required this.onSettlePressed,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final days = item.daysUntilReExport;
    Color statusColor;
    String statusTitle;

    if (item.isSettled) {
      statusColor = AppTheme.emerald;
      statusTitle = l10n.customsRegimesStatusSettledSuccess;
    } else if (days == null) {
      statusColor = AppTheme.textMuted;
      statusTitle = l10n.customsRegimesStatusNoDeadline;
    } else if (days < 0) {
      statusColor = AppTheme.crimson;
      statusTitle = '${l10n.customsRegimesStatusOverdue} (${l10n.customsRegimesDaysOverdue(days.abs())})';
    } else if (days <= 30) {
      statusColor = AppTheme.orange;
      statusTitle = '${l10n.customsRegimesStatusApproachingDeadline} (${l10n.customsRegimesDaysRemaining(days)})';
    } else {
      statusColor = AppTheme.emerald;
      statusTitle = '${l10n.customsRegimesStatusDeadlineActive} (${l10n.customsRegimesDaysRemaining(days)})';
    }

    final tiles = [
      _buildInfoTile(
        density,
        l10n.customsRegimesMaxLegalDeadline,
        item.reExportDeadline != null
            ? item.reExportDeadline!.toIso8601String().substring(0, 10)
            : l10n.customsRegimesUnspecified,
      ),
      _buildInfoTile(
        density,
        l10n.customsRegimesActualReExportDate,
        item.actualReExportDate != null
            ? item.actualReExportDate!.toIso8601String().substring(0, 10)
            : l10n.customsRegimesInProgress,
      ),
      _buildInfoTile(
        density,
        l10n.customsRegimesExportCertNumber,
        item.reExportExportDeclarationNo ?? l10n.customsRegimesNotAvailable,
      ),
      _buildInfoTile(
        density,
        l10n.customsRegimesRefundedDrawbackAmount,
        '${item.drawbackRefundAmount.toStringAsFixed(2)} ${item.guaranteeCurrency}',
      ),
    ];

    return Card(
      elevation: 0,
      margin: EdgeInsets.all(density.contentPadding.left),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(10),
        side: BorderSide(color: statusColor, width: 1.5),
      ),
      child: Padding(
        padding: density.cardPadding,
        child: LayoutBuilder(
          builder: (context, constraints) {
            final narrow = constraints.maxWidth < 560;
            return Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Icon(
                      item.isSettled ? Icons.verified_outlined : Icons.alarm_outlined,
                      color: statusColor,
                      size: density.headerIconSize,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        statusTitle,
                        style: TextStyle(
                          color: statusColor,
                          fontWeight: FontWeight.bold,
                          fontSize: DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize + 1),
                        ),
                      ),
                    ),
                    if (!item.isSettled) ...[
                      const SizedBox(width: 8),
                      AppButton(
                        label: l10n.customsRegimesActionSettle,
                        icon: Icons.check,
                        size: density.isUltraCompact ? AppButtonSize.small : AppButtonSize.medium,
                        variant: AppButtonVariant.success,
                        onPressed: onSettlePressed,
                      ),
                    ],
                  ],
                ),
                Divider(height: density.byDensity(24.0, 16.0, 12.0)),
                if (narrow)
                  Wrap(
                    spacing: 16,
                    runSpacing: 10,
                    children: tiles,
                  )
                else
                  Row(
                    children: tiles.map((tile) => Expanded(child: tile)).toList(),
                  ),
              ],
            );
          },
        ),
      ),
    );
  }

  Widget _buildInfoTile(DisplayDensityMode density, String title, String value) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(
          title,
          style: TextStyle(
            fontSize: DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize),
            color: AppTheme.textMuted,
          ),
        ),
        const SizedBox(height: 4),
        Text(
          value,
          style: TextStyle(
            fontSize: DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize),
            fontWeight: FontWeight.bold,
            color: AppTheme.charcoal,
          ),
        ),
      ],
    );
  }
}

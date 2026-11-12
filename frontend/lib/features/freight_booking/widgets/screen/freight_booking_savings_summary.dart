import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../../customs_clearance/widgets/customs_ui.dart';

/// Cost comparison: quoted price vs executed price vs difference, with an
/// optional per-charge savings breakdown. Used by the form (compact) and the
/// read-only view dialog.
class FbkSavingsSummary extends StatelessWidget {
  const FbkSavingsSummary({
    super.key,
    required this.original,
    required this.executed,
    required this.hasSavings,
    required this.hasIncrease,
    this.providerName,
    this.breakdownLines = const [],
    this.notes,
  });

  final double original;
  final double executed;
  final bool hasSavings;
  final bool hasIncrease;
  final String? providerName;
  final List<String> breakdownLines;
  final String? notes;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final diff = (original - executed).abs();
    final pct = original > 0 ? (diff / original * 100) : 0.0;
    final severity = hasSavings
        ? AppSeverity.success
        : (hasIncrease ? AppSeverity.danger : AppSeverity.info);
    final fg = AppTheme.severityForegroundOf(context, severity);
    final bg = AppTheme.severityBackgroundOf(context, severity);
    final title = hasSavings
        ? l.freightBookingCostSavingsTitle
        : (hasIncrease ? l.freightBookingCostIncreaseTitle : l.freightBookingNoPriceVariance);
    final badge = hasSavings
        ? l.freightBookingCostSavingsBadgeAmount(diff.toStringAsFixed(2), pct.toStringAsFixed(1))
        : (hasIncrease
            ? l.freightBookingCostIncreaseBadgeAmount(diff.toStringAsFixed(2))
            : l.freightBookingCostMatchBadge);

    return Container(
      width: double.infinity,
      padding: const EdgeInsetsDirectional.all(14),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(AppTheme.radiusLg),
        border: Border.all(color: fg.withValues(alpha: 0.5)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: 10,
            runSpacing: 6,
            children: [
              Icon(
                hasSavings
                    ? Icons.savings_outlined
                    : (hasIncrease ? Icons.trending_up : Icons.compare_arrows),
                color: fg,
                size: 22,
              ),
              Text(title, style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: fg)),
              AppStatusBadge(label: badge, severity: severity, size: AppStatusBadgeSize.small),
            ],
          ),
          if (providerName != null && providerName!.isNotEmpty) ...[
            const SizedBox(height: 4),
            Text(
              l.freightBookingBasedOnQuote(providerName!),
              style: TextStyle(fontSize: 11, color: AppTheme.textSecondaryOf(context)),
            ),
          ],
          const SizedBox(height: 10),
          LayoutBuilder(builder: (context, c) {
            final narrow = c.maxWidth < 420;
            final cells = [
              _cell(context, l.freightBookingOriginalQuotedPrice, original,
                  AppTheme.textSecondaryOf(context),
                  strike: true),
              _cell(context, l.freightBookingExecutedPrice, executed, AppTheme.cobalt),
              _cell(
                context,
                hasSavings
                    ? l.freightBookingCostSavingsBadge
                    : (hasIncrease ? l.freightBookingCostIncreaseBadge : l.freightBookingNetDifference),
                diff,
                fg,
                prefix: hasSavings ? '-' : '+',
              ),
            ];
            if (narrow) {
              return Column(
                children: [
                  for (final c in cells)
                    Padding(padding: const EdgeInsetsDirectional.only(bottom: 6), child: c),
                ],
              );
            }
            return Row(
              children: [
                for (var i = 0; i < cells.length; i++) ...[
                  if (i > 0) const SizedBox(width: 8),
                  Expanded(child: cells[i]),
                ],
              ],
            );
          }),
          if (breakdownLines.isNotEmpty) ...[
            const SizedBox(height: 10),
            Container(
              width: double.infinity,
              padding: const EdgeInsetsDirectional.all(8),
              decoration: BoxDecoration(
                color: AppTheme.surfaceOf(context),
                borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                border: Border.all(color: AppTheme.borderOf(context)),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    l.freightBookingBreakdownHeader,
                    style: TextStyle(
                        fontSize: 11, fontWeight: FontWeight.bold, color: AppTheme.textPrimaryOf(context)),
                  ),
                  const SizedBox(height: 4),
                  for (final line in breakdownLines)
                    Padding(
                      padding: const EdgeInsetsDirectional.symmetric(vertical: 2),
                      child: Text(
                        line,
                        style: TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.w600,
                          color: AppTheme.severityForegroundOf(context, AppSeverity.success),
                        ),
                      ),
                    ),
                ],
              ),
            ),
          ] else if (notes != null && notes!.isNotEmpty) ...[
            const SizedBox(height: 10),
            Text(
              notes!,
              style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: fg),
            ),
          ],
        ],
      ),
    );
  }

  Widget _cell(BuildContext context, String label, double value, Color color,
      {bool strike = false, String prefix = ''}) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsetsDirectional.all(10),
      decoration: BoxDecoration(
        color: AppTheme.surfaceOf(context),
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(color: AppTheme.borderOf(context)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: color),
          ),
          const SizedBox(height: 4),
          LtrText(
            '$prefix\$ ${CcFormat.money(value)}',
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(
              fontSize: 15,
              fontWeight: FontWeight.bold,
              color: strike ? AppTheme.textPrimaryOf(context) : color,
              decoration: strike ? TextDecoration.lineThrough : TextDecoration.none,
            ),
          ),
        ],
      ),
    );
  }
}

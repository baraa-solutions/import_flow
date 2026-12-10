import 'package:flutter/material.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../models/customs_consultation_model.dart';

class RecalculationVarianceKpiStrip extends StatelessWidget {
  final CustomsRecalculationResponseModel result;
  final Color statusColor;
  final DisplayDensityMode density;

  const RecalculationVarianceKpiStrip({
    super.key,
    required this.result,
    required this.statusColor,
    required this.density,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return LayoutBuilder(
      builder: (context, constraints) {
        final isWide = constraints.maxWidth >= 900;
        final kpi1 = _buildKpiCard(
          context: context,
          title: l.fobEgpCol,
          preliminaryVal: result.preliminaryFobEgp,
          finalVal: result.finalFobEgp,
          varianceVal: result.fobVarianceEgp,
          color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
        );
        final kpi2 = _buildKpiCard(
          context: context,
          title: l.cifEgpCol,
          preliminaryVal: result.preliminaryCifEgp,
          finalVal: result.finalCifEgp,
          varianceVal: result.cifVarianceEgp,
          color: AppTheme.cobalt,
        );
        final kpi3 = _buildKpiCard(
          context: context,
          title: l.customsDutyCol,
          preliminaryVal: result.preliminaryDutyEgp,
          finalVal: result.finalDutyEgp,
          varianceVal: result.dutyVarianceEgp,
          color: AppTheme.cobalt,
        );
        final kpi4 = _buildKpiCard(
          context: context,
          title: l.totalTaxesAndDutiesCol,
          preliminaryVal: result.preliminaryTotalTaxesEgp,
          finalVal: result.finalTotalTaxesEgp,
          varianceVal: result.totalTaxesVarianceEgp,
          color: statusColor,
          isGrandTotal: true,
        );

        if (isWide) {
          return Row(
            children: [
              Expanded(child: kpi1),
              const SizedBox(width: 12),
              Expanded(child: kpi2),
              const SizedBox(width: 12),
              Expanded(child: kpi3),
              const SizedBox(width: 12),
              Expanded(child: kpi4),
            ],
          );
        }
        return Column(
          children: [
            Row(
              children: [
                Expanded(child: kpi1),
                const SizedBox(width: 12),
                Expanded(child: kpi2),
              ],
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(child: kpi3),
                const SizedBox(width: 12),
                Expanded(child: kpi4),
              ],
            ),
          ],
        );
      },
    );
  }

  Widget _buildKpiCard({
    required BuildContext context,
    required String title,
    required double preliminaryVal,
    required double finalVal,
    required double varianceVal,
    required Color color,
    bool isGrandTotal = false,
  }) {
    final l = context.l10n;
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final diffSign = varianceVal > 0 ? '+' : '';
    final diffColor = varianceVal > 0
        ? AppTheme.crimson
        : (varianceVal < 0 ? AppTheme.emerald : AppTheme.textStrong);
    final labelSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);

    return Container(
      padding: density.cardPadding,
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkElevatedSurface : color.withValues(alpha: 0.05),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(
          color: isGrandTotal
              ? color
              : (isDark ? AppTheme.darkBorder : color.withValues(alpha: 0.2)),
          width: isGrandTotal ? 1.5 : 1.0,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            title,
            style: TextStyle(
              fontSize: DisplayDensityMode.clampFontSize(density.metricTitleFontSize - 1),
              fontWeight: FontWeight.bold,
              color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
            ),
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      l.preliminaryPoLabel,
                      style: TextStyle(
                        fontSize: labelSize,
                        color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
                      ),
                    ),
                    FittedBox(
                      fit: BoxFit.scaleDown,
                      alignment: AlignmentDirectional.centerStart,
                      child: Text(
                        '${preliminaryVal.toStringAsFixed(2)} EGP',
                        style: TextStyle(
                          fontSize: labelSize,
                          color: isDark ? AppTheme.darkTextSecondary : AppTheme.textStrong,
                          decoration: varianceVal != 0 ? TextDecoration.lineThrough : null,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              const Padding(
                padding: EdgeInsets.symmetric(horizontal: 4),
                child: Icon(Icons.arrow_forward, size: 14, color: AppTheme.textMuted),
              ),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    Text(
                      l.recalculatedLabel,
                      style: TextStyle(
                        fontSize: labelSize,
                        color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
                      ),
                    ),
                    FittedBox(
                      fit: BoxFit.scaleDown,
                      alignment: AlignmentDirectional.centerEnd,
                      child: Text(
                        '${finalVal.toStringAsFixed(2)} EGP',
                        style: TextStyle(
                          fontSize: DisplayDensityMode.clampFontSize(density.metricValueFontSize),
                          fontWeight: FontWeight.bold,
                          color: color,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
            decoration: BoxDecoration(
              color: diffColor.withValues(alpha: 0.1),
              borderRadius: BorderRadius.circular(4),
            ),
            child: Wrap(
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Text(
                  '${l.varianceLabel} ',
                  style: TextStyle(
                    fontSize: labelSize,
                    color: isDark ? AppTheme.darkTextSecondary : AppTheme.textStrong,
                  ),
                ),
                Text(
                  '$diffSign${varianceVal.toStringAsFixed(2)} EGP',
                  style: TextStyle(
                    fontSize: labelSize,
                    fontWeight: FontWeight.bold,
                    color: diffColor,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

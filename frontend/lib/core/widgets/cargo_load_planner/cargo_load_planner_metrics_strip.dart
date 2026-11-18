import 'package:flutter/material.dart';

import '../../localization/app_localizations.dart';
import '../../theme/app_theme.dart';

/// Metrics summary strip displaying live load plan KPIs including Net and Gross weights.
class CargoLoadPlannerMetricsStrip extends StatelessWidget {
  final int totalPkgs;
  final double totalPlanNetWeight;
  final double totalPlanGrossWeight;
  final double totalPlanVolume;
  final int stackableCount;
  final int nonStackableCount;

  const CargoLoadPlannerMetricsStrip({
    super.key,
    required this.totalPkgs,
    required this.totalPlanNetWeight,
    required this.totalPlanGrossWeight,
    required this.totalPlanVolume,
    required this.stackableCount,
    required this.nonStackableCount,
  });

  static Widget _buildMetricPill(String label, String value, Color color) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(4),
        border: Border.all(color: color.withValues(alpha: 0.3)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(label, style: TextStyle(fontSize: 10, color: color, fontWeight: FontWeight.w600)),
          const SizedBox(width: 4),
          Text(value, style: TextStyle(fontSize: 10, color: color, fontWeight: FontWeight.bold)),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkElevatedSurface : AppTheme.charcoal.withValues(alpha: 0.04),
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: isDark ? AppTheme.darkBorder : AppTheme.cloudWhite),
      ),
      child: Wrap(
        spacing: 8,
        runSpacing: 6,
        alignment: WrapAlignment.spaceBetween,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 6,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              _buildMetricPill(l.qtyCol, '$totalPkgs', AppTheme.cobalt),
              if (totalPlanNetWeight > 0)
                _buildMetricPill(l.netWeightMetric, '${totalPlanNetWeight.toStringAsFixed(0)} kg', AppTheme.wcagEmerald),
              _buildMetricPill(l.grossWeightMetric, '${totalPlanGrossWeight.toStringAsFixed(0)} kg', isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal),
              _buildMetricPill(l.totalCbmVolumeMetric, '${totalPlanVolume.toStringAsFixed(3)} m³', AppTheme.wcagOrange),
            ],
          ),
          Wrap(
            spacing: 8,
            runSpacing: 6,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              _buildMetricPill(l.stackableOption, '$stackableCount', AppTheme.wcagEmerald),
              _buildMetricPill(l.nonStackableOption, '$nonStackableCount', AppTheme.crimson),
            ],
          ),
        ],
      ),
    );
  }
}

import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import 'dashboard_card_drilldown_dialog.dart';

/// Standalone Compact KPI Card for Operational Dashboard metrics.
///
/// Follows Strict Design Standard:
/// - Fixed compact height: 78px (range 72–84px)
/// - Top row: Label & Category Icon
/// - Middle row: Bold accent value & Drill-down indicator
/// - Bottom row: Subtitle / context description
/// - Spacing: 8–10px padding (`EdgeInsetsDirectional.fromSTEB(10, 8, 10, 8)`)
/// - Zero hardcoded raw color tokens
class OperationalKpiCard extends StatelessWidget {
  final DisplayDensityMode density;
  final String title;
  final String mainValue;
  final String subtitle;
  final IconData icon;
  final Color color;
  final List<DrillDownItem> records;
  final VoidCallback onTap;
  final String clickHint;
  final double cardWidth;

  const OperationalKpiCard({
    super.key,
    required this.density,
    required this.title,
    required this.mainValue,
    required this.subtitle,
    required this.icon,
    required this.color,
    this.records = const [],
    required this.onTap,
    required this.clickHint,
    this.cardWidth = 200,
  });

  @override
  Widget build(BuildContext context) {
    final isDark = AppTheme.isDark(context);

    return SizedBox(
      width: cardWidth,
      height: 78,
      child: Tooltip(
        message: clickHint,
        child: Material(
          color: Colors.transparent,
          child: InkWell(
            onTap: onTap,
            hoverColor: color.withValues(alpha: 0.05),
            borderRadius: BorderRadius.circular(AppTheme.radiusMd),
            child: Container(
              padding: const EdgeInsetsDirectional.fromSTEB(10, 8, 10, 8),
              decoration: BoxDecoration(
                color: isDark ? AppTheme.darkSurface : AppTheme.surface,
                borderRadius: BorderRadius.circular(AppTheme.radiusMd),
                border: Border.all(
                  color: isDark ? AppTheme.darkBorder : AppTheme.border,
                  width: 1.0,
                ),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  // Top Row: Label & Category Icon
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Expanded(
                        child: Text(
                          title,
                          style: TextStyle(
                            fontSize: 11,
                            fontWeight: FontWeight.w600,
                            color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
                          ),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      const SizedBox(width: 6),
                      Icon(icon, size: 13, color: color),
                    ],
                  ),
                  // Middle Row: Bold Accent Value & Drill-down indicator
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Expanded(
                        child: CopyableText(
                          mainValue,
                          style: TextStyle(
                            fontSize: 15,
                            fontWeight: FontWeight.bold,
                            color: color,
                          ),
                          showIcon: false,
                        ),
                      ),
                      const SizedBox(width: 4),
                      Icon(
                        Icons.open_in_new_rounded,
                        size: 11,
                        color: isDark ? AppTheme.darkTextMuted : AppTheme.textMuted,
                      ),
                    ],
                  ),
                  // Bottom Row: Subtitle / context description
                  Text(
                    subtitle,
                    style: TextStyle(
                      fontSize: 10,
                      color: isDark ? AppTheme.darkTextMuted : AppTheme.textMuted,
                    ),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

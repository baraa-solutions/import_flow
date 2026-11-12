import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';

/// Mini Quick-Facts Capsule Bar for Shipment Milestone Tracker
class MilestoneQuickFactsBar extends StatelessWidget {
  final String displayCbm;
  final String displayWeight;
  final String displayLine;
  final bool isArabic;
  final bool isDark;

  const MilestoneQuickFactsBar({
    super.key,
    required this.displayCbm,
    required this.displayWeight,
    required this.displayLine,
    required this.isArabic,
    required this.isDark,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(bottom: 14),
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkElevatedSurface : AppTheme.surfaceAlt,
        borderRadius: BorderRadius.circular(30),
        border: Border.all(color: isDark ? AppTheme.darkBorder : AppTheme.border),
      ),
      child: Wrap(
        alignment: WrapAlignment.center,
        crossAxisAlignment: WrapCrossAlignment.center,
        spacing: 16,
        runSpacing: 6,
        children: [
          // Volume Fact
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.view_in_ar_rounded, size: 15, color: AppTheme.orange),
              const SizedBox(width: 5),
              Text(
                isArabic ? 'الحجم الإجمالي: ' : 'Total Volume: ',
                style: TextStyle(
                  fontSize: 11,
                  color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
                ),
              ),
              Text(
                displayCbm,
                style: TextStyle(
                  fontSize: 11.5,
                  fontWeight: FontWeight.bold,
                  color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                ),
              ),
            ],
          ),
          Container(width: 1, height: 14, color: isDark ? AppTheme.darkBorder : AppTheme.border),
          // Weight Fact
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.fitness_center_rounded, size: 15, color: AppTheme.emerald),
              const SizedBox(width: 5),
              Text(
                isArabic ? 'الوزن القائم: ' : 'Gross Weight: ',
                style: TextStyle(
                  fontSize: 11,
                  color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
                ),
              ),
              Text(
                displayWeight,
                style: TextStyle(
                  fontSize: 11.5,
                  fontWeight: FontWeight.bold,
                  color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                ),
              ),
            ],
          ),
          Container(width: 1, height: 14, color: isDark ? AppTheme.darkBorder : AppTheme.border),
          // Shipping Line Fact
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.directions_boat_rounded, size: 15, color: AppTheme.cobalt),
              const SizedBox(width: 5),
              Text(
                isArabic ? 'الخط الناقل: ' : 'Carrier: ',
                style: TextStyle(
                  fontSize: 11,
                  color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
                ),
              ),
              Text(
                displayLine,
                style: TextStyle(
                  fontSize: 11.5,
                  fontWeight: FontWeight.bold,
                  color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

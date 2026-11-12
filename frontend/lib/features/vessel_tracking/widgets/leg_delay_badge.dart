import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';

/// ⏱️ شارة انحراف وتأخير الرحلة لكل مرحلة
///
/// Delay Variance Badges:
/// 🟢 `On Schedule` (0 days)
/// 🟡 `Minor Delay (+1 to +2 Days)`
/// 🔴 `Critical Rollover (+X Days Delay)` with reason tooltip/tag
class LegDelayBadge extends StatelessWidget {
  final int delayDays;
  final String? delayReason;
  final bool isCompact;

  const LegDelayBadge({
    super.key,
    required this.delayDays,
    this.delayReason,
    this.isCompact = false,
  });

  @override
  Widget build(BuildContext context) {
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    final isDark = AppTheme.isDark(context);

    if (delayDays <= 0) {
      return _buildBadge(
        label: isCompact
            ? (isArabic ? 'منتظمة' : 'On Schedule')
            : (isArabic ? 'منتظمة (On Schedule)' : 'On Schedule'),
        icon: Icons.check_circle_outline,
        color: AppTheme.wcagEmerald,
        bgColor: isDark ? AppTheme.emeraldLight : AppTheme.successBackground,
        borderColor: isDark ? AppTheme.emeraldBorder : AppTheme.emerald.withValues(alpha: 0.35),
      );
    }

    if (delayDays <= 2) {
      final text = isArabic
          ? 'تأخير طفيف (+$delayDays يوم)'
          : 'Minor Delay (+$delayDays Days)';
      return _buildBadge(
        label: text,
        icon: Icons.warning_amber_rounded,
        color: AppTheme.orange,
        bgColor: isDark ? AppTheme.orangeLight : AppTheme.warningBackground,
        borderColor: isDark ? AppTheme.orange.withValues(alpha: 0.5) : AppTheme.orange.withValues(alpha: 0.35),
      );
    }

    // Critical Rollover (> 2 days)
    final text = isArabic
        ? 'ترحيل حرج (+$delayDays يوم)'
        : 'Critical Rollover (+$delayDays Days Delay)';
    return _buildCriticalBadge(text, isArabic, isDark);
  }

  Widget _buildBadge({
    required String label,
    required IconData icon,
    required Color color,
    required Color bgColor,
    required Color borderColor,
  }) {
    return Container(
      padding: EdgeInsetsDirectional.symmetric(
        horizontal: isCompact ? 7 : 9,
        vertical: isCompact ? 3 : 5,
      ),
      decoration: BoxDecoration(
        color: bgColor,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: borderColor),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 13, color: color),
          const SizedBox(width: 4),
          Text(
            label,
            style: TextStyle(
              fontSize: isCompact ? 11 : 12,
              fontWeight: FontWeight.bold,
              color: color,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildCriticalBadge(String text, bool isArabic, bool isDark) {
    final tooltip = delayReason != null && delayReason!.isNotEmpty
        ? (isArabic ? 'السبب: $delayReason' : 'Reason: $delayReason')
        : (isArabic ? 'تأخير استدعى ترحيل موعد الوصول' : 'Delay triggered schedule rollover');

    return Tooltip(
      message: tooltip,
      child: Container(
        padding: EdgeInsetsDirectional.symmetric(
          horizontal: isCompact ? 7 : 9,
          vertical: isCompact ? 3 : 5,
        ),
        decoration: BoxDecoration(
          color: AppTheme.crimsonLight,
          borderRadius: BorderRadius.circular(AppTheme.radiusSm),
          border: Border.all(
            color: isDark ? AppTheme.crimsonBorder : AppTheme.crimson.withValues(alpha: 0.35),
          ),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.report_problem_outlined, size: 13, color: AppTheme.crimson),
            const SizedBox(width: 4),
            Text(
              text,
              style: TextStyle(
                fontSize: isCompact ? 11 : 12,
                fontWeight: FontWeight.bold,
                color: AppTheme.crimson,
              ),
            ),
            if (delayReason != null && delayReason!.isNotEmpty && !isCompact) ...[
              const SizedBox(width: 5),
              Container(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 5, vertical: 1),
                decoration: BoxDecoration(
                  color: AppTheme.crimson.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(4),
                ),
                child: Text(
                  delayReason!,
                  style: const TextStyle(
                    fontSize: 10.5,
                    fontWeight: FontWeight.w600,
                    color: AppTheme.crimson,
                  ),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

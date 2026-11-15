import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/locale_provider.dart';
import '../../../core/providers/navigation_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../vessel_tracking/models/vessel_tracking_model.dart';
import '../../vessel_tracking/providers/vessel_tracking_provider.dart';

/// ⏱️ شارة / عداد KPI لمتابعة الالتزام كل 72 ساعة (Ocean Tracking SLA Counter Badge)
///
/// يعرض عدد المتابعات المستحقة اليوم أو المتأخرة، وعند النقر يفتح رادار التتبع الملاحي (شاشة 71).
class OperationalSlaKpiBadge extends ConsumerWidget {
  final VoidCallback? onTap;

  const OperationalSlaKpiBadge({
    super.key,
    this.onTap,
  });

  bool _isArabic(BuildContext context, WidgetRef ref) {
    try {
      if (ref.watch(localeProvider).languageCode == 'ar') return true;
    } catch (_) {}
    try {
      return Localizations.localeOf(context).languageCode == 'ar';
    } catch (_) {
      return true;
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final isArabic = _isArabic(context, ref);
    final isDark = AppTheme.isDark(context);

    int overdueCount = 0;
    int dueTodayCount = 0;
    try {
      final radar = ref.watch(vesselTrackingRadarProvider).valueOrNull;
      if (radar != null) {
        for (final s in radar.shipments) {
          if (s.slaStatus == TrackingSlaStatus.overdue) {
            overdueCount++;
          } else if (s.slaStatus == TrackingSlaStatus.dueToday) {
            dueTodayCount++;
          }
        }
      }
    } catch (_) {
      // Graceful fallback when rendered without ambient ProviderScope in tests
    }

    final totalAlerts = overdueCount + dueTodayCount;
    final color = overdueCount > 0
        ? AppTheme.crimson
        : (dueTodayCount > 0 ? AppTheme.orange : AppTheme.emerald);

    final bg = overdueCount > 0
        ? (isDark ? AppTheme.crimsonLight : AppTheme.dangerBackground)
        : (dueTodayCount > 0
            ? (isDark ? AppTheme.orangeLight : AppTheme.warningBackground)
            : (isDark ? AppTheme.emeraldLight : AppTheme.successBackground));

    final border = overdueCount > 0
        ? (isDark ? AppTheme.crimsonBorder : AppTheme.crimson.withValues(alpha: 0.4))
        : (dueTodayCount > 0
            ? (isDark ? AppTheme.orange.withValues(alpha: 0.5) : AppTheme.orange.withValues(alpha: 0.35))
            : (isDark ? AppTheme.emeraldBorder : AppTheme.emerald.withValues(alpha: 0.35)));

    final statusText = overdueCount > 0
        ? (isArabic
            ? '\u200E$overdueCount\u200F متأخرة | \u200E$dueTodayCount\u200F اليوم'
            : '$overdueCount Overdue | $dueTodayCount Today')
        : (dueTodayCount > 0
            ? (isArabic ? '\u200E$dueTodayCount\u200F تستحق اليوم' : '$dueTodayCount Due Today')
            : (isArabic ? 'محدثة بالكامل' : 'All Up to Date'));

    return SelectionArea(
      child: Tooltip(
        message: isArabic
            ? 'انقر لفتح رادار التتبع الملاحي'
            : 'Click to open Ocean Vessel Tracking Radar',
        child: Material(
          color: Colors.transparent,
          child: InkWell(
            borderRadius: BorderRadius.circular(AppTheme.radiusMd),
            onTap: onTap ?? () => selectNavigationIndex(ref, 71),
            child: Container(
              padding: const EdgeInsetsDirectional.fromSTEB(12, 8, 12, 8),
              decoration: BoxDecoration(
                color: bg,
                borderRadius: BorderRadius.circular(AppTheme.radiusMd),
                border: Border.all(color: border, width: totalAlerts > 0 ? 1.4 : 1.0),
              ),
              child: FittedBox(
                fit: BoxFit.scaleDown,
                alignment: AlignmentDirectional.centerStart,
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(
                      overdueCount > 0
                          ? Icons.warning_amber_rounded
                          : (dueTodayCount > 0 ? Icons.alarm : Icons.check_circle_outline),
                      size: 16,
                      color: color,
                    ),
                    const SizedBox(width: 8),
                    Text(
                      isArabic ? 'متابعة الـ 72 ساعة' : '72h Tracking SLA',
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.bold,
                        color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                      ),
                    ),
                    const SizedBox(width: 8),
                    Container(
                      padding: const EdgeInsetsDirectional.fromSTEB(6, 2, 6, 2),
                      decoration: BoxDecoration(
                        color: color.withValues(alpha: isDark ? 0.25 : 0.15),
                        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                      ),
                      child: Text(
                        statusText,
                        style: TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.bold,
                          color: color,
                        ),
                      ),
                    ),
                    const SizedBox(width: 6),
                    Icon(
                      Icons.arrow_forward_ios_rounded,
                      size: 11,
                      color: color,
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

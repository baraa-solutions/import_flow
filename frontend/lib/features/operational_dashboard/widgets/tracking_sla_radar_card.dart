import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/locale_provider.dart';
import '../../../core/providers/navigation_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../vessel_tracking/models/vessel_tracking_model.dart';
import '../../vessel_tracking/providers/vessel_tracking_provider.dart';
import 'tracking_sla_metric_tile.dart';
import 'tracking_sla_urgent_chips.dart';

export 'tracking_sla_metric_tile.dart';
export 'tracking_sla_urgent_chips.dart';

/// 🚢 رادار المتابعة البحرية والـ SLA الملاحي (Executive Desktop Banner)
///
/// يعرض نظرة تنفيذية شاملة لمتابعة السفن في عرض البحر، والالتزام بمراجعة كل 72 ساعة،
/// وتاريخ الوصول المتوقع للموقع الميداني (POD ETA + 13 days).
class TrackingSlaRadarCard extends ConsumerWidget {
  const TrackingSlaRadarCard({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final radarAsync = ref.watch(vesselTrackingRadarProvider);
    final isDark = AppTheme.isDark(context);
    final isArabic = _isArabic(context, ref);

    return radarAsync.when(
      loading: () => _buildLoadingSkeleton(context, isDark),
      error: (_, __) => const SizedBox.shrink(),
      data: (overview) => _buildCard(context, ref, overview, isDark, isArabic),
    );
  }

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

  Widget _buildLoadingSkeleton(BuildContext context, bool isDark) {
    return Container(
      height: 140,
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkSurface : AppTheme.surface,
        borderRadius: BorderRadius.circular(AppTheme.radiusLg),
        border: Border.all(
          color: isDark ? AppTheme.darkBorder : AppTheme.border,
        ),
      ),
      child: const Center(
        child: CircularProgressIndicator(),
      ),
    );
  }

  Widget _buildCard(
    BuildContext context,
    WidgetRef ref,
    LiveRadarOverviewModel radar,
    bool isDark,
    bool isArabic,
  ) {
    final atSeaCount = radar.underwayCount > 0
        ? radar.underwayCount
        : radar.shipments
            .where((s) =>
                s.trackingMilestone.toLowerCase().contains('underway') ||
                s.trackingMilestone.toLowerCase().contains('sea'))
            .length;

    final approachingCount = radar.approachingPortCount > 0
        ? radar.approachingPortCount
        : radar.shipments
            .where((s) =>
                s.trackingMilestone.toLowerCase().contains('approach') ||
                s.trackingMilestone.contains('تقترب'))
            .length;

    final overdueList =
        radar.shipments.where((s) => s.slaStatus == TrackingSlaStatus.overdue).toList();
    final dueTodayList =
        radar.shipments.where((s) => s.slaStatus == TrackingSlaStatus.dueToday).toList();
    final overdueCount = overdueList.length;
    final dueTodayCount = dueTodayList.length;

    DateTime? earliestSiteDelivery;
    for (final s in radar.shipments) {
      final d = s.effectiveSiteDelivery;
      if (d != null && (earliestSiteDelivery == null || d.isBefore(earliestSiteDelivery))) {
        earliestSiteDelivery = d;
      }
    }

    final siteDeliveryText = earliestSiteDelivery != null
        ? '${earliestSiteDelivery.year}-${earliestSiteDelivery.month.toString().padLeft(2, '0')}-${earliestSiteDelivery.day.toString().padLeft(2, '0')}'
        : (isArabic ? 'غير محدد' : 'N/A');

    final urgentShipments = [...overdueList, ...dueTodayList].take(4).toList();

    final borderColor = overdueCount > 0
        ? AppTheme.crimson.withValues(alpha: 0.55)
        : (dueTodayCount > 0
            ? AppTheme.orange.withValues(alpha: 0.5)
            : (isDark ? AppTheme.darkBorder : AppTheme.border));

    return SelectionArea(
      child: Container(
        key: const Key('trackingSlaRadarCard'),
        decoration: BoxDecoration(
          color: isDark ? AppTheme.darkSurface : AppTheme.surface,
          borderRadius: BorderRadius.circular(AppTheme.radiusLg),
          border: Border.all(
            color: borderColor,
            width: overdueCount > 0 ? 1.5 : 1.0,
          ),
          boxShadow: AppTheme.shadowSoft,
        ),
        padding: const EdgeInsetsDirectional.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // 1. Header Row
            LayoutBuilder(
              builder: (context, constraints) {
                final isCompact = constraints.maxWidth < 600;
                final button = AppButton(
                  label: isArabic ? 'فتح رادار التتبع الملاحي' : 'Open Tracking Radar',
                  icon: Icons.open_in_new,
                  variant: AppButtonVariant.primary,
                  size: AppButtonSize.small,
                  onPressed: () => selectNavigationIndex(ref, 71),
                );

                final headerInfo = Row(
                  children: [
                    Container(
                      padding: const EdgeInsetsDirectional.all(8),
                      decoration: BoxDecoration(
                        color: overdueCount > 0
                            ? AppTheme.crimsonLight
                            : (dueTodayCount > 0 ? AppTheme.orangeLight : AppTheme.cobaltLight),
                        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
                      ),
                      child: Icon(
                        Icons.track_changes_outlined,
                        color: overdueCount > 0
                            ? AppTheme.crimson
                            : (dueTodayCount > 0 ? AppTheme.orange : AppTheme.cobalt),
                        size: 22,
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            isArabic
                                ? 'رادار المتابعة البحرية والـ SLA الملاحي'
                                : 'Ocean Vessel Tracking & 72h SLA Radar',
                            style: TextStyle(
                              fontSize: 15,
                              fontWeight: FontWeight.bold,
                              color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                            ),
                            overflow: TextOverflow.ellipsis,
                          ),
                          const SizedBox(height: 2),
                          Text(
                            isArabic
                                ? 'متابعة دورية كل 72 ساعة وتتبع مسارات الشحن المباشرة والترانزيت وتقدير التسليم'
                                : '72h periodic tracking SLA, direct/transit vessel routes, and site delivery formula',
                            style: TextStyle(
                              fontSize: 11,
                              color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
                            ),
                            overflow: TextOverflow.ellipsis,
                          ),
                        ],
                      ),
                    ),
                  ],
                );

                if (isCompact) {
                  return Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      headerInfo,
                      const SizedBox(height: 10),
                      Align(
                        alignment: AlignmentDirectional.centerEnd,
                        child: button,
                      ),
                    ],
                  );
                }

                return Row(
                  children: [
                    Expanded(child: headerInfo),
                    const SizedBox(width: 12),
                    button,
                  ],
                );
              },
            ),
            const SizedBox(height: 14),

            // 2. Metrics Row
            LayoutBuilder(
              builder: (context, constraints) {
                final isWide = constraints.maxWidth >= 780;
                final itemWidth = isWide
                    ? (constraints.maxWidth - (4 * 10)) / 5
                    : (constraints.maxWidth - 10) / 2;

                return Wrap(
                  spacing: 10,
                  runSpacing: 10,
                  children: [
                    TrackingSlaMetricTile(
                      width: itemWidth,
                      label: isArabic ? 'في عرض البحر' : 'Vessels at Sea',
                      value: '$atSeaCount',
                      icon: Icons.sailing_rounded,
                      color: AppTheme.cobalt,
                      isDark: isDark,
                    ),
                    TrackingSlaMetricTile(
                      width: itemWidth,
                      label: isArabic ? 'تقترب من الميناء' : 'Approaching Port',
                      value: '$approachingCount',
                      icon: Icons.near_me_outlined,
                      color: AppTheme.sorourSky,
                      isDark: isDark,
                    ),
                    TrackingSlaMetricTile(
                      width: itemWidth,
                      label: isArabic ? 'تستحق التدقيق اليوم' : '72h Due Today',
                      value: '$dueTodayCount',
                      icon: Icons.hourglass_top_rounded,
                      color: AppTheme.orange,
                      isDark: isDark,
                    ),
                    TrackingSlaMetricTile(
                      width: itemWidth,
                      label: isArabic ? 'متأخرة التدقيق' : '72h Overdue',
                      value: '$overdueCount',
                      icon: Icons.warning_amber_rounded,
                      color: overdueCount > 0 ? AppTheme.crimson : AppTheme.textSecondary,
                      isDark: isDark,
                    ),
                    TrackingSlaMetricTile(
                      width: itemWidth,
                      label: isArabic ? 'أقرب وصول للموقع' : 'Earliest On-Site',
                      value: siteDeliveryText,
                      icon: Icons.factory_outlined,
                      color: AppTheme.emerald,
                      isDark: isDark,
                      isDate: true,
                    ),
                  ],
                );
              },
            ),

            // 3. Urgent Action Chips
            const SizedBox(height: 12),
            TrackingSlaUrgentChips(
              ref: ref,
              urgentShipments: urgentShipments,
              isDark: isDark,
              isArabic: isArabic,
            ),
          ],
        ),
      ),
    );
  }
}

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/providers/navigation_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../import_files/models/import_file_model.dart';
import '../../vessel_tracking/models/vessel_tracking_model.dart';
import '../../vessel_tracking/providers/vessel_tracking_provider.dart';

/// 🚢 شارة المتابعة الملاحية والـ SLA للشحنة في كارت العمليات
///
/// يعرض هذا الـ Widget:
/// 1. نوع المسار: مباشر (🟢) أو ترانزيت (🟣)
/// 2. نبض الالتزام بمتابعة الـ 72 ساعة (🟢 محدثة / 🟡 تستحق اليوم / 🔴 متأخرة)
/// 3. موعد وصول الموقع الميداني المتوقع (POD ETA + 13 days) مع عزل BiDi LTR
class OperationalShipmentCardTrackingBadge extends ConsumerWidget {
  final ImportFileModel? shipment;
  final int? importFileId;
  final ShipmentTrackingModel? tracking;
  final bool isArabic;
  final VoidCallback? onTap;

  const OperationalShipmentCardTrackingBadge({
    super.key,
    this.shipment,
    this.importFileId,
    this.tracking,
    this.isArabic = true,
    this.onTap,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final effectiveTracking = _resolveTracking(ref);
    if (effectiveTracking == null) {
      return const SizedBox.shrink();
    }

    final isDark = AppTheme.isDark(context);
    final siteDelivery = effectiveTracking.effectiveSiteDelivery;
    final formattedDate = siteDelivery != null
        ? '${siteDelivery.year}-${siteDelivery.month.toString().padLeft(2, '0')}-${siteDelivery.day.toString().padLeft(2, '0')}'
        : (isArabic ? 'قيد التحديد' : 'TBD');

    return SelectionArea(
      child: Container(
        margin: const EdgeInsetsDirectional.only(top: 8, bottom: 4),
        decoration: BoxDecoration(
          color: isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt,
          borderRadius: BorderRadius.circular(AppTheme.radiusSm),
          border: Border.all(
            color: effectiveTracking.slaStatus == TrackingSlaStatus.overdue
                ? AppTheme.crimson.withValues(alpha: 0.45)
                : (isDark ? AppTheme.darkBorder : AppTheme.border),
          ),
        ),
        child: Material(
          color: Colors.transparent,
          child: InkWell(
            borderRadius: BorderRadius.circular(AppTheme.radiusSm),
            onTap: onTap ?? () => selectNavigationIndex(ref, 71),
            child: Padding(
              padding: const EdgeInsetsDirectional.fromSTEB(10, 6, 10, 6),
              child: Wrap(
                spacing: 8,
                runSpacing: 6,
                crossAxisAlignment: WrapCrossAlignment.center,
                alignment: WrapAlignment.spaceBetween,
                children: [
                  // Badges cluster: Route Type & 72h SLA Pulse
                  Wrap(
                    spacing: 8,
                    runSpacing: 4,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      _buildRouteBadge(context, effectiveTracking, isDark),
                      _buildSlaPulseBadge(context, effectiveTracking, isDark),
                    ],
                  ),
                  // Estimated Site Delivery (POD ETA + 13 Days)
                  _buildSiteDeliveryBadge(context, formattedDate, isDark),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  ShipmentTrackingModel? _resolveTracking(WidgetRef ref) {
    if (tracking != null) return tracking;
    final fileId = importFileId ?? shipment?.importFileId;
    if (fileId == null) return null;

    try {
      final radar = ref.watch(vesselTrackingRadarProvider).valueOrNull;
      if (radar != null) {
        for (final s in radar.shipments) {
          if (s.importFileId == fileId) return s;
        }
      }
    } catch (_) {
      // Gracefully handle widget tests rendered without an ambient ProviderScope
      return null;
    }
    return null;
  }

  Widget _buildRouteBadge(
    BuildContext context,
    ShipmentTrackingModel t,
    bool isDark,
  ) {
    final isDirect = t.isDirectRoute;
    final color = isDirect ? AppTheme.emerald : AppTheme.transitPurple;
    final bg = isDirect
        ? (isDark ? AppTheme.emeraldLight : AppTheme.successBackground)
        : (isDark
            ? AppTheme.transitPurple.withValues(alpha: 0.22)
            : AppTheme.transitPurple.withValues(alpha: 0.1));
    final border = isDirect
        ? (isDark ? AppTheme.emeraldBorder : AppTheme.emerald.withValues(alpha: 0.35))
        : (isDark
            ? AppTheme.transitPurple.withValues(alpha: 0.4)
            : AppTheme.transitPurple.withValues(alpha: 0.3));

    final label = isDirect
        ? (isArabic ? 'مسار مباشر' : 'Direct Route')
        : (isArabic
            ? (t.transshipmentCount > 0 ? 'ترانزيت ${t.transshipmentCount}' : 'ترانزيت')
            : (t.transshipmentCount > 0 ? 'Transit ${t.transshipmentCount}' : 'Transit'));

    return Container(
      padding: const EdgeInsetsDirectional.fromSTEB(8, 3, 8, 3),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: border),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(
            isDirect ? Icons.navigation_outlined : Icons.alt_route_rounded,
            size: 13,
            color: color,
          ),
          const SizedBox(width: 4),
          Text(
            label,
            style: TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.bold,
              color: color,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildSlaPulseBadge(
    BuildContext context,
    ShipmentTrackingModel t,
    bool isDark,
  ) {
    final status = t.slaStatus;
    final Color color;
    final Color bg;
    final Color border;
    final IconData icon;
    final String label;

    switch (status) {
      case TrackingSlaStatus.upToDate:
        color = AppTheme.emerald;
        bg = isDark ? AppTheme.emeraldLight : AppTheme.successBackground;
        border = isDark ? AppTheme.emeraldBorder : AppTheme.emerald.withValues(alpha: 0.35);
        icon = Icons.check_circle_outline;
        label = isArabic ? 'متابعة محدثة' : 'Up to Date';
        break;
      case TrackingSlaStatus.dueToday:
        color = AppTheme.orange;
        bg = isDark ? AppTheme.orangeLight : AppTheme.warningBackground;
        border = isDark ? AppTheme.orange.withValues(alpha: 0.4) : AppTheme.orange.withValues(alpha: 0.3);
        icon = Icons.hourglass_top_outlined;
        label = isArabic ? 'تستحق اليوم' : 'Due Today';
        break;
      case TrackingSlaStatus.overdue:
        color = AppTheme.crimson;
        bg = isDark ? AppTheme.crimsonLight : AppTheme.dangerBackground;
        border = isDark ? AppTheme.crimsonBorder : AppTheme.crimson.withValues(alpha: 0.4);
        icon = Icons.warning_amber_rounded;
        label = isArabic ? 'متأخرة التدقيق' : '72h Overdue';
        break;
    }

    return Container(
      padding: const EdgeInsetsDirectional.fromSTEB(8, 3, 8, 3),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: border),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 13, color: color),
          const SizedBox(width: 4),
          Text(
            label,
            style: TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.bold,
              color: color,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildSiteDeliveryBadge(
    BuildContext context,
    String formattedDate,
    bool isDark,
  ) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(
          Icons.factory_outlined,
          size: 14,
          color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
        ),
        const SizedBox(width: 5),
        Text(
          isArabic ? 'وصول الموقع الميداني:' : 'Site Delivery:',
          style: TextStyle(
            fontSize: 11,
            color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
          ),
        ),
        const SizedBox(width: 4),
        Directionality(
          textDirection: TextDirection.ltr,
          child: Text(
            formattedDate,
            style: TextStyle(
              fontSize: 11.5,
              fontWeight: FontWeight.bold,
              color: isDark ? AppTheme.darkTextPrimary : AppTheme.textPrimary,
            ),
          ),
        ),
      ],
    );
  }
}

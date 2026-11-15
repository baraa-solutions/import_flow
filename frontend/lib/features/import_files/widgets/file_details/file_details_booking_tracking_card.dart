import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/providers/navigation_provider.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/app_status_badge.dart';
import '../../../../core/widgets/buttons/app_button.dart';
import '../../models/import_file_model.dart';
import '../../../vessel_tracking/models/vessel_tracking_model.dart';
import '../../../vessel_tracking/providers/vessel_tracking_provider.dart';

/// ⏱️ Overview Tab Card: Confirmed Carrier Booking & Periodic Tracking SLA Hub
class FileDetailsBookingTrackingCard extends ConsumerWidget {
  final ImportFileModel file;
  final bool isDark;
  final bool isAr;

  const FileDetailsBookingTrackingCard({
    super.key,
    required this.file,
    required this.isDark,
    required this.isAr,
  });

  static String _formatDate(DateTime? dt) {
    if (dt == null) return '—';
    final y = dt.year.toString().padLeft(4, '0');
    final m = dt.month.toString().padLeft(2, '0');
    final d = dt.day.toString().padLeft(2, '0');
    return '$y-$m-$d';
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final radarAsync = ref.watch(vesselTrackingRadarProvider);
    final shipments = radarAsync.valueOrNull?.shipments ?? const <ShipmentTrackingModel>[];

    ShipmentTrackingModel? tracking;
    for (final s in shipments) {
      if (s.importFileId == file.importFileId || (s.importFileCode != null && s.importFileCode == file.importFileCode)) {
        tracking = s;
        break;
      }
    }

    final bookingNo = tracking?.bookingId != null ? 'BK-${tracking!.bookingId}' : (file.bookingNo ?? (isAr ? 'قيد التثبيت' : 'Pending Booking'));
    final carrierLine = tracking?.shippingLineName ?? file.selectedScenario ?? file.inlandCarrierName ?? (isAr ? 'الخط الملاحي المعتمد' : 'Appointed Carrier');
    final vessel = tracking?.vesselName ?? file.vesselName ?? (isAr ? 'بانتظار الإخطار' : 'Pending Notice');
    final locationPulse = tracking?.effectiveLocationStatus ?? (file.currentStage.isNotEmpty ? file.currentStage : (isAr ? 'متابعة دورية منتظمة' : 'Periodic tracking active'));

    final currentEta = tracking?.effectivePodEta ?? DateTime.tryParse(file.requiredEta ?? '') ?? DateTime(2026, 12, 15);
    final siteDelivery = tracking?.effectiveSiteDelivery ?? currentEta.add(const Duration(days: 13));

    final isDirect = tracking?.isDirectRoute ?? true;
    final transshipmentCount = tracking?.transshipmentCount ?? 0;
    final sla = tracking?.slaStatus ?? TrackingSlaStatus.upToDate;

    return SelectionArea(
      child: Container(
        padding: const EdgeInsetsDirectional.all(14),
        decoration: BoxDecoration(
          color: isDark ? AppTheme.darkSurface : Colors.white,
          borderRadius: BorderRadius.circular(AppTheme.radiusMd),
          border: Border.all(color: AppTheme.cobalt.withValues(alpha: isDark ? 0.4 : 0.25)),
          boxShadow: [
            BoxShadow(
              color: Colors.black.withValues(alpha: isDark ? 0.2 : 0.03),
              blurRadius: 4,
              offset: const Offset(0, 2),
            ),
          ],
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(Icons.directions_boat_outlined, color: AppTheme.cobalt, size: 20),
                const SizedBox(width: 8),
                Text(
                  isAr ? '⏱️ الحجز الملاحي وموقف التتبع الدوري' : '⏱️ Carrier Booking & Periodic Tracking SLA',
                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: DisplayDensityMode.clampFontSize(13), color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal),
                ),
                const Spacer(),
                _buildRouteBadge(isDirect, transshipmentCount, isAr),
                const SizedBox(width: 8),
                _buildSlaBadge(sla, isAr),
              ],
            ),
            const SizedBox(height: 12),
            LayoutBuilder(
              builder: (ctx, constraints) {
                final isWide = constraints.maxWidth >= 720;
                final tiles = [
                  _buildMetricTile(
                    label: isAr ? 'رقم الحجز والخط الملاحي' : 'Booking No & Carrier',
                    valueWidget: Directionality(
                      textDirection: TextDirection.ltr,
                      child: Text(bookingNo, style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(13), fontWeight: FontWeight.bold, color: AppTheme.cobalt), overflow: TextOverflow.ellipsis),
                    ),
                    subtitle: carrierLine,
                    icon: Icons.confirmation_number_outlined,
                    color: AppTheme.cobalt,
                  ),
                  _buildMetricTile(
                    label: isAr ? 'السفينة ونوع المسار' : 'Vessel & Route',
                    valueWidget: Text(vessel, style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(13), fontWeight: FontWeight.bold, color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal), overflow: TextOverflow.ellipsis),
                    subtitle: isDirect ? (isAr ? 'مسار مباشر' : 'Direct Route') : (isAr ? 'ترانزيت ($transshipmentCount محطات)' : 'Transshipment ($transshipmentCount stops)'),
                    icon: Icons.alt_route_rounded,
                    color: AppTheme.emerald,
                  ),
                  _buildMetricTile(
                    label: isAr ? 'آخر نبضة تتبع' : 'Latest Tracking Pulse',
                    valueWidget: Text(locationPulse, style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(12), fontWeight: FontWeight.bold, color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal), overflow: TextOverflow.ellipsis, maxLines: 1),
                    subtitle: isAr ? 'مراجعة دورية كل 72 ساعة' : '72h periodic SLA review',
                    icon: Icons.track_changes_outlined,
                    color: AppTheme.orange,
                  ),
                  _buildMetricTile(
                    label: isAr ? 'موعد الوصول للموقع' : 'Estimated Site Delivery',
                    valueWidget: Directionality(
                      textDirection: TextDirection.ltr,
                      child: Text(_formatDate(siteDelivery), style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(13), fontWeight: FontWeight.bold, color: AppTheme.cobalt)),
                    ),
                    subtitle: isAr ? 'حسبة الوصول: رسو + 13 يوم' : 'Formula: POD ETA + 13 days',
                    icon: Icons.local_shipping_outlined,
                    color: AppTheme.cobalt,
                  ),
                ];

                if (isWide) {
                  return Row(
                    children: [
                      for (int i = 0; i < tiles.length; i++) ...[
                        if (i > 0) const SizedBox(width: 8),
                        Expanded(child: tiles[i]),
                      ],
                    ],
                  );
                }

                return Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: tiles.map((t) => SizedBox(width: (constraints.maxWidth - 8) / 2, child: t)).toList(),
                );
              },
            ),
            const SizedBox(height: 12),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Expanded(
                  child: Row(
                    children: [
                      const Icon(Icons.info_outline, size: 15, color: AppTheme.cobalt),
                      const SizedBox(width: 6),
                      Expanded(
                        child: Text(
                          isAr ? 'تحديث ومتابعة دورية تلقائية للمسار والترانزيت وجاهزية استلام الموقع' : 'Automated periodic review of vessel routing, transshipments, and site readiness',
                          style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(11), color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary),
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 12),
                AppButton(
                  label: isAr ? 'فتح رادار التتبع الدوري' : 'Open Tracking SLA Hub',
                  icon: Icons.radar_outlined,
                  variant: AppButtonVariant.primary,
                  size: AppButtonSize.small,
                  onPressed: () {
                    ref.read(navigationIndexProvider.notifier).state = 71;
                    selectNavigationIndex(ref, 71);
                    Navigator.of(context).pop();
                  },
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildMetricTile({
    required String label,
    required Widget valueWidget,
    required String subtitle,
    required IconData icon,
    required Color color,
  }) {
    return Container(
      padding: const EdgeInsetsDirectional.all(10),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkCardBackground : AppTheme.cloudWhite,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: color.withValues(alpha: isDark ? 0.35 : 0.2)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, color: color, size: 16),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  label,
                  style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(11), fontWeight: FontWeight.bold, color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal),
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          valueWidget,
          const SizedBox(height: 2),
          Text(
            subtitle,
            style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(10.5), color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary),
            overflow: TextOverflow.ellipsis,
            maxLines: 1,
          ),
        ],
      ),
    );
  }

  Widget _buildRouteBadge(bool isDirect, int transshipmentCount, bool isAr) {
    if (isDirect || transshipmentCount == 0) {
      return Container(
        padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 3),
        decoration: BoxDecoration(
          color: isDark ? AppTheme.emeraldLight : AppTheme.successBackground,
          borderRadius: BorderRadius.circular(AppTheme.radiusSm),
          border: Border.all(color: isDark ? AppTheme.emeraldBorder : AppTheme.emerald.withValues(alpha: 0.35)),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.navigation_outlined, size: 13, color: AppTheme.wcagEmerald),
            const SizedBox(width: 4),
            Text(isAr ? 'شحنة مباشرة' : 'Direct Route', style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(11), fontWeight: FontWeight.bold, color: AppTheme.wcagEmerald)),
          ],
        ),
      );
    }

    final label = isAr ? 'ترانزيت ($transshipmentCount)' : 'Transshipment ($transshipmentCount)';
    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.cobaltLight : AppTheme.infoBackground,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: isDark ? AppTheme.cobaltBorder : AppTheme.cobalt.withValues(alpha: 0.35)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.alt_route_rounded, size: 13, color: AppTheme.cobalt),
          const SizedBox(width: 4),
          Text(label, style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(11), fontWeight: FontWeight.bold, color: AppTheme.cobalt)),
        ],
      ),
    );
  }

  Widget _buildSlaBadge(TrackingSlaStatus status, bool isAr) => switch (status) {
        TrackingSlaStatus.upToDate => AppStatusBadge(label: isAr ? 'محدثة' : 'Up to Date', severity: AppSeverity.success, icon: Icons.check_circle_outline, size: AppStatusBadgeSize.small),
        TrackingSlaStatus.dueToday => AppStatusBadge(label: isAr ? 'تستحق اليوم' : 'Due Today', severity: AppSeverity.warning, icon: Icons.hourglass_top_outlined, size: AppStatusBadgeSize.small),
        TrackingSlaStatus.overdue => AppStatusBadge(label: isAr ? 'متأخرة المراجعة' : 'Overdue Review', severity: AppSeverity.danger, icon: Icons.warning_amber_rounded, size: AppStatusBadgeSize.small),
      };
}

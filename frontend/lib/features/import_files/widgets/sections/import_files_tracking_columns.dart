import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/app_status_badge.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../../../../core/widgets/enterprise_data_table/models/enterprise_column.dart';
import '../../../vessel_tracking/models/vessel_tracking_model.dart';
import '../../../vessel_tracking/providers/vessel_tracking_provider.dart';
import '../../models/import_file_model.dart';

/// Formats date into standard ISO YYYY-MM-DD
String _formatDate(DateTime? dt) {
  if (dt == null) return '—';
  final y = dt.year.toString().padLeft(4, '0');
  final m = dt.month.toString().padLeft(2, '0');
  final d = dt.day.toString().padLeft(2, '0');
  return '$y-$m-$d';
}

/// Builds the executive tracking and route columns for the Import Files master table.
List<EnterpriseColumn<ImportFileModel>> buildImportFilesTrackingColumns({
  required WidgetRef ref,
  required bool isDark,
  required bool isAr,
  required dynamic density,
}) {
  return [
    buildRouteBookingColumn(
      ref: ref,
      isDark: isDark,
      isAr: isAr,
      density: density,
    ),
    buildTrackingPulseColumn(
      ref: ref,
      isDark: isDark,
      isAr: isAr,
      density: density,
    ),
  ];
}

/// Column 1: Route & Booking No (المسار ورقم الحجز)
EnterpriseColumn<ImportFileModel> buildRouteBookingColumn({
  required WidgetRef ref,
  required bool isDark,
  required bool isAr,
  required dynamic density,
}) {
  const double colRouteBookingWidth = 140.0;
  final radarAsync = ref.watch(vesselTrackingRadarProvider);
  final shipments = radarAsync.valueOrNull?.shipments ?? const <ShipmentTrackingModel>[];

  final Map<int, ShipmentTrackingModel> trackingByFileId = {
    for (final s in shipments) s.importFileId: s,
  };
  final Map<String, ShipmentTrackingModel> trackingByCode = {
    for (final s in shipments)
      if (s.importFileCode != null && s.importFileCode!.isNotEmpty)
        s.importFileCode!: s,
  };

  ShipmentTrackingModel? resolveTracking(ImportFileModel file) {
    return trackingByFileId[file.importFileId] ??
        (file.importFileCode.isNotEmpty ? trackingByCode[file.importFileCode] : null);
  }

  final double secondaryFontSize = density is DisplayDensityMode
      ? DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize)
      : DisplayDensityMode.clampFontSize(
          (density?.tableCellSecondaryFontSize as double?) ?? 11.0,
        );

  return EnterpriseColumn<ImportFileModel>(
    id: 'route_booking',
    title: isAr ? 'المسار ورقم الحجز' : 'Route & Booking No',
    width: colRouteBookingWidth,
    isSortable: true,
    sortComparator: (a, b) {
      final tA = resolveTracking(a);
      final tB = resolveTracking(b);
      final bA = tA?.bookingId != null ? 'BK-${tA!.bookingId}' : (a.bookingNo ?? '');
      final bB = tB?.bookingId != null ? 'BK-${tB!.bookingId}' : (b.bookingNo ?? '');
      return bA.compareTo(bB);
    },
    searchValue: (file) {
      final tracking = resolveTracking(file);
      final isDirect = tracking?.isDirectRoute ?? true;
      final routeLabel = isDirect
          ? (isAr ? 'مباشر' : 'Direct')
          : (isAr ? 'ترانزيت' : 'Transit');
      final rawBooking = tracking?.bookingId != null ? 'BK-${tracking!.bookingId}' : file.bookingNo;
      return '$routeLabel ${rawBooking ?? ""}';
    },
    exportValue: (file) {
      final tracking = resolveTracking(file);
      final isDirect = tracking?.isDirectRoute ?? true;
      final routeLabel = isDirect
          ? (isAr ? 'مباشر' : 'Direct')
          : (isAr ? 'ترانزيت' : 'Transit');
      final rawBooking = tracking?.bookingId != null ? 'BK-${tracking!.bookingId}' : file.bookingNo;
      return '$routeLabel | ${rawBooking ?? "-"}';
    },
    cellBuilder: (context, file, index) {
      final tracking = resolveTracking(file);
      final isDirect = tracking?.isDirectRoute ?? true;
      final routeLabel = isDirect
          ? (isAr ? 'مباشر' : 'Direct')
          : (isAr ? 'ترانزيت' : 'Transit');

      final rawBooking = tracking?.bookingId != null ? 'BK-${tracking!.bookingId}' : file.bookingNo;
      final hasBooking = rawBooking != null && rawBooking.trim().isNotEmpty;
      final bookingText = hasBooking ? rawBooking.trim() : (isAr ? 'قيد التثبيت' : 'Pending');

      return SelectionArea(
        child: Padding(
          padding: const EdgeInsetsDirectional.symmetric(vertical: 4.0),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            mainAxisAlignment: MainAxisAlignment.center,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              AppStatusBadge(
                label: routeLabel,
                severity: isDirect ? AppSeverity.success : AppSeverity.info,
                size: AppStatusBadgeSize.small,
                icon: isDirect ? Icons.navigation_outlined : Icons.alt_route_rounded,
              ),
              const SizedBox(height: 3),
              Directionality(
                textDirection: TextDirection.ltr,
                child: CopyableText(
                  bookingText,
                  showIcon: hasBooking,
                  textDirection: TextDirection.ltr,
                  tooltip: isAr ? 'نسخ رقم الحجز' : 'Copy booking no',
                  copyMessage: isAr ? 'تم نسخ رقم الحجز' : 'Booking number copied',
                  style: TextStyle(
                    fontSize: secondaryFontSize,
                    fontWeight: FontWeight.w600,
                    color: hasBooking
                        ? (isDark ? AppTheme.darkHyperlink : AppTheme.cobalt)
                        : (isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary),
                  ),
                ),
              ),
            ],
          ),
        ),
      );
    },
  );
}

/// Column 2: 72h Tracking Pulse & Site Delivery (نبض التتبع والموقع)
EnterpriseColumn<ImportFileModel> buildTrackingPulseColumn({
  required WidgetRef ref,
  required bool isDark,
  required bool isAr,
  required dynamic density,
}) {
  const double colTrackingPulseWidth = 150.0;
  final radarAsync = ref.watch(vesselTrackingRadarProvider);
  final shipments = radarAsync.valueOrNull?.shipments ?? const <ShipmentTrackingModel>[];

  final Map<int, ShipmentTrackingModel> trackingByFileId = {
    for (final s in shipments) s.importFileId: s,
  };
  final Map<String, ShipmentTrackingModel> trackingByCode = {
    for (final s in shipments)
      if (s.importFileCode != null && s.importFileCode!.isNotEmpty)
        s.importFileCode!: s,
  };

  ShipmentTrackingModel? resolveTracking(ImportFileModel file) {
    return trackingByFileId[file.importFileId] ??
        (file.importFileCode.isNotEmpty ? trackingByCode[file.importFileCode] : null);
  }

  final double secondaryFontSize = density is DisplayDensityMode
      ? DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize)
      : DisplayDensityMode.clampFontSize(
          (density?.tableCellSecondaryFontSize as double?) ?? 11.0,
        );

  return EnterpriseColumn<ImportFileModel>(
    id: 'tracking_pulse',
    title: isAr ? 'نبض التتبع والموقع' : '72h Tracking & Site Delivery',
    width: colTrackingPulseWidth,
    isSortable: true,
    sortComparator: (a, b) {
      final tA = resolveTracking(a);
      final tB = resolveTracking(b);
      final etaA = tA?.effectiveSiteDelivery ??
          DateTime.tryParse(a.requiredEta ?? '')?.add(const Duration(days: 13));
      final etaB = tB?.effectiveSiteDelivery ??
          DateTime.tryParse(b.requiredEta ?? '')?.add(const Duration(days: 13));
      if (etaA == null && etaB == null) return 0;
      if (etaA == null) return 1;
      if (etaB == null) return -1;
      return etaA.compareTo(etaB);
    },
    searchValue: (file) {
      final tracking = resolveTracking(file);
      final sla = tracking?.slaStatus ?? TrackingSlaStatus.upToDate;
      final slaLabel = switch (sla) {
        TrackingSlaStatus.upToDate => isAr ? 'محدثة' : 'Up to Date',
        TrackingSlaStatus.dueToday => isAr ? 'تستحق اليوم' : 'Due Today',
        TrackingSlaStatus.overdue => isAr ? 'متأخرة' : 'Overdue',
      };
      final basePodEta = tracking?.effectivePodEta ?? DateTime.tryParse(file.requiredEta ?? '');
      final siteDelivery = tracking?.effectiveSiteDelivery ?? (basePodEta?.add(const Duration(days: 13)));
      final dateText = siteDelivery != null ? _formatDate(siteDelivery) : '';
      return '$slaLabel $dateText';
    },
    exportValue: (file) {
      final tracking = resolveTracking(file);
      final sla = tracking?.slaStatus ?? TrackingSlaStatus.upToDate;
      final slaLabel = switch (sla) {
        TrackingSlaStatus.upToDate => isAr ? 'محدثة' : 'Up to Date',
        TrackingSlaStatus.dueToday => isAr ? 'تستحق اليوم' : 'Due Today',
        TrackingSlaStatus.overdue => isAr ? 'متأخرة' : 'Overdue',
      };
      final basePodEta = tracking?.effectivePodEta ?? DateTime.tryParse(file.requiredEta ?? '');
      final siteDelivery = tracking?.effectiveSiteDelivery ?? (basePodEta?.add(const Duration(days: 13)));
      final dateText = siteDelivery != null ? _formatDate(siteDelivery) : '-';
      return '$slaLabel | $dateText';
    },
    cellBuilder: (context, file, index) {
      final tracking = resolveTracking(file);
      final sla = tracking?.slaStatus ?? TrackingSlaStatus.upToDate;

      final slaLabel = switch (sla) {
        TrackingSlaStatus.upToDate => isAr ? 'محدثة' : 'Up to Date',
        TrackingSlaStatus.dueToday => isAr ? 'تستحق اليوم' : 'Due Today',
        TrackingSlaStatus.overdue => isAr ? 'متأخرة' : 'Overdue',
      };
      final slaSeverity = switch (sla) {
        TrackingSlaStatus.upToDate => AppSeverity.success,
        TrackingSlaStatus.dueToday => AppSeverity.warning,
        TrackingSlaStatus.overdue => AppSeverity.danger,
      };
      final slaIcon = switch (sla) {
        TrackingSlaStatus.upToDate => Icons.check_circle_outline,
        TrackingSlaStatus.dueToday => Icons.hourglass_top_outlined,
        TrackingSlaStatus.overdue => Icons.warning_amber_rounded,
      };

      final basePodEta = tracking?.effectivePodEta ?? DateTime.tryParse(file.requiredEta ?? '');
      final siteDelivery = tracking?.effectiveSiteDelivery ?? (basePodEta?.add(const Duration(days: 13)));
      final siteDeliveryText = siteDelivery != null ? _formatDate(siteDelivery) : '—';

      return SelectionArea(
        child: Padding(
          padding: const EdgeInsetsDirectional.symmetric(vertical: 4.0),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            mainAxisAlignment: MainAxisAlignment.center,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              AppStatusBadge(
                label: slaLabel,
                severity: slaSeverity,
                icon: slaIcon,
                size: AppStatusBadgeSize.small,
              ),
              const SizedBox(height: 3),
              Tooltip(
                message: isAr
                    ? 'موعد الوصول للموقع: رسو + 13 يوم'
                    : 'Calculated Site Delivery: POD ETA + 13 days',
                child: Directionality(
                  textDirection: TextDirection.ltr,
                  child: Text(
                    siteDeliveryText,
                    style: TextStyle(
                      fontSize: secondaryFontSize,
                      fontWeight: FontWeight.bold,
                      color: isDark ? AppTheme.darkHyperlink : AppTheme.cobalt,
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      );
    },
  );
}

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/locale_provider.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/app_status_badge.dart';
import '../../../../core/widgets/buttons/app_button.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../../models/import_file_model.dart';
import '../../../vessel_tracking/models/vessel_tracking_model.dart';
import '../../../vessel_tracking/providers/vessel_tracking_provider.dart';

/// ⏱️ Section 4: Carrier Booking & Periodic Tracking SLA Matrix Card.
class MasterReportCarrierTrackingMatrixCard extends ConsumerWidget {
  final List<ImportFileModel> displayFiles;
  final bool isDark;
  final ValueChanged<int>? onOpenRadar;

  const MasterReportCarrierTrackingMatrixCard({
    super.key,
    required this.displayFiles,
    required this.isDark,
    this.onOpenRadar,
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
    final isAr = ref.watch(localeProvider).languageCode == 'ar' ||
        Localizations.localeOf(context).languageCode == 'ar';
    final density = ref.watch(displayDensityProvider);
    final headerFontSize = DisplayDensityMode.clampFontSize(density.tableHeaderFontSize);
    final radarAsync = ref.watch(vesselTrackingRadarProvider);
    final radarShipments = radarAsync.valueOrNull?.shipments ?? const <ShipmentTrackingModel>[];

    final Map<int, ShipmentTrackingModel> trackingByFileId = {
      for (final s in radarShipments) s.importFileId: s,
    };
    final Map<String, ShipmentTrackingModel> trackingByCode = {
      for (final s in radarShipments)
        if (s.importFileCode != null && s.importFileCode!.isNotEmpty)
          s.importFileCode!: s,
    };

    return SelectionArea(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Expanded(
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Icon(Icons.directions_boat_outlined, color: AppTheme.cobalt, size: 22),
                    const SizedBox(width: 8),
                    Flexible(
                      child: Text(
                        isAr ? '⏱️ 4. الحجز الملاحي وموقف التتبع الدوري' : '⏱️ 4. Carrier Booking & Periodic Tracking SLA Matrix',
                        style: TextStyle(
                          fontWeight: FontWeight.bold,
                          fontSize: DisplayDensityMode.clampFontSize(density.byDensity(15.0, 14.0, 13.0)),
                          color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                        ),
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              AppButton(
                label: isAr ? 'فتح رادار التتبع الدوري' : 'Open Tracking SLA Hub',
                icon: Icons.radar_outlined,
                variant: AppButtonVariant.secondary,
                size: AppButtonSize.small,
                onPressed: () => onOpenRadar?.call(displayFiles.isNotEmpty ? displayFiles.first.importFileId : 0),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Card(
            elevation: isDark ? 0 : 2,
            color: isDark ? AppTheme.darkSurface : Colors.white,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(AppTheme.radiusMd),
              side: BorderSide(color: isDark ? AppTheme.darkBorder : AppTheme.cobalt.withValues(alpha: 0.2)),
            ),
            child: LayoutBuilder(
              builder: (context, constraints) => SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: ConstrainedBox(
                  constraints: BoxConstraints(minWidth: constraints.maxWidth),
                  child: DataTable(
                    headingRowColor: WidgetStateProperty.all(
                      isDark ? AppTheme.darkCardBackground : AppTheme.charcoal.withValues(alpha: 0.05),
                    ),
                    headingTextStyle: TextStyle(
                      color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                      fontWeight: FontWeight.bold,
                      fontSize: headerFontSize,
                    ),
                    headingRowHeight: density.tableHeadingHeight,
                    dataRowMinHeight: density.tableRowHeight,
                    dataRowMaxHeight: density.tableRowHeight + 12,
                    columnSpacing: density.byDensity(20.0, 14.0, 10.0),
                    horizontalMargin: density.byDensity(16.0, 12.0, 8.0),
                    columns: [
                      DataColumn(label: Text(isAr ? 'كود الملف' : 'File Code')),
                      DataColumn(label: Text(isAr ? 'المورد الأجنبي' : 'Foreign Supplier')),
                      DataColumn(label: Text(isAr ? 'الشركة / المشروع' : 'Company / Project')),
                      DataColumn(label: Text(isAr ? 'رقم الحجز والخط الملاحي' : 'Booking No & Carrier')),
                      DataColumn(label: Text(isAr ? 'نوع المسار' : 'Route Type')),
                      DataColumn(label: Text(isAr ? 'السفينة والموقع الحالي' : 'Vessel & Location')),
                      DataColumn(label: Text(isAr ? 'الوصول المخطط / الفعلي' : 'Planned / Actual ETA')),
                      DataColumn(label: Text(isAr ? 'انحراف التأخير' : 'Delay Variance')),
                      DataColumn(label: Text(isAr ? 'تسليم الموقع (ETA + 13)' : 'Site Delivery (ETA + 13d)')),
                      DataColumn(label: Text(isAr ? 'مراجعة SLA (72 س)' : '72h SLA Review')),
                      DataColumn(label: Text(isAr ? 'الإجراء' : 'Action')),
                    ],
                    rows: displayFiles.map((f) => _buildRow(f, trackingByFileId[f.importFileId] ?? trackingByCode[f.importFileCode], isAr)).toList(),
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  DataRow _buildRow(ImportFileModel f, ShipmentTrackingModel? tracking, bool isAr) {
    final bookingNo = tracking?.bookingId != null ? 'BK-${tracking!.bookingId}' : (f.bookingNo ?? (isAr ? 'قيد التثبيت' : 'Pending'));
    final carrier = tracking?.shippingLineName ?? f.selectedScenario ?? f.inlandCarrierName ?? (isAr ? 'الخط المعتمد' : 'Appointed Carrier');
    final vessel = tracking?.vesselName ?? f.vesselName ?? (isAr ? 'بانتظار الإخطار' : 'Pending');
    final loc = tracking?.effectiveLocationStatus ?? (f.portOfLoading != null ? '${f.portOfLoading} → ${f.portOfDischarge ?? ""}' : (isAr ? 'في المسار' : 'In Transit'));

    final baseEta = tracking?.effectiveBaselinePodEta ?? DateTime.tryParse(f.requiredEta ?? '') ?? DateTime(2026, 12, 15);
    final curEta = tracking?.effectivePodEta ?? DateTime.tryParse(f.requiredEta ?? '') ?? DateTime(2026, 12, 15);
    final delay = tracking?.totalDelayDays ?? 0;
    final siteDelivery = tracking?.effectiveSiteDelivery ?? curEta.add(const Duration(days: 13));

    return DataRow(
      cells: [
        DataCell(CopyableText(f.primaryNameWithCode, style: TextStyle(fontWeight: FontWeight.bold, fontSize: DisplayDensityMode.clampFontSize(11.5), color: AppTheme.cobalt))),
        DataCell(ConstrainedBox(constraints: const BoxConstraints(maxWidth: 150), child: Text(f.supplierName, style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(11.5)), overflow: TextOverflow.ellipsis))),
        DataCell(ConstrainedBox(constraints: const BoxConstraints(maxWidth: 150), child: Text(f.projectNames?.isNotEmpty == true ? '${f.companyName} • ${f.projectNames}' : f.companyName, style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(11), color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary), overflow: TextOverflow.ellipsis))),
        DataCell(Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.start, children: [
          Directionality(textDirection: TextDirection.ltr, child: Text(bookingNo, style: TextStyle(fontWeight: FontWeight.bold, fontSize: DisplayDensityMode.clampFontSize(11.5), color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal))),
          Text(carrier, style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(10.5), color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary), overflow: TextOverflow.ellipsis),
        ])),
        DataCell(_buildRouteTypeBadge(tracking?.isDirectRoute ?? true, tracking?.transshipmentCount ?? 0, tracking?.transshipmentHubNames ?? const [], isAr)),
        DataCell(ConstrainedBox(constraints: const BoxConstraints(maxWidth: 140), child: Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(mainAxisSize: MainAxisSize.min, children: [
            const Icon(Icons.directions_boat, size: 12, color: AppTheme.cobalt),
            const SizedBox(width: 4),
            Flexible(child: Text(vessel, style: TextStyle(fontWeight: FontWeight.bold, fontSize: DisplayDensityMode.clampFontSize(11)), overflow: TextOverflow.ellipsis)),
          ]),
          Text(loc, style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(10.5), color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary), overflow: TextOverflow.ellipsis),
        ]))),
        DataCell(Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.start, children: [
          Directionality(textDirection: TextDirection.ltr, child: Text(_formatDate(baseEta), style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(10.5), color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary))),
          Directionality(textDirection: TextDirection.ltr, child: Text(_formatDate(curEta), style: TextStyle(fontWeight: FontWeight.bold, fontSize: DisplayDensityMode.clampFontSize(11.5), color: delay > 0 ? AppTheme.crimson : AppTheme.emerald))),
        ])),
        DataCell(delay <= 0
            ? AppStatusBadge(label: isAr ? 'منتظم' : 'On Schedule', severity: AppSeverity.success, icon: Icons.check_circle_outline, size: AppStatusBadgeSize.small)
            : AppStatusBadge(label: isAr ? '+$delay يوم' : '+$delay d', severity: delay > 2 ? AppSeverity.danger : AppSeverity.warning, icon: Icons.warning_amber_rounded, size: AppStatusBadgeSize.small)),
        DataCell(Directionality(textDirection: TextDirection.ltr, child: Text(_formatDate(siteDelivery), style: TextStyle(fontWeight: FontWeight.bold, fontSize: DisplayDensityMode.clampFontSize(12), color: AppTheme.cobalt)))),
        DataCell(_buildSlaBadge(tracking?.slaStatus ?? TrackingSlaStatus.upToDate, isAr)),
        DataCell(AppButton(label: isAr ? 'رادار' : 'Radar', icon: Icons.radar_outlined, variant: AppButtonVariant.primary, size: AppButtonSize.small, fit: true, onPressed: () => onOpenRadar?.call(f.importFileId))),
      ],
    );
  }

  Widget _buildRouteTypeBadge(bool isDirect, int transshipmentCount, List<String> hubs, bool isAr) {
    if (isDirect || transshipmentCount == 0) {
      return Container(
        padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
        decoration: BoxDecoration(
          color: isDark ? AppTheme.emeraldLight : AppTheme.successBackground,
          borderRadius: BorderRadius.circular(AppTheme.radiusSm),
          border: Border.all(color: isDark ? AppTheme.emeraldBorder : AppTheme.emerald.withValues(alpha: 0.35)),
        ),
        child: Row(mainAxisSize: MainAxisSize.min, children: [
          const Icon(Icons.navigation_outlined, size: 13, color: AppTheme.wcagEmerald),
          const SizedBox(width: 4),
          Text(isAr ? 'شحنة مباشرة' : 'Direct Route', style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(11), fontWeight: FontWeight.bold, color: AppTheme.wcagEmerald)),
        ]),
      );
    }
    final count = transshipmentCount > 0 ? transshipmentCount : hubs.length;
    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.cobaltLight : AppTheme.infoBackground,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: isDark ? AppTheme.cobaltBorder : AppTheme.cobalt.withValues(alpha: 0.35)),
      ),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        const Icon(Icons.alt_route_rounded, size: 13, color: AppTheme.cobalt),
        const SizedBox(width: 4),
        Text(isAr ? 'ترانزيت ($count)' : 'Transshipment ($count)', style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(11), fontWeight: FontWeight.bold, color: AppTheme.cobalt)),
      ]),
    );
  }

  Widget _buildSlaBadge(TrackingSlaStatus status, bool isAr) => switch (status) {
        TrackingSlaStatus.upToDate => AppStatusBadge(label: isAr ? 'محدثة' : 'Up to Date', severity: AppSeverity.success, icon: Icons.check_circle_outline, size: AppStatusBadgeSize.small),
        TrackingSlaStatus.dueToday => AppStatusBadge(label: isAr ? 'تستحق اليوم' : 'Due Today', severity: AppSeverity.warning, icon: Icons.hourglass_top_outlined, size: AppStatusBadgeSize.small),
        TrackingSlaStatus.overdue => AppStatusBadge(label: isAr ? 'متأخرة المراجعة' : 'Overdue Review', severity: AppSeverity.danger, icon: Icons.warning_amber_rounded, size: AppStatusBadgeSize.small),
      };
}

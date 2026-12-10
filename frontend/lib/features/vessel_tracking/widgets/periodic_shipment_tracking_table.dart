import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/app_status_badge.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../models/vessel_tracking_model.dart';
import '../services/carrier_deep_link_resolver.dart';
import 'leg_delay_badge.dart';
import 'route_type_badge.dart';

/// 🚢 72-Hour Periodic Shipment Tracking Table — ImportFlow ERP
///
/// Master operational table tracking active ocean shipments every 72 hours,
/// SLA compliance badges, direct 1-click carrier tracking, and automated port berthing.
/// Strictly complies with the 400-line ceiling and enterprise UI standards.
class PeriodicShipmentTrackingTable extends ConsumerWidget {
  final List<ShipmentTrackingModel> shipments;
  final ShipmentTrackingModel? selectedShipment;
  final ValueChanged<ShipmentTrackingModel>? onSelectShipment;
  final Future<void> Function(ShipmentTrackingModel shipment)? onConfirmOnSchedule;
  final Future<void> Function(ShipmentTrackingModel shipment) onRecordFollowUp;
  final Future<void> Function(ShipmentTrackingModel shipment) onConfirmArrival;

  const PeriodicShipmentTrackingTable({
    super.key,
    required this.shipments,
    this.selectedShipment,
    this.onSelectShipment,
    this.onConfirmOnSchedule,
    required this.onRecordFollowUp,
    required this.onConfirmArrival,
  });

  static String _formatDate(DateTime? dt) {
    if (dt == null) return '—';
    final y = dt.year.toString().padLeft(4, '0');
    final m = dt.month.toString().padLeft(2, '0');
    final d = dt.day.toString().padLeft(2, '0');
    return '$y-$m-$d';
  }

  static String _formatDateTime(DateTime? dt) {
    if (dt == null) return '—';
    final date = _formatDate(dt);
    final hh = dt.hour.toString().padLeft(2, '0');
    final mm = dt.minute.toString().padLeft(2, '0');
    return '$date $hh:$mm';
  }

  Widget _buildSlaBadge(TrackingSlaStatus status, bool isArabic) => switch (status) {
        TrackingSlaStatus.upToDate => AppStatusBadge(
            label: status.label(isArabic),
            severity: AppSeverity.success,
            icon: Icons.check_circle_outline,
          ),
        TrackingSlaStatus.dueToday => AppStatusBadge(
            label: status.label(isArabic),
            severity: AppSeverity.warning,
            icon: Icons.hourglass_top_outlined,
          ),
        TrackingSlaStatus.overdue => AppStatusBadge(
            label: status.label(isArabic),
            severity: AppSeverity.danger,
            icon: Icons.warning_amber_rounded,
          ),
      };

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    final density = ref.watch(displayDensityProvider);
    final headerFontSize = DisplayDensityMode.clampFontSize(density.tableHeaderFontSize);
    final primaryFontSize = DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize);
    final secondaryFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);

    if (shipments.isEmpty) {
      return Container(
        decoration: AppTheme.cardDecorationOf(context),
        padding: density.contentPadding,
        child: Center(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.directions_boat_outlined, size: 48, color: AppTheme.textSecondaryOf(context)),
              const SizedBox(height: 12),
              Text(
                isArabic
                    ? 'لا توجد شحنات بحرية نشطة مسجلة في جدول المتابعة الدورية'
                    : 'No active ocean shipments found in periodic tracking schedule',
                style: TextStyle(fontSize: primaryFontSize, fontWeight: FontWeight.w600, color: AppTheme.textSecondaryOf(context)),
              ),
            ],
          ),
        ),
      );
    }

    return SelectionArea(
      child: Container(
        decoration: AppTheme.cardDecorationOf(context),
        clipBehavior: Clip.antiAlias,
        child: LayoutBuilder(
          builder: (context, constraints) {
            return SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: ConstrainedBox(
                constraints: BoxConstraints(minWidth: constraints.maxWidth),
                child: DataTable(
                  showCheckboxColumn: false,
                  headingRowColor: WidgetStateProperty.all(AppTheme.surfaceAltOf(context)),
                  headingTextStyle: TextStyle(fontSize: headerFontSize, fontWeight: FontWeight.bold, color: AppTheme.textPrimaryOf(context)),
                  headingRowHeight: density.tableHeadingHeight,
                  dataRowMinHeight: density.tableRowHeight,
                  dataRowMaxHeight: density.byDensity(92.0, 84.0, 76.0),
                  columnSpacing: density.byDensity(18.0, 14.0, 10.0),
                  horizontalMargin: density.byDensity(16.0, 12.0, 8.0),
                  columns: [
                    DataColumn(label: Text(isArabic ? 'كود الشحنة والبوليسة' : 'Shipment Code & B/L')),
                    DataColumn(label: Text(isArabic ? 'اسم المشروع / مركز التكلفة' : 'Project / Cost Center')),
                    DataColumn(label: Text(isArabic ? 'الخط الملاحي والتتبع' : 'Carrier Line & Tracking')),
                    DataColumn(label: Text(isArabic ? 'موقع الشحنة الحالي' : 'Current Location')),
                    DataColumn(label: Text(isArabic ? 'تاريخ آخر متابعة' : 'Last Follow-up')),
                    DataColumn(label: Text(isArabic ? 'استحقاق المتابعة (+3 أيام)' : 'Next Follow-up Due (+3d)')),
                    DataColumn(label: Text(isArabic ? 'حالة الالتزام 72 ساعة' : '72h SLA Status')),
                    DataColumn(label: Text(isArabic ? 'تاريخ وصول الميناء' : 'POD ETA')),
                    DataColumn(label: Text(isArabic ? 'تاريخ توريد الموقع (+13 يوم)' : 'Site Delivery (+13d)')),
                    DataColumn(label: Text(isArabic ? 'تسجيل تحديث' : 'Quick Action')),
                    DataColumn(label: Text(isArabic ? 'تأكيد الرسو' : 'Arrival Action')),
                  ],
                  rows: shipments.map((s) {
                    final isArrived = s.actualArrival != null ||
                        s.trackingMilestone.contains('In Port') ||
                        s.trackingMilestone.contains('Berthed');
                    final isSelected = selectedShipment?.importFileId == s.importFileId;
                    final isDark = AppTheme.isDark(context);

                    return DataRow(
                      selected: isSelected,
                      onSelectChanged: (_) => onSelectShipment?.call(s),
                      color: isSelected
                          ? WidgetStateProperty.all(isDark ? AppTheme.cobaltMedium : AppTheme.cobaltLight)
                          : null,
                      cells: [
                        // 1. Shipment Code & B/L & Route Type
                        DataCell(
                          Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Text(s.effectiveShipmentCode, style: const TextStyle(fontWeight: FontWeight.bold, color: AppTheme.cobalt, fontSize: 13)),
                                  const SizedBox(width: 4),
                                  InkWell(
                                    onTap: () => CopyHelper.copy(context, s.effectiveShipmentCode),
                                    child: Icon(Icons.copy, size: 14, color: AppTheme.textSecondaryOf(context)),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 2),
                              Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Text(s.effectiveBlNumber, style: TextStyle(fontSize: 11, color: AppTheme.textSecondaryOf(context), fontFamily: 'monospace')),
                                  const SizedBox(width: 4),
                                  InkWell(
                                    onTap: () => CopyHelper.copy(context, s.effectiveBlNumber),
                                    child: Icon(Icons.copy, size: 13, color: AppTheme.textSecondaryOf(context)),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 4),
                              RouteTypeBadge(
                                isDirectRoute: s.isDirectRoute,
                                transshipmentCount: s.transshipmentCount,
                                hubNames: s.transshipmentHubNames,
                                isCompact: true,
                              ),
                            ],
                          ),
                        ),

                        // 2. Project Name / Cost Center
                        DataCell(
                          SizedBox(
                            width: 130,
                            child: Text(
                              s.effectiveProjectName,
                              style: TextStyle(fontSize: 12, fontWeight: FontWeight.w500, color: AppTheme.textPrimaryOf(context)),
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                        ),

                        // 3. Carrier Line & 1-Click Deep Link Button
                        DataCell(
                          Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              Text(s.shippingLineName ?? (isArabic ? 'خط غير محدد' : 'Unknown Line'), style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                              const SizedBox(height: 4),
                              AppButton(
                                label: isArabic ? 'فتح تتبع الخط الملاحي' : 'Carrier Portal',
                                icon: Icons.open_in_new,
                                variant: AppButtonVariant.outline,
                                size: AppButtonSize.small,
                                onPressed: () => CarrierDeepLinkResolver.openCarrierPortal(
                                  context,
                                  s.shippingLineName ?? '',
                                  s.effectiveBlNumber,
                                ),
                              ),
                            ],
                          ),
                        ),

                        // 4. Current Location Status
                        DataCell(
                          Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              const Icon(Icons.place_outlined, color: AppTheme.cobalt, size: 16),
                              const SizedBox(width: 6),
                              Text(s.effectiveLocationStatus, style: TextStyle(fontSize: 12, fontWeight: FontWeight.w500, color: AppTheme.textPrimaryOf(context))),
                            ],
                          ),
                        ),

                        // 5. Last Follow-up Date
                        DataCell(
                          Text(_formatDateTime(s.effectiveLastFollowUp), style: TextStyle(fontSize: 11, color: AppTheme.textSecondaryOf(context))),
                        ),

                        // 6. Next Follow-up Due (+3 days)
                        DataCell(
                          Text(_formatDateTime(s.effectiveNextFollowUp), style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: AppTheme.textPrimaryOf(context))),
                        ),

                        // 7. 72h SLA Status Badge
                        DataCell(_buildSlaBadge(s.slaStatus, isArabic)),

                        // 8. POD ETA & Delay Variance Badge
                        DataCell(
                          Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              Text(
                                _formatDate(s.effectivePodEta),
                                style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: AppTheme.cobalt),
                              ),
                              if (s.totalDelayDays > 0) ...[
                                const SizedBox(height: 3),
                                LegDelayBadge(delayDays: s.totalDelayDays, isCompact: true),
                              ],
                            ],
                          ),
                        ),

                        // 9. Estimated Site Delivery Date (+13 days) & Ripple Tag
                        DataCell(
                          Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              Text(
                                _formatDate(s.effectiveSiteDelivery),
                                style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: AppTheme.emerald),
                              ),
                              if (s.totalDelayDays > 0) ...[
                                const SizedBox(height: 2),
                                Text(
                                  isArabic ? 'ترحيل متتالي (+${s.totalDelayDays}ي)' : 'Ripple +${s.totalDelayDays}d',
                                  style: TextStyle(fontSize: secondaryFontSize, fontWeight: FontWeight.bold, color: AppTheme.crimson),
                                ),
                              ],
                            ],
                          ),
                        ),

                        // 10. Quick Actions: [تأكيد فوري] & [تسجيل تحديث]
                        DataCell(
                          Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              AppButton(
                                label: isArabic ? 'تأكيد فوري' : 'On-Schedule',
                                icon: Icons.check_circle_outline,
                                variant: AppButtonVariant.success,
                                size: AppButtonSize.small,
                                onPressed: onConfirmOnSchedule != null ? () => onConfirmOnSchedule!(s) : null,
                              ),
                              const SizedBox(width: 6),
                              AppButton(
                                label: isArabic ? 'تسجيل تحديث' : 'Update',
                                icon: Icons.edit_calendar_outlined,
                                variant: isSelected ? AppButtonVariant.primary : AppButtonVariant.secondary,
                                size: AppButtonSize.small,
                                onPressed: () {
                                  if (onSelectShipment != null) {
                                    onSelectShipment!(s);
                                  } else {
                                    onRecordFollowUp(s);
                                  }
                                },
                              ),
                            ],
                          ),
                        ),

                        // 11. Arrival Action: [تأكيد رسو السفينة]
                        DataCell(
                          isArrived
                              ? AppStatusBadge(
                                  label: isArabic ? 'رست بالميناء' : 'Berthed',
                                  severity: AppSeverity.info,
                                  icon: Icons.check,
                                )
                              : AppButton(
                                  label: isArabic ? 'تأكيد رسو السفينة' : 'Confirm Berthing',
                                  icon: Icons.anchor,
                                  variant: AppButtonVariant.success,
                                  size: AppButtonSize.small,
                                  onPressed: () => onConfirmArrival(s),
                                ),
                        ),
                      ],
                    );
                  }).toList(),
                ),
              ),
            );
          },
        ),
      ),
    );
  }
}

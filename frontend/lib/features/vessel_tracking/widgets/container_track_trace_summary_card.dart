import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../models/vessel_tracking_model.dart';
import 'route_type_badge.dart';
import 'site_delivery_formula_box.dart';
import 'transshipment_legs_card.dart';

/// 📦 بطاقة ملخص تتبع الحاوية ومراحل الترانزيت وحسبة الوصول لموقع المشروع
///
/// Top Container Summary Card with Route Type Badge (Direct vs. Indirect Transshipment),
/// Baseline vs. Recalculated Schedules, and Egyptian Site Delivery Formula Box.
/// Strictly maintains < 400 lines (target: 240-300 lines).
class ContainerTrackTraceSummaryCard extends StatelessWidget {
  final String importFileNumber;
  final String cargoCommodity;
  final String projectName;
  final String costCenterCode;
  final String importerCompanyName;
  final String shippingLine;
  final String billOfLading;
  final String containerNumber;
  final String isoType;
  final String latestMoveLocation;
  final DateTime? podEta;
  final DateTime? baselinePodEta;
  final bool isDirectRoute;
  final int transshipmentCount;
  final List<String> hubNames;
  final List<TransshipmentLegModel> legs;
  final int totalDelayDays;
  final VoidCallback? onTapImportFile;
  final VoidCallback? onConfirmArrival;
  final VoidCallback? onOpenCarrierTracker;
  final bool isConfirmingArrival;

  const ContainerTrackTraceSummaryCard({
    super.key,
    this.importFileNumber = 'IMP-2026-0001',
    this.cargoCommodity = 'PET RESIN',
    this.projectName = 'مشروع أبراج العاصمة الإدارية',
    this.costCenterCode = 'Cost Center #104',
    this.importerCompanyName = 'الشركة المصرية للصناعات',
    this.shippingLine = 'MSC Mediterranean Shipping',
    this.billOfLading = 'MEDU1298412',
    this.containerNumber = 'MSNU7490569',
    this.isoType = "40' HIGH CUBE",
    this.latestMoveLocation = 'ANTWERP, BE',
    this.podEta,
    this.baselinePodEta,
    this.isDirectRoute = true,
    this.transshipmentCount = 0,
    this.hubNames = const [],
    this.legs = const [],
    this.totalDelayDays = 0,
    this.onTapImportFile,
    this.onConfirmArrival,
    this.onOpenCarrierTracker,
    this.isConfirmingArrival = false,
  });

  /// Factory helper from [ShipmentTrackingModel]
  factory ContainerTrackTraceSummaryCard.fromShipment({
    Key? key,
    required ShipmentTrackingModel shipment,
    String? containerNumber,
    String? isoType,
    String? latestMoveLocation,
    String? projectName,
    String? costCenterCode,
    String? importerCompanyName,
    String? cargoCommodity,
    VoidCallback? onTapImportFile,
    VoidCallback? onConfirmArrival,
    VoidCallback? onOpenCarrierTracker,
    bool isConfirmingArrival = false,
  }) =>
      ContainerTrackTraceSummaryCard(
        key: key,
        importFileNumber: shipment.trackingCode.isNotEmpty
            ? shipment.trackingCode
            : 'IMP-${shipment.importFileId}',
        cargoCommodity: cargoCommodity ?? 'PET RESIN',
        projectName: projectName ?? 'مشروع أبراج العاصمة الإدارية',
        costCenterCode: costCenterCode ?? 'Cost Center #104',
        importerCompanyName: importerCompanyName ?? 'الشركة المصرية للصناعات',
        shippingLine: shipment.shippingLineName ?? 'MSC Mediterranean Shipping',
        billOfLading: shipment.voyageNumber ?? 'MEDU1298412',
        containerNumber: containerNumber ?? 'MSNU7490569',
        isoType: isoType ?? "40' HIGH CUBE",
        latestMoveLocation: latestMoveLocation ?? shipment.polPortName,
        podEta: shipment.effectivePodEta,
        baselinePodEta: shipment.effectiveBaselinePodEta,
        isDirectRoute: shipment.isDirectRoute,
        transshipmentCount: shipment.transshipmentCount,
        hubNames: shipment.transshipmentHubNames,
        legs: shipment.legs,
        totalDelayDays: shipment.totalDelayDays,
        onTapImportFile: onTapImportFile,
        onConfirmArrival: onConfirmArrival,
        onOpenCarrierTracker: onOpenCarrierTracker,
        isConfirmingArrival: isConfirmingArrival,
      );

  static String _formatDate(DateTime dt) =>
      '${dt.day.toString().padLeft(2, '0')}/${dt.month.toString().padLeft(2, '0')}/${dt.year}';

  @override
  Widget build(BuildContext context) {
    final isDark = AppTheme.isDark(context);
    final effectiveEta = podEta ?? DateTime(2026, 10, 25);

    return SelectionArea(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Container(
            decoration: AppTheme.cardDecorationOf(context),
            padding: const EdgeInsetsDirectional.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _buildHeaderRow(context, isDark),
                const SizedBox(height: 12),
                _buildSpecsBar(context, isDark, effectiveEta),
                const SizedBox(height: 14),
                SiteDeliveryFormulaBox(
                  effectiveEta: effectiveEta,
                  baselineEta: baselinePodEta,
                  totalDelayDays: totalDelayDays,
                ),
                const SizedBox(height: 16),
                _buildActionRow(),
              ],
            ),
          ),
          if (legs.isNotEmpty) ...[
            const SizedBox(height: 14),
            TransshipmentLegsCard(
              legs: legs,
              baselinePodEta: baselinePodEta,
              recalculatedPodEta: podEta,
              totalDelayDays: totalDelayDays,
            ),
          ],
        ],
      ),
    );
  }

  /// Section A: Multi-Entity Header Row with Route Type Badge
  Widget _buildHeaderRow(BuildContext context, bool isDark) {
    return Wrap(
      spacing: 10,
      runSpacing: 8,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        RouteTypeBadge(
          isDirectRoute: isDirectRoute,
          transshipmentCount: transshipmentCount,
          hubNames: hubNames,
        ),
        InkWell(
          onTap: onTapImportFile,
          borderRadius: BorderRadius.circular(AppTheme.radiusSm),
          child: Container(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 6),
            decoration: BoxDecoration(
              color: isDark ? AppTheme.cobaltMedium : AppTheme.cobaltLight,
              borderRadius: BorderRadius.circular(AppTheme.radiusSm),
              border: Border.all(color: AppTheme.cobaltBorder),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.folder_open, size: 16, color: AppTheme.cobalt),
                const SizedBox(width: 6),
                Text(
                  'ملف الشحنة: $importFileNumber ($cargoCommodity)',
                  style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.bold, color: AppTheme.cobalt),
                ),
              ],
            ),
          ),
        ),
        _buildChip(Icons.apartment, 'المشروع: $projectName ($costCenterCode)', isDark),
        _buildChip(Icons.business, 'الشركة المستوردة: $importerCompanyName', isDark),
        Container(
          padding: const EdgeInsetsDirectional.only(start: 10, end: 4, top: 3, bottom: 3),
          decoration: BoxDecoration(
            color: isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt,
            borderRadius: BorderRadius.circular(AppTheme.radiusSm),
            border: Border.all(color: isDark ? AppTheme.darkBorder : AppTheme.border),
          ),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.directions_boat_outlined, size: 16, color: AppTheme.cobalt),
              const SizedBox(width: 6),
              Text(
                'الخط الملاحي: $shippingLine (B/L: $billOfLading)',
                style: TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w600,
                  color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                ),
              ),
              const SizedBox(width: 4),
              IconButton(
                icon: const Icon(Icons.copy, size: 14),
                color: AppTheme.cobalt,
                tooltip: 'نسخ رقم البوليصة',
                padding: EdgeInsets.zero,
                constraints: const BoxConstraints(minWidth: 26, minHeight: 26),
                onPressed: () => CopyHelper.copy(context, billOfLading),
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _buildChip(IconData icon, String text, bool isDark) => Container(
        padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 6),
        decoration: BoxDecoration(
          color: isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt,
          borderRadius: BorderRadius.circular(AppTheme.radiusSm),
          border: Border.all(color: isDark ? AppTheme.darkBorder : AppTheme.border),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 16, color: isDark ? AppTheme.darkTextSecondary : AppTheme.charcoal),
            const SizedBox(width: 6),
            Text(text, style: TextStyle(fontSize: 12, color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal)),
          ],
        ),
      );

  /// Section B: Container Specs Bar
  Widget _buildSpecsBar(BuildContext context, bool isDark, DateTime eta) {
    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 14, vertical: 10),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt,
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(color: isDark ? AppTheme.darkBorder : AppTheme.border),
      ),
      child: Wrap(
        spacing: 16,
        runSpacing: 8,
        alignment: WrapAlignment.spaceBetween,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          InkWell(
            onTap: () => CopyHelper.copy(context, containerNumber),
            borderRadius: BorderRadius.circular(AppTheme.radiusSm),
            child: Container(
              padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
              decoration: BoxDecoration(
                color: isDark ? AppTheme.charcoalSurface : AppTheme.surface,
                borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                border: Border.all(color: isDark ? AppTheme.darkBorderLight : AppTheme.borderStrong),
              ),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Icon(Icons.inventory_2, size: 16, color: AppTheme.cobalt),
                  const SizedBox(width: 6),
                  Text(
                    containerNumber,
                    style: TextStyle(
                      fontWeight: FontWeight.bold,
                      fontSize: 13,
                      letterSpacing: 0.5,
                      color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                    ),
                  ),
                  const SizedBox(width: 6),
                  const Icon(Icons.copy, size: 13, color: AppTheme.cobalt),
                ],
              ),
            ),
          ),
          _buildSpecItem(Icons.description_outlined, isoType, isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal),
          _buildSpecItem(Icons.location_on_outlined, latestMoveLocation, isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal, iconColor: AppTheme.crimson),
          Container(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 4),
            decoration: BoxDecoration(
              color: isDark ? AppTheme.emeraldLight : AppTheme.successBackground,
              borderRadius: BorderRadius.circular(AppTheme.radiusSm),
              border: Border.all(color: AppTheme.emeraldBorder),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.timer_outlined, size: 16, color: AppTheme.wcagEmerald),
                const SizedBox(width: 6),
                Text(
                  'وصول الميناء (ETA): ${_formatDate(eta)}',
                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12.5, color: AppTheme.wcagEmerald),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildSpecItem(IconData icon, String text, Color textColor, {Color? iconColor}) => Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 16, color: iconColor ?? AppTheme.charcoal),
          const SizedBox(width: 6),
          Text(text, style: TextStyle(fontWeight: FontWeight.w600, fontSize: 12.5, color: textColor)),
        ],
      );

  /// Section D: Procedural Actions
  Widget _buildActionRow() {
    return Wrap(
      spacing: 12,
      runSpacing: 8,
      alignment: WrapAlignment.end,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        AppButton(
          label: 'تتبع الحاوية لدى الخط الملاحي',
          variant: AppButtonVariant.outline,
          icon: Icons.open_in_new,
          onPressed: onOpenCarrierTracker,
        ),
        AppButton(
          label: 'تأكيد رسو وتفريغ السفينة',
          variant: AppButtonVariant.primary,
          icon: Icons.directions_boat,
          isLoading: isConfirmingArrival,
          onPressed: onConfirmArrival,
        ),
      ],
    );
  }
}

import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/utils/container_requirement_engine.dart';
import '../../../core/widgets/widgets.dart';
import '../models/cbm_calculator_model.dart';

/// Live results summary metrics header reflecting stacking and loss-of-height penalties.
class CbmResultsSummaryHeader extends StatelessWidget {
  final List<CBMItemModel> items;
  final String shipmentMode;
  final bool isStackable;

  const CbmResultsSummaryHeader({
    super.key,
    required this.items,
    required this.shipmentMode,
    required this.isStackable,
  });

  Widget _buildResultCardItem(
    BuildContext context,
    String title,
    String value,
    IconData icon,
    Color color, {
    String? subtitle,
  }) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    return Card(
      elevation: 2,
      color: isDark ? AppTheme.darkCardBackground : AppTheme.white,
      child: Padding(
        padding: const EdgeInsetsDirectional.all(12),
        child: Row(
          children: [
            Container(
              padding: const EdgeInsetsDirectional.all(10),
              decoration: BoxDecoration(color: color.withValues(alpha: 0.1), borderRadius: BorderRadius.circular(8)),
              child: Icon(icon, color: color, size: 24),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    style: TextStyle(
                      fontSize: 11,
                      color: isDark ? AppTheme.darkTextSecondary : AppTheme.textMuted,
                      fontWeight: FontWeight.bold,
                    ),
                    overflow: TextOverflow.ellipsis,
                  ),
                  const SizedBox(height: 2),
                  CopyableText(
                    value,
                    style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: color),
                    overflow: TextOverflow.ellipsis,
                  ),
                  if (subtitle != null) ...[
                    const SizedBox(height: 2),
                    CopyableText(
                      subtitle,
                      style: TextStyle(fontSize: 10, color: isDark ? AppTheme.darkTextSecondary : AppTheme.charcoal),
                      overflow: TextOverflow.ellipsis,
                    ),
                  ],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';

    double totalPhysicalCbm = 0.0;
    double totalGrossWt = 0.0;
    double totalNetWt = 0.0;
    double totalFloorAreaM2 = 0.0;
    double totalBilledCbm = 0.0;
    double totalStandardVolumetricWt = 0.0;
    bool hasNonStackable = !isStackable;

    for (final item in items) {
      final effectiveStackable = isStackable ? item.isStackable : false;
      if (!effectiveStackable) {
        hasNonStackable = true;
      }

      final out = ContainerRequirementEngine.calculateCargoLineOutputs(
        lengthM: item.lengthM,
        widthM: item.widthM,
        heightM: item.heightM,
        quantity: item.quantity,
        grossWeightPerUnitKg: item.grossWeightPerUnitKg,
        netWeightPerUnitKg: item.netWeightPerUnitKg,
        isStackable: effectiveStackable,
        shipmentMode: shipmentMode,
      );

      totalPhysicalCbm += out.physicalCbm;
      totalFloorAreaM2 += out.floorAreaM2;
      totalGrossWt += out.grossWeight;
      totalNetWt += out.netWeight;
      totalBilledCbm += out.billedCbm;
      totalStandardVolumetricWt += out.physicalCbm * kAirVolumetricKgPerCbm;
    }

    final double totalLossOfHeightCbm = math.max(0.0, totalBilledCbm - totalPhysicalCbm);
    final double standardAirChargeableWt = math.max(totalGrossWt, totalStandardVolumetricWt);
    final double effectiveAirVolumetricWt = totalBilledCbm * kAirVolumetricKgPerCbm;
    final double effectiveAirChargeableWt = math.max(totalGrossWt, effectiveAirVolumetricWt);
    final double airPenaltyKg = math.max(0.0, effectiveAirChargeableWt - standardAirChargeableWt);

    final totalLdm = ContainerRequirementEngine.calculateLdm(floorAreaM2: totalFloorAreaM2);
    final totalRevenueTon = ContainerRequirementEngine.calculateOceanRevenueTon(
      chargeableCbm: totalBilledCbm,
      totalGrossWeightKg: totalGrossWt,
    );

    final dualRec = ContainerRequirementEngine.calculateBoth(totalCbm: totalPhysicalCbm, totalWeightKg: totalGrossWt);
    final containerRec = isStackable ? dualRec.stackableResult : dualRec.nonStackableResult;
    final modeRec = dualRec.modeRecommendation;

    String recMethod = isArabic ? modeRec.recommendedModeAr : modeRec.recommendedMode;
    String recContainer = isArabic ? modeRec.reasonAr : modeRec.reasonEn;
    if (totalPhysicalCbm >= 15.0) {
      recContainer = isArabic ? containerRec.recommendationSummary : containerRec.recommendationSummaryEn;
    }

    return SelectionArea(
      child: LayoutBuilder(
        builder: (context, constraints) {
          final cards = [
            _buildResultCardItem(
              context,
              l.totalCbmVolumeMetric,
              '${totalPhysicalCbm.toStringAsFixed(4)} m³',
              Icons.view_in_ar,
              AppTheme.orange,
              subtitle: '${isArabic ? "المساحة الأرضية" : "Floor Area"}: ${totalFloorAreaM2.toStringAsFixed(2)} m²',
            ),
            if (hasNonStackable && totalLossOfHeightCbm > 0.0001)
              _buildResultCardItem(
                context,
                isArabic ? 'الحجم المحاسبي' : 'Billed Volume',
                '${totalBilledCbm.toStringAsFixed(3)} m³',
                Icons.vertical_align_top,
                AppTheme.wcagOrange,
                subtitle: '+${totalLossOfHeightCbm.toStringAsFixed(3)} m³ ${isArabic ? "فراغ رأسي غير قابل للرص" : "loss of height penalty"}',
              ),
            if (shipmentMode == 'sea') ...[
              _buildResultCardItem(
                context,
                isArabic ? 'طن الإيراد' : 'Revenue Ton',
                '${totalRevenueTon.toStringAsFixed(3)} RT',
                Icons.waves,
                AppTheme.cobalt,
                subtitle: totalRevenueTon > totalBilledCbm
                    ? (isArabic ? 'محاسبة بالوزن الفعلي' : 'Billed by gross weight')
                    : (isArabic ? 'محاسبة بالحجم التكعيبي' : 'Billed by volume'),
              ),
              _buildResultCardItem(
                context,
                l.netWeightMetric,
                '${totalNetWt.toStringAsFixed(1)} KG',
                Icons.fitness_center_outlined,
                AppTheme.wcagEmerald,
                subtitle: '${(totalNetWt / 1000.0).toStringAsFixed(3)} ${isArabic ? "طن متري" : "Metric Ton"}',
              ),
              _buildResultCardItem(
                context,
                l.grossWeightMetric,
                '${totalGrossWt.toStringAsFixed(1)} KG',
                Icons.scale,
                AppTheme.emerald,
                subtitle: '${(totalGrossWt / 1000.0).toStringAsFixed(3)} ${isArabic ? "طن متري" : "Metric Ton"}',
              ),
            ] else if (shipmentMode == 'road') ...[
              _buildResultCardItem(
                context,
                isArabic ? 'أمتار التحميل' : 'Loading Meters',
                '${totalLdm.toStringAsFixed(2)} LDM',
                Icons.local_shipping,
                AppTheme.emerald,
                subtitle: '${(totalLdm / kStandardTrailerMaxLdm * 100).toStringAsFixed(1)}% ${isArabic ? "من حمولة التريلا القياسية" : "of standard trailer"}',
              ),
              _buildResultCardItem(
                context,
                isArabic ? 'المساحة الأرضية' : 'Floor Footprint',
                '${totalFloorAreaM2.toStringAsFixed(2)} m²',
                Icons.square_foot,
                AppTheme.cobalt,
                subtitle: isArabic ? 'عرض التريلا القياسي 2.40م' : 'Based on 2.40m trailer width',
              ),
              _buildResultCardItem(
                context,
                l.netWeightMetric,
                '${totalNetWt.toStringAsFixed(1)} KG',
                Icons.fitness_center_outlined,
                AppTheme.wcagEmerald,
                subtitle: '${(totalNetWt / 1000.0).toStringAsFixed(3)} ${isArabic ? "طن متري" : "Metric Ton"}',
              ),
              _buildResultCardItem(
                context,
                l.grossWeightMetric,
                '${totalGrossWt.toStringAsFixed(1)} KG',
                Icons.scale,
                AppTheme.orange,
                subtitle: '${(totalGrossWt / 1000.0).toStringAsFixed(3)} ${isArabic ? "طن متري" : "Metric Ton"}',
              ),
            ] else if (shipmentMode == 'air') ...[
              _buildResultCardItem(
                context,
                l.airChargeableWtMetric,
                '${effectiveAirChargeableWt.toStringAsFixed(2)} KG',
                Icons.airplanemode_active,
                AppTheme.cobalt,
                subtitle: '${l.volumetricWeight}: ${effectiveAirVolumetricWt.toStringAsFixed(2)} kg',
              ),
              if (hasNonStackable && airPenaltyKg > 0.01)
                _buildResultCardItem(
                  context,
                  isArabic ? 'غرامة الارتفاع الجوي' : 'Air Height Penalty',
                  '+${airPenaltyKg.toStringAsFixed(1)} KG',
                  Icons.flight_takeoff,
                  AppTheme.wcagOrange,
                  subtitle: '+${totalLossOfHeightCbm.toStringAsFixed(3)} m³ ${isArabic ? "خلوص جوي 1.60م" : "1.60m air clearance"}',
                ),
              _buildResultCardItem(
                context,
                l.netWeightMetric,
                '${totalNetWt.toStringAsFixed(2)} KG',
                Icons.fitness_center_outlined,
                AppTheme.wcagEmerald,
                subtitle: '${(totalNetWt / 1000.0).toStringAsFixed(3)} ${isArabic ? "طن متري" : "Metric Ton"}',
              ),
              _buildResultCardItem(
                context,
                l.grossWeightMetric,
                '${totalGrossWt.toStringAsFixed(2)} KG',
                Icons.scale,
                AppTheme.emerald,
                subtitle: '${(totalGrossWt / 1000.0).toStringAsFixed(3)} ${isArabic ? "طن متري" : "Metric Ton"}',
              ),
            ],
            _buildResultCardItem(
              context,
              l.recommendedShippingMetric,
              recMethod,
              Icons.directions_boat,
              modeRec.isAirSuggested ? AppTheme.cobalt : (modeRec.isLclSuggested ? AppTheme.wcagOrange : AppTheme.cobalt),
              subtitle: recContainer,
            ),
          ];

          if (constraints.maxWidth > 950) {
            return Row(
              children: cards.map((c) => Expanded(child: Padding(padding: const EdgeInsetsDirectional.only(end: 8), child: c))).toList(),
            );
          } else if (constraints.maxWidth > 550) {
            return Wrap(
              spacing: 8,
              runSpacing: 8,
              children: cards.map((c) => SizedBox(width: (constraints.maxWidth - 8) / 2, child: c)).toList(),
            );
          } else {
            return Wrap(
              spacing: 8,
              runSpacing: 8,
              children: cards.map((c) => SizedBox(width: constraints.maxWidth, child: c)).toList(),
            );
          }
        },
      ),
    );
  }
}

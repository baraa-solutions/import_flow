import 'dart:math' as math;
import 'package:flutter/material.dart';

import '../../../../../../core/constants/cargo_constants.dart';
import '../../../../../../core/localization/app_localizations.dart';
import '../../../../../../core/theme/app_theme.dart';
import '../../../../../../core/utils/container_requirement_engine.dart';
import '../../../models/purchase_order_model.dart';
import '../po_form_extractor.dart';

/// Metrics summary pill (Volume, Gross Weight, Air Chargeable, Floor Footprint & Stacking penalty).
class PackingItemMetricsPill extends StatelessWidget {
  final PackingListItemModel p;
  final AppLocalizations l;
  final bool? isArabic;

  const PackingItemMetricsPill({
    super.key,
    required this.p,
    required this.l,
    this.isArabic,
  });

  @override
  Widget build(BuildContext context) {
    final isAr = isArabic ?? (Localizations.maybeLocaleOf(context)?.languageCode == 'ar');
    final double floorAreaM2 = p.lengthM > 0 && p.widthM > 0
        ? (p.lengthM * p.widthM * p.qtyPkg)
        : ((p.lengthCm * p.widthCm * p.qtyPkg) / 10000.0);
    final double physicalCbm = p.calculatedCbm;

    final double billedCbm = !p.isStackable
        ? ContainerRequirementEngine.calculateLclChargeableCbm(
            physicalCbm: physicalCbm,
            floorAreaM2: floorAreaM2,
            isStackable: false,
          )
        : physicalCbm;
    final double penaltyCbm = math.max(0.0, billedCbm - physicalCbm);

    final double effectiveAirCbm = !p.isStackable
        ? math.max(physicalCbm, floorAreaM2 * 1.60)
        : physicalCbm;
    final double airChargeableKg = math.max(
      p.computedTotalGrossWeightKg,
      effectiveAirCbm * kAirVolumetricKgPerCbm,
    );

    return SelectionArea(
      child: Container(
        padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 5),
        decoration: BoxDecoration(
          color: !p.isStackable ? AppTheme.warningBackground : AppTheme.white,
          borderRadius: BorderRadius.circular(6),
          border: Border.all(
            color: !p.isStackable ? AppTheme.orange : AppTheme.cobaltBorder,
            width: !p.isStackable ? 1.2 : 1.0,
          ),
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            FittedBox(
              fit: BoxFit.scaleDown,
              alignment: AlignmentDirectional.centerStart,
              child: Row(
                children: [
                  _MetricItem(
                    label: l.totalVolumePill,
                    value: '${physicalCbm.toStringAsFixed(4)} m³',
                    color: AppTheme.orange,
                  ),
                  const SizedBox(width: 8),
                  _MetricItem(
                    label: isAr ? 'المساحة' : 'Floor Area',
                    value: '${floorAreaM2.toStringAsFixed(2)} m²',
                    color: AppTheme.cobalt,
                  ),
                  const SizedBox(width: 8),
                  _MetricItem(
                    label: l.totalGrossWeightPill,
                    value: '${PoFormExtractor.formatDecimalInput(p.computedTotalGrossWeightKg)} kg',
                    color: AppTheme.cobalt,
                  ),
                  const SizedBox(width: 8),
                  _MetricItem(
                    label: l.airChargeablePill,
                    value: '${PoFormExtractor.formatDecimalInput(airChargeableKg)} kg',
                    color: !p.isStackable ? AppTheme.wcagOrange : AppTheme.cobalt,
                  ),
                ],
              ),
            ),
            if (!p.isStackable) ...[
              const SizedBox(height: 4),
              FittedBox(
                fit: BoxFit.scaleDown,
                alignment: AlignmentDirectional.centerStart,
                child: Row(
                  children: [
                    Container(
                      padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 2),
                      decoration: BoxDecoration(
                        color: AppTheme.orangeLight,
                        borderRadius: BorderRadius.circular(4),
                        border: Border.all(color: AppTheme.orange),
                      ),
                      child: Text(
                        isAr ? '🚫 أرضي فقط (Z=0)' : '🚫 Floor-Only (Z=0)',
                        style: const TextStyle(
                          fontSize: 10,
                          fontWeight: FontWeight.bold,
                          color: AppTheme.wcagOrange,
                        ),
                      ),
                    ),
                    const SizedBox(width: 6),
                    Container(
                      padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 2),
                      decoration: BoxDecoration(
                        color: AppTheme.orangeLight,
                        borderRadius: BorderRadius.circular(4),
                        border: Border.all(color: AppTheme.orange),
                      ),
                      child: Text(
                        '${isAr ? 'حجم الفوترة LCL' : 'Billed CBM'}: ${billedCbm.toStringAsFixed(4)} m³'
                        '${penaltyCbm > 0.0001 ? ' (+${penaltyCbm.toStringAsFixed(3)} m³)' : ''}',
                        style: const TextStyle(
                          fontSize: 10,
                          fontWeight: FontWeight.bold,
                          color: AppTheme.wcagOrange,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _MetricItem extends StatelessWidget {
  final String label;
  final String value;
  final Color color;

  const _MetricItem({
    required this.label,
    required this.value,
    required this.color,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: const TextStyle(fontSize: 9, color: AppTheme.textMuted)),
        Text(
          value,
          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11, color: color),
        ),
      ],
    );
  }
}

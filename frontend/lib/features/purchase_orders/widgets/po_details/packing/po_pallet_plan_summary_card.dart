import 'dart:math' as math;
import 'package:flutter/material.dart';

import '../../../../../core/theme/app_theme.dart';
import '../../../../../core/utils/container_requirement_engine.dart';
import '../../../models/purchase_order_model.dart';
import '../po_resolved_metrics.dart';

/// Summary card displaying Total Floor Footprint, Billed CBM, and Non-Stackable Loss-of-Height penalty (< 200 lines).
class PoPalletPlanSummaryCard extends StatelessWidget {
  final POResolvedMetrics metrics;
  final List<PackingListItemModel>? packingListItems;
  final List<PalletPlanItemModel>? palletPlanItems;

  const PoPalletPlanSummaryCard({
    super.key,
    required this.metrics,
    this.packingListItems,
    this.palletPlanItems,
  });

  @override
  Widget build(BuildContext context) {
    final isAr = Localizations.maybeLocaleOf(context)?.languageCode == 'ar';
    final isDark = Theme.of(context).brightness == Brightness.dark;

    double totalFloorM2 = 0.0, totalPhysCbm = 0.0, totalBilledCbm = 0.0;
    bool hasNonStackable = false;

    if (palletPlanItems != null && palletPlanItems!.isNotEmpty) {
      for (final pal in palletPlanItems!) {
        final floor = (pal.lengthCm * pal.widthCm * pal.palletCount) / 10000.0;
        final cbm = pal.calculatedCbm > 0 ? pal.calculatedCbm : (pal.lengthCm * pal.widthCm * pal.heightCm / 1000000.0) * pal.palletCount;
        final billed = ContainerRequirementEngine.calculateLclChargeableCbm(physicalCbm: cbm, floorAreaM2: floor, isStackable: pal.isStackable);
        totalFloorM2 += floor; totalPhysCbm += cbm; totalBilledCbm += billed;
        if (!pal.isStackable) hasNonStackable = true;
      }
    } else {
      final items = packingListItems ?? metrics.resolvedPoItems.expand((r) => r.matchedPackingItems).toSet().toList();
      for (final pl in items) {
        final floor = pl.lengthM > 0 && pl.widthM > 0 ? (pl.lengthM * pl.widthM * pl.qtyPkg) : ((pl.lengthCm * pl.widthCm * pl.qtyPkg) / 10000.0);
        final cbm = pl.calculatedCbm > 0 ? pl.calculatedCbm : pl.totalCbm;
        final billed = ContainerRequirementEngine.calculateLclChargeableCbm(physicalCbm: cbm, floorAreaM2: floor, isStackable: pl.isStackable);
        totalFloorM2 += floor; totalPhysCbm += cbm; totalBilledCbm += billed;
        if (!pl.isStackable) hasNonStackable = true;
      }
    }

    if (totalFloorM2 <= 0 && totalPhysCbm <= 0) return const SizedBox.shrink();

    final penalty = math.max(0.0, totalBilledCbm - totalPhysCbm);
    final ldm = ContainerRequirementEngine.calculateLdm(floorAreaM2: totalFloorM2);

    return SelectionArea(
      child: Container(
        padding: const EdgeInsetsDirectional.all(12),
        margin: const EdgeInsetsDirectional.only(bottom: 14),
        decoration: BoxDecoration(
          color: hasNonStackable ? (isDark ? AppTheme.darkCardBackground : AppTheme.warningBackground) : (isDark ? AppTheme.darkCardBackground : AppTheme.charcoalSurface),
          borderRadius: BorderRadius.circular(8),
          border: Border.all(color: hasNonStackable ? AppTheme.orange : (isDark ? AppTheme.darkBorder : AppTheme.cloudWhite), width: hasNonStackable ? 1.2 : 1.0),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(Icons.view_in_ar_rounded, color: AppTheme.cobalt, size: 20),
                const SizedBox(width: 8),
                Text(isAr ? 'تحليل المساحة الأرضية والفوترة' : 'Floor Footprint & Billing Analysis', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal)),
                const Spacer(),
                if (hasNonStackable)
                  Container(
                    padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 3),
                    decoration: BoxDecoration(color: AppTheme.orangeLight, borderRadius: BorderRadius.circular(12), border: Border.all(color: AppTheme.orange)),
                    child: Text(isAr ? '🚫 أرضي فقط (Z=0)' : '🚫 Floor-Only (Z=0)', style: const TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: AppTheme.wcagOrange)),
                  ),
              ],
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(child: _tile(isAr ? 'المساحة الأرضية' : 'Total Floor Footprint', '${totalFloorM2.toStringAsFixed(2)} m²', '${ldm.toStringAsFixed(2)} LDM', AppTheme.cobalt, isDark)),
                const SizedBox(width: 8),
                Expanded(child: _tile(isAr ? 'الحجم الفعلي' : 'Physical Volume', '${totalPhysCbm.toStringAsFixed(3)} m³', null, AppTheme.orange, isDark)),
                const SizedBox(width: 8),
                Expanded(child: _tile(isAr ? 'حجم الفوترة المحتسب' : 'Total Billed CBM', '${totalBilledCbm.toStringAsFixed(3)} m³', null, hasNonStackable ? AppTheme.wcagOrange : AppTheme.cobalt, isDark)),
                if (hasNonStackable && penalty > 0.0001) ...[
                  const SizedBox(width: 8),
                  Expanded(child: _tile(isAr ? 'فقدان الارتفاع (عدم الرص)' : 'Loss of Height Penalty', '+${penalty.toStringAsFixed(3)} m³', null, AppTheme.crimson, isDark)),
                ],
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _tile(String label, String value, String? sub, Color color, bool isDark) {
    return Container(
      padding: const EdgeInsetsDirectional.all(8),
      decoration: BoxDecoration(color: isDark ? AppTheme.darkSurface : AppTheme.white, borderRadius: BorderRadius.circular(6), border: Border.all(color: isDark ? AppTheme.darkBorder : AppTheme.cloudWhite)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: const TextStyle(fontSize: 10, color: AppTheme.textMuted)),
          const SizedBox(height: 2),
          Text(value, style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12, color: color)),
          if (sub != null) Text(sub, style: const TextStyle(fontSize: 9, color: AppTheme.textMuted)),
        ],
      ),
    );
  }
}

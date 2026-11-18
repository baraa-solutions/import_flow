import 'package:flutter/material.dart';

import '../../../../../core/localization/app_localizations.dart';
import '../../../../../core/theme/app_theme.dart';
import '../../../../../core/utils/container_requirement_engine.dart';
import '../../../../../core/widgets/copyable_data_helper.dart';
import '../../../models/cbm_calculator_model.dart';

/// Computed badge cell displaying physical CBM, billed CBM, loss-of-height penalty, and weights.
class CbmRowComputedBadgeCell extends StatelessWidget {
  final CBMItemModel item;
  final String shipmentMode;

  const CbmRowComputedBadgeCell({
    super.key,
    required this.item,
    required this.shipmentMode,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';

    final out = ContainerRequirementEngine.calculateCargoLineOutputs(
      lengthM: item.lengthM,
      widthM: item.widthM,
      heightM: item.heightM,
      quantity: item.quantity,
      grossWeightPerUnitKg: item.grossWeightPerUnitKg,
      netWeightPerUnitKg: item.netWeightPerUnitKg,
      isStackable: item.isStackable,
      shipmentMode: shipmentMode,
    );

    final hasLoss = !item.isStackable && out.lossOfHeightPenalty > 0.0001;

    return SizedBox(
      width: 165,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          CopyableText(
            '${l.cbmRowLineCbm}: ${out.physicalCbm.toStringAsFixed(4)} m³',
            style: const TextStyle(fontWeight: FontWeight.bold, color: AppTheme.orange, fontSize: 12),
          ),
          if (hasLoss) ...[
            const SizedBox(height: 1),
            Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Flexible(
                  child: CopyableText(
                    '${isArabic ? "المحاسبي" : "Billed"}: ${out.billedCbm.toStringAsFixed(3)} m³',
                    style: const TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: AppTheme.wcagOrange),
                  ),
                ),
                const SizedBox(width: 3),
                Container(
                  padding: const EdgeInsetsDirectional.symmetric(horizontal: 3, vertical: 1),
                  decoration: BoxDecoration(
                    color: AppTheme.wcagOrange.withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(3),
                  ),
                  child: Text(
                    '+${out.lossOfHeightPenalty.toStringAsFixed(2)}',
                    style: const TextStyle(fontSize: 9, fontWeight: FontWeight.bold, color: AppTheme.wcagOrange),
                  ),
                ),
              ],
            ),
          ],
          CopyableText(
            '${isArabic ? "صافي" : "Net"}: ${out.netWeight.toStringAsFixed(1)} kg | ${isArabic ? "قائم" : "Gross"}: ${out.grossWeight.toStringAsFixed(1)} kg',
            style: const TextStyle(fontSize: 9.5, color: AppTheme.textMuted),
          ),
          CopyableText(
            '${isArabic ? "المساحة" : "Area"}: ${out.floorAreaM2.toStringAsFixed(2)} m²',
            style: const TextStyle(fontSize: 9.5, color: AppTheme.textMuted),
          ),
          if (shipmentMode == 'air') ...[
            CopyableText(
              '${isArabic ? "الوزن المحاسبي" : "Chg Wt"}: ${out.airChargeableWt.toStringAsFixed(1)} kg',
              style: const TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: AppTheme.cobalt),
            ),
          ] else if (shipmentMode == 'road') ...[
            CopyableText(
              '${out.ldm.toStringAsFixed(2)} LDM',
              style: const TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: AppTheme.emerald),
            ),
          ],
        ],
      ),
    );
  }
}

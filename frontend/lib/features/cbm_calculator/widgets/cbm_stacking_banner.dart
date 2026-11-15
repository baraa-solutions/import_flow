import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/utils/container_requirement_engine.dart';
import '../../../core/widgets/widgets.dart';
import '../models/cbm_calculator_model.dart';

/// Stacking instructions banner reflecting single or mixed cargo stacking states.
class CbmStackingBanner extends StatelessWidget {
  final bool isStackable;
  final ValueChanged<bool> onStackableChanged;
  final VoidCallback onCompareContainers;
  final VoidCallback onVisualLoadPlan;
  final ContainerDualRecommendationResult dualRec;
  final List<CBMItemModel>? items;

  const CbmStackingBanner({
    super.key,
    required this.isStackable,
    required this.onStackableChanged,
    required this.onCompareContainers,
    required this.onVisualLoadPlan,
    required this.dualRec,
    this.items,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    final modeRec = dualRec.modeRecommendation;

    final hasItems = items != null && items!.isNotEmpty;
    final int stackCount = hasItems ? items!.where((i) => i.isStackable).length : 0;
    final int nonStackCount = hasItems ? items!.where((i) => !i.isStackable).length : 0;
    final bool isMixed = hasItems && stackCount > 0 && nonStackCount > 0;

    final Color bgColor = modeRec.isAirSuggested
        ? (isDark ? AppTheme.cobalt.withValues(alpha: 0.15) : AppTheme.cobaltLight)
        : (modeRec.isLclSuggested
            ? (isDark ? AppTheme.orange.withValues(alpha: 0.15) : AppTheme.orangeLight)
            : AppTheme.cobalt.withValues(alpha: isDark ? 0.15 : 0.08));
    final Color borderColor = modeRec.isAirSuggested
        ? AppTheme.cobaltBorder
        : (modeRec.isLclSuggested ? AppTheme.orange : AppTheme.cobalt.withValues(alpha: 0.3));

    return SelectionArea(
      child: Container(
        padding: const EdgeInsetsDirectional.symmetric(horizontal: 14, vertical: 10),
        decoration: BoxDecoration(color: bgColor, borderRadius: BorderRadius.circular(8), border: Border.all(color: borderColor)),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Wrap(
              alignment: WrapAlignment.spaceBetween,
              crossAxisAlignment: WrapCrossAlignment.center,
              spacing: 12,
              runSpacing: 8,
              children: [
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    const Icon(Icons.inventory_2, color: AppTheme.cobalt, size: 22),
                    const SizedBox(width: 4),
                    Text(l.cargoStackingInstructions, style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal)),
                    const SizedBox(width: 4),
                    ChoiceChip(
                      label: Text(l.stackableOption),
                      selected: isStackable,
                      selectedColor: AppTheme.cobalt,
                      labelStyle: TextStyle(color: isStackable ? AppTheme.white : (isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal), fontWeight: FontWeight.bold, fontSize: 11),
                      onSelected: (val) => onStackableChanged(true),
                    ),
                    ChoiceChip(
                      label: Text(l.nonStackableOption),
                      selected: !isStackable,
                      selectedColor: AppTheme.wcagOrange,
                      labelStyle: TextStyle(color: !isStackable ? AppTheme.white : (isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal), fontWeight: FontWeight.bold, fontSize: 11),
                      onSelected: (val) => onStackableChanged(false),
                    ),
                    if (isMixed)
                      Container(
                        padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
                        decoration: BoxDecoration(
                          color: AppTheme.wcagOrange.withValues(alpha: 0.12),
                          borderRadius: BorderRadius.circular(6),
                          border: Border.all(color: AppTheme.wcagOrange.withValues(alpha: 0.5)),
                        ),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            const Icon(Icons.call_split, size: 14, color: AppTheme.wcagOrange),
                            const SizedBox(width: 4),
                            Text(
                              isArabic ? 'بضاعة مختلطة الرص ($stackCount قابل / $nonStackCount غير قابل)' : 'Mixed Stacking ($stackCount stackable / $nonStackCount non-stackable)',
                              style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: AppTheme.wcagOrange),
                            ),
                          ],
                        ),
                      ),
                  ],
                ),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    AppButton(label: l.compareContainersMatrix, icon: Icons.table_chart, variant: AppButtonVariant.primary, size: AppButtonSize.small, onPressed: onCompareContainers),
                    AppButton(label: l.visualLoadPlanSimulator, icon: Icons.view_in_ar, variant: AppButtonVariant.success, size: AppButtonSize.small, onPressed: onVisualLoadPlan),
                  ],
                ),
              ],
            ),
            const SizedBox(height: 6),
            Container(
              padding: const EdgeInsetsDirectional.all(8),
              decoration: BoxDecoration(
                color: isDark ? AppTheme.darkCardBackground : AppTheme.white,
                borderRadius: BorderRadius.circular(6),
                border: Border.all(color: isDark ? AppTheme.darkBorder : AppTheme.cloudWhite),
              ),
              child: Row(
                children: [
                  Icon(
                    modeRec.isAirSuggested ? Icons.airplanemode_active : (modeRec.isLclSuggested ? Icons.inventory : Icons.directions_boat),
                    color: modeRec.isAirSuggested ? AppTheme.cobalt : (modeRec.isLclSuggested ? AppTheme.wcagOrange : AppTheme.cobalt),
                    size: 18,
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      isArabic ? modeRec.reasonAr : modeRec.reasonEn,
                      style: TextStyle(
                        fontSize: 11,
                        fontWeight: FontWeight.bold,
                        color: modeRec.isAirSuggested ? AppTheme.wcagCobalt : (modeRec.isLclSuggested ? AppTheme.wcagOrange : AppTheme.charcoal),
                      ),
                    ),
                  ),
                ],
              ),
            ),
            if (isMixed) ...[
              const SizedBox(height: 6),
              Container(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 6),
                decoration: BoxDecoration(
                  color: isDark ? AppTheme.darkElevatedSurface : AppTheme.cloudWhite,
                  borderRadius: BorderRadius.circular(6),
                  border: Border.all(color: isDark ? AppTheme.darkBorder : AppTheme.border),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.info_outline, size: 16, color: AppTheme.cobalt),
                    const SizedBox(width: 6),
                    Expanded(
                      child: Text(
                        isArabic
                            ? 'ملاحظة: الشحنة تتضمن بنوداً مختلطة الرص؛ يتم احتساب غرامة فقد الارتفاع للبضائع غير القابلة للرص فقط.'
                            : 'Note: Shipment contains mixed stacking items; loss-of-height penalty applies only to non-stackable lines.',
                        style: TextStyle(fontSize: 11, color: isDark ? AppTheme.darkTextSecondary : AppTheme.charcoal),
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

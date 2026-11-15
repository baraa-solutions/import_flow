import 'package:flutter/material.dart';

import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/core/utils/container_requirement_engine.dart';
import 'package:frontend/core/widgets/widgets.dart';

import '../../purchase_orders/models/purchase_order_model.dart';
import 'evaluator/acid_compliance_feasibility_banner.dart';
import 'evaluator/postal_savings_breakdown_card.dart';

/// Card showing container calculation engine, stacking options, and recommendations
class ShippingScenarioContainerEngineCard extends StatelessWidget {
  final double totalCargoCbm;
  final double totalCargoWeightKg;
  final double totalCargoValueUsd;
  final double totalFloorAreaM2;
  final double totalLdm;
  final double oceanRevenueTon;
  final double lclChargeableCbm;
  final int linkedPlCount;
  final List<PurchaseOrderModel> filteredPOs;
  final bool hasExplicitPackingList;
  final bool hasNonStackableItems;
  final bool isStackable;
  final ValueChanged<bool> onStackableChanged;
  final ContainerRecommendationResult containerRec;
  final ContainerDualRecommendationResult dualRec;
  final VoidCallback onShowContainerComparison;
  final VoidCallback onShowVisualLoadPlan;

  const ShippingScenarioContainerEngineCard({
    super.key,
    required this.totalCargoCbm,
    required this.totalCargoWeightKg,
    required this.totalCargoValueUsd,
    required this.totalFloorAreaM2,
    required this.totalLdm,
    required this.oceanRevenueTon,
    required this.lclChargeableCbm,
    required this.linkedPlCount,
    required this.filteredPOs,
    required this.hasExplicitPackingList,
    required this.hasNonStackableItems,
    required this.isStackable,
    required this.onStackableChanged,
    required this.containerRec,
    required this.dualRec,
    required this.onShowContainerComparison,
    required this.onShowVisualLoadPlan,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Container(
          padding: const EdgeInsetsDirectional.all(12),
          decoration: BoxDecoration(
            color: AppTheme.cobaltLight.withValues(alpha: 0.6),
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: AppTheme.cobaltBorder),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  const Icon(Icons.inventory_2, color: AppTheme.cobalt, size: 20),
                  const SizedBox(width: 8),
                  Text(
                    '${l.totalShipmentSummary}: ',
                    style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.charcoal),
                  ),
                  Expanded(
                    child: Text(
                      '${totalCargoCbm.toStringAsFixed(3)} m³ | ${totalCargoWeightKg.toStringAsFixed(0)} kg | ${totalFloorAreaM2.toStringAsFixed(2)} m² | ${totalLdm.toStringAsFixed(2)} LDM | ${oceanRevenueTon.toStringAsFixed(2)} RT (${filteredPOs.length} POs | $linkedPlCount items)',
                      style: const TextStyle(fontWeight: FontWeight.bold, color: AppTheme.cobalt, fontSize: 13),
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                ],
              ),
              if (hasExplicitPackingList) ...[
                const SizedBox(height: 6),
                Container(
                  padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 4),
                  decoration: BoxDecoration(
                    color: hasNonStackableItems ? AppTheme.orangeLight : AppTheme.emeraldLight,
                    borderRadius: BorderRadius.circular(4),
                    border: Border.all(color: hasNonStackableItems ? AppTheme.orange : AppTheme.emeraldBorder),
                  ),
                  child: Text(
                    hasNonStackableItems ? '⚠️ ${l.nonStackableOption}' : '✅ ${l.stackableOption}',
                    style: TextStyle(
                      fontWeight: FontWeight.bold,
                      fontSize: 11,
                      color: hasNonStackableItems ? AppTheme.wcagOrange : AppTheme.wcagEmerald,
                    ),
                  ),
                ),
                const SizedBox(height: 6),
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    if (totalFloorAreaM2 > 0)
                      Container(
                        padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
                        decoration: BoxDecoration(
                          color: AppTheme.cobaltLight,
                          borderRadius: BorderRadius.circular(4),
                          border: Border.all(color: AppTheme.cobaltBorder),
                        ),
                        child: Text(
                          '📐 ${totalFloorAreaM2.toStringAsFixed(2)} m² | ${totalLdm.toStringAsFixed(2)} LDM',
                          style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11, color: AppTheme.cobalt),
                        ),
                      ),
                    Container(
                      padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
                      decoration: BoxDecoration(
                        color: AppTheme.emeraldLight,
                        borderRadius: BorderRadius.circular(4),
                        border: Border.all(color: AppTheme.emeraldBorder),
                      ),
                      child: Text(
                        '🌊 ${oceanRevenueTon.toStringAsFixed(2)} RT (Revenue Ton W/M)',
                        style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11, color: AppTheme.wcagEmerald),
                      ),
                    ),
                    if (lclChargeableCbm > totalCargoCbm)
                      Container(
                        padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
                        decoration: BoxDecoration(
                          color: AppTheme.orangeLight,
                          borderRadius: BorderRadius.circular(4),
                          border: Border.all(color: AppTheme.orange),
                        ),
                        child: Text(
                          '⚠️ Billed CBM: ${lclChargeableCbm.toStringAsFixed(2)} m³ (+${(lclChargeableCbm - totalCargoCbm).toStringAsFixed(2)} m³)',
                          style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11, color: AppTheme.wcagOrange),
                        ),
                      ),
                  ],
                ),
              ],
              const SizedBox(height: 8),
              Row(
                children: [
                  Text('${l.cargoStackingType}: ', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.charcoal)),
                  const SizedBox(width: 8),
                  ChoiceChip(
                    label: Text('📦 ${l.stackableOption}'),
                    selected: isStackable,
                    selectedColor: AppTheme.cobalt,
                    labelStyle: TextStyle(
                      color: isStackable ? AppTheme.white : AppTheme.charcoal,
                      fontWeight: FontWeight.bold,
                      fontSize: 11,
                    ),
                    onSelected: (val) => onStackableChanged(true),
                  ),
                  const SizedBox(width: 8),
                  ChoiceChip(
                    label: Text('🚫 ${l.nonStackableOption}'),
                    selected: !isStackable,
                    selectedColor: AppTheme.wcagOrange,
                    labelStyle: TextStyle(
                      color: !isStackable ? AppTheme.white : AppTheme.charcoal,
                      fontWeight: FontWeight.bold,
                      fontSize: 11,
                    ),
                    onSelected: (val) => onStackableChanged(false),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Wrap(
                crossAxisAlignment: WrapCrossAlignment.center,
                spacing: 8,
                runSpacing: 6,
                children: [
                  Text('${l.approvedRecommendation}: ', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.charcoal)),
                  Container(
                    padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 4),
                    decoration: BoxDecoration(
                      color: (isStackable ? AppTheme.emerald : AppTheme.wcagOrange).withValues(alpha: 0.15),
                      borderRadius: BorderRadius.circular(6),
                      border: Border.all(color: isStackable ? AppTheme.emerald : AppTheme.wcagOrange),
                    ),
                    child: Text(
                      containerRec.recommendationSummary,
                      style: TextStyle(
                        fontWeight: FontWeight.bold,
                        color: isStackable ? AppTheme.emerald : AppTheme.wcagOrange,
                        fontSize: 12,
                      ),
                    ),
                  ),
                  Container(
                    padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
                    decoration: BoxDecoration(
                      color: AppTheme.cloudWhite,
                      borderRadius: BorderRadius.circular(6),
                      border: Border.all(color: AppTheme.textMuted),
                    ),
                    child: Text(
                      isStackable
                          ? '${l.nonStackableOption}: ${dualRec.nonStackableResult.requiredContainersCount}x ${dualRec.nonStackableResult.recommendedContainerCode}'
                          : '${l.stackableOption}: ${dualRec.stackableResult.requiredContainersCount}x ${dualRec.stackableResult.recommendedContainerCode}',
                      style: const TextStyle(fontWeight: FontWeight.bold, color: AppTheme.charcoal, fontSize: 11),
                    ),
                  ),
                  AppButton(
                    label: l.compareContainersMatrix,
                    icon: Icons.table_chart,
                    variant: AppButtonVariant.secondary,
                    size: AppButtonSize.small,
                    onPressed: onShowContainerComparison,
                  ),
                  const SizedBox(width: 8),
                  AppButton(
                    label: l.visualLoadPlanSimulator,
                    icon: Icons.view_in_ar,
                    variant: AppButtonVariant.success,
                    size: AppButtonSize.small,
                    onPressed: onShowVisualLoadPlan,
                  ),
                ],
              ),
            ],
          ),
        ),
        // ACID Compliance & Express Courier Feasibility for Linked Cargo
        const SizedBox(height: 14),
        AcidComplianceFeasibilityBanner(
          grossWeightKg: totalCargoWeightKg,
          customsValueUsd: totalCargoValueUsd,
        ),
        if (totalCargoWeightKg <= 50.0 && totalCargoValueUsd <= 2000.0) ...[
          const SizedBox(height: 12),
          PostalSavingsBreakdownCard(
            grossWeightKg: totalCargoWeightKg,
            customsValueUsd: totalCargoValueUsd,
          ),
        ],
      ],
    );
  }
}

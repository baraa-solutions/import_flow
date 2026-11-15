import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/widgets.dart';
import '../models/lifecycle_board_model.dart';
import 'split_tier_phase_card.dart';
import 'stacked_dual_phase_card.dart';
import 'standard_phase_card.dart';

/// 7-Column Capped 3-Step Symmetrical Matrix for the Shipment Lifecycle Board.
///
/// Features exact 3-step vertical height parity (~125-132px) across all 7 columns:
/// - Col 1: Phase 1 (Standard 3-step: STEP_01, STEP_02, STEP_03)
/// - Col 2: Stacked Phase 2 over Phase 3 (StackedDualPhaseCard: STEP_04 over STEP_05)
/// - Col 3: Stacked Phase 4 over Phase 5 (StackedDualPhaseCard: STEP_06 over STEP_07)
/// - Col 4: Split Phase 6 (SplitTierPhaseCard: 6A & 6B)
/// - Col 5: Phase 7 (Standard 3-step: STEP_10, STEP_11, STEP_12)
/// - Col 6: Split Phase 8 (SplitTierPhaseCard: 8A & 8B)
/// - Col 7: Phase 9 (Standard 3-step: STEP_19, STEP_20, STEP_21)
/// - Reset Card: "All Shipments" Reset Card (~110px).
class LifecycleCompactMatrix extends ConsumerWidget {
  final List<PhaseSummaryModel> phases;
  final int totalActiveFiles;
  final int? selectedPhaseId;
  final String? selectedStepCode;
  final ValueChanged<int> onSelectPhase;
  final void Function(int phaseId, String stepCode) onSelectStep;
  final VoidCallback onSelectAll;
  final ScrollController? scrollController;

  const LifecycleCompactMatrix({
    super.key,
    required this.phases,
    required this.totalActiveFiles,
    required this.selectedPhaseId,
    required this.selectedStepCode,
    required this.onSelectPhase,
    required this.onSelectStep,
    required this.onSelectAll,
    this.scrollController,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final p1 = _findPhase(phases, 1);
    final p2 = _findPhase(phases, 2);
    final p3 = _findPhase(phases, 3);
    final p4 = _findPhase(phases, 4);
    final p5 = _findPhase(phases, 5);
    final p6 = _findPhase(phases, 6);
    final p7 = _findPhase(phases, 7);
    final p8 = _findPhase(phases, 8);
    final p9 = _findPhase(phases, 9);

    return SingleChildScrollView(
      controller: scrollController,
      scrollDirection: Axis.horizontal,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Col 1: Phase 1 (Standard 3-step)
          StandardPhaseCard(
            phase: p1,
            isPhaseSelected: selectedPhaseId == 1 && selectedStepCode == null,
            selectedStepCode: selectedPhaseId == 1 ? selectedStepCode : null,
            onSelectPhase: onSelectPhase,
            onSelectStep: onSelectStep,
          ),

          // Col 2: Stacked Phase 2 over Phase 3
          StackedDualPhaseCard(
            topPhase: p2,
            bottomPhase: p3,
            selectedPhaseId: selectedPhaseId,
            selectedStepCode: selectedStepCode,
            onSelectPhase: onSelectPhase,
            onSelectStep: onSelectStep,
          ),

          // Col 3: Stacked Phase 4 over Phase 5
          StackedDualPhaseCard(
            topPhase: p4,
            bottomPhase: p5,
            selectedPhaseId: selectedPhaseId,
            selectedStepCode: selectedStepCode,
            onSelectPhase: onSelectPhase,
            onSelectStep: onSelectStep,
          ),

          // Col 4: Split Phase 6 (6A & 6B)
          SplitTierPhaseCard(
            phase: p6,
            tierALabelEn: '6A: PO & Match',
            tierALabelAr: '6A: أمر الشراء والمطابقة',
            tierAStepCodes: const ['STEP_08_PO', 'STEP_08_BL', 'STEP_08_MATCH'],
            tierBLabelEn: '6B: Origin & Approvals',
            tierBLabelAr: '6B: المنشأ والاعتماد',
            tierBStepCodes: const ['STEP_08_COO', 'STEP_08_COC', 'STEP_09'],
            isPhaseSelected: selectedPhaseId == 6 && selectedStepCode == null,
            selectedStepCode: selectedPhaseId == 6 ? selectedStepCode : null,
            onSelectPhase: onSelectPhase,
            onSelectStep: onSelectStep,
          ),

          // Col 5: Phase 7 (Standard 3-step)
          StandardPhaseCard(
            phase: p7,
            isPhaseSelected: selectedPhaseId == 7 && selectedStepCode == null,
            selectedStepCode: selectedPhaseId == 7 ? selectedStepCode : null,
            onSelectPhase: onSelectPhase,
            onSelectStep: onSelectStep,
          ),

          // Col 6: Split Phase 8 (8A & 8B)
          SplitTierPhaseCard(
            phase: p8,
            tierALabelEn: '8A: Manifest & Inspection',
            tierALabelAr: '8A: الإقرار والمعاينة',
            tierAStepCodes: const ['STEP_13', 'STEP_14', 'STEP_15'],
            tierBLabelEn: '8B: Taxes & Port Release',
            tierBLabelAr: '8B: الرسوم والإفراج',
            tierBStepCodes: const ['STEP_16', 'STEP_17', 'STEP_18'],
            isPhaseSelected: selectedPhaseId == 8 && selectedStepCode == null,
            selectedStepCode: selectedPhaseId == 8 ? selectedStepCode : null,
            onSelectPhase: onSelectPhase,
            onSelectStep: onSelectStep,
          ),

          // Col 7: Phase 9 (Standard 3-step)
          StandardPhaseCard(
            phase: p9,
            isPhaseSelected: selectedPhaseId == 9 && selectedStepCode == null,
            selectedStepCode: selectedPhaseId == 9 ? selectedStepCode : null,
            onSelectPhase: onSelectPhase,
            onSelectStep: onSelectStep,
          ),

          // Reset Filter Card: "All Shipments"
          _buildResetCard(context, ref),
        ],
      ),
    );
  }

  Widget _buildResetCard(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final isDark = AppTheme.isDark(context);
    final isAllSelected = selectedPhaseId == null && selectedStepCode == null;

    final cardHeight = switch (density) {
      DisplayDensityMode.comfortable => 132.0,
      DisplayDensityMode.compact => 128.0,
      DisplayDensityMode.ultraCompact => 125.0,
    };
    final cardWidth = switch (density) {
      DisplayDensityMode.comfortable => 120.0,
      DisplayDensityMode.compact => 110.0,
      DisplayDensityMode.ultraCompact => 105.0,
    };

    return SelectionArea(
      child: Container(
        width: cardWidth,
        height: cardHeight,
        margin: const EdgeInsetsDirectional.only(end: 8),
        decoration: BoxDecoration(
          color: isAllSelected
              ? AppTheme.cobalt.withValues(alpha: isDark ? 0.2 : 0.08)
              : (isDark ? AppTheme.darkCardBackground : AppTheme.white),
          borderRadius: BorderRadius.circular(AppTheme.radiusSm),
          border: Border.all(
            color: isAllSelected
                ? AppTheme.cobalt
                : (isDark ? AppTheme.darkBorder : AppTheme.border),
            width: isAllSelected ? 2.0 : 1.0,
          ),
          boxShadow: [
            BoxShadow(
              color: AppTheme.black.withValues(alpha: isDark ? 0.2 : 0.04),
              blurRadius: 3,
              offset: const Offset(0, 1),
            ),
          ],
        ),
        child: InkWell(
          onTap: onSelectAll,
          borderRadius: BorderRadius.circular(AppTheme.radiusSm),
          child: Padding(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 8),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(
                  Icons.all_inclusive,
                  size: 20,
                  color: isAllSelected ? AppTheme.cobalt : AppTheme.textSecondaryOf(context),
                ),
                const SizedBox(height: 6),
                Text(
                  l10n.allShipmentsAllPhases,
                  style: TextStyle(
                    fontSize: 11.0,
                    fontWeight: FontWeight.bold,
                    color: isAllSelected
                        ? AppTheme.cobalt
                        : AppTheme.textPrimaryOf(context),
                  ),
                  textAlign: TextAlign.center,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                ),
                const SizedBox(height: 6),
                AppStatusBadge(
                  label: '$totalActiveFiles',
                  severity: AppSeverity.info,
                  size: AppStatusBadgeSize.small,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  static PhaseSummaryModel _findPhase(List<PhaseSummaryModel> phases, int phaseId) {
    for (final p in phases) {
      if (p.phaseId == phaseId) return p;
    }
    return PhaseSummaryModel(
      phaseId: phaseId,
      titleEn: 'Phase $phaseId',
      titleAr: 'المرحلة $phaseId',
      colorHex: '#3498DB',
      stepCodes: const [],
      totalActiveShipments: 0,
      stepCounts: const {},
    );
  }
}

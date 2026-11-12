import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/widgets.dart';
import '../models/lifecycle_board_model.dart';
import 'lifecycle_board_helpers.dart';

/// Vertically stacks two 1-step phases (e.g. Phase 2 over Phase 3, or Phase 4 over Phase 5)
/// into a single column of 2 steps height (<= 3-step ceiling) with exact height parity.
class StackedDualPhaseCard extends ConsumerWidget {
  final PhaseSummaryModel topPhase;
  final PhaseSummaryModel bottomPhase;
  final double? width;
  final int? selectedPhaseId;
  final String? selectedStepCode;
  final ValueChanged<int> onSelectPhase;
  final void Function(int phaseId, String stepCode) onSelectStep;

  const StackedDualPhaseCard({
    super.key,
    required this.topPhase,
    required this.bottomPhase,
    this.width,
    this.selectedPhaseId,
    this.selectedStepCode,
    required this.onSelectPhase,
    required this.onSelectStep,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final isDark = AppTheme.isDark(context);

    final cardWidth = width ?? _resolveCardWidth(density);
    final cardHeight = _resolveCardHeight(density);

    final topColor = parseHexColor(topPhase.colorHex);
    final bottomColor = parseHexColor(bottomPhase.colorHex);

    final isTopActive = selectedPhaseId == topPhase.phaseId ||
        (selectedStepCode != null && topPhase.stepCodes.contains(selectedStepCode));
    final isBottomActive = selectedPhaseId == bottomPhase.phaseId ||
        (selectedStepCode != null && bottomPhase.stepCodes.contains(selectedStepCode));

    final activeBorderColor = isTopActive
        ? topColor
        : (isBottomActive ? bottomColor : (isDark ? AppTheme.darkBorder : AppTheme.border));

    return SelectionArea(
      child: Container(
        width: cardWidth,
        height: cardHeight,
        margin: const EdgeInsetsDirectional.only(end: 8),
        decoration: BoxDecoration(
          color: isDark ? AppTheme.darkCardBackground : AppTheme.white,
          borderRadius: BorderRadius.circular(AppTheme.radiusSm),
          border: Border.all(
            color: activeBorderColor,
            width: (isTopActive || isBottomActive) ? 1.5 : 1.0,
          ),
          boxShadow: [
            BoxShadow(
              color: AppTheme.black.withValues(alpha: isDark ? 0.2 : 0.04),
              blurRadius: 3,
              offset: const Offset(0, 1),
            ),
          ],
        ),
        child: Column(
          children: [
            Expanded(child: _buildPhaseSection(context, topPhase, topColor, isDark, l10n)),
            Container(height: 1, color: isDark ? AppTheme.darkBorder : AppTheme.border),
            Expanded(child: _buildPhaseSection(context, bottomPhase, bottomColor, isDark, l10n)),
          ],
        ),
      ),
    );
  }

  Widget _buildPhaseSection(
    BuildContext context,
    PhaseSummaryModel phase,
    Color color,
    bool isDark,
    AppLocalizations l10n,
  ) {
    final isPhaseSelected = selectedPhaseId == phase.phaseId;
    final stepCode = phase.stepCodes.isNotEmpty ? phase.stepCodes.first : null;
    final isStepSelected = stepCode != null && selectedStepCode == stepCode;
    final stepCount = stepCode != null ? (phase.stepCounts[stepCode] ?? 0) : 0;
    final phaseTitle = l10n.lifecyclePhaseName(phase.phaseId, phase.titleAr, phase.titleEn);
    final stepName = stepCode != null ? l10n.lifecycleStepName(stepCode) : '';

    return Padding(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 4, vertical: 2),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // Compact Phase Header (~24px)
          InkWell(
            onTap: () => onSelectPhase(phase.phaseId),
            borderRadius: BorderRadius.circular(4),
            child: Container(
              height: 24,
              padding: const EdgeInsetsDirectional.symmetric(horizontal: 4, vertical: 2),
              decoration: BoxDecoration(
                color: isPhaseSelected
                    ? color.withValues(alpha: 0.16)
                    : (isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt),
                borderRadius: BorderRadius.circular(4),
                border: isPhaseSelected ? Border.all(color: color, width: 1) : null,
              ),
              child: Row(
                children: [
                  Container(
                    width: 3,
                    height: 12,
                    margin: const EdgeInsetsDirectional.only(end: 4),
                    decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(1.5)),
                  ),
                  Expanded(
                    child: Text(
                      phaseTitle,
                      style: TextStyle(
                        fontSize: 11.0,
                        fontWeight: FontWeight.bold,
                        color: isPhaseSelected ? color : AppTheme.textPrimaryOf(context),
                      ),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  AppStatusBadge(
                    label: '${phase.totalActiveShipments}',
                    severity: phase.totalActiveShipments > 0 ? AppSeverity.warning : AppSeverity.info,
                    size: AppStatusBadgeSize.small,
                  ),
                ],
              ),
            ),
          ),
          // 1 Step Row
          if (stepCode != null)
            Expanded(
              child: InkWell(
                onTap: () => onSelectStep(phase.phaseId, stepCode),
                borderRadius: BorderRadius.circular(4),
                child: Container(
                  margin: const EdgeInsetsDirectional.only(top: 2),
                  padding: const EdgeInsetsDirectional.symmetric(horizontal: 4, vertical: 1),
                  decoration: BoxDecoration(
                    color: isStepSelected
                        ? color.withValues(alpha: 0.18)
                        : (stepCount > 0 ? color.withValues(alpha: 0.05) : null),
                    borderRadius: BorderRadius.circular(4),
                    border: isStepSelected
                        ? Border.all(color: color, width: 1.5)
                        : (stepCount > 0 ? Border.all(color: color.withValues(alpha: 0.25), width: 1) : null),
                  ),
                  child: Row(
                    children: [
                      Icon(
                        isStepSelected
                            ? Icons.check_circle
                            : (stepCount > 0 ? Icons.radio_button_checked : Icons.radio_button_unchecked),
                        size: 11,
                        color: isStepSelected ? color : (stepCount > 0 ? color : AppTheme.textMutedOf(context)),
                      ),
                      const SizedBox(width: 4),
                      Expanded(
                        child: Text(
                          stepName,
                          style: TextStyle(
                            fontSize: 11.0,
                            fontWeight: isStepSelected || stepCount > 0 ? FontWeight.bold : FontWeight.w500,
                            color: isStepSelected ? color : AppTheme.textPrimaryOf(context),
                          ),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      AppStatusBadge(
                        label: '$stepCount',
                        severity: stepCount > 0 ? AppSeverity.warning : AppSeverity.info,
                        size: AppStatusBadgeSize.small,
                      ),
                    ],
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }

  static double _resolveCardWidth(DisplayDensityMode d) => switch (d) {
    DisplayDensityMode.comfortable => 165.0,
    DisplayDensityMode.compact => 155.0,
    DisplayDensityMode.ultraCompact => 145.0,
  };

  static double _resolveCardHeight(DisplayDensityMode d) => switch (d) {
    DisplayDensityMode.comfortable => 132.0,
    DisplayDensityMode.compact => 128.0,
    DisplayDensityMode.ultraCompact => 125.0,
  };
}

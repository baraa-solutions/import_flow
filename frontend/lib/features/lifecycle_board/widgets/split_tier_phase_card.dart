import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/widgets.dart';
import '../models/lifecycle_board_model.dart';
import 'lifecycle_board_helpers.dart';

/// Splits 6-step phases (Phase 6: Document Review Hub, Phase 8: Port Operations & Customs Clearance)
/// into dual 3-step sub-columns side-by-side under a unified phase header with exact height parity.
class SplitTierPhaseCard extends ConsumerWidget {
  final PhaseSummaryModel phase;
  final String tierALabelEn;
  final String tierALabelAr;
  final List<String> tierAStepCodes;
  final String tierBLabelEn;
  final String tierBLabelAr;
  final List<String>? tierBStepCodes;
  final double? width;
  final bool isPhaseSelected;
  final String? selectedStepCode;
  final ValueChanged<int> onSelectPhase;
  final void Function(int phaseId, String stepCode) onSelectStep;

  const SplitTierPhaseCard({
    super.key,
    required this.phase,
    required this.tierALabelEn,
    required this.tierALabelAr,
    required this.tierAStepCodes,
    required this.tierBLabelEn,
    required this.tierBLabelAr,
    this.tierBStepCodes,
    this.width,
    required this.isPhaseSelected,
    required this.selectedStepCode,
    required this.onSelectPhase,
    required this.onSelectStep,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final isDark = AppTheme.isDark(context);
    final isAr = Directionality.of(context) == TextDirection.rtl;
    final headerColor = parseHexColor(phase.colorHex);

    final effectiveTierB = tierBStepCodes ??
        (phase.stepCodes.length > tierAStepCodes.length
            ? phase.stepCodes.sublist(tierAStepCodes.length)
            : <String>[]);
    final isAnyStepSelected = selectedStepCode != null &&
        (tierAStepCodes.contains(selectedStepCode) || effectiveTierB.contains(selectedStepCode));

    final borderColor = isPhaseSelected
        ? headerColor
        : (isAnyStepSelected ? headerColor.withValues(alpha: 0.6) : (isDark ? AppTheme.darkBorder : AppTheme.border));

    return SelectionArea(
      child: Container(
        width: width ?? _resolveCardWidth(density),
        height: _resolveCardHeight(density),
        margin: const EdgeInsetsDirectional.only(end: 8),
        decoration: BoxDecoration(
          color: isDark ? AppTheme.darkCardBackground : AppTheme.white,
          borderRadius: BorderRadius.circular(AppTheme.radiusSm),
          border: Border.all(color: borderColor, width: isPhaseSelected ? 2.0 : (isAnyStepSelected ? 1.5 : 1.0)),
          boxShadow: [
            BoxShadow(
              color: AppTheme.black.withValues(alpha: isDark ? 0.2 : 0.04),
              blurRadius: 3,
              offset: const Offset(0, 1),
            ),
          ],
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Unified Phase Header
            InkWell(
              onTap: () => onSelectPhase(phase.phaseId),
              borderRadius: const BorderRadius.vertical(top: Radius.circular(AppTheme.radiusSm - 1)),
              child: Container(
                height: 26,
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 3),
                decoration: BoxDecoration(
                  color: headerColor,
                  borderRadius: const BorderRadiusDirectional.only(
                    topStart: Radius.circular(AppTheme.radiusSm - 1),
                    topEnd: Radius.circular(AppTheme.radiusSm - 1),
                  ),
                ),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(
                        l10n.lifecyclePhaseName(phase.phaseId, phase.titleAr, phase.titleEn),
                        style: const TextStyle(color: AppTheme.white, fontWeight: FontWeight.bold, fontSize: 11.0),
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
            // Sub-header strip
            Container(
              height: 18,
              padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 1),
              decoration: BoxDecoration(
                color: isDark ? AppTheme.darkSurface : headerColor.withValues(alpha: 0.08),
                border: Border(
                  bottom: BorderSide(
                    color: isDark ? AppTheme.darkBorder : headerColor.withValues(alpha: 0.2),
                    width: 0.5,
                  ),
                ),
              ),
              child: Row(
                children: [
                  Expanded(
                    child: Text(
                      isAr ? '${phase.totalActiveShipments} ملفات نشطة بالطور' : '${phase.totalActiveShipments} active files in phase',
                      style: TextStyle(fontSize: 11.0, fontWeight: FontWeight.w600, color: AppTheme.textSecondaryOf(context)),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  if (phase.totalActiveShipments > 0)
                    AppStatusBadge(label: isAr ? 'نشط' : 'Active', severity: AppSeverity.warning, size: AppStatusBadgeSize.small),
                ],
              ),
            ),
            // Dual 3-Step Sub-Columns Body
            Expanded(
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Expanded(child: _buildSubColumn(context, isAr ? tierALabelAr : tierALabelEn, tierAStepCodes, headerColor, l10n)),
                  Container(width: 1, color: isDark ? AppTheme.darkBorder : AppTheme.border),
                  Expanded(child: _buildSubColumn(context, isAr ? tierBLabelAr : tierBLabelEn, effectiveTierB, headerColor, l10n)),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildSubColumn(BuildContext context, String label, List<String> stepCodes, Color color, AppLocalizations l10n) {
    return Padding(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 4, vertical: 2),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Container(
            height: 16,
            alignment: AlignmentDirectional.centerStart,
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 2),
            child: Text(label, style: TextStyle(fontSize: 11.0, fontWeight: FontWeight.bold, color: color), maxLines: 1, overflow: TextOverflow.ellipsis),
          ),
          ...stepCodes.map((sCode) {
            final count = phase.stepCounts[sCode] ?? 0;
            final isSelected = selectedStepCode == sCode;
            return Expanded(
              child: InkWell(
                onTap: () => onSelectStep(phase.phaseId, sCode),
                borderRadius: BorderRadius.circular(4),
                child: Container(
                  margin: const EdgeInsetsDirectional.only(bottom: 1),
                  padding: const EdgeInsetsDirectional.symmetric(horizontal: 3, vertical: 1),
                  decoration: BoxDecoration(
                    color: isSelected ? color.withValues(alpha: 0.18) : (count > 0 ? color.withValues(alpha: 0.05) : null),
                    borderRadius: BorderRadius.circular(4),
                    border: isSelected
                        ? Border.all(color: color, width: 1.5)
                        : (count > 0 ? Border.all(color: color.withValues(alpha: 0.25), width: 1) : null),
                  ),
                  child: Row(
                    children: [
                      Icon(isSelected ? Icons.check_circle : (count > 0 ? Icons.radio_button_checked : Icons.radio_button_unchecked),
                          size: 11, color: isSelected ? color : (count > 0 ? color : AppTheme.textMutedOf(context))),
                      const SizedBox(width: 3),
                      Expanded(
                        child: Text(
                          l10n.lifecycleStepName(sCode),
                          style: TextStyle(
                            fontSize: 11.0,
                            fontWeight: isSelected || count > 0 ? FontWeight.bold : FontWeight.w500,
                            color: isSelected ? color : AppTheme.textPrimaryOf(context),
                          ),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      AppStatusBadge(label: '$count', severity: count > 0 ? AppSeverity.warning : AppSeverity.info, size: AppStatusBadgeSize.small),
                    ],
                  ),
                ),
              ),
            );
          }),
        ],
      ),
    );
  }

  static double _resolveCardWidth(DisplayDensityMode d) => switch (d) {
    DisplayDensityMode.comfortable => 270.0,
    DisplayDensityMode.compact => 255.0,
    DisplayDensityMode.ultraCompact => 240.0,
  };

  static double _resolveCardHeight(DisplayDensityMode d) => switch (d) {
    DisplayDensityMode.comfortable => 132.0,
    DisplayDensityMode.compact => 128.0,
    DisplayDensityMode.ultraCompact => 125.0,
  };
}

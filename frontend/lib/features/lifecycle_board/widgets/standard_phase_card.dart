import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/widgets.dart';
import '../models/lifecycle_board_model.dart';
import 'lifecycle_board_helpers.dart';

/// Renders a clean 3-step phase card (e.g. Phase 1, Phase 7, Phase 9)
/// with exact 3-step height parity across the Lifecycle Board matrix.
class StandardPhaseCard extends ConsumerWidget {
  final PhaseSummaryModel phase;
  final double? width;
  final bool isPhaseSelected;
  final String? selectedStepCode;
  final ValueChanged<int> onSelectPhase;
  final void Function(int phaseId, String stepCode) onSelectStep;

  const StandardPhaseCard({
    super.key,
    required this.phase,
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

    final cardWidth = width ?? _resolveCardWidth(density);
    final cardHeight = _resolveCardHeight(density);

    final isAnyStepSelected = selectedStepCode != null && phase.stepCodes.contains(selectedStepCode);
    final borderColor = isPhaseSelected
        ? headerColor
        : (isAnyStepSelected ? headerColor.withValues(alpha: 0.6) : (isDark ? AppTheme.darkBorder : AppTheme.border));
    final borderWidth = isPhaseSelected ? 2.0 : (isAnyStepSelected ? 1.5 : 1.0);

    return SelectionArea(
      child: Container(
        width: cardWidth,
        height: cardHeight,
        margin: const EdgeInsetsDirectional.only(end: 8),
        decoration: BoxDecoration(
          color: isDark ? AppTheme.darkCardBackground : AppTheme.white,
          borderRadius: BorderRadius.circular(AppTheme.radiusSm),
          border: Border.all(color: borderColor, width: borderWidth),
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
            // Phase Header with Colored Bar, Title, and Pending Badge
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
            // Sub-strip for pending files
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
            // Column of 3 Step Rows
            Expanded(
              child: Padding(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 4, vertical: 2),
                child: Column(
                  children: phase.stepCodes.map((stepCode) {
                    final count = phase.stepCounts[stepCode] ?? 0;
                    final isStepSelected = selectedStepCode == stepCode;
                    final localizedName = l10n.lifecycleStepName(stepCode);

                    return Expanded(
                      child: InkWell(
                        onTap: () => onSelectStep(phase.phaseId, stepCode),
                        borderRadius: BorderRadius.circular(4),
                        child: Container(
                          margin: const EdgeInsetsDirectional.only(bottom: 1),
                          padding: const EdgeInsetsDirectional.symmetric(horizontal: 4, vertical: 1),
                          decoration: BoxDecoration(
                            color: isStepSelected
                                ? headerColor.withValues(alpha: 0.18)
                                : (count > 0 ? headerColor.withValues(alpha: 0.05) : null),
                            borderRadius: BorderRadius.circular(4),
                            border: isStepSelected
                                ? Border.all(color: headerColor, width: 1.5)
                                : (count > 0 ? Border.all(color: headerColor.withValues(alpha: 0.25), width: 1) : null),
                          ),
                          child: Row(
                            children: [
                              Icon(
                                isStepSelected
                                    ? Icons.check_circle
                                    : (count > 0 ? Icons.radio_button_checked : Icons.radio_button_unchecked),
                                size: 11,
                                color: isStepSelected
                                    ? headerColor
                                    : (count > 0 ? headerColor : AppTheme.textMutedOf(context)),
                              ),
                              const SizedBox(width: 4),
                              Expanded(
                                child: Text(
                                  localizedName,
                                  style: TextStyle(
                                    fontSize: 11.0,
                                    fontWeight: isStepSelected || count > 0 ? FontWeight.bold : FontWeight.w500,
                                    color: isStepSelected ? headerColor : AppTheme.textPrimaryOf(context),
                                  ),
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                ),
                              ),
                              AppStatusBadge(
                                label: '$count',
                                severity: count > 0 ? AppSeverity.warning : AppSeverity.info,
                                size: AppStatusBadgeSize.small,
                              ),
                            ],
                          ),
                        ),
                      ),
                    );
                  }).toList(),
                ),
              ),
            ),
          ],
        ),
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

import 'package:flutter/material.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../lifecycle_board/models/lifecycle_board_model.dart';
import 'operational_format_helper.dart';
import 'operational_lifecycle_phases_data.dart';
export 'operational_lifecycle_phases_data.dart';

/// Standalone Lifecycle Operations Board Summary Card displaying all 9 canonical phases and 25 sub-steps.
class OperationalLifecycleBoardSummaryCard extends StatelessWidget {
  final LifecycleBoardSummaryModel? boardData;
  final bool isLoading;
  final String? selectedPhase;
  final bool isArabic;
  final ValueChanged<String>? onTogglePhase;
  final VoidCallback? onClearFilter;
  final VoidCallback? onOpenFullBoard;

  const OperationalLifecycleBoardSummaryCard({
    super.key,
    this.boardData,
    this.isLoading = false,
    this.selectedPhase,
    this.isArabic = true,
    this.onTogglePhase,
    this.onClearFilter,
    this.onOpenFullBoard,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isDark = AppTheme.isDark(context);

    return Card(
      elevation: 2.5,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // Header Bar (Responsive)
            LayoutBuilder(
              builder: (context, headerConstraints) {
                final isCompact = headerConstraints.maxWidth < 650;
                final headerInfo = Row(
                  children: [
                    Container(
                      padding: const EdgeInsets.all(8),
                      decoration: BoxDecoration(
                        color: AppTheme.wcagCobalt.withValues(alpha: 0.12),
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: const Icon(Icons.view_kanban_outlined, color: AppTheme.wcagCobalt, size: 22),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            l.lifecycleBoardSummaryTitle,
                            style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14.5, color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal),
                          ),
                          Text(
                            l.lifecycleBoardSummaryDesc,
                            style: TextStyle(fontSize: 11, color: isDark ? AppTheme.darkTextSecondary : Colors.grey),
                          ),
                        ],
                      ),
                    ),
                  ],
                );

                final actionButtons = Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    if (selectedPhase != null && onClearFilter != null)
                      AppButton(
                        onPressed: onClearFilter,
                        icon: Icons.clear,
                        variant: AppButtonVariant.danger,
                        size: AppButtonSize.small,
                        label: '${l.clearFilter} (${OperationalFormatHelper.formatStageName(selectedPhase, isArabic: isArabic)})',
                      ),
                    if (onOpenFullBoard != null)
                      AppButton(
                        onPressed: onOpenFullBoard,
                        icon: Icons.open_in_new,
                        variant: AppButtonVariant.outline,
                        size: AppButtonSize.small,
                        label: l.fullOperationsBoardButton,
                      ),
                  ],
                );

                if (isCompact) {
                  return Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      headerInfo,
                      const SizedBox(height: 10),
                      actionButtons,
                    ],
                  );
                }

                return Row(
                  children: [
                    Expanded(child: headerInfo),
                    actionButtons,
                  ],
                );
              },
            ),
            const SizedBox(height: 14),
            const Divider(height: 1),
            const SizedBox(height: 14),

            if (isLoading)
              const LifecycleSummaryShimmerSkeleton()
            else
              _buildDynamicLifecyclePhases(context, isDark, l),
          ],
        ),
      ),
    );
  }

  Widget _buildDynamicLifecyclePhases(BuildContext context, bool isDark, AppLocalizations l) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final double cardWidth;
        if (constraints.maxWidth < 650) {
          cardWidth = constraints.maxWidth; // 1 column on mobile (<650px)
        } else if (constraints.maxWidth < 1100) {
          cardWidth = (constraints.maxWidth - 12) / 2; // 2 columns on tablet
        } else {
          cardWidth = (constraints.maxWidth - 24) / 3; // 3 columns on desktop
        }

        return Wrap(
          spacing: 12,
          runSpacing: 12,
          children: kLifecyclePhases.map((phaseMeta) {
            final int phaseId = phaseMeta['phase_id'];
            final String phaseName = isArabic ? phaseMeta['name_ar'] : phaseMeta['name_en'];
            final Color phaseColor = phaseMeta['color'];
            final List<Map<String, String>> steps = List<Map<String, String>>.from(phaseMeta['steps']);

            final matchingPhase = boardData?.phases.where((p) => p.phaseId == phaseId).firstOrNull;
            final int phaseActiveCount = matchingPhase?.totalActiveShipments ?? 0;
            final Map<String, int> stepCounts = matchingPhase?.stepCounts ?? {};

            final bool isPhaseSelected = selectedPhase == 'Phase $phaseId' || selectedPhase == 'P$phaseId';

            return Container(
              width: cardWidth,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: isPhaseSelected ? phaseColor.withValues(alpha: isDark ? 0.18 : 0.08) : (isDark ? AppTheme.darkCardBackground : Colors.white),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(
                  color: isPhaseSelected ? phaseColor : (isDark ? AppTheme.darkBorder : Colors.grey.shade300),
                  width: isPhaseSelected ? 2 : 1,
                ),
                boxShadow: [
                  BoxShadow(
                    color: Colors.black.withValues(alpha: isDark ? 0.15 : 0.02),
                    blurRadius: 4,
                    offset: const Offset(0, 2),
                  ),
                ],
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  // Phase Header
                  InkWell(
                    onTap: () => onTogglePhase?.call('Phase $phaseId'),
                    borderRadius: BorderRadius.circular(6),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(vertical: 2),
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Expanded(
                            child: Row(
                              children: [
                                Container(
                                  width: 10,
                                  height: 10,
                                  decoration: BoxDecoration(
                                    color: phaseColor,
                                    shape: BoxShape.circle,
                                  ),
                                ),
                                const SizedBox(width: 8),
                                Expanded(
                                  child: Text(
                                    phaseName,
                                    style: TextStyle(
                                      fontWeight: FontWeight.bold,
                                      fontSize: 12.5,
                                      color: isPhaseSelected ? phaseColor : (isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal),
                                    ),
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                ),
                              ],
                            ),
                          ),
                          const SizedBox(width: 6),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                            decoration: BoxDecoration(
                              color: phaseColor.withValues(alpha: 0.15),
                              borderRadius: BorderRadius.circular(12),
                            ),
                            child: Text(
                              '$phaseActiveCount ${l.shipmentCountUnit}',
                              style: TextStyle(
                                fontSize: 11,
                                fontWeight: FontWeight.bold,
                                color: phaseColor,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(height: 8),
                  const Divider(height: 1, thickness: 0.5),
                  const SizedBox(height: 8),

                  // Steps Chips
                  Wrap(
                    spacing: 6,
                    runSpacing: 6,
                    children: steps.map((step) {
                      final String stepCode = step['code']!;
                      final String stepName = isArabic ? (step['name_ar'] ?? step['name'] ?? '') : (step['name_en'] ?? step['name'] ?? '');
                      final int count = stepCounts[stepCode] ?? 0;
                      final bool isStepSelected = selectedPhase == stepCode;

                      return InkWell(
                        onTap: () => onTogglePhase?.call(stepCode),
                        borderRadius: BorderRadius.circular(6),
                        child: AnimatedContainer(
                          duration: const Duration(milliseconds: 150),
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                          decoration: BoxDecoration(
                            color: isStepSelected
                                ? phaseColor
                                : (count > 0 ? phaseColor.withValues(alpha: isDark ? 0.22 : 0.12) : (isDark ? AppTheme.darkSurface : Colors.grey.shade100)),
                            borderRadius: BorderRadius.circular(6),
                            border: Border.all(
                              color: isStepSelected
                                  ? phaseColor
                                  : (count > 0 ? phaseColor.withValues(alpha: isDark ? 0.6 : 0.4) : (isDark ? AppTheme.darkBorder : Colors.grey.shade300)),
                            ),
                          ),
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Flexible(
                                child: Text(
                                  stepName,
                                  overflow: TextOverflow.ellipsis,
                                  style: TextStyle(
                                    fontSize: 11,
                                    fontWeight: isStepSelected ? FontWeight.bold : FontWeight.normal,
                                    color: isStepSelected
                                        ? Colors.white
                                        : (count > 0 ? (isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal) : (isDark ? AppTheme.darkTextSecondary : Colors.grey.shade700)),
                                  ),
                                ),
                              ),
                              const SizedBox(width: 5),
                              Container(
                                padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1),
                                decoration: BoxDecoration(
                                  color: isStepSelected
                                      ? Colors.white.withValues(alpha: 0.35)
                                      : (count > 0 ? phaseColor : Colors.grey.shade400),
                                  borderRadius: BorderRadius.circular(8),
                                ),
                                child: Text(
                                  '$count',
                                  style: const TextStyle(
                                    fontSize: 11.0,
                                    fontWeight: FontWeight.bold,
                                    color: Colors.white,
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ),
                      );
                    }).toList(),
                  ),
                ],
              ),
            );
          }).toList(),
        );
      },
    );
  }
}

import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';
import 'pipeline_models.dart';

/// Single phase column widget for the 9-Phase Operational Lifecycle Track.
class LifecyclePhaseColumn extends StatefulWidget {
  final PipelinePhaseItem phase;
  final bool isSelected;
  final String? selectedStepCode;
  final bool forceShowAllSteps;
  final ValueChanged<int>? onSelectPhase;
  final ValueChanged<String>? onSelectStep;
  final double width;

  const LifecyclePhaseColumn({
    super.key,
    required this.phase,
    this.isSelected = false,
    this.selectedStepCode,
    this.forceShowAllSteps = false,
    this.onSelectPhase,
    this.onSelectStep,
    this.width = 152.0,
  });

  @override
  State<LifecyclePhaseColumn> createState() => _LifecyclePhaseColumnState();
}

class _LifecyclePhaseColumnState extends State<LifecyclePhaseColumn> {
  bool _expandedLocally = false;

  Color _statusColor(StepHealthStatus status) {
    switch (status) {
      case StepHealthStatus.normal:
        return AppTheme.emerald;
      case StepHealthStatus.approaching:
        return AppTheme.orange;
      case StepHealthStatus.delayed:
        return AppTheme.crimson;
    }
  }

  @override
  Widget build(BuildContext context) {
    final isDark = AppTheme.isDark(context);
    final isArabic = Directionality.of(context) == TextDirection.rtl ||
        Localizations.maybeLocaleOf(context)?.languageCode == 'ar';
    final showAll = widget.forceShowAllSteps || _expandedLocally;
    final displayedSteps = showAll ? widget.phase.steps : widget.phase.activeSteps;
    final inactiveCount = widget.phase.inactiveStepsCount;

    return SelectionArea(
      child: Container(
        width: widget.width,
        decoration: BoxDecoration(
          color: isDark ? AppTheme.darkCardBackground : AppTheme.white,
          borderRadius: BorderRadius.circular(8),
          border: Border.all(
            color: widget.isSelected
                ? AppTheme.cobalt
                : (isDark ? AppTheme.darkBorder : AppTheme.border),
            width: widget.isSelected ? 1.8 : 1.0,
          ),
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _buildHeader(isDark, isArabic),
            Padding(
              padding: const EdgeInsetsDirectional.fromSTEB(6, 6, 6, 6),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  for (final step in displayedSteps)
                    _buildStepRow(step, isDark, isArabic),
                  if (displayedSteps.isEmpty)
                    _buildEmptyStepsPlaceholder(isDark, isArabic),
                  if (inactiveCount > 0 && !widget.forceShowAllSteps)
                    _buildInactiveFooterPill(inactiveCount, showAll, isDark, isArabic),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildHeader(bool isDark, bool isArabic) {
    return InkWell(
      onTap: () => widget.onSelectPhase?.call(widget.phase.phaseId),
      borderRadius: const BorderRadiusDirectional.only(
        topStart: Radius.circular(7),
        topEnd: Radius.circular(7),
      ).resolve(Directionality.of(context)),
      child: Container(
        padding: const EdgeInsetsDirectional.fromSTEB(8, 8, 8, 8),
        decoration: BoxDecoration(
          color: widget.isSelected ? AppTheme.cobalt : AppTheme.charcoal,
          borderRadius: const BorderRadiusDirectional.only(
            topStart: Radius.circular(7),
            topEnd: Radius.circular(7),
          ),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Expanded(
                  child: Text(
                    widget.phase.localizedTitle(isArabic),
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontSize: 11.5,
                      fontWeight: FontWeight.bold,
                      color: AppTheme.white,
                      height: 1.25,
                    ),
                  ),
                ),
                Container(
                  padding: const EdgeInsetsDirectional.fromSTEB(5, 2, 5, 2),
                  decoration: BoxDecoration(
                    color: AppTheme.cobaltMedium,
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: AppTheme.cobaltBorder, width: 0.8),
                  ),
                  child: Text(
                    isArabic
                        ? '\u200E${widget.phase.totalFiles}\u200E ملف'
                        : '\u200E${widget.phase.totalFiles}\u200E ${widget.phase.totalFiles == 1 ? "File" : "Files"}',
                    style: const TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.bold,
                      color: AppTheme.white,
                    ),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildStepRow(PipelineStepItem step, bool isDark, bool isArabic) {
    final isSelectedStep = widget.selectedStepCode == step.code;
    final dotColor = _statusColor(step.status);

    return Padding(
      padding: const EdgeInsetsDirectional.only(bottom: 4),
      child: Material(
        color: isSelectedStep
            ? (isDark ? AppTheme.cobaltMedium : AppTheme.cobaltLight)
            : (isDark ? AppTheme.darkInputBackground : AppTheme.sorourSurfaceTint),
        borderRadius: BorderRadius.circular(6),
        child: InkWell(
          onTap: () => widget.onSelectStep?.call(step.code),
          borderRadius: BorderRadius.circular(6),
          child: Container(
            padding: const EdgeInsetsDirectional.fromSTEB(6, 6, 6, 6),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(6),
              border: Border.all(
                color: isSelectedStep
                    ? AppTheme.cobalt
                    : (isDark ? AppTheme.darkBorderLight : AppTheme.border),
                width: isSelectedStep ? 1.2 : 0.6,
              ),
            ),
            child: Row(
              children: [
                Container(
                  width: 7,
                  height: 7,
                  decoration: BoxDecoration(
                    color: dotColor,
                    shape: BoxShape.circle,
                  ),
                ),
                const SizedBox(width: 5),
                Expanded(
                  child: Text(
                    step.localizedTitle(isArabic),
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: 11,
                      fontWeight: isSelectedStep ? FontWeight.bold : FontWeight.w500,
                      color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                      height: 1.2,
                    ),
                  ),
                ),
                const SizedBox(width: 4),
                Container(
                  padding: const EdgeInsetsDirectional.fromSTEB(4, 1, 4, 1),
                  decoration: BoxDecoration(
                    color: step.hasFiles
                        ? (isDark ? AppTheme.darkElevatedSurface : AppTheme.cloudWhite)
                        : (isDark ? AppTheme.darkSurface : AppTheme.charcoalSurface),
                    borderRadius: BorderRadius.circular(4),
                  ),
                  child: Text(
                    '\u200E${step.fileCount}\u200E',
                    style: TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.bold,
                      color: step.hasFiles
                          ? (isDark ? AppTheme.white : AppTheme.charcoal)
                          : (isDark ? AppTheme.darkTextMuted : AppTheme.textSecondary),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildEmptyStepsPlaceholder(bool isDark, bool isArabic) {
    return Container(
      padding: const EdgeInsetsDirectional.fromSTEB(6, 12, 6, 12),
      alignment: Alignment.center,
      child: Text(
        isArabic ? 'لا توجد خطوات نشطة حالياً' : 'No active steps currently',
        textAlign: TextAlign.center,
        style: TextStyle(
          fontSize: 11,
          color: isDark ? AppTheme.darkTextMuted : AppTheme.textSecondary,
        ),
      ),
    );
  }

  Widget _buildInactiveFooterPill(int count, bool isExpanded, bool isDark, bool isArabic) {
    return Padding(
      padding: const EdgeInsetsDirectional.only(top: 3),
      child: Material(
        color: isDark ? AppTheme.darkSurface : AppTheme.charcoalSurface,
        borderRadius: BorderRadius.circular(12),
        child: InkWell(
          onTap: () {
            setState(() {
              _expandedLocally = !_expandedLocally;
            });
          },
          borderRadius: BorderRadius.circular(12),
          child: Container(
            padding: const EdgeInsetsDirectional.fromSTEB(6, 4, 6, 4),
            alignment: Alignment.center,
            child: Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(
                  isExpanded ? Icons.expand_less_rounded : Icons.add_rounded,
                  size: 13,
                  color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
                ),
                const SizedBox(width: 3),
                Flexible(
                  child: Text(
                    isArabic
                        ? (isExpanded ? 'إخفاء الخطوات الفارغة' : '+ \u200E$count\u200E خطوات بلا ملفات')
                        : (isExpanded ? 'Hide Empty Steps' : '+ \u200E$count\u200E Empty Steps'),
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.w600,
                      color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

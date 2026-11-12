import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/buttons/app_button.dart';
import 'lifecycle_exceptions_column.dart';
import 'lifecycle_phase_column.dart';
import 'pipeline_models.dart';

/// Full interactive 9-Phase + Exceptions Column Track for the Operational Dashboard.
///
/// Lays out 10 columns:
/// - Phase 1 to Phase 9
/// - Column 10: استثناءات خارج المسار
/// Fits desktop 1366x768 resolution gracefully with horizontal scroll support.
class LifecyclePipelineTrack extends StatefulWidget {
  final List<PipelinePhaseItem> phases;
  final List<PipelineExceptionItem> exceptions;
  final int? selectedPhaseId;
  final String? selectedStepCode;
  final ExceptionCategoryType? selectedExceptionCategory;
  final ValueChanged<int>? onSelectPhase;
  final ValueChanged<String>? onSelectStep;
  final ValueChanged<ExceptionCategoryType>? onSelectException;
  final VoidCallback? onResetFilters;

  const LifecyclePipelineTrack({
    super.key,
    this.phases = kDefaultCanonicalPipelinePhases,
    this.exceptions = kDefaultCanonicalPipelineExceptions,
    this.selectedPhaseId,
    this.selectedStepCode,
    this.selectedExceptionCategory,
    this.onSelectPhase,
    this.onSelectStep,
    this.onSelectException,
    this.onResetFilters,
  });

  @override
  State<LifecyclePipelineTrack> createState() => _LifecyclePipelineTrackState();
}

class _LifecyclePipelineTrackState extends State<LifecyclePipelineTrack> {
  bool _showAllStepsGlobally = false;

  int _countAllSteps() {
    return widget.phases.fold<int>(0, (sum, phase) => sum + phase.steps.length);
  }

  @override
  Widget build(BuildContext context) {
    final isDark = AppTheme.isDark(context);
    final isArabic = Directionality.of(context) == TextDirection.rtl ||
        Localizations.maybeLocaleOf(context)?.languageCode == 'ar';
    final totalStepsCount = _countAllSteps();

    return SelectionArea(
      child: Container(
        width: double.infinity,
        decoration: BoxDecoration(
          color: isDark ? AppTheme.darkCardBackground : AppTheme.surface,
          borderRadius: BorderRadius.circular(10),
          border: Border.all(
            color: isDark ? AppTheme.darkBorder : AppTheme.border,
            width: 1.0,
          ),
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _buildHeaderBar(isDark, totalStepsCount, isArabic),
            Divider(
              height: 1,
              thickness: 1,
              color: isDark ? AppTheme.darkBorder : AppTheme.border,
            ),
            _buildColumnsTrack(isDark, isArabic),
          ],
        ),
      ),
    );
  }

  Widget _buildHeaderBar(bool isDark, int totalStepsCount, bool isArabic) {
    return Padding(
      padding: const EdgeInsetsDirectional.fromSTEB(14, 10, 14, 10),
      child: Wrap(
        spacing: 12,
        runSpacing: 8,
        alignment: WrapAlignment.spaceBetween,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(
                Icons.alt_route_rounded,
                size: 18,
                color: AppTheme.cobalt,
              ),
              const SizedBox(width: 8),
              Text(
                isArabic ? 'مسار الشحنات عبر المراحل التسع' : 'Shipment Pipeline Across 9 Phases',
                style: TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.bold,
                  color: isDark ? AppTheme.darkTextPrimary : AppTheme.textPrimary,
                ),
              ),
              if (widget.selectedPhaseId != null ||
                  widget.selectedStepCode != null ||
                  widget.selectedExceptionCategory != null) ...[
                const SizedBox(width: 10),
                _buildActiveFilterIndicator(isDark, isArabic),
              ],
            ],
          ),
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              _buildLegend(isDark, isArabic),
              const SizedBox(width: 12),
              AppButton(
                label: _showAllStepsGlobally
                    ? (isArabic ? 'عرض الخطوات النشطة فقط' : 'Active Steps Only')
                    : (isArabic ? 'عرض كل الخطوات ($totalStepsCount)' : 'Show All Steps ($totalStepsCount)'),
                icon: _showAllStepsGlobally
                    ? Icons.unfold_less_rounded
                    : Icons.unfold_more_rounded,
                variant: AppButtonVariant.outline,
                size: AppButtonSize.small,
                onPressed: () {
                  setState(() {
                    _showAllStepsGlobally = !_showAllStepsGlobally;
                  });
                },
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildLegend(bool isDark, bool isArabic) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        _buildLegendItem(AppTheme.emerald, isArabic ? 'طبيعي' : 'Normal', isDark),
        const SizedBox(width: 10),
        _buildLegendItem(AppTheme.orange, isArabic ? 'يقترب الموعد' : 'Approaching', isDark),
        const SizedBox(width: 10),
        _buildLegendItem(AppTheme.crimson, isArabic ? 'متأخر / متجاوز الحد' : 'Delayed / Exceeded', isDark),
      ],
    );
  }

  Widget _buildLegendItem(Color dotColor, String label, bool isDark) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          width: 8,
          height: 8,
          decoration: BoxDecoration(
            color: dotColor,
            shape: BoxShape.circle,
          ),
        ),
        const SizedBox(width: 4),
        Text(
          label,
          style: TextStyle(
            fontSize: 11,
            fontWeight: FontWeight.w500,
            color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
          ),
        ),
      ],
    );
  }

  Widget _buildActiveFilterIndicator(bool isDark, bool isArabic) {
    return Container(
      padding: const EdgeInsetsDirectional.fromSTEB(6, 2, 6, 2),
      decoration: BoxDecoration(
        color: AppTheme.cobaltLight,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppTheme.cobaltBorder, width: 0.8),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(
            isArabic ? 'تصفية مفعلة' : 'Filter Active',
            style: const TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.bold,
              color: AppTheme.cobalt,
            ),
          ),
          if (widget.onResetFilters != null) ...[
            const SizedBox(width: 4),
            InkWell(
              onTap: widget.onResetFilters,
              child: const Icon(
                Icons.close_rounded,
                size: 13,
                color: AppTheme.cobalt,
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildColumnsTrack(bool isDark, bool isArabic) {
    return Directionality(
      textDirection: isArabic ? TextDirection.rtl : TextDirection.ltr,
      child: SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsetsDirectional.fromSTEB(12, 12, 12, 12),
        child: IntrinsicHeight(
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              for (int i = 0; i < widget.phases.length; i++) ...[
                LifecyclePhaseColumn(
                  phase: widget.phases[i],
                  isSelected: widget.selectedPhaseId == widget.phases[i].phaseId,
                  selectedStepCode: widget.selectedStepCode,
                  forceShowAllSteps: _showAllStepsGlobally,
                  onSelectStep: widget.onSelectStep,
                  onSelectPhase: widget.onSelectPhase,
                ),
                const SizedBox(width: 10),
              ],
              LifecycleExceptionsColumn(
                exceptions: widget.exceptions,
                selectedCategory: widget.selectedExceptionCategory,
                onSelectException: widget.onSelectException,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

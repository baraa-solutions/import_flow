import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../import_files/providers/import_files_provider.dart';
import '../../lifecycle_board/models/lifecycle_board_model.dart';
import '../../lifecycle_board/providers/lifecycle_board_provider.dart';
import '../../lifecycle_board/providers/live_polling_provider.dart';
import 'control/control.dart';
import 'lifecycle_operations_data_mapper.dart';
import 'pipeline/pipeline.dart';
import 'split_pane/split_pane.dart';
import 'stage_execution_section.dart';

/// Full operational dashboard view faithfully implementing:
/// "داشبورد عمليات الاستيراد \u200F(6 مراحل و 25 خطوة)\u200F"
///
/// Features 4 balanced zones:
/// - Zone 1: [DashboardTopControlBar]
/// - Zone 2: [ExecutiveKpiStrip7]
/// - Zone 3: [LifecyclePipelineTrack] (Interactive 6 phases [25 steps] + Column 7 exceptions)
/// - Zone 4: Dual-mode interactive execution area:
///     1. Stage Shipments Execution Table with full operational data, timeline dossier, step advance dialog, & export tools.
///     2. Focused Shipment Cockpit & Urgent Actions Queue.
class LifecycleOperationsDashboardView extends ConsumerStatefulWidget {
  final VoidCallback? onRefresh;

  const LifecycleOperationsDashboardView({
    super.key,
    this.onRefresh,
  });

  @override
  ConsumerState<LifecycleOperationsDashboardView> createState() =>
      _LifecycleOperationsDashboardViewState();
}

class _LifecycleOperationsDashboardViewState
    extends ConsumerState<LifecycleOperationsDashboardView> {
  final TextEditingController _searchController = TextEditingController();
  final TextEditingController _tableSearchController = TextEditingController();

  String _selectedScope = 'all';
  DashboardViewMode _viewMode = DashboardViewMode.operational;
  int? _selectedPhaseId;
  String? _selectedStepCode;
  ExceptionCategoryType? _selectedExceptionCategory;
  String _tableSearchQuery = '';
  int _activeExecutionTab = 0; // 0: Shipments Table, 1: Cockpit & Urgent Actions

  @override
  void dispose() {
    _searchController.dispose();
    _tableSearchController.dispose();
    super.dispose();
  }

  void _handleReset() {
    setState(() {
      _selectedScope = 'all';
      _searchController.clear();
      _tableSearchController.clear();
      _tableSearchQuery = '';
      _viewMode = DashboardViewMode.operational;
      _selectedPhaseId = null;
      _selectedStepCode = null;
      _selectedExceptionCategory = null;
      _activeExecutionTab = 0;
    });
    widget.onRefresh?.call();
  }

  @override
  Widget build(BuildContext context) {
    final isDark = AppTheme.isDark(context);
    final isArabic = Directionality.of(context) == TextDirection.rtl ||
        Localizations.maybeLocaleOf(context)?.languageCode == 'ar';
    final boardAsync = ref.watch(lifecycleBoardSummaryProvider);
    final allImportFiles = ref.watch(importFilesProvider).valueOrNull ?? [];
    final radarData = ref.watch(livePollingProvider).valueOrNull ??
        ref.watch(liveLogisticsTrackingProvider).valueOrNull;

    final trackingMap = {
      for (final item in radarData?.items ?? <LiveLogisticsTrackingItemModel>[])
        item.importFileCode: item,
    };

    final summary = boardAsync.valueOrNull;
    final computedKpiData = LifecycleOperationsDataMapper.computeKpiData(
      allImportFiles: allImportFiles,
      summary: summary,
      radarData: radarData,
    );
    final dynamicPhases = LifecycleOperationsDataMapper.computePhases(summary: summary);
    final dynamicExceptions = LifecycleOperationsDataMapper.computeExceptions(allImportFiles: allImportFiles);
    final urgentActionItems = LifecycleOperationsDataMapper.computeUrgentActions(allImportFiles: allImportFiles);

    return SelectionArea(
      child: Container(
        color: isDark ? AppTheme.darkScaffoldBackground : AppTheme.surfaceAlt,
        child: SingleChildScrollView(
          padding: const EdgeInsetsDirectional.all(16),
          physics: const BouncingScrollPhysics(),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // ── Zone 1: Top Control Bar ──
              DashboardTopControlBar(
                selectedScopeId: _selectedScope,
                onScopeChanged: (val) => setState(() => _selectedScope = val),
                searchController: _searchController,
                onSearchChanged: (query) {
                  setState(() {
                    _tableSearchController.text = query;
                    _tableSearchQuery = query;
                  });
                },
                onReset: _handleReset,
                currentViewMode: _viewMode,
                onViewModeChanged: (mode) => setState(() => _viewMode = mode),
              ),
              const SizedBox(height: 12),

              // ── Zone 2: Executive 7-KPI Strip ──
              ExecutiveKpiStrip7(
                data: computedKpiData,
                onCardTap: (index) {
                  // Filter or focus according to KPI tapped
                },
              ),
              const SizedBox(height: 12),

              // ── Zone 3: Balanced 6-Phase Pipeline Track (25 Steps + Column 7) ──
              LifecyclePipelineTrack(
                phases: dynamicPhases,
                exceptions: dynamicExceptions,
                selectedPhaseId: _selectedPhaseId,
                selectedStepCode: _selectedStepCode,
                selectedExceptionCategory: _selectedExceptionCategory,
                onSelectPhase: (phaseId) {
                  setState(() {
                    _selectedPhaseId = _selectedPhaseId == phaseId ? null : phaseId;
                    _selectedStepCode = null;
                    _activeExecutionTab = 0; // Focus on shipments table for this phase
                  });
                },
                onSelectStep: (stepCode) {
                  setState(() {
                    _selectedStepCode = _selectedStepCode == stepCode ? null : stepCode;
                    _activeExecutionTab = 0; // Focus on shipments table for this step
                  });
                },
                onSelectException: (category) {
                  setState(() {
                    _selectedExceptionCategory =
                        _selectedExceptionCategory == category ? null : category;
                  });
                },
                onResetFilters: _handleReset,
              ),
              const SizedBox(height: 14),

              // ── Zone 4 Header & View Switcher ──
              _buildExecutionTabSwitcher(isDark, isArabic),
              const SizedBox(height: 10),

              // ── Zone 4 Content: Stage Shipments Execution Table OR Cockpit Split-Pane ──
              if (_activeExecutionTab == 0) ...[
                // Shipments Table matching user request with all operational information
                StageExecutionSection(
                  boardData: boardAsync.valueOrNull,
                  allImportFiles: allImportFiles,
                  trackingMap: trackingMap,
                  selectedPhaseId: _selectedPhaseId,
                  selectedStepCode: _selectedStepCode,
                  searchQuery: _tableSearchQuery,
                  searchController: _tableSearchController,
                  onSearchChanged: (val) => setState(() => _tableSearchQuery = val),
                  onRefresh: widget.onRefresh,
                ),
              ] else ...[
                // Cockpit & Urgent Actions Queue
                OperationalSplitPaneView(
                  initialItems: urgentActionItems,
                  onShipmentSelected: (item) {},
                  onExecuteAction: (item) {
                    ScaffoldMessenger.of(context).showSnackBar(
                      AppTheme.snackBar(
                        context,
                        isArabic
                            ? 'جاري تنفيذ: ${item.actionRequired} للملف ${item.fileNumber}'
                            : 'Executing: ${item.actionRequired} for file ${item.fileNumber}',
                        severity: item.isOverdue ? AppSeverity.danger : AppSeverity.info,
                      ),
                    );
                  },
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildExecutionTabSwitcher(bool isDark, bool isArabic) {
    return Wrap(
      spacing: 8,
      runSpacing: 6,
      alignment: WrapAlignment.spaceBetween,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        Wrap(
          spacing: 8,
          runSpacing: 6,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            _buildTabBtn(
              index: 0,
              label: isArabic
                  ? 'جدول تنفيذ شحنات المرحلة (بيانات تفصيلية)'
                  : 'Stage Shipments Execution Table (Detailed)',
              icon: Icons.table_chart_outlined,
              isDark: isDark,
            ),
            _buildTabBtn(
              index: 1,
              label: isArabic
                  ? 'كابينة الشحنة المركزة والإجراءات العاجلة'
                  : 'Focused Shipment Cockpit & Urgent Actions',
              icon: Icons.dashboard_outlined,
              isDark: isDark,
            ),
          ],
        ),
        if (_selectedPhaseId != null || _selectedStepCode != null)
          AppButton(
            label: isArabic ? 'إلغاء تصفية المرحلة' : 'Clear Phase Filter',
            icon: Icons.filter_alt_off_outlined,
            variant: AppButtonVariant.outline,
            size: AppButtonSize.small,
            onPressed: () {
              setState(() {
                _selectedPhaseId = null;
                _selectedStepCode = null;
              });
            },
          ),
      ],
    );
  }

  Widget _buildTabBtn({
    required int index,
    required String label,
    required IconData icon,
    required bool isDark,
  }) {
    final isSelected = _activeExecutionTab == index;

    return InkWell(
      onTap: () => setState(() => _activeExecutionTab = index),
      borderRadius: BorderRadius.circular(AppTheme.radiusSm),
      child: Container(
        padding: const EdgeInsetsDirectional.symmetric(horizontal: 12, vertical: 6),
        decoration: BoxDecoration(
          color: isSelected
              ? AppTheme.cobalt
              : (isDark ? AppTheme.darkSurface : AppTheme.surface),
          borderRadius: BorderRadius.circular(AppTheme.radiusSm),
          border: Border.all(
            color: isSelected
                ? AppTheme.cobalt
                : (isDark ? AppTheme.darkBorder : AppTheme.border),
          ),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              icon,
              size: 14,
              color: isSelected
                  ? AppTheme.white
                  : (isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary),
            ),
            const SizedBox(width: 6),
            Text(
              label,
              style: TextStyle(
                fontSize: 11.5,
                fontWeight: isSelected ? FontWeight.bold : FontWeight.w500,
                color: isSelected
                    ? AppTheme.white
                    : (isDark ? AppTheme.darkTextPrimary : AppTheme.textPrimary),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

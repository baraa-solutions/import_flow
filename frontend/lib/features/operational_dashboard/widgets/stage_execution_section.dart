import 'package:flutter/material.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/services/display_name_resolver.dart';
import '../../../../core/theme/app_theme.dart';
import '../../import_files/models/import_file_model.dart';
import '../../lifecycle_board/models/lifecycle_board_model.dart';
import '../../lifecycle_board/widgets/kanban_shipments_table.dart';
import '../../lifecycle_board/widgets/kanban_table_top_bar.dart';
import '../../lifecycle_board/widgets/lifecycle_board_helpers.dart';

/// Stage Shipments Execution Section displaying filtered shipments for the active phase/step
/// with full operational details, timeline dossier actions, step advance dialogs, and export tools.
class StageExecutionSection extends StatelessWidget {
  final LifecycleBoardSummaryModel? boardData;
  final List<ImportFileModel> allImportFiles;
  final Map<String, LiveLogisticsTrackingItemModel> trackingMap;
  final int? selectedPhaseId;
  final String? selectedStepCode;
  final String searchQuery;
  final TextEditingController searchController;
  final ValueChanged<String> onSearchChanged;
  final VoidCallback? onRefresh;

  const StageExecutionSection({
    super.key,
    required this.boardData,
    required this.allImportFiles,
    required this.trackingMap,
    required this.selectedPhaseId,
    required this.selectedStepCode,
    required this.searchQuery,
    required this.searchController,
    required this.onSearchChanged,
    this.onRefresh,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final isDark = AppTheme.isDark(context);
    final isAr = Directionality.of(context) == TextDirection.rtl;

    final allShipments = boardData?.allShipments ?? [];
    final phases = boardData?.phases ?? [];

    final filteredShipments = allShipments.where((s) {
      final matchesStep = selectedStepCode == null || s.stepCode == selectedStepCode;
      final matchesPhase = selectedPhaseId == null ||
          isStepInPhase(s.stepCode, selectedPhaseId!, phases);

      final shipmentName = DisplayNameResolver.resolveShipmentNameByCode(
        s.importFileCode,
        shipments: allImportFiles,
        isArabic: isAr,
      );

      final matchesSearch = searchQuery.isEmpty ||
          s.importFileCode.toLowerCase().contains(searchQuery.toLowerCase()) ||
          shipmentName.toLowerCase().contains(searchQuery.toLowerCase()) ||
          s.companyName.toLowerCase().contains(searchQuery.toLowerCase()) ||
          s.supplierName.toLowerCase().contains(searchQuery.toLowerCase()) ||
          (s.poNumber != null && s.poNumber!.toLowerCase().contains(searchQuery.toLowerCase())) ||
          (s.notes != null && s.notes!.toLowerCase().contains(searchQuery.toLowerCase()));

      if (selectedStepCode != null) {
        return matchesStep && matchesSearch;
      } else if (selectedPhaseId != null) {
        return matchesPhase && matchesSearch;
      }
      return matchesSearch;
    }).toList();

    return SelectionArea(
      child: Container(
        decoration: BoxDecoration(
          color: isDark ? AppTheme.darkCardBackground : AppTheme.surface,
          borderRadius: BorderRadius.circular(AppTheme.radiusMd),
          border: Border.all(
            color: isDark ? AppTheme.darkBorder : AppTheme.border,
          ),
          boxShadow: isDark
              ? null
              : [
                  BoxShadow(
                    color: AppTheme.charcoal.withValues(alpha: 0.04),
                    blurRadius: 3,
                    offset: const Offset(0, 1),
                  ),
                ],
        ),
        clipBehavior: Clip.antiAlias,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // ── Top Toolbar with Phase Badge, Count, Exports & Search ──
            KanbanTableTopBar(
              filteredShipments: filteredShipments,
              phases: phases,
              allImportFiles: allImportFiles,
              selectedPhaseId: selectedPhaseId,
              selectedStepCode: selectedStepCode,
              searchController: searchController,
              onSearchChanged: onSearchChanged,
            ),

            // ── Shipments Data Table or Empty State ──
            SizedBox(
              height: 380,
              child: filteredShipments.isEmpty
                  ? _buildEmptyState(context, l10n, isDark)
                  : KanbanShipmentsTable(
                      shipments: filteredShipments,
                      phases: phases,
                      allImportFiles: allImportFiles,
                      trackingMap: trackingMap,
                    ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildEmptyState(BuildContext context, AppLocalizations l10n, bool isDark) {
    return Center(
      child: Padding(
        padding: const EdgeInsetsDirectional.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              Icons.folder_open_outlined,
              size: 44,
              color: isDark ? AppTheme.darkBorder : AppTheme.border,
            ),
            const SizedBox(height: 8),
            Text(
              l10n.noShipmentsInStage,
              style: TextStyle(
                fontSize: 13,
                fontWeight: FontWeight.bold,
                color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
              ),
            ),
            const SizedBox(height: 3),
            Text(
              l10n.noShipmentsInStageDesc,
              style: TextStyle(
                fontSize: 11,
                color: isDark ? AppTheme.darkTextMuted : AppTheme.textSecondary,
              ),
              textAlign: TextAlign.center,
            ),
          ],
        ),
      ),
    );
  }
}

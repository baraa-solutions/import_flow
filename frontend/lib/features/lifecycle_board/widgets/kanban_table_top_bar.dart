import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/services/display_name_resolver.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../import_files/models/import_file_model.dart';
import '../models/lifecycle_board_model.dart';
import '../services/lifecycle_board_export_service.dart';
import 'lifecycle_board_helpers.dart';

/// Top toolbar for the Kanban shipments table with filter chips, canonical AppButtons, and search input.
class KanbanTableTopBar extends StatelessWidget {
  final List<ShipmentStageCardModel> filteredShipments;
  final List<PhaseSummaryModel> phases;
  final List<ImportFileModel> allImportFiles;
  final int? selectedPhaseId;
  final String? selectedStepCode;
  final TextEditingController searchController;
  final ValueChanged<String> onSearchChanged;

  const KanbanTableTopBar({
    super.key,
    required this.filteredShipments,
    required this.phases,
    required this.allImportFiles,
    required this.selectedPhaseId,
    required this.selectedStepCode,
    required this.searchController,
    required this.onSearchChanged,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final isAr = Directionality.of(context) == TextDirection.rtl;
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final filteredCount = filteredShipments.length;

    String selectedTitle = l10n.allShipmentsAllPhases;
    Color badgeColor = AppTheme.cobalt;

    if (selectedStepCode != null) {
      final cleanStepName = DisplayNameResolver.resolveStepName(selectedStepCode!, isArabic: isAr);
      selectedTitle = cleanStepName;
      final phaseStr = kLifecycleStepPhases[selectedStepCode!];
      final phaseId = int.tryParse(phaseStr ?? '1') ?? 1;
      final p = phases.firstWhere((ph) => ph.phaseId == phaseId, orElse: () => phases[0]);
      badgeColor = parseHexColor(p.colorHex);
    } else if (selectedPhaseId != null) {
      final p = phases.firstWhere((ph) => ph.phaseId == selectedPhaseId, orElse: () => phases[0]);
      selectedTitle = l10n.lifecyclePhaseName(p.phaseId, p.titleAr, p.titleEn);
      badgeColor = parseHexColor(p.colorHex);
    }

    return SelectionArea(
      child: Container(
        height: 44,
        padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 5),
        decoration: BoxDecoration(
          color: isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt,
          borderRadius: const BorderRadiusDirectional.only(
            topStart: Radius.circular(7),
            topEnd: Radius.circular(7),
          ),
          border: Border(
            bottom: BorderSide(color: isDark ? AppTheme.darkBorder : AppTheme.border),
          ),
        ),
        child: SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(
            children: [
              // ── Phase / Step Badge ──
              Container(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
                decoration: BoxDecoration(
                  color: badgeColor,
                  borderRadius: BorderRadius.circular(4),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      selectedTitle,
                      style: const TextStyle(
                        color: AppTheme.white,
                        fontWeight: FontWeight.bold,
                        fontSize: 11,
                      ),
                    ),
                    if (selectedStepCode != null) ...[
                      const SizedBox(width: 5),
                      LtrText(
                        '\u200E${selectedStepCode!}\u200E',
                        style: TextStyle(
                          color: AppTheme.white.withValues(alpha: 0.7),
                          fontSize: 10,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
              const SizedBox(width: 8),

              // ── Count Pill ──
              Container(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 3),
                decoration: BoxDecoration(
                  color: isDark ? AppTheme.darkBorder : AppTheme.border,
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Text(
                  l10n.shipmentsCountFormatted(filteredCount),
                  style: TextStyle(
                    fontSize: 11.0,
                    fontWeight: FontWeight.bold,
                    color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
                  ),
                ),
              ),
              const SizedBox(width: 12),

              // ── Canonical AppButton Exports ──
              AppButton(
                label: l10n.lifecycleExportTsvBtn,
                icon: Icons.table_chart_outlined,
                variant: AppButtonVariant.outline,
                size: AppButtonSize.small,
                onPressed: filteredShipments.isEmpty
                    ? null
                    : () => LifecycleBoardExportService.exportKanbanToTsv(
                          context: context,
                          shipments: filteredShipments,
                          allImportFiles: allImportFiles,
                          filterTitle: selectedTitle,
                        ),
              ),
              const SizedBox(width: 6),
              AppButton(
                label: l10n.lifecycleExportExcelBtn,
                icon: Icons.file_download_outlined,
                variant: AppButtonVariant.outline,
                size: AppButtonSize.small,
                onPressed: filteredShipments.isEmpty
                    ? null
                    : () => LifecycleBoardExportService.exportKanbanToExcel(
                          context: context,
                          shipments: filteredShipments,
                          allImportFiles: allImportFiles,
                          filterTitle: selectedTitle,
                        ),
              ),
              const SizedBox(width: 6),
              AppButton(
                label: l10n.lifecyclePrintPdfBtn,
                icon: Icons.picture_as_pdf_outlined,
                variant: AppButtonVariant.outline,
                size: AppButtonSize.small,
                onPressed: filteredShipments.isEmpty
                    ? null
                    : () => LifecycleBoardExportService.printOrSaveKanbanPdf(
                          context: context,
                          shipments: filteredShipments,
                          phases: phases,
                          allImportFiles: allImportFiles,
                          filterTitle: selectedTitle,
                        ),
              ),
              const SizedBox(width: 6),
              AppButton(
                label: l10n.lifecycleCopyDossierBtn,
                icon: Icons.content_copy_outlined,
                variant: AppButtonVariant.outline,
                size: AppButtonSize.small,
                onPressed: filteredShipments.isEmpty
                    ? null
                    : () => LifecycleBoardExportService.copyKanbanDossier(
                          context: context,
                          shipments: filteredShipments,
                          phases: phases,
                          allImportFiles: allImportFiles,
                          filterTitle: selectedTitle,
                        ),
              ),
              const SizedBox(width: 6),
              AppButton(
                label: isAr ? 'نسخ الجدول' : 'Copy Table',
                icon: Icons.copy_all_outlined,
                variant: AppButtonVariant.outline,
                size: AppButtonSize.small,
                onPressed: filteredShipments.isEmpty
                    ? null
                    : () => LifecycleBoardExportService.copyKanbanTable(
                          context: context,
                          shipments: filteredShipments,
                          allImportFiles: allImportFiles,
                        ),
              ),
              const SizedBox(width: 14),

              // ── Search Field ──
              SizedBox(
                width: 220,
                height: 32,
                child: ValueListenableBuilder<TextEditingValue>(
                  valueListenable: searchController,
                  builder: (context, val, _) {
                    return TextField(
                      controller: searchController,
                      onChanged: onSearchChanged,
                      style: TextStyle(
                        fontSize: 11,
                        color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                      ),
                      decoration: InputDecoration(
                        hintText: l10n.searchLifecycleTableHint,
                        hintStyle: TextStyle(
                          fontSize: 11,
                          color: isDark ? AppTheme.darkTextMuted : AppTheme.textMuted,
                        ),
                        prefixIcon: const Icon(Icons.search, size: 14, color: AppTheme.cobalt),
                        suffixIcon: val.text.isNotEmpty
                            ? IconButton(
                                icon: Icon(
                                  Icons.clear,
                                  size: 12,
                                  color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
                                ),
                                onPressed: () {
                                  searchController.clear();
                                  onSearchChanged('');
                                },
                              )
                            : null,
                        filled: true,
                        fillColor: isDark ? AppTheme.darkInputBackground : AppTheme.surface,
                        contentPadding: EdgeInsetsDirectional.zero,
                        border: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(5),
                          borderSide: BorderSide(
                            color: isDark ? AppTheme.darkBorder : AppTheme.border,
                          ),
                        ),
                        enabledBorder: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(5),
                          borderSide: BorderSide(
                            color: isDark ? AppTheme.darkBorder : AppTheme.border,
                          ),
                        ),
                      ),
                    );
                  },
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

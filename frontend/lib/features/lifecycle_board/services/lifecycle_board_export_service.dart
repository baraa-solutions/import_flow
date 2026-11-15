import '../../../core/utils/bidi_text.dart';
import 'package:flutter/material.dart';

import '../../../core/helpers/table_copy_helper.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/services/display_name_resolver.dart';
import '../../../core/widgets/widgets.dart';
import '../../import_files/models/import_file_model.dart';
import '../models/lifecycle_board_model.dart';
import 'lifecycle_board_pdf_builder.dart';
import 'lifecycle_kanban_export_helper.dart';
import 'lifecycle_radar_export_service.dart';

export 'lifecycle_kanban_export_helper.dart';

export 'lifecycle_radar_export_service.dart';

/// Central export and dossier generation service for the Lifecycle Board & Live Radar (Screen 48).
class LifecycleBoardExportService {
  // ===========================================================================
  // 1. KANBAN PHASES BOARD EXPORTS
  // ===========================================================================
  static String buildKanbanDossierText({
    required BuildContext context,
    required List<ShipmentStageCardModel> shipments,
    required List<PhaseSummaryModel> phases,
    List<ImportFileModel>? allImportFiles,
    String? filterTitle,
  }) {
    final l = context.l10n;
    final isAr = Directionality.of(context) == TextDirection.rtl;
    final sb = StringBuffer();

    sb.writeln('================================================================');
    sb.writeln(l.lifecycleDossierHeader);
    if (filterTitle != null && filterTitle.isNotEmpty) {
      sb.writeln('[$filterTitle]');
    }
    sb.writeln('================================================================');
    sb.writeln(l.totalActiveShipmentsCount(shipments.length, phases.length));
    sb.writeln();

    for (int i = 0; i < shipments.length; i++) {
      final s = shipments[i];
      final shipmentTitle = DisplayNameResolver.resolveShipmentTitleByCode(
        s.importFileCode,
        shipments: allImportFiles,
        isArabic: isAr,
        includeCodeSecondary: true,
      );
      final stepName = DisplayNameResolver.resolveStepName(s.stepCode, isArabic: isAr);
      sb.writeln('${i + 1}. $shipmentTitle - $stepName');
      sb.writeln('   ${l.colImportCompany}: ${s.companyName} | ${l.colForeignSupplier}: ${s.supplierName}');
      if (s.poNumber != null && s.poNumber!.isNotEmpty) {
        sb.writeln('   ${l.colPurchaseOrder}: ${s.poNumber}');
      }
      sb.writeln('   ${l.colModeAndIncoterm}: ${s.shipmentMode ?? "-"} | ${s.incotermCode ?? "-"}');
      sb.writeln('   ${l.colEstimatedValue}: ${s.estimatedCost != null ? s.estimatedCost!.toStringAsFixed(0) : "-"} ${s.estimatedCostCurrency ?? ""}');
      if (s.status == 'On-Hold') {
        sb.writeln('   ${l.lifecycleTsvHeaderStatus}: ${l.onHoldStatusTag}');
      }
      if (s.previousStepCode != null) {
        final prevStepName = DisplayNameResolver.resolveStepName(s.previousStepCode!, isArabic: isAr);
        sb.writeln('   ${l.colPreviousStep}: $prevStepName');
      }
      if (s.nextStepCode != null) {
        final nxtStepName = DisplayNameResolver.resolveStepName(s.nextStepCode!, isArabic: isAr);
        sb.writeln('   ${l.colNextStep}: $nxtStepName');
      }
      if (s.notes != null && s.notes!.isNotEmpty) {
        sb.writeln('   ${l.colNotesAndActivities}: ${s.notes}');
      }
      sb.writeln('----------------------------------------------------------------');
    }

    return stripBidiIsolates(sb.toString());
  }

  /// Copies the Kanban dossier to the system clipboard cleanly using [CopyHelper].
  static Future<void> copyKanbanDossier({
    required BuildContext context,
    required List<ShipmentStageCardModel> shipments,
    required List<PhaseSummaryModel> phases,
    List<ImportFileModel>? allImportFiles,
    String? filterTitle,
  }) async {
    final dossier = buildKanbanDossierText(
      context: context,
      shipments: shipments,
      phases: phases,
      allImportFiles: allImportFiles,
      filterTitle: filterTitle,
    );
    await CopyHelper.copy(
      context,
      dossier,
      customMessage: context.l10n.lifecycleCopyDossierSuccess,
    );
  }

  /// Copies the Kanban table as TSV directly to clipboard using [TableCopyHelper.copyTable].
  static Future<void> copyKanbanTable({
    required BuildContext context,
    required List<ShipmentStageCardModel> shipments,
    List<ImportFileModel>? allImportFiles,
  }) async {
    final l = context.l10n;
    final isAr = Directionality.of(context) == TextDirection.rtl;
    final headers = [
      l.operationalTsvHeaderShipmentName,
      l.lifecycleTsvHeaderFileCode,
      l.lifecycleTsvHeaderPreviousStep,
      l.lifecycleTsvHeaderCurrentStep,
      l.lifecycleTsvHeaderNextStep,
      l.lifecycleTsvHeaderCompany,
      l.lifecycleTsvHeaderSupplier,
      l.lifecycleTsvHeaderPoNumber,
      l.lifecycleTsvHeaderShipmentMode,
      l.lifecycleTsvHeaderEstimatedCost,
      l.lifecycleTsvHeaderStatus,
      l.lifecycleTsvHeaderNotes,
    ];
    final rows = shipments.map((s) {
      final shipmentName = DisplayNameResolver.resolveShipmentNameByCode(
        s.importFileCode,
        shipments: allImportFiles,
        isArabic: isAr,
      );
      final prevStep = s.previousStepCode != null
          ? DisplayNameResolver.resolveStepName(s.previousStepCode!, isArabic: isAr)
          : '-';
      final curStep = DisplayNameResolver.resolveStepName(s.stepCode, isArabic: isAr);
      final nxtStep = s.nextStepCode != null
          ? DisplayNameResolver.resolveStepName(s.nextStepCode!, isArabic: isAr)
          : '-';
      final statusStr = s.status == 'On-Hold' ? l.onHoldStatusTag : s.status;

      return [
        shipmentName,
        s.importFileCode,
        prevStep,
        curStep,
        nxtStep,
        s.companyName,
        s.supplierName,
        s.poNumber ?? '-',
        '${s.shipmentMode ?? "-"} | ${s.incotermCode ?? "-"}',
        '${s.estimatedCost != null ? s.estimatedCost!.toStringAsFixed(0) : "-"} ${s.estimatedCostCurrency ?? ""}',
        statusStr,
        s.notes ?? '',
      ];
    }).toList();

    await TableCopyHelper.copyTable(context, headers, rows);
  }

  /// Exports the Kanban shipments table to TSV format with UTF-8 BOM.
  static Future<void> exportKanbanToTsv({
    required BuildContext context,
    required List<ShipmentStageCardModel> shipments,
    List<ImportFileModel>? allImportFiles,
    String? filterTitle,
  }) async {
    await LifecycleKanbanExportHelper.exportToTsv(
      context: context,
      shipments: shipments,
      allImportFiles: allImportFiles,
      filterTitle: filterTitle,
    );
  }

  /// Exports the Kanban shipments table to unmerged CSV/Excel with UTF-8 BOM.
  static Future<void> exportKanbanToExcel({
    required BuildContext context,
    required List<ShipmentStageCardModel> shipments,
    List<ImportFileModel>? allImportFiles,
    String? filterTitle,
  }) async {
    await LifecycleKanbanExportHelper.exportToExcel(
      context: context,
      shipments: shipments,
      allImportFiles: allImportFiles,
      filterTitle: filterTitle,
    );
  }

  /// Generates vector A4 landscape Cairo PDF and opens printing / saving dialogue for Kanban board.

  /// Generates vector A4 landscape Cairo PDF and opens printing / saving dialogue for Kanban board.
  static Future<void> printOrSaveKanbanPdf({
    required BuildContext context,
    required List<ShipmentStageCardModel> shipments,
    required List<PhaseSummaryModel> phases,
    List<ImportFileModel>? allImportFiles,
    String? filterTitle,
  }) async {
    await LifecycleBoardPdfBuilder.printOrSaveKanbanPdf(
      context: context,
      shipments: shipments,
      phases: phases,
      allImportFiles: allImportFiles,
      filterTitle: filterTitle,
    );
  }

  // ===========================================================================
  // 2. LIVE LOGISTICS TRACKING RADAR EXPORTS (Delegated to LifecycleRadarExportService)
  // ===========================================================================

  static String buildRadarDossierText({
    required BuildContext context,
    required List<LiveLogisticsTrackingItemModel> items,
    List<ImportFileModel>? allImportFiles,
  }) => LifecycleRadarExportService.buildRadarDossierText(
        context: context, items: items, allImportFiles: allImportFiles);

  static Future<void> copyRadarDossier({
    required BuildContext context,
    required List<LiveLogisticsTrackingItemModel> items,
    List<ImportFileModel>? allImportFiles,
  }) => LifecycleRadarExportService.copyRadarDossier(
        context: context, items: items, allImportFiles: allImportFiles);

  static Future<void> copyRadarTable({
    required BuildContext context,
    required List<LiveLogisticsTrackingItemModel> items,
    List<ImportFileModel>? allImportFiles,
  }) => LifecycleRadarExportService.copyRadarTable(
        context: context, items: items, allImportFiles: allImportFiles);

  static Future<void> exportRadarToTsv({
    required BuildContext context,
    required List<LiveLogisticsTrackingItemModel> items,
    List<ImportFileModel>? allImportFiles,
  }) => LifecycleRadarExportService.exportRadarToTsv(
        context: context, items: items, allImportFiles: allImportFiles);

  static Future<void> exportRadarToExcel({
    required BuildContext context,
    required List<LiveLogisticsTrackingItemModel> items,
    List<ImportFileModel>? allImportFiles,
  }) => LifecycleRadarExportService.exportRadarToExcel(
        context: context, items: items, allImportFiles: allImportFiles);

  static Future<void> printOrSaveRadarPdf({
    required BuildContext context,
    required List<LiveLogisticsTrackingItemModel> items,
    List<ImportFileModel>? allImportFiles,
  }) => LifecycleRadarExportService.printOrSaveRadarPdf(
        context: context, items: items, allImportFiles: allImportFiles);
}

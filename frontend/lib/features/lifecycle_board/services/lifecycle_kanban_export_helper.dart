import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/services/display_name_resolver.dart';
import '../../../core/services/file_save_helper.dart';
import '../../import_files/models/import_file_model.dart';
import '../models/lifecycle_board_model.dart';

/// Helper handling file exports (TSV and Excel/CSV) for the Kanban board.
class LifecycleKanbanExportHelper {
  /// Exports the Kanban shipments table to tab-separated file (.tsv).
  static Future<void> exportToTsv({
    required BuildContext context,
    required List<ShipmentStageCardModel> shipments,
    List<ImportFileModel>? allImportFiles,
    String? filterTitle,
  }) async {
    final l = context.l10n;
    final isAr = Directionality.of(context) == TextDirection.rtl;
    final sb = StringBuffer();

    // Headers
    sb.writeln([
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
    ].join('\t'));

    for (final s in shipments) {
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

      sb.writeln([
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
      ].join('\t'));
    }

    final dateStr = DateTime.now().toIso8601String().split('T').first;
    await FileSaveHelper.saveText(
      context: context,
      textContent: sb.toString(),
      defaultFileName: 'Lifecycle_Kanban_$dateStr.tsv',
      dialogTitle: l.lifecycleExportTsvDialogTitle,
      allowedExtensions: ['tsv', 'txt'],
      addUtf8Bom: true,
    );
  }

  /// Exports the Kanban shipments table to unmerged CSV/Excel with UTF-8 BOM.
  static Future<void> exportToExcel({
    required BuildContext context,
    required List<ShipmentStageCardModel> shipments,
    List<ImportFileModel>? allImportFiles,
    String? filterTitle,
  }) async {
    final l = context.l10n;
    final isAr = Directionality.of(context) == TextDirection.rtl;
    final sb = StringBuffer();

    String escapeCsv(String text) {
      if (text.contains(',') || text.contains('"') || text.contains('\n')) {
        return '"${text.replaceAll('"', '""')}"';
      }
      return text;
    }

    // Headers
    sb.writeln([
      escapeCsv(l.operationalTsvHeaderShipmentName),
      escapeCsv(l.lifecycleTsvHeaderFileCode),
      escapeCsv(l.lifecycleTsvHeaderPreviousStep),
      escapeCsv(l.lifecycleTsvHeaderCurrentStep),
      escapeCsv(l.lifecycleTsvHeaderNextStep),
      escapeCsv(l.lifecycleTsvHeaderCompany),
      escapeCsv(l.lifecycleTsvHeaderSupplier),
      escapeCsv(l.lifecycleTsvHeaderPoNumber),
      escapeCsv(l.lifecycleTsvHeaderShipmentMode),
      escapeCsv(l.lifecycleTsvHeaderEstimatedCost),
      escapeCsv(l.lifecycleTsvHeaderStatus),
      escapeCsv(l.lifecycleTsvHeaderNotes),
    ].join(','));

    for (final s in shipments) {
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

      sb.writeln([
        escapeCsv(shipmentName),
        escapeCsv(s.importFileCode),
        escapeCsv(prevStep),
        escapeCsv(curStep),
        escapeCsv(nxtStep),
        escapeCsv(s.companyName),
        escapeCsv(s.supplierName),
        escapeCsv(s.poNumber ?? '-'),
        escapeCsv('${s.shipmentMode ?? "-"} | ${s.incotermCode ?? "-"}'),
        escapeCsv('${s.estimatedCost != null ? s.estimatedCost!.toStringAsFixed(0) : "-"} ${s.estimatedCostCurrency ?? ""}'),
        escapeCsv(statusStr),
        escapeCsv(s.notes ?? ''),
      ].join(','));
    }

    final dateStr = DateTime.now().toIso8601String().split('T').first;
    await FileSaveHelper.saveText(
      context: context,
      textContent: sb.toString(),
      defaultFileName: 'Lifecycle_Kanban_$dateStr.csv',
      dialogTitle: l.lifecycleExportExcelDialogTitle,
      allowedExtensions: ['csv', 'xlsx'],
      addUtf8Bom: true,
    );
  }
}

import 'dart:convert';
import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/services/file_save_helper.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../../import_files/models/import_file_model.dart';
import '../models/operational_dashboard_report_models.dart';
import 'operational_dashboard_pdf_builder.dart';

export '../models/operational_dashboard_report_models.dart';

/// Unified Export & Dossier Service for Operational Workspace Dashboard (Screen 0)
class OperationalDashboardExportService {
  static String _clean(String val) {
    return val.replaceAll('\t', ' ').replaceAll('\r', '').replaceAll('\n', ' ').trim();
  }

  static String _escapeCsv(String field) {
    if (field.contains(',') || field.contains('"') || field.contains('\n') || field.contains('\r')) {
      return '"${field.replaceAll('"', '""')}"';
    }
    return field;
  }

  /// 1. Export as TSV with UTF-8 BOM
  static Future<void> exportTsv({
    required BuildContext context,
    required List<ImportFileModel> shipments,
    String? filterSummary,
  }) async {
    final l = context.l10n;
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    final buffer = StringBuffer();

    // UTF-8 BOM
    buffer.write('\uFEFF');

    // Header
    buffer.writeln([
      _clean(l.operationalTsvHeaderShipmentName),
      _clean(l.operationalTsvHeaderFileCode),
      _clean(l.operationalTsvHeaderImporter),
      _clean(l.operationalTsvHeaderSupplier),
      _clean(l.operationalTsvHeaderPriority),
      _clean(l.operationalTsvHeaderCurrentPhase),
      _clean(l.operationalTsvHeaderOperationalStep),
      _clean(l.operationalTsvHeaderBroker),
      _clean(l.operationalTsvHeaderPoNumber),
      _clean(l.operationalTsvHeaderProgress),
      _clean(l.operationalTsvHeaderNextAction),
      _clean(l.operationalTsvHeaderStatus),
    ].join('\t'));

    // Rows
    for (final s in shipments) {
      final row = OperationalDashboardReportRow.fromImportFile(s, l, isArabic);
      buffer.writeln([
        _clean(row.shipmentName),
        _clean(row.importFileCode),
        _clean(row.companyName),
        _clean(row.supplierName),
        _clean(row.priority),
        _clean(row.currentPhase),
        _clean(row.operationalStep),
        _clean(row.brokerName),
        _clean(row.poNumber),
        '${row.progressPercent.toStringAsFixed(0)}%',
        _clean(row.nextAction),
        _clean(row.status),
      ].join('\t'));
    }

    final bytes = utf8.encode(buffer.toString());
    await FileSaveHelper.saveBytes(
      context: context,
      bytes: bytes,
      defaultFileName: 'operational_workspace_${DateTime.now().millisecondsSinceEpoch}.tsv',
      dialogTitle: l.operationalExportTsvDialogTitle,
      allowedExtensions: ['tsv', 'txt'],
    );
  }

  /// 2. Export as CSV with RFC-4180 Escaping & UTF-8 BOM
  static Future<void> exportCsv({
    required BuildContext context,
    required List<ImportFileModel> shipments,
    String? filterSummary,
  }) async {
    final l = context.l10n;
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    final buffer = StringBuffer();

    // UTF-8 BOM
    buffer.write('\uFEFF');

    // Header
    buffer.writeln([
      _escapeCsv(l.operationalTsvHeaderShipmentName),
      _escapeCsv(l.operationalTsvHeaderFileCode),
      _escapeCsv(l.operationalTsvHeaderImporter),
      _escapeCsv(l.operationalTsvHeaderSupplier),
      _escapeCsv(l.operationalTsvHeaderPriority),
      _escapeCsv(l.operationalTsvHeaderCurrentPhase),
      _escapeCsv(l.operationalTsvHeaderOperationalStep),
      _escapeCsv(l.operationalTsvHeaderBroker),
      _escapeCsv(l.operationalTsvHeaderPoNumber),
      _escapeCsv(l.operationalTsvHeaderProgress),
      _escapeCsv(l.operationalTsvHeaderNextAction),
      _escapeCsv(l.operationalTsvHeaderStatus),
    ].join(','));

    // Rows
    for (final s in shipments) {
      final row = OperationalDashboardReportRow.fromImportFile(s, l, isArabic);
      buffer.writeln([
        _escapeCsv(row.shipmentName),
        _escapeCsv(row.importFileCode),
        _escapeCsv(row.companyName),
        _escapeCsv(row.supplierName),
        _escapeCsv(row.priority),
        _escapeCsv(row.currentPhase),
        _escapeCsv(row.operationalStep),
        _escapeCsv(row.brokerName),
        _escapeCsv(row.poNumber),
        '${row.progressPercent.toStringAsFixed(0)}%',
        _escapeCsv(row.nextAction),
        _escapeCsv(row.status),
      ].join(','));
    }

    final bytes = utf8.encode(buffer.toString());
    await FileSaveHelper.saveBytes(
      context: context,
      bytes: bytes,
      defaultFileName: 'operational_workspace_${DateTime.now().millisecondsSinceEpoch}.csv',
      dialogTitle: l.operationalExportExcelDialogTitle,
      allowedExtensions: ['csv'],
    );
  }

  /// 3. Print / PDF View: Vector A4 Landscape with Cairo Font
  static Future<void> printPdf({
    required BuildContext context,
    required List<ImportFileModel> shipments,
    required String filterSummary,
    required String username,
  }) async {
    await OperationalDashboardPdfBuilder.printPdf(
      context: context,
      shipments: shipments,
      filterSummary: filterSummary,
      username: username,
    );
  }

  /// 4. Copy Dossier to Clipboard (Task D integrated)
  static void copyDossier({
    required BuildContext context,
    required List<ImportFileModel> shipments,
    required String filterSummary,
  }) {
    final l = context.l10n;
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    final buffer = StringBuffer();

    buffer.writeln('📋 ${l.operationalReportTitle}');
    buffer.writeln('═══════════════════════════════════════════════');
    if (filterSummary.isNotEmpty) {
      buffer.writeln('🔍 ${l.operationalDossierCriteria}$filterSummary');
    }
    buffer.writeln('📊 ${l.matchingShipments}: ${shipments.length} ${l.shipmentCountUnit}');
    buffer.writeln('───────────────────────────────────────────────');

    for (int i = 0; i < shipments.length; i++) {
      final r = OperationalDashboardReportRow.fromImportFile(shipments[i], l, isArabic);
      buffer.writeln('[${i + 1}] ${r.shipmentTitle}');
      buffer.writeln('    - ${l.operationalTsvHeaderImporter}: ${r.companyName} | ${l.operationalTsvHeaderSupplier}: ${r.supplierName}');
      buffer.writeln('    - ${l.operationalTsvHeaderPriority}: ${r.priority} | ${l.operationalTsvHeaderProgress}: ${r.progressPercent.toStringAsFixed(0)}%');
      buffer.writeln('    - ${l.operationalTsvHeaderCurrentPhase}: ${r.currentPhase} (${r.operationalStep})');
      buffer.writeln('    - ${l.operationalTsvHeaderBroker}: ${r.brokerName} | ${l.operationalTsvHeaderPoNumber}: ${r.poNumber}');
      buffer.writeln('    - ${l.operationalTsvHeaderNextAction}: ${r.nextAction}');
      buffer.writeln('');
    }

    CopyHelper.copy(
      context,
      buffer.toString(),
      customMessage: l.operationalCopiedDossierSuccess,
    );
  }
}

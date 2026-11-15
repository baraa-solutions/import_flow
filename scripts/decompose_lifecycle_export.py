import os

with open('frontend/lib/features/lifecycle_board/services/lifecycle_board_export_service.dart', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# 1. Kanban PDF: lines 304 to 468 (0-indexed: 303 to 468)
# Let's inspect where printOrSaveKanbanPdf starts and ends
pdf_start = None
pdf_end = None
radar_start = None

for i, line in enumerate(lines):
    if 'static Future<void> printOrSaveKanbanPdf' in line:
        pdf_start = i
    if '// 2. LIVE LOGISTICS TRACKING RADAR EXPORTS' in line:
        radar_start = i
    if pdf_start is not None and radar_start is None and line.strip() == '}' and i > 450:
        pdf_end = i + 1

print(f'pdf_start: {pdf_start}, pdf_end: {pdf_end}, radar_start: {radar_start}')

# Create lifecycle_board_pdf_builder.dart
kanban_pdf_content = """import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/services/display_name_resolver.dart';
import '../../../core/utils/bidi_text.dart';
import '../../import_files/models/import_file_model.dart';
import '../models/lifecycle_board_model.dart';

/// PDF builder for Lifecycle Board Kanban view.
class LifecycleBoardPdfBuilder {
""" + "".join(lines[pdf_start:pdf_end]) + "\n}\n"

with open('frontend/lib/features/lifecycle_board/services/lifecycle_board_pdf_builder.dart', 'w', encoding='utf-8') as f:
    f.write(kanban_pdf_content)
print('Created lifecycle_board_pdf_builder.dart')

# Create lifecycle_radar_export_service.dart
radar_lines = lines[radar_start:]
radar_content = """import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import '../../../core/helpers/table_copy_helper.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/services/display_name_resolver.dart';
import '../../../core/services/file_save_helper.dart';
import '../../../core/utils/bidi_text.dart';
import '../../../core/widgets/widgets.dart';
import '../../import_files/models/import_file_model.dart';
import '../models/lifecycle_board_model.dart';

/// Dedicated export and dossier service for Live Logistics Tracking Radar.
class LifecycleRadarExportService {
""" + "".join(radar_lines)

with open('frontend/lib/features/lifecycle_board/services/lifecycle_radar_export_service.dart', 'w', encoding='utf-8') as f:
    f.write(radar_content)
print('Created lifecycle_radar_export_service.dart')

# Now rewrite lifecycle_board_export_service.dart
kanban_lines = lines[:pdf_start]

# Add delegators and imports
header = """import 'package:flutter/material.dart';

import '../../../core/helpers/table_copy_helper.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/services/display_name_resolver.dart';
import '../../../core/services/file_save_helper.dart';
import '../../../core/widgets/widgets.dart';
import '../../import_files/models/import_file_model.dart';
import '../models/lifecycle_board_model.dart';
import 'lifecycle_board_pdf_builder.dart';
import 'lifecycle_radar_export_service.dart';

export 'lifecycle_radar_export_service.dart';

/// Central export and dossier generation service for the Lifecycle Board & Live Radar (Screen 48).
class LifecycleBoardExportService {
  // ===========================================================================
  // 1. KANBAN PHASES BOARD EXPORTS
  // ===========================================================================
"""

kanban_body = "".join(lines[23:pdf_start])

forwarding = """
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
"""

with open('frontend/lib/features/lifecycle_board/services/lifecycle_board_export_service.dart', 'w', encoding='utf-8') as f:
    f.write(header + kanban_body + forwarding)
print('Updated lifecycle_board_export_service.dart')

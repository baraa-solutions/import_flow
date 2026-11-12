import 'package:flutter/material.dart';
import 'lifecycle_radar_pdf_builder.dart';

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
  // 2. LIVE LOGISTICS TRACKING RADAR EXPORTS
  // ===========================================================================

  /// Builds a plain-text dossier of the Live Radar tracking items for clipboard copy.
  static String buildRadarDossierText({
    required BuildContext context,
    required List<LiveLogisticsTrackingItemModel> items,
    List<ImportFileModel>? allImportFiles,
  }) {
    final l = context.l10n;
    final isAr = Directionality.of(context) == TextDirection.rtl;
    final sb = StringBuffer();

    sb.writeln('================================================================');
    sb.writeln(l.radarDossierHeader);
    sb.writeln('================================================================');
    sb.writeln(l.shipmentsCountFormatted(items.length));
    sb.writeln();

    for (int i = 0; i < items.length; i++) {
      final item = items[i];
      final shipmentTitle = DisplayNameResolver.resolveShipmentTitleByCode(
        item.importFileCode,
        shipments: allImportFiles,
        isArabic: isAr,
        includeCodeSecondary: true,
      );
      sb.writeln('${i + 1}. $shipmentTitle - ${item.companyName} → ${item.supplierName}');
      sb.writeln('   ${l.radarTsvHeaderCarrierVessel}: ${item.carrierName ?? l.colCarrierUnderPrep} (${item.vesselName ?? "-"})');
      sb.writeln('   ${l.radarTsvHeaderBlRoute}: ${l.colBillOfLadingPrefix}: ${item.blNumber ?? l.colCarrierUnderPrep} | ${item.polName ?? "-"} → ${item.podName ?? "-"}');
      sb.writeln('   ${l.radarTsvHeaderArrivalStatus}: ${l.colEtaPrefix}: ${item.eta ?? "-"} | ${item.arrivalStatus}');
      if (item.accumulatedDemurrageFx > 0) {
        sb.writeln('   ${l.radarTsvHeaderDemurrageRisk}: ${l.demurrageIncurredBadge} (${l.demurrageFeesFormatted(item.accumulatedDemurrageFx.toStringAsFixed(0), item.accumulatedDemurrageEgp.toStringAsFixed(0))})');
      } else {
        final demRemainingStr = item.freeDaysRemaining != null ? l.freeDaysRemainingBadge(item.freeDaysRemaining) : '-';
        final demConsumedStr = item.freeDaysTotal != null ? l.freeDaysConsumed(item.usedFreeDays, item.freeDaysTotal) : '-';
        sb.writeln('   ${l.radarTsvHeaderDemurrageRisk}: $demRemainingStr ($demConsumedStr)');
      }
      sb.writeln('   ${l.radarTsvHeaderTestingStatus}: ${item.sampleTestStatus}');
      sb.writeln('   ${l.radarTsvHeaderDocReadiness}: ${item.docReadinessPercent.toStringAsFixed(0)}%');
      sb.writeln('----------------------------------------------------------------');
    }

    return stripBidiIsolates(sb.toString());
  }

  /// Copies the Live Logistics Radar dossier to the system clipboard cleanly using [CopyHelper].
  static Future<void> copyRadarDossier({
    required BuildContext context,
    required List<LiveLogisticsTrackingItemModel> items,
    List<ImportFileModel>? allImportFiles,
  }) async {
    final dossier = buildRadarDossierText(
      context: context,
      items: items,
      allImportFiles: allImportFiles,
    );
    await CopyHelper.copy(
      context,
      dossier,
      customMessage: context.l10n.lifecycleCopyDossierSuccess,
    );
  }

  /// Copies the Live Logistics Radar table as TSV directly to clipboard using [TableCopyHelper.copyTable].
  static Future<void> copyRadarTable({
    required BuildContext context,
    required List<LiveLogisticsTrackingItemModel> items,
    List<ImportFileModel>? allImportFiles,
  }) async {
    final l = context.l10n;
    final isAr = Directionality.of(context) == TextDirection.rtl;
    final headers = [
      l.operationalTsvHeaderShipmentName,
      l.radarTsvHeaderFileCode,
      l.radarTsvHeaderCarrierVessel,
      l.radarTsvHeaderBlRoute,
      l.radarTsvHeaderArrivalStatus,
      l.radarTsvHeaderDemurrageRisk,
      l.radarTsvHeaderTestingStatus,
      l.radarTsvHeaderDocReadiness,
    ];
    final rows = items.map((item) {
      final shipmentName = DisplayNameResolver.resolveShipmentNameByCode(
        item.importFileCode,
        shipments: allImportFiles,
        isArabic: isAr,
      );
      final carrierVessel = '${item.carrierName ?? l.colCarrierUnderPrep} (${item.vesselName ?? "-"})';
      final blRoute = '${item.blNumber ?? l.colCarrierUnderPrep} | ${item.polName ?? "-"} -> ${item.podName ?? "-"}';
      final arrivalStr = '${item.eta ?? "-"} (${item.arrivalStatus})';
      final demurrageStr = item.accumulatedDemurrageFx > 0
          ? '${l.demurrageIncurredBadge}: \$${item.accumulatedDemurrageFx.toStringAsFixed(0)}'
          : (item.freeDaysRemaining != null ? l.freeDaysRemainingBadge(item.freeDaysRemaining) : '-');

      return [
        shipmentName,
        item.importFileCode,
        carrierVessel,
        blRoute,
        arrivalStr,
        demurrageStr,
        item.sampleTestStatus,
        '${item.docReadinessPercent.toStringAsFixed(0)}%',
      ];
    }).toList();

    await TableCopyHelper.copyTable(context, headers, rows);
  }

  /// Exports the Live Radar table to TSV format with UTF-8 BOM.
  static Future<void> exportRadarToTsv({
    required BuildContext context,
    required List<LiveLogisticsTrackingItemModel> items,
    List<ImportFileModel>? allImportFiles,
  }) async {
    final l = context.l10n;
    final isAr = Directionality.of(context) == TextDirection.rtl;
    final sb = StringBuffer();

    sb.writeln([
      l.operationalTsvHeaderShipmentName,
      l.radarTsvHeaderFileCode,
      l.radarTsvHeaderCarrierVessel,
      l.radarTsvHeaderBlRoute,
      l.radarTsvHeaderArrivalStatus,
      l.radarTsvHeaderDemurrageRisk,
      l.radarTsvHeaderTestingStatus,
      l.radarTsvHeaderDocReadiness,
    ].join('\t'));

    for (final item in items) {
      final shipmentName = DisplayNameResolver.resolveShipmentNameByCode(
        item.importFileCode,
        shipments: allImportFiles,
        isArabic: isAr,
      );
      final carrierVessel = '${item.carrierName ?? l.colCarrierUnderPrep} (${item.vesselName ?? "-"})';
      final blRoute = '${item.blNumber ?? l.colCarrierUnderPrep} | ${item.polName ?? "-"} -> ${item.podName ?? "-"}';
      final arrivalStr = '${item.eta ?? "-"} (${item.arrivalStatus})';
      final demurrageStr = item.accumulatedDemurrageFx > 0
          ? '${l.demurrageIncurredBadge}: \$${item.accumulatedDemurrageFx.toStringAsFixed(0)}'
          : (item.freeDaysRemaining != null ? l.freeDaysRemainingBadge(item.freeDaysRemaining) : '-');

      sb.writeln([
        shipmentName,
        '${item.importFileCode} (${item.shipmentMode ?? "-"}|${item.incotermCode ?? "-"})',
        carrierVessel,
        blRoute,
        arrivalStr,
        demurrageStr,
        item.sampleTestStatus,
        '${item.docReadinessPercent.toStringAsFixed(0)}%',
      ].join('\t'));
    }

    final dateStr = DateTime.now().toIso8601String().split('T').first;
    await FileSaveHelper.saveText(
      context: context,
      textContent: sb.toString(),
      defaultFileName: 'Logistics_Radar_$dateStr.tsv',
      dialogTitle: l.radarExportTsvDialogTitle,
      allowedExtensions: ['tsv', 'txt'],
      addUtf8Bom: true,
    );
  }

  /// Exports the Live Radar table to unmerged CSV/Excel with UTF-8 BOM.
  static Future<void> exportRadarToExcel({
    required BuildContext context,
    required List<LiveLogisticsTrackingItemModel> items,
    List<ImportFileModel>? allImportFiles,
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

    sb.writeln([
      escapeCsv(l.operationalTsvHeaderShipmentName),
      escapeCsv(l.radarTsvHeaderFileCode),
      escapeCsv(l.radarTsvHeaderCarrierVessel),
      escapeCsv(l.radarTsvHeaderBlRoute),
      escapeCsv(l.radarTsvHeaderArrivalStatus),
      escapeCsv(l.radarTsvHeaderDemurrageRisk),
      escapeCsv(l.radarTsvHeaderTestingStatus),
      escapeCsv(l.radarTsvHeaderDocReadiness),
    ].join(','));

    for (final item in items) {
      final shipmentName = DisplayNameResolver.resolveShipmentNameByCode(
        item.importFileCode,
        shipments: allImportFiles,
        isArabic: isAr,
      );
      final carrierVessel = '${item.carrierName ?? l.colCarrierUnderPrep} (${item.vesselName ?? "-"})';
      final blRoute = '${item.blNumber ?? l.colCarrierUnderPrep} | ${item.polName ?? "-"} -> ${item.podName ?? "-"}';
      final arrivalStr = '${item.eta ?? "-"} (${item.arrivalStatus})';
      final demurrageStr = item.accumulatedDemurrageFx > 0
          ? '${l.demurrageIncurredBadge}: \$${item.accumulatedDemurrageFx.toStringAsFixed(0)}'
          : (item.freeDaysRemaining != null ? l.freeDaysRemainingBadge(item.freeDaysRemaining) : '-');

      sb.writeln([
        escapeCsv(shipmentName),
        escapeCsv('${item.importFileCode} (${item.shipmentMode ?? "-"}|${item.incotermCode ?? "-"})'),
        escapeCsv(carrierVessel),
        escapeCsv(blRoute),
        escapeCsv(arrivalStr),
        escapeCsv(demurrageStr),
        escapeCsv(item.sampleTestStatus),
        escapeCsv('${item.docReadinessPercent.toStringAsFixed(0)}%'),
      ].join(','));
    }

    final dateStr = DateTime.now().toIso8601String().split('T').first;
    await FileSaveHelper.saveText(
      context: context,
      textContent: sb.toString(),
      defaultFileName: 'Logistics_Radar_$dateStr.csv',
      dialogTitle: l.radarExportExcelDialogTitle,
      allowedExtensions: ['csv', 'xlsx'],
      addUtf8Bom: true,
    );
  }

  /// Generates vector A4 landscape Cairo PDF for Live Logistics Tracking Radar.
  /// Generates vector A4 landscape Cairo PDF for Live Logistics Tracking Radar.
  static Future<void> printOrSaveRadarPdf({
    required BuildContext context,
    required List<LiveLogisticsTrackingItemModel> items,
    List<ImportFileModel>? allImportFiles,
  }) async {
    await LifecycleRadarPdfBuilder.printOrSaveRadarPdf(
      context: context,
      items: items,
      allImportFiles: allImportFiles,
    );
  }
}

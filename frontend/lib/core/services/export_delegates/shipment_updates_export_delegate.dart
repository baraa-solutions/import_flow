import 'package:flutter/material.dart';

import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/file_save_helper.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/core/services/xlsx_workbook_builder.dart';
import 'package:frontend/features/shipment_updates/models/shipment_update_model.dart';

import 'helpers/shipment_updates_list_pdf_helper.dart';
import 'helpers/shipment_updates_slip_pdf_helper.dart';

class ShipmentUpdatesExportDelegate {
  static String formatDateSafe(dynamic dt) =>
      MasterDataExportService.formatDateSafe(dt);

  static String buildFileName({
    String? shipmentCode,
    required String extension,
    bool isAr = true,
  }) {
    final resolver = ExportLanguageResolver(
      lang: isAr ? ExportLanguage.ar : ExportLanguage.en,
    );
    final rawEntity = (shipmentCode != null && shipmentCode.trim().isNotEmpty)
        ? shipmentCode.trim()
        : 'Sorour_Logistics';
    return resolver.buildDynamicFileName(
      companyOrEntityName: rawEntity,
      docType: isAr ? 'تحديثات_الشحنات' : 'Shipment_Updates',
      extension: extension,
    );
  }

  static String buildSlipFileName({
    required String updateCode,
    bool isAr = true,
  }) {
    final resolver = ExportLanguageResolver(
      lang: isAr ? ExportLanguage.ar : ExportLanguage.en,
    );
    final rawEntity =
        updateCode.trim().isNotEmpty ? updateCode.trim() : 'Sorour_Logistics';
    return resolver.buildDynamicFileName(
      companyOrEntityName: rawEntity,
      docType: isAr ? 'تحديث_الشحنة' : 'Shipment_Update',
      extension: 'pdf',
    );
  }

  /// Builds real OOXML `.xlsx` bytes for daily shipment updates.
  static List<int> buildShipmentUpdatesXlsxBytes(
    List<ShipmentUpdateLogModel> logs, {
    String? shipmentCode,
    bool isAr = true,
  }) {
    final headers = isAr
        ? const [
            'كود التحديث',
            'رقم الشحنة',
            'التاريخ',
            'نوع التحديث',
            'المرحلة المستهدفة',
            'حالة المرحلة',
            'الملاحظات والتفاصيل',
            'بند التكلفة المعدل',
            'التكلفة السابقة',
            'التكلفة الجديدة',
            'مستوى الأولوية',
            'المستخدم المسؤول',
          ]
        : const [
            'Update Code',
            'Shipment Code',
            'Date',
            'Category',
            'Target Phase',
            'Phase Status',
            'Notes & Details',
            'Adjusted Cost Item',
            'Previous Cost',
            'New Cost',
            'Priority',
            'Assigned User',
          ];

    final rows = logs
        .map<List<dynamic>>((log) => [
              log.updateCode,
              log.importFileCode,
              formatDateSafe(log.logDate),
              log.updateCategory,
              log.targetPhase,
              log.phaseStatus,
              log.note.replaceAll('\n', ' / '),
              log.adjustedCostItem ?? '—',
              log.previousCost,
              log.newCost,
              log.alertPriority,
              log.assignedUser,
            ])
        .toList();

    return XlsxWorkbookBuilder.build(
      headers: headers,
      rows: rows,
      sheetName: isAr ? 'تحديثات الشحنات' : 'Shipment Updates',
      rightToLeft: isAr,
    );
  }

  static Future<void> exportShipmentUpdatesToExcel(
    BuildContext context,
    List<ShipmentUpdateLogModel> logs, {
    String? shipmentCode,
    bool isAr = true,
  }) async {
    final xlsxBytes = buildShipmentUpdatesXlsxBytes(
      logs,
      shipmentCode: shipmentCode,
      isAr: isAr,
    );
    final filename = buildFileName(
      shipmentCode: shipmentCode,
      extension: 'xlsx',
      isAr: isAr,
    );

    if (!context.mounted) return;
    await FileSaveHelper.exportAndSaveFile(
      context: context,
      bytes: xlsxBytes,
      defaultFileName: filename,
      extension: 'xlsx',
      allowedExtensions: const ['xlsx'],
      customDialogTitle: isAr
          ? 'تصدير سجلات التحديثات إلى ملف إكسيل'
          : 'Export Shipment Updates to Excel',
    );
  }

  static Future<void> printOrSaveShipmentUpdatesListPdf(
    BuildContext context,
    List<ShipmentUpdateLogModel> logs, {
    String? shipmentCode,
    bool isAr = true,
  }) =>
      ShipmentUpdatesListPdfHelper.printOrSaveShipmentUpdatesListPdf(
        context,
        logs,
        fileName: buildFileName(
          shipmentCode: shipmentCode,
          extension: 'pdf',
          isAr: isAr,
        ),
        shipmentCode: shipmentCode,
        isAr: isAr,
      );

  static Future<void> printOrSaveShipmentUpdateSlipPdf(
    ShipmentUpdateLogModel log, {
    bool isAr = true,
  }) =>
      ShipmentUpdatesSlipPdfHelper.printOrSaveShipmentUpdateSlipPdf(
        log,
        fileName: buildSlipFileName(updateCode: log.updateCode, isAr: isAr),
        isAr: isAr,
      );
}

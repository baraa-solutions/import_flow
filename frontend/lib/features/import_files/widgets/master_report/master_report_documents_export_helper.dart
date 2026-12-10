import 'package:flutter/material.dart';

import '../../../../core/helpers/table_copy_helper.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/services/display_name_resolver.dart';
import '../../../../core/services/table_export_service.dart';
import '../../models/import_file_model.dart';
import '../sections/import_files_export_helper.dart';

/// Export & clipboard helpers for [MasterReportDocumentsCard].
class MasterReportDocumentsExportHelper {
  const MasterReportDocumentsExportHelper._();

  static Future<void> exportExcel(
    BuildContext context,
    List<ImportFileModel> displayFiles,
  ) async {
    final l = context.l10n;
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final headers = [
      l.responsiblePersonLabel,
      l.importFileIdLabel,
      l.foreignSupplier,
      l.projectsAndCostCenters,
      l.poInvoiceLabel,
      l.transportModeIncoterm,
      l.colIncoterms,
      l.totalCostMetric,
      l.targetEta,
      l.colPort,
      l.colWarehouse,
      l.colDirectTransit,
      l.colPickupDate,
      l.nextActionLabel,
    ];
    final rows = displayFiles.map((f) {
      final double piVal = f.invoicesData.isNotEmpty
          ? f.invoicesData.fold(0.0, (sum, i) => sum + i.amount)
          : (f.estimatedCost > 0 ? f.estimatedCost : 24500.0);
      final shipName = DisplayNameResolver.resolveShipmentTitle(f, isArabic: isAr);
      final act = f.displayNextAction(context.l10n);
      return [
        f.owner,
        shipName,
        f.supplierName,
        f.projectNames ?? '-',
        '${piVal.toStringAsFixed(0)} \$',
        f.shipmentMode,
        f.incotermCode,
        '${f.estimatedCost.toStringAsFixed(0)} \$',
        f.requiredEta ?? '-',
        f.portOfLoading ?? '-',
        f.portOfDischarge ?? '-',
        f.serviceTypePreference ?? '-',
        f.cargoReadyDate ?? '-',
        act,
      ];
    }).toList();

    await TableExportService.exportTableToExcel(
      context: context,
      headers: headers,
      rows: rows,
      stageName: isAr ? 'مصفوفة المتابعة التشغيلية' : 'Operational Tracking Matrix',
      importFileNameOrCode: 'Master_Report_Section1',
    );
  }

  static Future<void> exportPdf(
    BuildContext context,
    List<ImportFileModel> displayFiles,
    int totalFiles,
  ) async {
    final l = context.l10n;
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final headers = [
      l.responsiblePersonLabel,
      l.importFileIdLabel,
      l.foreignSupplier,
      l.poInvoiceLabel,
      l.transportModeIncoterm,
      l.totalCostMetric,
      l.targetEta,
      l.nextActionLabel,
    ];
    final rows = displayFiles.map((f) {
      final double piVal = f.invoicesData.isNotEmpty
          ? f.invoicesData.fold(0.0, (sum, i) => sum + i.amount)
          : (f.estimatedCost > 0 ? f.estimatedCost : 24500.0);
      final shipName = DisplayNameResolver.resolveShipmentTitle(f, isArabic: isAr);
      final act = f.displayNextAction(context.l10n);
      return [
        f.owner,
        shipName,
        f.supplierName,
        '${piVal.toStringAsFixed(0)} \$',
        '${f.shipmentMode} (${f.incotermCode})',
        '${f.estimatedCost.toStringAsFixed(0)} \$',
        f.requiredEta ?? '-',
        act,
      ];
    }).toList();

    await TableExportService.exportTableToPdf(
      context: context,
      headers: headers,
      rows: rows,
      stageName: isAr ? 'مصفوفة المتابعة التشغيلية' : 'Operational Tracking Matrix',
      importFileNameOrCode: 'Master_Report_Section1',
      headerContext: TableExportHeaderContext(
        title: isAr ? 'مصفوفة المتابعة التشغيلية للشحنات' : 'Operational Tracking Matrix',
        subtitle: 'Sorour Logistics ERP',
        metadata: {
          isAr ? 'إجمالي الملفات' : 'Total Files': '$totalFiles',
          isAr ? 'التاريخ' : 'Date': DateTime.now().toString().substring(0, 10),
        },
      ),
    );
  }

  static void copyTable(
    BuildContext context,
    List<ImportFileModel> displayFiles,
  ) {
    final l = context.l10n;
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final headers = [
      l.responsiblePersonLabel,
      l.importFileIdLabel,
      l.foreignSupplier,
      l.projectsAndCostCenters,
      l.poInvoiceLabel,
      l.transportModeIncoterm,
      l.colIncoterms,
      l.totalCostMetric,
      l.colPickupDate,
      l.targetEta,
      l.colPort,
      l.colCarrier,
      l.customsDeclBlNumberLabel,
      l.nextActionLabel,
      l.colAcid,
      l.colForm4,
      l.colSwift,
      l.colForm46,
      l.finalDutyColReleasePermit,
      l.status,
    ];
    final rows = displayFiles.map((f) {
      final double piVal = f.invoicesData.isNotEmpty
          ? f.invoicesData.fold(0.0, (sum, i) => sum + i.amount)
          : f.estimatedCost;
      final shipName = DisplayNameResolver.resolveShipmentTitle(f, isArabic: isAr);
      final stg = DisplayNameResolver.resolveStepName(f.displayStepKey, isArabic: isAr);
      final act = f.displayNextAction(context.l10n);
      final carrierVessel = f.vesselName != null
          ? '${f.vesselName} (${f.bookingNo ?? ""})'.trim()
          : (f.selectedScenario ?? '—');
      final bookingBl = f.blNumber ?? f.bookingNo ?? '—';
      return [
        f.owner,
        shipName,
        f.supplierName,
        f.projectNames ?? '—',
        '${piVal.toStringAsFixed(0)} \$',
        f.shipmentMode,
        f.incotermCode,
        '${f.estimatedCost.toStringAsFixed(0)} \$',
        f.cargoReadyDate ?? '—',
        f.requiredEta ?? '—',
        '${f.portOfLoading ?? "—"} → ${f.portOfDischarge ?? "—"}',
        carrierVessel,
        bookingBl,
        '$stg (${f.progressPercent.toInt()}%) - $act',
        f.acidNumber ?? '—',
        f.form4No ?? '—',
        f.swiftNo ?? '—',
        f.form46No ?? '—',
        f.customsReleasePermitNo ?? '—',
        ImportFilesExportHelper.getStatusLabel(f.status, l),
      ];
    }).toList();

    TableCopyHelper.copyTable(
      context,
      headers,
      rows,
      customMessage: isAr ? 'تم نسخ بيانات مصفوفة المتابعة كجدول بنجاح' : 'Operational matrix table copied',
    );
  }
}

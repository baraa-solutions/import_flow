import 'package:flutter/material.dart';

import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/file_save_helper.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/core/services/xlsx_workbook_builder.dart';
import 'package:frontend/features/demurrage_detention/models/demurrage_model.dart';

import 'helpers/demurrage_list_pdf_helper.dart';
import 'helpers/demurrage_slip_pdf_helper.dart';
import 'helpers/export_delegate_helpers.dart';

class DemurrageExportDelegate {
  static String formatDateSafe(dynamic dt) =>
      MasterDataExportService.formatDateSafe(dt);

  static String buildTrackingsExportFileName({
    String extension = 'csv',
    bool isAr = true,
  }) {
    final resolver = ExportLanguageResolver(
      lang: isAr ? ExportLanguage.ar : ExportLanguage.en,
    );
    return resolver.buildDynamicFileName(
      companyOrEntityName: 'Sorour_Logistics',
      docType:
          resolver.isArabic ? 'تتبع_غرامات_الحاويات' : 'Demurrage_Trackings',
      extension: extension,
    );
  }

  static String buildTrackingSlipPdfFileName(
    DemurrageTrackingModel tracking, {
    bool isAr = true,
  }) {
    final resolver = ExportLanguageResolver(
      lang: isAr ? ExportLanguage.ar : ExportLanguage.en,
    );
    return resolver.buildDynamicFileName(
      companyOrEntityName: tracking.trackingCode,
      docType: resolver.isArabic ? 'إذن_غرامات_حاويات' : 'Demurrage_Slip',
      extension: 'pdf',
    );
  }

  static String buildPoliciesExportFileName({
    String extension = 'csv',
    bool isAr = true,
  }) {
    final resolver = ExportLanguageResolver(
      lang: isAr ? ExportLanguage.ar : ExportLanguage.en,
    );
    return resolver.buildDynamicFileName(
      companyOrEntityName: 'Sorour_Logistics',
      docType: resolver.isArabic
          ? 'سياسات_غرامات_الخطوط'
          : 'Carrier_Demurrage_Policies',
      extension: extension,
    );
  }

  static List<String> _trackingHeaders(bool isAr) => isAr
      ? const [
          'كود التتبع',
          'رقم بوليصة الشحن',
          'الخط الملاحي',
          'ميناء الوصول',
          'تاريخ التفريغ',
          'تاريخ خروج البوابة',
          'تاريخ إرجاع الفارغ',
          'عدد الحاويات',
          'غرامات الخط',
          'غرامات التأخير',
          'أرضيات الميناء (EGP)',
          'العملة',
          'سعر الصرف',
          'إجمالي التكلفة التقديرية (EGP)',
          'حالة التتبع',
          'مرحل للتسوية',
        ]
      : const [
          'Tracking Code',
          'Bill of Lading No',
          'Shipping Line',
          'Arrival Port',
          'Discharge Date',
          'Gate-Out Date',
          'Empty Return Date',
          'Containers Count',
          'Demurrage Fee',
          'Detention Fee',
          'Port Storage (EGP)',
          'Currency',
          'Exchange Rate',
          'Total Cost (EGP)',
          'Status',
          'Pushed to Settlement',
        ];

  /// Builds CSV text without any leading BOM (`FileSaveHelper` adds single BOM).
  static String buildTrackingsCsv(
    List<DemurrageTrackingModel> trackings, {
    bool isAr = true,
  }) {
    final headers = _trackingHeaders(isAr);
    final csvContent = StringBuffer()
      ..writeln(ExportDelegateHelpers.csvRow(headers));

    for (final t in trackings) {
      csvContent.writeln(ExportDelegateHelpers.csvRow([
        t.trackingCode,
        t.billOfLadingNo,
        t.carrierName,
        t.portName,
        formatDateSafe(t.dischargeDate),
        t.gateOutDate != null
            ? formatDateSafe(t.gateOutDate)
            : (isAr ? 'لم تخرج بعد' : 'Not Gated Out'),
        t.emptyReturnDate != null
            ? formatDateSafe(t.emptyReturnDate)
            : (isAr ? 'لم تُعد بعد' : 'Not Returned'),
        t.containers.length.toString(),
        t.totalDemurrageFx.toStringAsFixed(2),
        t.totalDetentionFx.toStringAsFixed(2),
        t.totalStorageEgp.toStringAsFixed(2),
        t.currency,
        t.exchangeRate?.toStringAsFixed(2) ?? ExportDelegateHelpers.unknownValue,
        t.totalCostEgp.toStringAsFixed(2),
        t.status,
        t.isPushedToSettlement ? (isAr ? 'نعم' : 'Yes') : (isAr ? 'لا' : 'No'),
      ]));
    }
    return csvContent.toString();
  }

  /// Builds real OOXML `.xlsx` bytes for demurrage trackings.
  static List<int> buildTrackingsXlsxBytes(
    List<DemurrageTrackingModel> trackings, {
    bool isAr = true,
  }) {
    final rows = trackings
        .map<List<dynamic>>((t) => [
              t.trackingCode,
              t.billOfLadingNo,
              t.carrierName,
              t.portName,
              formatDateSafe(t.dischargeDate),
              t.gateOutDate != null
                  ? formatDateSafe(t.gateOutDate)
                  : (isAr ? 'لم تخرج بعد' : 'Not Gated Out'),
              t.emptyReturnDate != null
                  ? formatDateSafe(t.emptyReturnDate)
                  : (isAr ? 'لم تُعد بعد' : 'Not Returned'),
              t.containers.length,
              t.totalDemurrageFx,
              t.totalDetentionFx,
              t.totalStorageEgp,
              t.currency,
              t.exchangeRate,
              t.totalCostEgp,
              t.status,
              t.isPushedToSettlement
                  ? (isAr ? 'نعم' : 'Yes')
                  : (isAr ? 'لا' : 'No'),
            ])
        .toList();

    return XlsxWorkbookBuilder.build(
      headers: _trackingHeaders(isAr),
      rows: rows,
      sheetName: isAr ? 'تتبع الغرامات' : 'Demurrage Trackings',
      rightToLeft: isAr,
    );
  }

  static Future<void> exportDemurrageTrackingsToExcel(
    BuildContext context,
    List<DemurrageTrackingModel> trackings, {
    bool isAr = true,
  }) async {
    final xlsxBytes = buildTrackingsXlsxBytes(trackings, isAr: isAr);
    final filename = buildTrackingsExportFileName(extension: 'xlsx', isAr: isAr);
    if (!context.mounted) return;
    await FileSaveHelper.exportAndSaveFile(
      context: context,
      bytes: xlsxBytes,
      defaultFileName: filename,
      extension: 'xlsx',
      allowedExtensions: const ['xlsx'],
      customDialogTitle:
          isAr ? 'تصدير جلسات تتبع الحاويات' : 'Export Container Trackings',
    );
  }

  static Future<void> printOrSaveDemurrageTrackingsListPdf(
    BuildContext context,
    List<DemurrageTrackingModel> trackings, {
    bool isAr = true,
  }) =>
      DemurrageListPdfHelper.printOrSaveDemurrageTrackingsListPdf(
        context,
        trackings,
        fileName: buildTrackingsExportFileName(extension: 'pdf', isAr: isAr),
        isAr: isAr,
      );

  static Future<void> printOrSaveDemurrageTrackingSlipPdf(
    BuildContext context,
    DemurrageTrackingModel tracking, {
    bool isAr = true,
  }) =>
      DemurrageSlipPdfHelper.printOrSaveDemurrageTrackingSlipPdf(
        context,
        tracking,
        fileName: buildTrackingSlipPdfFileName(tracking, isAr: isAr),
        isAr: isAr,
      );

  static String generateDemurrageTrackingWhatsAppText(
    DemurrageTrackingModel tracking, {
    bool isAr = true,
  }) {
    if (isAr) {
      return '''
*إشعار غرامات وأرضيات الحاويات*
• *كود التتبع:* ${tracking.trackingCode}
• *بوليصة الشحن:* ${tracking.billOfLadingNo}
• *الخط الملاحي:* ${tracking.carrierName}
• *ميناء الوصول:* ${tracking.portName}
• *تاريخ التفريغ:* ${formatDateSafe(tracking.dischargeDate)}
• *خروج البوابة:* ${tracking.gateOutDate != null ? formatDateSafe(tracking.gateOutDate) : "لم تخرج بعد"}
• *إعادة الفارغ:* ${tracking.emptyReturnDate != null ? formatDateSafe(tracking.emptyReturnDate) : "لم تُعد بعد"}
• *عدد الحاويات:* ${tracking.containers.length}
• *إجمالي الغرامات:* ${tracking.totalCostEgp.toStringAsFixed(2)} جنيه مصري
• *الحالة التشغيلية:* ${tracking.status}
_تم الإنشاء عبر Sorour Logistics ERP_
'''
          .trim();
    }
    return '''
*Sorour Logistics ERP — Demurrage & Port Storage Status Notice*
• *Tracking Code:* ${tracking.trackingCode}
• *Bill of Lading:* ${tracking.billOfLadingNo}
• *Shipping Line:* ${tracking.carrierName}
• *Arrival Port:* ${tracking.portName}
• *Discharge Date:* ${formatDateSafe(tracking.dischargeDate)}
• *Gate-Out:* ${tracking.gateOutDate != null ? formatDateSafe(tracking.gateOutDate) : "Not Gated Out"}
• *Empty Return:* ${tracking.emptyReturnDate != null ? formatDateSafe(tracking.emptyReturnDate) : "Not Returned"}
• *Containers Count:* ${tracking.containers.length}
• *Total Accrued Cost:* ${tracking.totalCostEgp.toStringAsFixed(2)} EGP
• *Status:* ${tracking.status}
_Generated via Sorour Logistics ERP_
'''
        .trim();
  }

  static String generateDemurrageTrackingEmailSubject(
    DemurrageTrackingModel tracking, {
    bool isAr = true,
  }) {
    return isAr
        ? 'تقرير غرامات وأرضيات الشحنة [${tracking.trackingCode}] — بوليصة: ${tracking.billOfLadingNo}'
        : 'Demurrage & Storage Calculation [${tracking.trackingCode}] — B/L: ${tracking.billOfLadingNo}';
  }

  static String generateDemurrageTrackingEmailBody(
    DemurrageTrackingModel tracking, {
    bool isAr = true,
  }) =>
      generateDemurrageTrackingWhatsAppText(tracking, isAr: isAr);

  static List<String> _policyHeaders(bool isAr) => isAr
      ? const [
          'الخط الملاحي',
          'نوع الحاوية',
          'سماح الأرضيات (يوم)',
          'سماح الفارغ (يوم)',
          'سماح تخزين الميناء (يوم)',
          'رسم التخزين اليومي (EGP)',
          'العملة',
        ]
      : const [
          'Shipping Line',
          'Container Type',
          'Demurrage Free Days',
          'Detention Free Days',
          'Port Storage Free Days',
          'Daily Storage Rate (EGP)',
          'Currency',
        ];

  /// Builds CSV text without any leading BOM (`FileSaveHelper` adds single BOM).
  static String buildPoliciesCsv(
    List<DemurragePolicyModel> policies, {
    bool isAr = true,
  }) {
    final csvContent = StringBuffer()
      ..writeln(ExportDelegateHelpers.csvRow(_policyHeaders(isAr)));

    for (final p in policies) {
      csvContent.writeln(ExportDelegateHelpers.csvRow([
        p.carrierName,
        p.containerType,
        p.demurrageFreeDays.toString(),
        p.detentionFreeDays.toString(),
        p.portStorageFreeDays.toString(),
        p.portStorageDailyRateEgp.toStringAsFixed(2),
        p.currency,
      ]));
    }
    return csvContent.toString();
  }

  /// Builds real OOXML `.xlsx` bytes for carrier demurrage policies.
  static List<int> buildPoliciesXlsxBytes(
    List<DemurragePolicyModel> policies, {
    bool isAr = true,
  }) {
    final rows = policies
        .map<List<dynamic>>((p) => [
              p.carrierName,
              p.containerType,
              p.demurrageFreeDays,
              p.detentionFreeDays,
              p.portStorageFreeDays,
              p.portStorageDailyRateEgp,
              p.currency,
            ])
        .toList();

    return XlsxWorkbookBuilder.build(
      headers: _policyHeaders(isAr),
      rows: rows,
      sheetName: isAr ? 'سياسات الغرامات' : 'Carrier Policies',
      rightToLeft: isAr,
    );
  }

  static Future<void> exportDemurragePoliciesToExcel(
    BuildContext context,
    List<DemurragePolicyModel> policies, {
    bool isAr = true,
  }) async {
    final xlsxBytes = buildPoliciesXlsxBytes(policies, isAr: isAr);
    final filename = buildPoliciesExportFileName(extension: 'xlsx', isAr: isAr);
    if (!context.mounted) return;
    await FileSaveHelper.exportAndSaveFile(
      context: context,
      bytes: xlsxBytes,
      defaultFileName: filename,
      extension: 'xlsx',
      allowedExtensions: const ['xlsx'],
      customDialogTitle:
          isAr ? 'تصدير سياسات الخطوط الملاحية' : 'Export Carrier Policies',
    );
  }
}

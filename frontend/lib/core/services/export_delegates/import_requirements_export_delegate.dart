import 'package:flutter/material.dart';

import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/file_save_helper.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/core/services/xlsx_workbook_builder.dart';
import 'package:frontend/features/import_requirements/models/import_requirement_model.dart';

import 'helpers/import_requirements_list_pdf_helper.dart';
import 'helpers/import_requirements_slip_pdf_helper.dart';

class ImportRequirementsExportDelegate {
  static String formatDateSafe(dynamic dt) =>
      MasterDataExportService.formatDateSafe(dt);

  static String buildRequirementsExportFileName({
    String extension = 'csv',
    bool isAr = true,
  }) {
    final resolver = ExportLanguageResolver(
      lang: isAr ? ExportLanguage.ar : ExportLanguage.en,
    );
    return resolver.buildDynamicFileName(
      companyOrEntityName: 'Sorour_Logistics',
      docType:
          resolver.isArabic ? 'المتطلبات_الرقابية' : 'Import_Requirements',
      extension: extension,
    );
  }

  static String buildRequirementsRegistryPdfFileName({bool isAr = true}) {
    final resolver = ExportLanguageResolver(
      lang: isAr ? ExportLanguage.ar : ExportLanguage.en,
    );
    return resolver.buildDynamicFileName(
      companyOrEntityName: 'Sorour_Logistics',
      docType: resolver.isArabic
          ? 'سجل_المتطلبات_الرقابية'
          : 'Import_Requirements_Registry',
      extension: 'pdf',
    );
  }

  static String buildRequirementSlipPdfFileName(
    ImportRequirementModel req, {
    bool isAr = true,
  }) {
    final resolver = ExportLanguageResolver(
      lang: isAr ? ExportLanguage.ar : ExportLanguage.en,
    );
    final entity =
        (req.importFileCode != null && req.importFileCode!.trim().isNotEmpty)
            ? req.importFileCode!.trim()
            : req.assessmentCode;
    return resolver.buildDynamicFileName(
      companyOrEntityName: entity,
      docType:
          resolver.isArabic ? 'إشعار_متطلبات_رقابية' : 'Requirement_Slip',
      extension: 'pdf',
    );
  }

  /// Builds real OOXML `.xlsx` bytes for regulatory import requirements.
  static List<int> buildRequirementsXlsxBytes(
    List<ImportRequirementModel> reqs, {
    bool isAr = true,
  }) {
    final headers = isAr
        ? const [
            'كود التقييم',
            'رقم ملف الشحنة',
            'بند التعريفة',
            'وصف السلعة',
            'القيمة',
            'العملة',
            'بلد المنشأ',
            'المورد',
            'قرار ٤٣',
            'شهادة المنشأ',
            'فحص ما قبل الشحن',
            'الموافقات الرقابية',
            'الشهادات الفنية',
            'حالة الإبحار',
            'الحالة العامة',
            'مستوى المخاطر',
            'المقيّم',
            'الملاحظات',
          ]
        : const [
            'Assessment Code',
            'Import File',
            'HS Code',
            'Commodity',
            'Value',
            'Currency',
            'Origin',
            'Supplier',
            'Decree 43',
            'COO',
            'Inspection',
            'Permits',
            'Tech Certs',
            'Sailing Status',
            'Overall Status',
            'Risk Level',
            'Assessed By',
            'Notes',
          ];

    final rows = reqs.map<List<dynamic>>((r) {
      final decreeText = r.decree43Applicable
          ? (r.whiteListVerified
              ? (isAr ? 'مسجل ومعتمد' : 'Verified')
              : (r.decree43Justification ??
                  (isAr ? 'غير مسجل' : 'Not Registered')))
          : (isAr ? 'غير خاضع' : 'Not Applicable');
      final cooText = r.cooRequired
          ? '${r.cooType ?? "COO"}: ${r.cooStatus}'
          : (isAr ? 'غير مطلوب' : 'Not Required');
      final inspText = r.inspectionRequired
          ? '${r.inspectionBody ?? "—"}: ${r.inspectionStatus}'
          : (isAr ? 'غير مطلوب' : 'Not Required');
      final permitText = r.importPermitRequired
          ? '${r.permitIssuingAuthority ?? "—"}: ${r.permitStatus}'
          : (isAr ? 'غير مطلوب' : 'Not Required');
      final techText = [
        if (r.msdsRequired) 'MSDS: ${r.msdsStatus}',
        if (r.halalCertRequired) 'Halal: ${r.halalCertStatus}',
        if (r.coaRequired) 'COA: ${r.coaStatus}',
      ].join('; ');

      return [
        r.assessmentCode,
        r.importFileCode ?? '',
        r.hsCode ?? '',
        r.commodityDescription ?? '',
        r.shipmentValue,
        r.currency,
        r.countryOfOrigin ?? '',
        r.supplierName ?? '',
        decreeText,
        cooText,
        inspText,
        permitText,
        techText,
        r.sailingStatus,
        r.overallStatus,
        r.riskLevel,
        r.assessedBy,
        r.assessmentNotes ?? '',
      ];
    }).toList();

    return XlsxWorkbookBuilder.build(
      headers: headers,
      rows: rows,
      sheetName: isAr ? 'المتطلبات الرقابية' : 'Import Requirements',
      rightToLeft: isAr,
    );
  }

  static Future<String?> exportImportRequirementsToExcel(
    BuildContext context,
    List<ImportRequirementModel> reqs, {
    bool isAr = true,
  }) async {
    final xlsxBytes = buildRequirementsXlsxBytes(reqs, isAr: isAr);
    final filename =
        buildRequirementsExportFileName(extension: 'xlsx', isAr: isAr);
    return FileSaveHelper.exportAndSaveFile(
      context: context,
      bytes: xlsxBytes,
      defaultFileName: filename,
      extension: 'xlsx',
      allowedExtensions: const ['xlsx'],
      customDialogTitle: isAr
          ? 'تصدير دراسات المتطلبات الرقابية بصيغة إكسيل'
          : 'Export Regulatory Requirements to Excel',
    );
  }

  static Future<void> printOrSaveImportRequirementsListPdf(
    BuildContext context,
    List<ImportRequirementModel> reqs, {
    bool isAr = true,
  }) =>
      ImportRequirementsListPdfHelper.printOrSaveImportRequirementsListPdf(
        context,
        reqs,
        fileName: buildRequirementsRegistryPdfFileName(isAr: isAr),
        isAr: isAr,
      );

  static Future<void> printOrSaveImportRequirementSlipPdf(
    BuildContext context,
    ImportRequirementModel req, {
    bool isAr = true,
  }) =>
      ImportRequirementsSlipPdfHelper.printOrSaveImportRequirementSlipPdf(
        context,
        req,
        fileName: buildRequirementSlipPdfFileName(req, isAr: isAr),
        isAr: isAr,
      );

  static String generateImportRequirementWhatsAppText(
    ImportRequirementModel req, {
    bool isAr = true,
  }) {
    if (isAr) {
      return '''
*إشعار دراسة المتطلبات الرقابية*
• *كود التقييم:* ${req.assessmentCode}
• *ملف الشحنة:* ${req.importFileCode ?? "-"}
• *بند التعريفة:* ${req.hsCode ?? "-"} - ${req.commodityDescription ?? "-"}
• *القيمة:* ${req.shipmentValue.toStringAsFixed(2)} ${req.currency}
• *حالة الإبحار:* ${req.sailingStatus}
• *مستوى المخاطر:* ${req.riskLevel}
• *الحالة العامة:* ${req.overallStatus}
_تم الإنشاء عبر Sorour Logistics ERP_
'''
          .trim();
    }
    return '''
*Sorour Logistics ERP — Pre-Shipment Regulatory Compliance Summary*
• *Assessment Code:* ${req.assessmentCode}
• *Import File:* ${req.importFileCode ?? "-"}
• *HS Code:* ${req.hsCode ?? "-"} - ${req.commodityDescription ?? "-"}
• *Value:* ${req.shipmentValue.toStringAsFixed(2)} ${req.currency}
• *Sailing Status:* ${req.sailingStatus}
• *Risk Level:* ${req.riskLevel}
• *Overall Status:* ${req.overallStatus}
_Generated via Sorour Logistics ERP_
'''
        .trim();
  }

  static String generateImportRequirementEmailSubject(
    ImportRequirementModel req, {
    bool isAr = true,
  }) {
    return isAr
        ? 'دراسة المتطلبات الرقابية للشحنة [${req.assessmentCode}] — ${req.importFileCode ?? ""}'
        : 'Regulatory Compliance Assessment [${req.assessmentCode}] — ${req.importFileCode ?? ""}';
  }

  static String generateImportRequirementEmailBody(
    ImportRequirementModel req, {
    bool isAr = true,
  }) =>
      generateImportRequirementWhatsAppText(req, isAr: isAr);
}

import 'package:flutter/material.dart';

import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/file_save_helper.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/core/services/xlsx_workbook_builder.dart';
import 'package:frontend/features/customs_tariff/models/customs_tariff_model.dart';

import 'helpers/export_delegate_helpers.dart';
import 'helpers/tariff_pdf_helper.dart';

class TariffExportDelegate {
  static String formatDateSafe(dynamic dt) =>
      MasterDataExportService.formatDateSafe(dt);

  /// Formats a preferential agreement's `reduction_percentage` ratio (`0.5` -> `'50%'`).
  /// Returns `'—'` when null or unparseable instead of fabricating `100%`.
  static String formatReductionPercentage(dynamic raw) =>
      ExportDelegateHelpers.formatReductionPercent(raw);

  static String buildTariffsExportFileName({
    String extension = 'csv',
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    return resolver.buildDynamicFileName(
      companyOrEntityName: 'Sorour_Logistics',
      docType: resolver.isArabic ? 'التعريفة_الجمركية' : 'Customs_Tariffs',
      extension: extension,
    );
  }

  static String buildTariffPdfFileName(
    CustomsTariffModel tariff, {
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    return resolver.buildDynamicFileName(
      companyOrEntityName: tariff.hsCode.replaceAll('.', '_'),
      docType: resolver.isArabic ? 'بطاقة_بند_جمركي' : 'Customs_Tariff',
      extension: 'pdf',
    );
  }

  static Future<void> printOrSaveTariffPdf(
    CustomsTariffModel tariff,
    List<Map<String, dynamic>> agreements,
  ) =>
      TariffPdfHelper.printOrSaveTariffPdf(
        tariff,
        agreements,
        fileName: buildTariffPdfFileName(tariff),
      );

  /// Builds real OOXML `.xlsx` bytes for customs tariffs.
  static List<int> buildTariffsXlsxBytes(
    List<CustomsTariffModel> tariffs, {
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final isAr = lang == ExportLanguage.ar;
    final headers = isAr
        ? const [
            'كود البند الجمركي',
            'وصف البند',
            'التصنيف',
            'ضريبة الوارد %',
            'ضريبة القيمة المضافة %',
            'ضريبة الجدول %',
            'رسم التنمية %',
            'رسم الوارد %',
            'الجهة الرقابية',
            'يتطلب تسجيل مسبق',
            'يتطلب شهادة منشأ',
            'يتطلب فحص نوعي',
            'الحالة',
            'ملاحظات',
          ]
        : const [
            'HS Code',
            'Description',
            'Category',
            'Customs Duty %',
            'VAT %',
            'Schedule Tax %',
            'Development Fee %',
            'Import Fee %',
            'Regulatory Authority',
            'Requires ACID',
            'Requires COO',
            'Requires Inspection',
            'Status',
            'Notes',
          ];

    final rows = tariffs
        .map<List<dynamic>>((t) => [
              t.hsCode,
              t.hsDescription,
              isAr ? (t.categoryLabelArabic ?? '') : (t.customsCategory ?? ''),
              t.customsDutyRate,
              t.vatRate,
              t.scheduleTaxRate,
              t.developmentFeeRate,
              t.importFeeRate,
              t.regulatoryAuthority ?? '',
              t.requiresAcid ? (isAr ? 'نعم' : 'Yes') : (isAr ? 'لا' : 'No'),
              t.requiresCoo ? (isAr ? 'نعم' : 'Yes') : (isAr ? 'لا' : 'No'),
              t.requiresInspection ? (isAr ? 'نعم' : 'Yes') : (isAr ? 'لا' : 'No'),
              t.isActive ? (isAr ? 'نشط' : 'Active') : (isAr ? 'متوقف' : 'Inactive'),
              t.notes ?? '',
            ])
        .toList();

    return XlsxWorkbookBuilder.build(
      headers: headers,
      rows: rows,
      sheetName: isAr ? 'التعريفة الجمركية' : 'Customs Tariffs',
      rightToLeft: isAr,
    );
  }

  static Future<String?> exportTariffsToExcel(
    BuildContext context,
    List<CustomsTariffModel> tariffs, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final isAr = lang == ExportLanguage.ar;
    final xlsxBytes = buildTariffsXlsxBytes(tariffs, lang: lang);
    final filename =
        buildTariffsExportFileName(extension: 'xlsx', lang: lang);
    return FileSaveHelper.exportAndSaveFile(
      context: context,
      bytes: xlsxBytes,
      defaultFileName: filename,
      extension: 'xlsx',
      allowedExtensions: const ['xlsx'],
      customDialogTitle: isAr
          ? 'تصدير جدول التعريفة الجمركية بصيغة إكسيل'
          : 'Export Customs Tariffs to Excel',
    );
  }

  static String generateTariffWhatsAppText(
    CustomsTariffModel tariff,
    List<Map<String, dynamic>> agreements,
  ) {
    final b = StringBuffer();
    b.writeln('*Sorour Logistics ERP — بطاقة بند التعريفة الجمركية*');
    b.writeln('• *كود البند:* ${tariff.hsCode}');
    b.writeln('• *الوصف:* ${tariff.hsDescription}');
    if (tariff.customsCategory != null) {
      b.writeln('• *التصنيف:* ${tariff.categoryLabelArabic ?? tariff.customsCategory!}');
    }
    b.writeln('• *الحالة:* ${tariff.isActive ? "مفعّل" : "متوقف"}');
    b.writeln('\n*نسب الضرائب والرسوم:*');
    b.writeln('• ضريبة الوارد: ${tariff.customsDutyRate}%');
    b.writeln('• ضريبة القيمة المضافة: ${tariff.vatRate}%');
    if (tariff.scheduleTaxRate > 0) b.writeln('• ضريبة الجدول: ${tariff.scheduleTaxRate}%');
    if (tariff.developmentFeeRate > 0) b.writeln('• رسم التنمية: ${tariff.developmentFeeRate}%');
    if (tariff.importFeeRate > 0) b.writeln('• رسم الوارد: ${tariff.importFeeRate}%');
    if (tariff.regulatoryAuthority != null) {
      b.writeln('• *الجهة الرقابية:* ${tariff.regulatoryAuthority}');
    }
    if (tariff.priorApprovalNote != null && tariff.priorApprovalNote!.isNotEmpty) {
      b.writeln('• *الموافقات المسبقة:* ${tariff.priorApprovalNote}');
    }
    if (agreements.isNotEmpty) {
      b.writeln('\n*الاتفاقيات التفضيلية:*');
      for (final ag in agreements) {
        final name = ag['agreement_name'] ?? 'اتفاقية';
        final red = formatReductionPercentage(ag['reduction_percentage']);
        b.writeln('• $name - التخفيض: $red');
      }
    }
    b.writeln('\n_تم الإنشاء عبر Sorour Logistics ERP_');
    return b.toString().trim();
  }

  static String generateTariffEmailSubject(CustomsTariffModel tariff) {
    return 'بيان البند الجمركي والضرائب والرسوم [${tariff.hsCode}]';
  }

  static String generateTariffEmailBody(
    CustomsTariffModel tariff,
    List<Map<String, dynamic>> agreements,
  ) {
    final b = StringBuffer();
    b.writeln('تحية طيبة وبعد،،،\n');
    b.writeln('مرفق لسيادتكم بيان بنسب الضرائب والرسوم والاشتراطات الرقابية لبند التعريفة الجمركية:\n');
    b.writeln('- كود البند: ${tariff.hsCode}');
    b.writeln('- الوصف: ${tariff.hsDescription}');
    if (tariff.customsCategory != null) {
      b.writeln('- التصنيف الجمركي: ${tariff.categoryLabelArabic ?? tariff.customsCategory!}');
    }
    b.writeln('- ضريبة الوارد: ${tariff.customsDutyRate}%');
    b.writeln('- ضريبة القيمة المضافة: ${tariff.vatRate}%');
    if (tariff.scheduleTaxRate > 0) b.writeln('- ضريبة الجدول: ${tariff.scheduleTaxRate}%');
    if (tariff.developmentFeeRate > 0) b.writeln('- رسم التنمية: ${tariff.developmentFeeRate}%');
    if (tariff.importFeeRate > 0) b.writeln('- رسم الوارد: ${tariff.importFeeRate}%');
    if (tariff.regulatoryAuthority != null) {
      b.writeln('- الجهة الرقابية المختصة: ${tariff.regulatoryAuthority}');
    }
    if (tariff.priorApprovalNote != null && tariff.priorApprovalNote!.isNotEmpty) {
      b.writeln('- الاشتراطات والموافقات المسبقة: ${tariff.priorApprovalNote}');
    }
    if (agreements.isNotEmpty) {
      b.writeln('\nالاتفاقيات التفضيلية والإعفاءات المتاحة:');
      for (final ag in agreements) {
        final name = ag['agreement_name'] ?? 'اتفاقية';
        final red = formatReductionPercentage(ag['reduction_percentage']);
        b.writeln('• $name - نسبة التخفيض: $red - دول المنشأ: ${ag['origin_countries'] ?? "—"}');
      }
    }
    b.writeln('\nشاكرين حسن تعاونكم،،،');
    b.writeln('إدارة التخليص والعمليات الجمركية');
    b.writeln('Sorour Logistics ERP');
    return b.toString().trim();
  }
}

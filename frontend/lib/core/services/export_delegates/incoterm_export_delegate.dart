import 'package:flutter/material.dart';

import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/file_save_helper.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/core/services/xlsx_workbook_builder.dart';
import 'package:frontend/features/incoterms/models/incoterm_model.dart';

import 'helpers/incoterm_pdf_helper.dart';

class IncotermExportDelegate {
  static String formatDateSafe(dynamic dt) =>
      MasterDataExportService.formatDateSafe(dt);

  static String buildIncotermExportFileName(
    IncotermModel incoterm, {
    String extension = 'csv',
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    return resolver.buildDynamicFileName(
      companyOrEntityName: incoterm.incotermCode,
      docType: resolver.isArabic ? 'شرط_تجارة' : 'Incoterm',
      extension: extension,
    );
  }

  static Future<void> printOrSaveIncotermPdf(
    IncotermModel incoterm,
    List<IncotermResponsibilityModel> responsibilities,
  ) =>
      IncotermPdfHelper.printOrSaveIncotermPdf(
        incoterm,
        responsibilities,
        fileName: buildIncotermExportFileName(incoterm, extension: 'pdf'),
      );

  /// Builds real OOXML `.xlsx` bytes for an incoterm and its responsibility matrix.
  static List<int> buildIncotermXlsxBytes(
    IncotermModel incoterm,
    List<IncotermResponsibilityModel> responsibilities, {
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final isAr = lang == ExportLanguage.ar;
    final termResponsibilities = responsibilities
        .where((r) =>
            r.incotermId == incoterm.incotermId ||
            r.incotermCode == incoterm.incotermCode)
        .toList();

    final summaryRows = <List<dynamic>>[
      [isAr ? 'كود الشرط' : 'Incoterm Code', incoterm.incotermCode],
      [isAr ? 'اسم الشرط الكامل' : 'Full Name', incoterm.incotermName],
      [isAr ? 'الإصدار المعتمد' : 'Version', incoterm.version],
      [
        isAr ? 'حالة السجل' : 'Status',
        incoterm.isActive
            ? (isAr ? 'نشط ومفعّل' : 'Active')
            : (isAr ? 'غير نشط' : 'Inactive'),
      ],
      [
        isAr ? 'نقطة انتقال المخاطر' : 'Risk Transfer Point',
        incoterm.description ?? '—',
      ],
    ];

    final matrixSection = XlsxWorkbookSection(
      title: isAr
          ? 'مصفوفة توزيع بنود التكلفة والمسؤوليات'
          : 'Cost & Responsibility Matrix',
      headers: isAr
          ? const [
              'بند التكلفة',
              'التصنيف',
              'الجهة المسؤولة',
              'مدرج بسعر الفاتورة',
              'ملاحظات',
            ]
          : const [
              'Cost Item',
              'Category',
              'Responsible Party',
              'Included in Price',
              'Notes',
            ],
      rows: termResponsibilities
          .map<List<dynamic>>((r) => [
                r.costItemName ?? '—',
                r.costCategory ?? '—',
                IncotermPdfHelper.partyLabel(r.responsibleParty, isAr: isAr),
                r.includedInIncoterm
                    ? (isAr ? 'نعم' : 'Yes')
                    : (isAr ? 'لا' : 'No'),
                r.notes ?? '—',
              ])
          .toList(),
    );

    return XlsxWorkbookBuilder.build(
      headers: isAr ? const ['البيان', 'القيمة'] : const ['Field', 'Value'],
      rows: summaryRows,
      additionalSections: [matrixSection],
      sheetName: incoterm.incotermCode,
      rightToLeft: isAr,
    );
  }

  static Future<String?> exportIncotermToExcel(
    BuildContext context,
    IncotermModel incoterm,
    List<IncotermResponsibilityModel> responsibilities, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final isAr = lang == ExportLanguage.ar;
    final xlsxBytes =
        buildIncotermXlsxBytes(incoterm, responsibilities, lang: lang);
    final filename =
        buildIncotermExportFileName(incoterm, extension: 'xlsx', lang: lang);
    return FileSaveHelper.exportAndSaveFile(
      context: context,
      bytes: xlsxBytes,
      defaultFileName: filename,
      extension: 'xlsx',
      allowedExtensions: const ['xlsx'],
      customDialogTitle: isAr
          ? 'حفظ بيانات شرط التجارة بصيغة إكسيل'
          : 'Export Incoterm to Excel',
    );
  }

  static String generateIncotermWhatsAppText(
    IncotermModel incoterm,
    List<IncotermResponsibilityModel> responsibilities,
  ) {
    final termResponsibilities = responsibilities
        .where((r) =>
            r.incotermId == incoterm.incotermId ||
            r.incotermCode == incoterm.incotermCode)
        .toList();

    final b = StringBuffer();
    b.writeln('*Sorour Logistics ERP — بطاقة شرط التجارة الدولي*');
    b.writeln('• *كود الشرط:* ${incoterm.incotermCode}');
    b.writeln('• *الاسم الكامل:* ${incoterm.incotermName}');
    b.writeln('• *الإصدار:* ${incoterm.version}');
    b.writeln('• *الحالة:* ${incoterm.isActive ? "مفعّل" : "متوقف"}');
    if (incoterm.description != null && incoterm.description!.isNotEmpty) {
      b.writeln('• *انتقال المخاطر:* ${incoterm.description}');
    }
    if (termResponsibilities.isNotEmpty) {
      b.writeln('\n*مصفوفة توزيع التكاليف والمسؤوليات:*');
      for (final r in termResponsibilities) {
        final party = IncotermPdfHelper.partyLabel(r.responsibleParty, isAr: true);
        final inc = r.includedInIncoterm ? 'مدرج بالسعر' : 'غير مدرج';
        b.writeln('• *${r.costItemName}:* $party - $inc');
      }
    }
    b.writeln('\n_تم الإنشاء عبر Sorour Logistics ERP_');
    return b.toString().trim();
  }

  static String generateIncotermEmailSubject(IncotermModel incoterm) {
    return 'بيان شرط التجارة ومصفوفة المسؤوليات [${incoterm.incotermCode}] - ${incoterm.incotermName}';
  }

  static String generateIncotermEmailBody(
    IncotermModel incoterm,
    List<IncotermResponsibilityModel> responsibilities,
  ) {
    final termResponsibilities = responsibilities
        .where((r) =>
            r.incotermId == incoterm.incotermId ||
            r.incotermCode == incoterm.incotermCode)
        .toList();

    final b = StringBuffer();
    b.writeln('تحية طيبة وبعد،،،\n');
    b.writeln('مرفق لسيادتكم بيان بمحددات وتفاصيل شرط التجارة الدولي ومصفوفة المسؤوليات:\n');
    b.writeln('- كود الشرط: ${incoterm.incotermCode}');
    b.writeln('- الاسم الكامل: ${incoterm.incotermName}');
    b.writeln('- الإصدار المعتمد: ${incoterm.version}');
    b.writeln('- حالة السجل: ${incoterm.isActive ? "مفعّل ونشط" : "متوقف وغير مفعّل"}');
    if (incoterm.description != null && incoterm.description!.isNotEmpty) {
      b.writeln('- نقطة انتقال المخاطر والمسؤولية: ${incoterm.description}');
    }
    if (termResponsibilities.isNotEmpty) {
      b.writeln('\nمصفوفة توزيع بنود التكلفة والمسؤوليات:');
      for (final r in termResponsibilities) {
        final party = IncotermPdfHelper.partyLabel(r.responsibleParty, isAr: true);
        final inc = r.includedInIncoterm ? 'نعم' : 'لا';
        b.writeln('• ${r.costItemName} - ${r.costCategory ?? "—"}: $party | مدرج بالسعر: $inc');
      }
    }
    b.writeln('\nشاكرين حسن تعاونكم،،،');
    b.writeln('فريق العمليات وإدارة الاستيراد');
    b.writeln('Sorour Logistics ERP');
    return b.toString().trim();
  }
}

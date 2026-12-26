import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/file_save_helper.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';

class DynamicReportExportDelegate {
  static String formatDateSafe(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static String buildFileName({
    String? fileNamePrefix,
    String? templateTitle,
    required String extension,
    bool isAr = true,
  }) {
    final resolver = ExportLanguageResolver(
      lang: isAr ? ExportLanguage.ar : ExportLanguage.en,
    );
    final rawEntity = (fileNamePrefix != null && fileNamePrefix.trim().isNotEmpty)
        ? fileNamePrefix.trim()
        : (templateTitle != null && templateTitle.trim().isNotEmpty
            ? templateTitle.trim()
            : 'Sorour_Logistics');
    return resolver.buildDynamicFileName(
      companyOrEntityName: rawEntity,
      docType: isAr ? 'تقرير_ديناميكي' : 'Dynamic_Report',
      extension: extension,
    );
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // 10. DYNAMIC REPORT BUILDER (التقارير الديناميكية والمخصصة)
  // ═══════════════════════════════════════════════════════════════════════════

  static Future<void> exportDynamicReportToExcel({
    required BuildContext context,
    required List<ImportFileModel> files,
    required List<String> visibleColumnIds,
    required Map<String, String> columnLabels,
    required String Function(ImportFileModel, String) cellValueGetter,
    required String templateTitle,
    required String timestamp,
    String? dialogTitle,
    String? fileNamePrefix,
  }) async {
    const bom = '\uFEFF';
    final headerMeta = '# $templateTitle | ${formatDateSafe(timestamp)} | Records: ${files.length}';
    final headerRow = visibleColumnIds.map((id) => columnLabels[id] ?? id).join(',');

    final rows = files.map((f) {
      return visibleColumnIds.map((id) {
        final val = cellValueGetter(f, id).replaceAll('\n', ' / ');
        return '"${val.replaceAll('"', '""')}"';
      }).join(',');
    }).toList();

    final csvContent = '$bom$headerMeta\n$headerRow\n${rows.join('\n')}';
    final filename = buildFileName(
      fileNamePrefix: fileNamePrefix,
      templateTitle: templateTitle,
      extension: 'csv',
    );

    await FileSaveHelper.saveText(
      context: context,
      textContent: csvContent,
      defaultFileName: filename,
      dialogTitle: dialogTitle ?? 'تصدير التقرير بصيغة جدول بيانات',
      allowedExtensions: ['csv', 'xlsx'],
    );
  }

  static Future<void> printOrSaveDynamicReportPdf({
    required BuildContext context,
    required List<ImportFileModel> files,
    required List<String> visibleColumnIds,
    required Map<String, String> columnLabels,
    required String Function(ImportFileModel, String) cellValueGetter,
    required String templateTitle,
    required String timestamp,
    required bool isAr,
    String? reportTitle,
    String? confidentialText,
    String? dialogTitle,
    String? fileNamePrefix,
  }) async {
    final pdf = pw.Document();
    final arabicFont = await PdfGoogleFonts.cairoRegular();
    final arabicBold = await PdfGoogleFonts.cairoBold();

    final headers = visibleColumnIds.map((id) => columnLabels[id] ?? id).toList();
    final tableData = files.map((f) {
      return visibleColumnIds.map((id) => cellValueGetter(f, id).replaceAll('\n', ' ')).toList();
    }).toList();

    pdf.addPage(
      pw.MultiPage(
        pageFormat: PdfPageFormat.a4.landscape,
        margin: const pw.EdgeInsets.all(18),
        theme: pw.ThemeData.withFont(base: arabicFont, bold: arabicBold),
        build: (pw.Context pdfContext) => [
          pw.Directionality(
            textDirection: isAr ? pw.TextDirection.rtl : pw.TextDirection.ltr,
            child: pw.Column(
              crossAxisAlignment: pw.CrossAxisAlignment.start,
              children: [
                pw.Container(
                  padding: const pw.EdgeInsets.only(bottom: 8),
                  decoration: const pw.BoxDecoration(
                    border: pw.Border(bottom: pw.BorderSide(color: PdfColors.blueGrey800, width: 2)),
                  ),
                  child: pw.Row(
                    mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                    children: [
                      pw.Column(
                        crossAxisAlignment: pw.CrossAxisAlignment.start,
                        children: [
                          pw.Text(
                            reportTitle ?? (isAr ? 'نظام Sorour Logistics ERP — تقرير الشحنات الديناميكي' : 'Sorour Logistics ERP — Dynamic Shipment Report'),
                            style: pw.TextStyle(
                              fontSize: 15,
                              fontWeight: pw.FontWeight.bold,
                              color: PdfColors.blueGrey800,
                            ),
                          ),
                          pw.SizedBox(height: 3),
                          pw.Text(
                            '$templateTitle | ${formatDateSafe(timestamp)} | ${files.length} ${isAr ? "سجل" : "records"}',
                            style: const pw.TextStyle(fontSize: 8.5, color: PdfColors.grey700),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 10),
                pw.Table(
                  border: pw.TableBorder.all(color: PdfColors.blueGrey200, width: 0.5),
                  columnWidths: {
                    for (int i = 0; i < headers.length; i++)
                      i: const pw.FlexColumnWidth(1),
                  },
                  children: [
                    pw.TableRow(
                      decoration: const pw.BoxDecoration(color: PdfColors.blueGrey800),
                      children: headers.map((h) => pw.Padding(
                        padding: const pw.EdgeInsets.symmetric(horizontal: 4, vertical: 4),
                        child: pw.Text(
                          h,
                          style: pw.TextStyle(
                            color: PdfColors.white,
                            fontSize: 7,
                            fontWeight: pw.FontWeight.bold,
                          ),
                          textAlign: isAr ? pw.TextAlign.right : pw.TextAlign.left,
                        ),
                      )).toList(),
                    ),
                    ...tableData.asMap().entries.map((entry) {
                      final isEven = entry.key.isEven;
                      return pw.TableRow(
                        decoration: pw.BoxDecoration(
                          color: isEven ? PdfColors.blueGrey50 : PdfColors.white,
                        ),
                        children: entry.value.map((cell) => pw.Padding(
                          padding: const pw.EdgeInsets.symmetric(horizontal: 4, vertical: 3),
                          child: pw.Text(
                            cell,
                            style: const pw.TextStyle(fontSize: 6.5, color: PdfColors.blueGrey900),
                            textAlign: isAr ? pw.TextAlign.right : pw.TextAlign.left,
                          ),
                        )).toList(),
                      );
                    }),
                  ],
                ),
                pw.SizedBox(height: 10),
                pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Text(
                      confidentialText ?? (isAr ? 'سري ومخصص للاستخدام الداخلي' : 'Confidential — Internal Use Only'),
                      style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600),
                    ),
                    pw.Text(
                      '${files.length} ${isAr ? "سجل" : "records"}',
                      style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );

    final bytes = await pdf.save();
    final filename = buildFileName(
      fileNamePrefix: fileNamePrefix,
      templateTitle: templateTitle,
      extension: 'pdf',
      isAr: isAr,
    );
    if (!context.mounted) return;
    await FileSaveHelper.saveBytes(
      context: context,
      bytes: bytes,
      defaultFileName: filename,
      dialogTitle: dialogTitle ?? (isAr ? 'تصدير التقرير بصيغة ملف بي دي إف' : 'Export Report as PDF'),
      allowedExtensions: ['pdf'],
    );
  }

}

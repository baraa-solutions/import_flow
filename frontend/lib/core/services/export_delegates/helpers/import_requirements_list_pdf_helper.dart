import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import 'package:frontend/core/services/file_save_helper.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/import_requirements/models/import_requirement_model.dart';

import 'export_delegate_helpers.dart';

class ImportRequirementsListPdfHelper {
  static String _fmtDate(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static Future<void> printOrSaveImportRequirementsListPdf(
    BuildContext context,
    List<ImportRequirementModel> reqs, {
    required String fileName,
    bool isAr = true,
  }) async {
    final pdf = pw.Document();
    final arabicFont = await PdfGoogleFonts.cairoRegular();
    final arabicBold = await PdfGoogleFonts.cairoBold();

    pdf.addPage(
      pw.MultiPage(
        pageFormat: PdfPageFormat.a4.landscape,
        margin: const pw.EdgeInsets.all(20),
        theme: pw.ThemeData.withFont(base: arabicFont, bold: arabicBold),
        build: (pw.Context ctx) => [
          pw.Directionality(
            textDirection: isAr ? pw.TextDirection.rtl : pw.TextDirection.ltr,
            child: pw.Column(
              crossAxisAlignment: pw.CrossAxisAlignment.start,
              children: [
                pw.Container(
                  padding: const pw.EdgeInsets.all(10),
                  decoration: pw.BoxDecoration(
                    color: PdfColor.fromHex('#0F386A'),
                    borderRadius: const pw.BorderRadius.all(pw.Radius.circular(6)),
                  ),
                  child: pw.Row(
                    mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                    children: [
                      pw.Column(
                        crossAxisAlignment: pw.CrossAxisAlignment.start,
                        children: [
                          pw.Text(
                            isAr ? 'سجل تقييمات المتطلبات والموافقات التنظيمية' : 'Regulatory Requirements & Pre-Shipment Compliance Registry',
                            style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold),
                          ),
                          pw.Text(
                            isAr ? 'تقرير شامل بالمتطلبات الرقابية وقرار ٤٣ والفحص المسبق والتصريح بالإبحار' : 'Comprehensive compliance, Decree 43, inspection, and sailing clearance report',
                            style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 8),
                          ),
                        ],
                      ),
                      pw.Text(
                        '${reqs.length} ${isAr ? "تقييم مسجل" : "Records"}',
                        style: pw.TextStyle(color: PdfColors.white, fontSize: 10, fontWeight: pw.FontWeight.bold),
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 10),
                pw.Table(
                  border: pw.TableBorder.all(color: PdfColors.grey300, width: 0.5),
                  columnWidths: const {
                    0: pw.FlexColumnWidth(2.0),
                    1: pw.FlexColumnWidth(2.2),
                    2: pw.FlexColumnWidth(1.8),
                    3: pw.FlexColumnWidth(2.0),
                    4: pw.FlexColumnWidth(2.2),
                    5: pw.FlexColumnWidth(2.2),
                    6: pw.FlexColumnWidth(2.2),
                    7: pw.FlexColumnWidth(1.8),
                    8: pw.FlexColumnWidth(1.6),
                  },
                  children: [
                    pw.TableRow(
                      decoration: pw.BoxDecoration(color: PdfColor.fromHex('#3498DB')),
                      children: [
                        ExportDelegateHelpers.pdfHeaderCell(isAr ? 'كود التقييم' : 'Assessment', isAr),
                        ExportDelegateHelpers.pdfHeaderCell(isAr ? 'ملف الشحنة' : 'Import File', isAr),
                        ExportDelegateHelpers.pdfHeaderCell(isAr ? 'بند التعريفة' : 'HS Code', isAr),
                        ExportDelegateHelpers.pdfHeaderCell(isAr ? 'قرار ٤٣' : 'Decree 43', isAr),
                        ExportDelegateHelpers.pdfHeaderCell(isAr ? 'شهادة المنشأ' : 'COO', isAr),
                        ExportDelegateHelpers.pdfHeaderCell(isAr ? 'فحص ما قبل الشحن' : 'Inspection', isAr),
                        ExportDelegateHelpers.pdfHeaderCell(isAr ? 'الموافقات' : 'Permits', isAr),
                        ExportDelegateHelpers.pdfHeaderCell(isAr ? 'الإبحار' : 'Sailing', isAr),
                        ExportDelegateHelpers.pdfHeaderCell(isAr ? 'الحالة' : 'Status', isAr),
                      ],
                    ),
                    ...reqs.map((r) {
                      final decreeText = r.decree43Applicable
                          ? (r.whiteListVerified ? (isAr ? 'معتمد' : 'Verified') : (isAr ? 'غير مسجل' : 'Not Reg'))
                          : (isAr ? 'معفى' : 'N/A');
                      return pw.TableRow(children: [
                        ExportDelegateHelpers.pdfDataCell(r.assessmentCode, isAr),
                        ExportDelegateHelpers.pdfDataCell(r.importFileCode ?? '—', isAr),
                        ExportDelegateHelpers.pdfDataCell(r.hsCode ?? '—', isAr),
                        ExportDelegateHelpers.pdfDataCell(decreeText, isAr),
                        ExportDelegateHelpers.pdfDataCell(r.cooRequired ? r.cooStatus : (isAr ? 'معفى' : 'N/A'), isAr),
                        ExportDelegateHelpers.pdfDataCell(r.inspectionRequired ? r.inspectionStatus : (isAr ? 'معفى' : 'N/A'), isAr),
                        ExportDelegateHelpers.pdfDataCell(r.importPermitRequired ? r.permitStatus : (isAr ? 'معفى' : 'N/A'), isAr),
                        ExportDelegateHelpers.pdfDataCell(r.sailingStatus, isAr),
                        ExportDelegateHelpers.pdfDataCell(r.overallStatus, isAr),
                      ]);
                    }),
                  ],
                ),
                pw.SizedBox(height: 12),
                pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Text(
                      isAr ? 'وثيقة تنظيمية رسمية — إدارة الالتزام الجمركي والاستيراد' : 'Official regulatory document — Customs & Import Compliance Dept',
                      style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600),
                    ),
                    pw.Text('${isAr ? "تاريخ الطباعة" : "Printed"}: ${_fmtDate(DateTime.now())}', style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600)),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );

    final bytes = await pdf.save();
    if (!context.mounted) return;
    await FileSaveHelper.exportAndSaveFile(
      context: context,
      bytes: bytes,
      defaultFileName: fileName,
      extension: 'pdf',
      allowedExtensions: const ['pdf'],
      customDialogTitle: isAr ? 'تصدير سجل المتطلبات بصيغة PDF' : 'Export Requirements as PDF',
    );
  }
}

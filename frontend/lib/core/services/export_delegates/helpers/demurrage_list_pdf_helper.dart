import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import 'package:frontend/core/services/file_save_helper.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/demurrage_detention/models/demurrage_model.dart';

import 'export_delegate_helpers.dart';

class DemurrageListPdfHelper {
  static String _fmtDate(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static Future<void> printOrSaveDemurrageTrackingsListPdf(
    BuildContext context,
    List<DemurrageTrackingModel> trackings, {
    required String fileName,
    bool isAr = true,
  }) async {
    final pdf = pw.Document();
    final arabicFont = await PdfGoogleFonts.cairoRegular();
    final arabicBold = await PdfGoogleFonts.cairoBold();
    final totalCost = trackings.fold<double>(0.0, (sum, t) => sum + t.totalCostEgp);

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
                            isAr ? 'كشف ومتابعة غرامات الحاويات وأرضيات الموانئ' : 'Demurrage, Detention & Port Storage Registry',
                            style: pw.TextStyle(color: PdfColors.white, fontSize: 12, fontWeight: pw.FontWeight.bold),
                          ),
                          pw.Text(
                            isAr ? 'تقرير حي بفترات السماح وتواريخ الخروج وإرجاع الفارغ والتكلفة بالجنيه' : 'Live report for free-time, gate-out milestones, and accrued charges in EGP',
                            style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 8),
                          ),
                        ],
                      ),
                      pw.Text(
                        '${trackings.length} ${isAr ? "جلسة تتبع" : "Trackings"}  |  ${isAr ? "الإجمالي" : "Total"}: ${totalCost.toStringAsFixed(0)} ${isAr ? "ج.م" : "EGP"}',
                        style: pw.TextStyle(color: PdfColors.white, fontSize: 9.5, fontWeight: pw.FontWeight.bold),
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 10),
                pw.Table(
                  border: pw.TableBorder.all(color: PdfColors.grey300, width: 0.5),
                  columnWidths: const {
                    0: pw.FlexColumnWidth(1.6),
                    1: pw.FlexColumnWidth(1.8),
                    2: pw.FlexColumnWidth(1.5),
                    3: pw.FlexColumnWidth(1.6),
                    4: pw.FlexColumnWidth(1.3),
                    5: pw.FlexColumnWidth(1.3),
                    6: pw.FlexColumnWidth(1.3),
                    7: pw.FlexColumnWidth(0.9),
                    8: pw.FlexColumnWidth(1.8),
                    9: pw.FlexColumnWidth(1.8),
                  },
                  children: [
                    pw.TableRow(
                      decoration: pw.BoxDecoration(color: PdfColor.fromHex('#3498DB')),
                      children: [
                        ExportDelegateHelpers.pdfHeaderCell(isAr ? 'كود التتبع' : 'Tracking Code', isAr),
                        ExportDelegateHelpers.pdfHeaderCell(isAr ? 'البوليصة' : 'B/L No', isAr),
                        ExportDelegateHelpers.pdfHeaderCell(isAr ? 'الخط الملاحي' : 'Carrier', isAr),
                        ExportDelegateHelpers.pdfHeaderCell(isAr ? 'ميناء الوصول' : 'Port', isAr),
                        ExportDelegateHelpers.pdfHeaderCell(isAr ? 'التفريغ' : 'Discharge', isAr),
                        ExportDelegateHelpers.pdfHeaderCell(isAr ? 'الخروج' : 'Gate-Out', isAr),
                        ExportDelegateHelpers.pdfHeaderCell(isAr ? 'إعادة الفارغ' : 'Return', isAr),
                        ExportDelegateHelpers.pdfHeaderCell(isAr ? 'العدد' : 'Qty', isAr),
                        ExportDelegateHelpers.pdfHeaderCell(isAr ? 'إجمالي التكلفة' : 'Total Cost', isAr),
                        ExportDelegateHelpers.pdfHeaderCell(isAr ? 'الحالة' : 'Status', isAr),
                      ],
                    ),
                    ...trackings.map((t) => pw.TableRow(
                          children: [
                            ExportDelegateHelpers.pdfDataCell(t.trackingCode, isAr),
                            ExportDelegateHelpers.pdfDataCell(t.billOfLadingNo, isAr),
                            ExportDelegateHelpers.pdfDataCell(t.carrierName, isAr),
                            ExportDelegateHelpers.pdfDataCell(t.portName, isAr),
                            ExportDelegateHelpers.pdfDataCell(_fmtDate(t.dischargeDate), isAr),
                            ExportDelegateHelpers.pdfDataCell(_fmtDate(t.gateOutDate), isAr),
                            ExportDelegateHelpers.pdfDataCell(_fmtDate(t.emptyReturnDate), isAr),
                            ExportDelegateHelpers.pdfDataCell(t.containers.length.toString(), isAr),
                            ExportDelegateHelpers.pdfDataCell(
                              '${t.totalCostEgp.toStringAsFixed(2)} ${isAr ? "ج.م" : "EGP"}',
                              isAr,
                              color: t.totalCostEgp > 0 ? PdfColor.fromHex('#C0392B') : PdfColor.fromHex('#27AE60'),
                            ),
                            ExportDelegateHelpers.pdfDataCell(t.status, isAr),
                          ],
                        )),
                  ],
                ),
                pw.SizedBox(height: 10),
                pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Text(
                      isAr ? 'كشف معتمد من إدارة العمليات اللوجستية والحسابات' : 'Certified operational demurrage report — Sorour Logistics ERP',
                      style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600),
                    ),
                    pw.Text(
                      '${isAr ? "تاريخ الطباعة" : "Printed"}: ${_fmtDate(DateTime.now())}',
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
    if (!context.mounted) return;
    await FileSaveHelper.exportAndSaveFile(
      context: context,
      bytes: bytes,
      defaultFileName: fileName,
      extension: 'pdf',
      allowedExtensions: const ['pdf'],
      customDialogTitle: isAr ? 'تصدير كشف المتابعة بصيغة PDF' : 'Export Demurrage List as PDF',
    );
  }
}

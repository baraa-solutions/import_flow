import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import 'package:frontend/core/services/file_save_helper.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/shipment_updates/models/shipment_update_model.dart';

class ShipmentUpdatesListPdfHelper {
  static String _fmtDate(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static Future<void> printOrSaveShipmentUpdatesListPdf(
    BuildContext context,
    List<ShipmentUpdateLogModel> logs, {
    required String fileName,
    String? shipmentCode,
    bool isAr = true,
  }) async {
    final pdf = pw.Document();
    final arabicFont = await PdfGoogleFonts.cairoRegular();
    final arabicBold = await PdfGoogleFonts.cairoBold();

    final title = isAr
        ? (shipmentCode != null ? 'سجل متابعة وتحديثات الشحنة ($shipmentCode)' : 'سجل متابعة وتحديثات الشحنات التشغيلية')
        : (shipmentCode != null ? 'Shipment Operational Updates Log ($shipmentCode)' : 'Shipment Operational Updates Log');

    final headers = isAr
        ? const ['كود التحديث', 'التاريخ', 'النوع', 'المرحلة', 'الملاحظات', 'التكلفة المعدلة', 'المسؤول']
        : const ['Code', 'Date', 'Type', 'Phase', 'Notes', 'Cost Adj.', 'User'];

    pdf.addPage(
      pw.MultiPage(
        pageFormat: PdfPageFormat.a4.landscape,
        margin: const pw.EdgeInsets.all(18),
        theme: pw.ThemeData.withFont(base: arabicFont, bold: arabicBold),
        header: (pw.Context ctx) => pw.Directionality(
          textDirection: isAr ? pw.TextDirection.rtl : pw.TextDirection.ltr,
          child: pw.Container(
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
                    pw.Text('Sorour Logistics ERP', style: pw.TextStyle(color: PdfColors.blueGrey800, fontSize: 13, fontWeight: pw.FontWeight.bold)),
                    pw.SizedBox(height: 2),
                    pw.Text(title, style: pw.TextStyle(color: PdfColor.fromHex('#3498DB'), fontSize: 11, fontWeight: pw.FontWeight.bold)),
                  ],
                ),
                pw.Text(_fmtDate(DateTime.now()), style: const pw.TextStyle(fontSize: 8.5, color: PdfColors.grey700)),
              ],
            ),
          ),
        ),
        build: (pw.Context ctx) => [
          pw.Directionality(
            textDirection: isAr ? pw.TextDirection.rtl : pw.TextDirection.ltr,
            child: pw.Column(
              crossAxisAlignment: pw.CrossAxisAlignment.start,
              children: [
                pw.SizedBox(height: 10),
                pw.Table(
                  border: pw.TableBorder.all(color: PdfColors.grey300),
                  columnWidths: const {
                    0: pw.FlexColumnWidth(1.4),
                    1: pw.FlexColumnWidth(1.2),
                    2: pw.FlexColumnWidth(1.6),
                    3: pw.FlexColumnWidth(1.3),
                    4: pw.FlexColumnWidth(3.4),
                    5: pw.FlexColumnWidth(1.8),
                    6: pw.FlexColumnWidth(1.2),
                  },
                  children: [
                    pw.TableRow(
                      decoration: pw.BoxDecoration(color: PdfColor.fromHex('#0F386A')),
                      children: headers
                          .map((h) => _cell(h, isAr, bold: true, color: PdfColors.white, fontSize: 8, vPad: 5))
                          .toList(),
                    ),
                    ...logs.asMap().entries.map((entry) {
                      final log = entry.value;
                      final costText = log.updateCategory == 'Phase Cost Adjustment'
                          ? '${log.previousCost.toStringAsFixed(0)} → ${log.newCost.toStringAsFixed(0)}'
                          : '—';
                      return pw.TableRow(
                        decoration: pw.BoxDecoration(color: entry.key.isEven ? PdfColors.blueGrey50 : PdfColors.white),
                        children: [
                          _cell(log.updateCode, isAr, bold: true, color: PdfColor.fromHex('#0F386A')),
                          _cell(_fmtDate(log.logDate), isAr),
                          _cell(log.updateCategory, isAr),
                          _cell(log.targetPhase, isAr),
                          _cell(log.note.replaceAll('\n', ' '), isAr, fontSize: 7),
                          _cell(costText, isAr),
                          _cell(log.assignedUser, isAr),
                        ],
                      );
                    }),
                  ],
                ),
                pw.SizedBox(height: 12),
                pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Text(
                      isAr ? 'وثيقة تشغيلية رسمية — سرية ومخصصة للاستخدام الداخلي' : 'Official operational document — Confidential, internal use only',
                      style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600),
                    ),
                    pw.Text('${logs.length} ${isAr ? "تحديث" : "updates"}', style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600)),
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
      customDialogTitle: isAr ? 'تصدير سجل التحديثات بصيغة PDF' : 'Export Updates as PDF',
    );
  }

  static pw.Widget _cell(String text, bool isAr, {bool bold = false, PdfColor? color, double fontSize = 7.5, double vPad = 4}) =>
      pw.Padding(
        padding: pw.EdgeInsets.symmetric(horizontal: 5, vertical: vPad),
        child: pw.Text(
          text,
          style: pw.TextStyle(fontSize: fontSize, fontWeight: bold ? pw.FontWeight.bold : pw.FontWeight.normal, color: color),
          textAlign: isAr ? pw.TextAlign.right : pw.TextAlign.left,
        ),
      );
}

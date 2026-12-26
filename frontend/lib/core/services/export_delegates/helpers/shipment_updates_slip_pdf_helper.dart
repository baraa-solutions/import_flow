import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/shipment_updates/models/shipment_update_model.dart';

class ShipmentUpdatesSlipPdfHelper {
  static String _fmtDate(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static Future<void> printOrSaveShipmentUpdateSlipPdf(
    ShipmentUpdateLogModel log, {
    required String fileName,
    bool isAr = true,
  }) async {
    final pdf = pw.Document();
    final arabicFont = await PdfGoogleFonts.cairoRegular();
    final arabicBold = await PdfGoogleFonts.cairoBold();

    pdf.addPage(
      pw.Page(
        pageFormat: PdfPageFormat.a4,
        margin: const pw.EdgeInsets.all(24),
        theme: pw.ThemeData.withFont(base: arabicFont, bold: arabicBold),
        build: (pw.Context context) => pw.Directionality(
          textDirection: isAr ? pw.TextDirection.rtl : pw.TextDirection.ltr,
          child: pw.Column(
            crossAxisAlignment: pw.CrossAxisAlignment.start,
            children: [
              pw.Container(
                padding: const pw.EdgeInsets.all(12),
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
                          isAr ? 'إشعار تحديث تشغيلي للشحنة' : 'Shipment Operational Update',
                          style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold),
                        ),
                        pw.Text(
                          isAr ? 'بطاقة توثيق الإجراء التشغيلي والمتابعة اليومية' : 'Daily Operational Update & Follow-up Slip',
                          style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 9),
                        ),
                      ],
                    ),
                    pw.Container(
                      padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                      decoration: pw.BoxDecoration(
                        color: PdfColor.fromHex('#3498DB'),
                        borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                      ),
                      child: pw.Text(
                        log.updateCode,
                        style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 10),
                      ),
                    ),
                  ],
                ),
              ),
              pw.SizedBox(height: 14),
              pw.Container(
                padding: const pw.EdgeInsets.all(12),
                decoration: pw.BoxDecoration(
                  border: pw.Border.all(color: PdfColors.grey300),
                  borderRadius: const pw.BorderRadius.all(pw.Radius.circular(6)),
                ),
                child: pw.Column(
                  crossAxisAlignment: pw.CrossAxisAlignment.start,
                  children: [
                    pw.Row(children: [
                      pw.Expanded(child: pw.Text('${isAr ? "رقم ملف الشحنة" : "Shipment Code"}: ${log.importFileCode}', style: const pw.TextStyle(fontSize: 10))),
                      pw.Expanded(child: pw.Text('${isAr ? "التاريخ" : "Date"}: ${_fmtDate(log.logDate)}', style: const pw.TextStyle(fontSize: 10))),
                    ]),
                    pw.SizedBox(height: 8),
                    pw.Row(children: [
                      pw.Expanded(child: pw.Text('${isAr ? "نوع التحديث" : "Category"}: ${log.updateCategory}', style: const pw.TextStyle(fontSize: 10))),
                      pw.Expanded(child: pw.Text('${isAr ? "المرحلة المستهدفة" : "Target Phase"}: ${log.targetPhase}', style: const pw.TextStyle(fontSize: 10))),
                    ]),
                    pw.SizedBox(height: 8),
                    pw.Row(children: [
                      pw.Expanded(child: pw.Text('${isAr ? "مستوى الأولوية" : "Priority"}: ${log.alertPriority}', style: const pw.TextStyle(fontSize: 10))),
                      pw.Expanded(child: pw.Text('${isAr ? "المستخدم المسؤول" : "Assigned User"}: ${log.assignedUser}', style: const pw.TextStyle(fontSize: 10))),
                    ]),
                    if (log.updateCategory == 'Phase Cost Adjustment') ...[
                      pw.SizedBox(height: 8),
                      pw.Text(
                        '${isAr ? "بند التكلفة المعدل" : "Adjusted Cost"}: ${log.adjustedCostItem ?? (isAr ? "التكلفة" : "Cost")} (${log.previousCost.toStringAsFixed(2)} → ${log.newCost.toStringAsFixed(2)})',
                        style: pw.TextStyle(fontSize: 10, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#C0392B')),
                      ),
                    ],
                  ],
                ),
              ),
              pw.SizedBox(height: 14),
              pw.Text(isAr ? 'ملاحظات وتفاصيل التحديث:' : 'Notes & Details:', style: pw.TextStyle(fontSize: 11, fontWeight: pw.FontWeight.bold)),
              pw.SizedBox(height: 6),
              pw.Container(
                width: double.infinity,
                padding: const pw.EdgeInsets.all(10),
                decoration: pw.BoxDecoration(
                  color: PdfColors.grey100,
                  border: pw.Border.all(color: PdfColors.grey300),
                  borderRadius: const pw.BorderRadius.all(pw.Radius.circular(6)),
                ),
                child: pw.Text(log.note, style: const pw.TextStyle(fontSize: 9.5)),
              ),
              pw.Spacer(),
              pw.Divider(color: PdfColors.grey300),
              pw.Row(
                mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                children: [
                  pw.Text(isAr ? 'وثيقة صادرة عن نظام Sorour Logistics ERP' : 'Issued by Sorour Logistics ERP System', style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600)),
                  pw.Text('${isAr ? "تاريخ الطباعة" : "Printed"}: ${_fmtDate(DateTime.now())}', style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600)),
                ],
              ),
            ],
          ),
        ),
      ),
    );

    await Printing.layoutPdf(onLayout: (PdfPageFormat format) async => pdf.save(), name: fileName);
  }
}

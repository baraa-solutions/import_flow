import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/demurrage_detention/models/demurrage_model.dart';

import 'export_delegate_helpers.dart';

class DemurrageSlipPdfHelper {
  static String _fmtDate(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static Future<void> printOrSaveDemurrageTrackingSlipPdf(
    BuildContext context,
    DemurrageTrackingModel tracking, {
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
        build: (pw.Context ctx) => pw.Directionality(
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
                          isAr ? 'إذن احتساب غرامات وأرضيات الحاويات' : 'Demurrage & Port Storage Slip',
                          style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold),
                        ),
                        pw.Text(
                          isAr ? 'وثيقة احتساب معتمدة ومطابقة لسياسات الخط الملاحي وهيئة الميناء' : 'Official calculation slip verified against carrier tariffs and port tiers',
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
                        tracking.trackingCode,
                        style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 10),
                      ),
                    ),
                  ],
                ),
              ),
              pw.SizedBox(height: 14),
              pw.Container(
                padding: const pw.EdgeInsets.all(10),
                decoration: pw.BoxDecoration(
                  border: pw.Border.all(color: PdfColors.grey300),
                  borderRadius: const pw.BorderRadius.all(pw.Radius.circular(6)),
                ),
                child: pw.Column(
                  crossAxisAlignment: pw.CrossAxisAlignment.start,
                  children: [
                    pw.Row(children: [
                      pw.Expanded(child: pw.Text('${isAr ? "رقم بوليصة الشحن" : "Bill of Lading"}: ${tracking.billOfLadingNo}', style: pw.TextStyle(fontSize: 10, fontWeight: pw.FontWeight.bold))),
                      pw.Expanded(child: pw.Text('${isAr ? "الخط الملاحي" : "Shipping Line"}: ${tracking.carrierName}', style: const pw.TextStyle(fontSize: 10))),
                    ]),
                    pw.SizedBox(height: 6),
                    pw.Row(children: [
                      pw.Expanded(child: pw.Text('${isAr ? "ميناء الوصول" : "Arrival Port"}: ${tracking.portName}', style: const pw.TextStyle(fontSize: 10))),
                      pw.Expanded(child: pw.Text('${isAr ? "تاريخ التفريغ" : "Discharge Date"}: ${_fmtDate(tracking.dischargeDate)}', style: const pw.TextStyle(fontSize: 10))),
                    ]),
                    pw.SizedBox(height: 6),
                    pw.Row(children: [
                      pw.Expanded(child: pw.Text('${isAr ? "خروج البوابة" : "Gate-Out"}: ${tracking.gateOutDate != null ? _fmtDate(tracking.gateOutDate) : (isAr ? "لم تخرج بعد" : "Not Gated Out")}', style: const pw.TextStyle(fontSize: 10))),
                      pw.Expanded(child: pw.Text('${isAr ? "إعادة الفارغ" : "Empty Return"}: ${tracking.emptyReturnDate != null ? _fmtDate(tracking.emptyReturnDate) : (isAr ? "لم تُعد بعد" : "Not Returned")}', style: const pw.TextStyle(fontSize: 10))),
                    ]),
                    pw.SizedBox(height: 6),
                    pw.Row(children: [
                      pw.Expanded(child: pw.Text('${isAr ? "عدد الحاويات" : "Containers Count"}: ${tracking.containers.length}', style: const pw.TextStyle(fontSize: 10))),
                      pw.Expanded(child: pw.Text('${isAr ? "سعر الصرف المعتمد" : "Exchange Rate"}: ${tracking.exchangeRate?.toStringAsFixed(2) ?? ExportDelegateHelpers.unknownValue} ${isAr ? "ج.م" : "EGP"}', style: const pw.TextStyle(fontSize: 10))),
                    ]),
                  ],
                ),
              ),
              pw.SizedBox(height: 14),
              pw.Text(
                isAr ? 'بيان تفصيلي للحاويات المسجلة والغرامات المحتسبة:' : 'Registered Containers & Accrued Demurrage Breakdown:',
                style: pw.TextStyle(fontSize: 11, fontWeight: pw.FontWeight.bold),
              ),
              pw.SizedBox(height: 6),
              pw.Table(
                border: pw.TableBorder.all(color: PdfColors.grey300, width: 0.5),
                columnWidths: const {
                  0: pw.FlexColumnWidth(2.5),
                  1: pw.FlexColumnWidth(2.0),
                  2: pw.FlexColumnWidth(1.8),
                  3: pw.FlexColumnWidth(1.8),
                  4: pw.FlexColumnWidth(2.0),
                  5: pw.FlexColumnWidth(2.2),
                },
                children: [
                  pw.TableRow(
                    decoration: pw.BoxDecoration(color: PdfColor.fromHex('#27AE60')),
                    children: [
                      ExportDelegateHelpers.pdfHeaderCell(isAr ? 'رقم الحاوية' : 'Container No', isAr),
                      ExportDelegateHelpers.pdfHeaderCell(isAr ? 'النوع' : 'Type', isAr),
                      ExportDelegateHelpers.pdfHeaderCell(isAr ? 'أيام الأرضيات' : 'Demurrage', isAr),
                      ExportDelegateHelpers.pdfHeaderCell(isAr ? 'أيام الفارغ' : 'Detention', isAr),
                      ExportDelegateHelpers.pdfHeaderCell(isAr ? 'أيام التخزين' : 'Storage', isAr),
                      ExportDelegateHelpers.pdfHeaderCell(isAr ? 'إجمالي الحاوية' : 'Container Total', isAr),
                    ],
                  ),
                  ...tracking.containers.map((c) {
                    final map = c is Map ? c : null;
                    return pw.TableRow(children: [
                      ExportDelegateHelpers.pdfDataCell(map?['container_no']?.toString() ?? ExportDelegateHelpers.unknownValue, isAr),
                      ExportDelegateHelpers.pdfDataCell(map?['container_type']?.toString() ?? ExportDelegateHelpers.unknownValue, isAr),
                      ExportDelegateHelpers.pdfDataCell(ExportDelegateHelpers.formatNumberOrDash(map?['demurrage_days'], unit: isAr ? 'يوم' : 'days'), isAr),
                      ExportDelegateHelpers.pdfDataCell(ExportDelegateHelpers.formatNumberOrDash(map?['detention_days'], unit: isAr ? 'يوم' : 'days'), isAr),
                      ExportDelegateHelpers.pdfDataCell(ExportDelegateHelpers.formatNumberOrDash(map?['storage_days'], unit: isAr ? 'يوم' : 'days'), isAr),
                      ExportDelegateHelpers.pdfDataCell(ExportDelegateHelpers.formatNumberOrDash(map?['total_egp'], decimals: 2, unit: isAr ? 'ج.م' : 'EGP'), isAr),
                    ]);
                  }),
                ],
              ),
              pw.SizedBox(height: 14),
              pw.Container(
                padding: const pw.EdgeInsets.all(12),
                decoration: pw.BoxDecoration(
                  color: PdfColors.grey100,
                  borderRadius: const pw.BorderRadius.all(pw.Radius.circular(6)),
                  border: pw.Border.all(color: PdfColors.grey300),
                ),
                child: pw.Column(
                  crossAxisAlignment: pw.CrossAxisAlignment.start,
                  children: [
                    _costRow(isAr ? 'غرامات أرضيات الخط الملاحي:' : 'Carrier Demurrage Fee:', '${tracking.totalDemurrageFx.toStringAsFixed(2)} ${tracking.currency}'),
                    pw.SizedBox(height: 4),
                    _costRow(isAr ? 'غرامات تأخير إعادة الفارغ:' : 'Carrier Detention Fee:', '${tracking.totalDetentionFx.toStringAsFixed(2)} ${tracking.currency}'),
                    pw.SizedBox(height: 4),
                    _costRow(isAr ? 'أرضيات ساحات هيئة الميناء:' : 'Port Storage Charges:', '${tracking.totalStorageEgp.toStringAsFixed(2)} ${isAr ? "ج.م" : "EGP"}'),
                    pw.Divider(color: PdfColors.grey400),
                    pw.Row(
                      mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                      children: [
                        pw.Text(isAr ? 'إجمالي التكلفة الشاملة المستحقة:' : 'Grand Total Payable Cost:', style: pw.TextStyle(fontSize: 12, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#C0392B'))),
                        pw.Text('${tracking.totalCostEgp.toStringAsFixed(2)} ${isAr ? "جنيه مصري" : "EGP"}', style: pw.TextStyle(fontSize: 13, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#C0392B'))),
                      ],
                    ),
                  ],
                ),
              ),
              pw.SizedBox(height: 10),
              pw.Container(
                width: double.infinity,
                padding: const pw.EdgeInsets.all(8),
                decoration: pw.BoxDecoration(
                  color: tracking.isPushedToSettlement ? PdfColor.fromHex('#E8F8F5') : PdfColor.fromHex('#FEF9E7'),
                  borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                  border: pw.Border.all(color: tracking.isPushedToSettlement ? PdfColor.fromHex('#27AE60') : PdfColor.fromHex('#F39C12')),
                ),
                child: pw.Text(
                  tracking.isPushedToSettlement
                      ? (isAr ? 'تم ترحيل هذا المصروف تلقائياً إلى تسوية التكلفة الإجمالية للشحنة.' : 'This expense has been automatically pushed to Landed Cost Financial Settlement.')
                      : (isAr ? 'جلسة التتبع قيد المراجعة والمتابعة التشغيلية ولم يتم الترحيل النهائي للتسوية بعد.' : 'Tracking session is in active review and not yet pushed to settlement.'),
                  style: const pw.TextStyle(fontSize: 8.5, color: PdfColors.grey800),
                ),
              ),
              pw.Spacer(),
              pw.Divider(color: PdfColors.grey300),
              pw.Row(
                mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                children: [
                  pw.Text(
                    isAr ? 'قسم اللوجستيات وحسابات الشحن — اعتماد المحاسب المسؤول' : 'Logistics & Freight Accounting — Verified by Operations',
                    style: pw.TextStyle(fontSize: 8.5, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#0F386A')),
                  ),
                  pw.Text('${isAr ? "تاريخ الإصدار" : "Issued"}: ${_fmtDate(DateTime.now())}', style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600)),
                ],
              ),
            ],
          ),
        ),
      ),
    );

    await Printing.layoutPdf(onLayout: (PdfPageFormat format) async => pdf.save(), name: fileName);
  }

  static pw.Widget _costRow(String label, String value) => pw.Row(
        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
        children: [
          pw.Text(label, style: const pw.TextStyle(fontSize: 10)),
          pw.Text(value, style: pw.TextStyle(fontSize: 10, fontWeight: pw.FontWeight.bold)),
        ],
      );
}

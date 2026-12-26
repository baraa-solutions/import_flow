import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/file_save_helper.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/shipment_updates/models/shipment_update_model.dart';

class ShipmentUpdatesExportDelegate {
  static String formatDateSafe(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static String buildFileName({
    String? shipmentCode,
    required String extension,
    bool isAr = true,
  }) {
    final resolver = ExportLanguageResolver(
      lang: isAr ? ExportLanguage.ar : ExportLanguage.en,
    );
    final rawEntity = (shipmentCode != null && shipmentCode.trim().isNotEmpty)
        ? shipmentCode.trim()
        : 'Sorour_Logistics';
    return resolver.buildDynamicFileName(
      companyOrEntityName: rawEntity,
      docType: isAr ? 'تحديثات_الشحنات' : 'Shipment_Updates',
      extension: extension,
    );
  }

  static String buildSlipFileName({
    required String updateCode,
    bool isAr = true,
  }) {
    final resolver = ExportLanguageResolver(
      lang: isAr ? ExportLanguage.ar : ExportLanguage.en,
    );
    final rawEntity = updateCode.trim().isNotEmpty
        ? updateCode.trim()
        : 'Sorour_Logistics';
    return resolver.buildDynamicFileName(
      companyOrEntityName: rawEntity,
      docType: isAr ? 'تحديث_الشحنة' : 'Shipment_Update',
      extension: 'pdf',
    );
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // 11. OPERATIONAL & DAILY SHIPMENT UPDATES (سجلات التحديث اليومي ومتابعة الشحنات)
  // ═══════════════════════════════════════════════════════════════════════════

  static Future<void> exportShipmentUpdatesToExcel(
    BuildContext context,
    List<ShipmentUpdateLogModel> logs, {
    String? shipmentCode,
    bool isAr = true,
  }) async {
    const bom = '\uFEFF';
    final timestamp = formatDateSafe(DateTime.now());
    final title = isAr
        ? (shipmentCode != null ? 'سجل متابعة وتحديثات الشحنة ($shipmentCode)' : 'سجل التحديثات التشغيلية واليومية')
        : (shipmentCode != null ? 'Shipment Updates Log ($shipmentCode)' : 'Operational & Daily Shipment Updates Log');

    final metaHeader = '# $title | $timestamp | ${logs.length} ${isAr ? "سجل" : "records"}';

    final headers = isAr
        ? [
            'كود التحديث',
            'رقم الشحنة',
            'التاريخ',
            'نوع التحديث',
            'المرحلة المستهدفة',
            'حالة المرحلة',
            'الملاحظات والتفاصيل',
            'بند التكلفة المعدل',
            'التكلفة السابقة',
            'التكلفة الجديدة',
            'مستوى الأولوية',
            'المستخدم المسؤول',
          ]
        : [
            'Update Code',
            'Shipment Code',
            'Date',
            'Category',
            'Target Phase',
            'Phase Status',
            'Notes & Details',
            'Adjusted Cost Item',
            'Previous Cost',
            'New Cost',
            'Priority',
            'Assigned User',
          ];

    final headerRow = headers.join(',');

    final rows = logs.map((log) {
      final cells = [
        log.updateCode,
        log.importFileCode,
        formatDateSafe(log.logDate),
        log.updateCategory,
        log.targetPhase,
        log.phaseStatus,
        log.note.replaceAll('\n', ' / '),
        log.adjustedCostItem ?? '-',
        log.previousCost.toStringAsFixed(2),
        log.newCost.toStringAsFixed(2),
        log.alertPriority,
        log.assignedUser,
      ];
      return cells.map((c) => '"${c.replaceAll('"', '""')}"').join(',');
    }).toList();

    final csvContent = '$bom$metaHeader\n$headerRow\n${rows.join('\n')}';
    final filename = buildFileName(
      shipmentCode: shipmentCode,
      extension: 'csv',
      isAr: isAr,
    );

    if (!context.mounted) return;
    await FileSaveHelper.saveText(
      context: context,
      textContent: csvContent,
      defaultFileName: filename,
      dialogTitle: isAr ? 'تصدير سجلات التحديثات إلى ملف إكسيل' : 'Export Shipment Updates to Excel',
      allowedExtensions: ['csv', 'xlsx'],
    );
  }

  static Future<void> printOrSaveShipmentUpdatesListPdf(
    BuildContext context,
    List<ShipmentUpdateLogModel> logs, {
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
        ? ['كود التحديث', 'التاريخ', 'النوع', 'المرحلة', 'الملاحظات', 'التكلفة المعدلة', 'المسؤول']
        : ['Code', 'Date', 'Type', 'Phase', 'Notes', 'Cost Adj.', 'User'];

    pdf.addPage(
      pw.MultiPage(
        pageFormat: PdfPageFormat.a4.landscape,
        margin: const pw.EdgeInsets.all(18),
        theme: pw.ThemeData.withFont(base: arabicFont, bold: arabicBold),
        header: (pw.Context ctx) {
          return pw.Directionality(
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
                      pw.Text(
                        'Sorour Logistics ERP',
                        style: pw.TextStyle(color: PdfColors.blueGrey800, fontSize: 13, fontWeight: pw.FontWeight.bold),
                      ),
                      pw.SizedBox(height: 2),
                      pw.Text(
                        title,
                        style: pw.TextStyle(color: PdfColor.fromHex('#3498DB'), fontSize: 11, fontWeight: pw.FontWeight.bold),
                      ),
                    ],
                  ),
                  pw.Text(
                    formatDateSafe(DateTime.now()),
                    style: const pw.TextStyle(fontSize: 8.5, color: PdfColors.grey700),
                  ),
                ],
              ),
            ),
          );
        },
        build: (pw.Context ctx) => [
          pw.Directionality(
            textDirection: isAr ? pw.TextDirection.rtl : pw.TextDirection.ltr,
            child: pw.Column(
              crossAxisAlignment: pw.CrossAxisAlignment.start,
              children: [
                pw.SizedBox(height: 10),
                pw.Table(
                  border: pw.TableBorder.all(color: PdfColors.grey300),
                  columnWidths: {
                    0: const pw.FlexColumnWidth(1.4),
                    1: const pw.FlexColumnWidth(1.2),
                    2: const pw.FlexColumnWidth(1.6),
                    3: const pw.FlexColumnWidth(1.3),
                    4: const pw.FlexColumnWidth(3.4),
                    5: const pw.FlexColumnWidth(1.8),
                    6: const pw.FlexColumnWidth(1.2),
                  },
                  children: [
                    pw.TableRow(
                      decoration: pw.BoxDecoration(color: PdfColor.fromHex('#0F386A')),
                      children: headers.map((h) => pw.Padding(
                        padding: const pw.EdgeInsets.symmetric(horizontal: 5, vertical: 5),
                        child: pw.Text(
                          h,
                          style: pw.TextStyle(color: PdfColors.white, fontSize: 8, fontWeight: pw.FontWeight.bold),
                          textAlign: isAr ? pw.TextAlign.right : pw.TextAlign.left,
                        ),
                      )).toList(),
                    ),
                    ...logs.asMap().entries.map((entry) {
                      final isEven = entry.key.isEven;
                      final log = entry.value;
                      final costText = log.updateCategory == 'Phase Cost Adjustment'
                          ? '${log.previousCost.toStringAsFixed(0)} ➔ ${log.newCost.toStringAsFixed(0)}'
                          : '-';

                      return pw.TableRow(
                        decoration: pw.BoxDecoration(color: isEven ? PdfColors.blueGrey50 : PdfColors.white),
                        children: [
                          pw.Padding(
                            padding: const pw.EdgeInsets.symmetric(horizontal: 5, vertical: 4),
                            child: pw.Text(log.updateCode, style: pw.TextStyle(fontSize: 7.5, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#0F386A')), textAlign: isAr ? pw.TextAlign.right : pw.TextAlign.left),
                          ),
                          pw.Padding(
                            padding: const pw.EdgeInsets.symmetric(horizontal: 5, vertical: 4),
                            child: pw.Text(formatDateSafe(log.logDate), style: const pw.TextStyle(fontSize: 7.5), textAlign: isAr ? pw.TextAlign.right : pw.TextAlign.left),
                          ),
                          pw.Padding(
                            padding: const pw.EdgeInsets.symmetric(horizontal: 5, vertical: 4),
                            child: pw.Text(log.updateCategory, style: const pw.TextStyle(fontSize: 7.5), textAlign: isAr ? pw.TextAlign.right : pw.TextAlign.left),
                          ),
                          pw.Padding(
                            padding: const pw.EdgeInsets.symmetric(horizontal: 5, vertical: 4),
                            child: pw.Text(log.targetPhase, style: const pw.TextStyle(fontSize: 7.5), textAlign: isAr ? pw.TextAlign.right : pw.TextAlign.left),
                          ),
                          pw.Padding(
                            padding: const pw.EdgeInsets.symmetric(horizontal: 5, vertical: 4),
                            child: pw.Text(log.note.replaceAll('\n', ' '), style: const pw.TextStyle(fontSize: 7), textAlign: isAr ? pw.TextAlign.right : pw.TextAlign.left),
                          ),
                          pw.Padding(
                            padding: const pw.EdgeInsets.symmetric(horizontal: 5, vertical: 4),
                            child: pw.Text(costText, style: const pw.TextStyle(fontSize: 7.5), textAlign: isAr ? pw.TextAlign.right : pw.TextAlign.left),
                          ),
                          pw.Padding(
                            padding: const pw.EdgeInsets.symmetric(horizontal: 5, vertical: 4),
                            child: pw.Text(log.assignedUser, style: const pw.TextStyle(fontSize: 7.5), textAlign: isAr ? pw.TextAlign.right : pw.TextAlign.left),
                          ),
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
                    pw.Text(
                      '${logs.length} ${isAr ? "تحديث" : "updates"}',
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
      shipmentCode: shipmentCode,
      extension: 'pdf',
      isAr: isAr,
    );
    if (!context.mounted) return;
    await FileSaveHelper.saveBytes(
      context: context,
      bytes: bytes,
      defaultFileName: filename,
      dialogTitle: isAr ? 'تصدير سجل التحديثات بصيغة بي دي إف' : 'Export Updates as PDF',
      allowedExtensions: ['pdf'],
    );
  }

  static Future<void> printOrSaveShipmentUpdateSlipPdf(ShipmentUpdateLogModel log, {bool isAr = true}) async {
    final pdf = pw.Document();
    final arabicFont = await PdfGoogleFonts.cairoRegular();
    final arabicBold = await PdfGoogleFonts.cairoBold();

    pdf.addPage(
      pw.Page(
        pageFormat: PdfPageFormat.a4,
        margin: const pw.EdgeInsets.all(24),
        theme: pw.ThemeData.withFont(base: arabicFont, bold: arabicBold),
        build: (pw.Context context) {
          return pw.Directionality(
            textDirection: isAr ? pw.TextDirection.rtl : pw.TextDirection.ltr,
            child: pw.Column(
              crossAxisAlignment: pw.CrossAxisAlignment.start,
              children: [
                // Header Banner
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
                            isAr ? 'Sorour Logistics ERP — إشعار تحديث تشغيلي للشحنة' : 'Sorour Logistics ERP — Shipment Operational Update',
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

                // Details Card
                pw.Container(
                  padding: const pw.EdgeInsets.all(12),
                  decoration: pw.BoxDecoration(
                    border: pw.Border.all(color: PdfColors.grey300),
                    borderRadius: const pw.BorderRadius.all(pw.Radius.circular(6)),
                  ),
                  child: pw.Column(
                    crossAxisAlignment: pw.CrossAxisAlignment.start,
                    children: [
                      pw.Row(
                        children: [
                          pw.Expanded(child: pw.Text('${isAr ? "رقم ملف الشحنة" : "Shipment Code"}: ${log.importFileCode}', style: const pw.TextStyle(fontSize: 10))),
                          pw.Expanded(child: pw.Text('${isAr ? "التاريخ" : "Date"}: ${formatDateSafe(log.logDate)}', style: const pw.TextStyle(fontSize: 10))),
                        ],
                      ),
                      pw.SizedBox(height: 8),
                      pw.Row(
                        children: [
                          pw.Expanded(child: pw.Text('${isAr ? "نوع التحديث" : "Category"}: ${log.updateCategory}', style: const pw.TextStyle(fontSize: 10))),
                          pw.Expanded(child: pw.Text('${isAr ? "المرحلة المستهدفة" : "Target Phase"}: ${log.targetPhase}', style: const pw.TextStyle(fontSize: 10))),
                        ],
                      ),
                      pw.SizedBox(height: 8),
                      pw.Row(
                        children: [
                          pw.Expanded(child: pw.Text('${isAr ? "مستوى الأولوية" : "Priority"}: ${log.alertPriority}', style: const pw.TextStyle(fontSize: 10))),
                          pw.Expanded(child: pw.Text('${isAr ? "المستخدم المسؤول" : "Assigned User"}: ${log.assignedUser}', style: const pw.TextStyle(fontSize: 10))),
                        ],
                      ),
                      if (log.updateCategory == 'Phase Cost Adjustment') ...[
                        pw.SizedBox(height: 8),
                        pw.Text(
                          '${isAr ? "بند التكلفة المعدل" : "Adjusted Cost"}: ${log.adjustedCostItem ?? (isAr ? "التكلفة" : "Cost")} (${log.previousCost.toStringAsFixed(2)} ➔ ${log.newCost.toStringAsFixed(2)})',
                          style: pw.TextStyle(fontSize: 10, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#C0392B')),
                        ),
                      ],
                    ],
                  ),
                ),
                pw.SizedBox(height: 14),

                // Notes Box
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
                    pw.Text(isAr ? 'وثيقة صادرة عن نظام سرور للخدمات اللوجستية' : 'Issued by Sorour Logistics ERP System', style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600)),
                    pw.Text('${isAr ? "تاريخ الطباعة" : "Printed"}: ${formatDateSafe(DateTime.now())}', style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600)),
                  ],
                ),
              ],
            ),
          );
        },
      ),
    );

    await Printing.layoutPdf(
      onLayout: (PdfPageFormat format) async => pdf.save(),
      name: buildSlipFileName(updateCode: log.updateCode, isAr: isAr),
    );
  }

}

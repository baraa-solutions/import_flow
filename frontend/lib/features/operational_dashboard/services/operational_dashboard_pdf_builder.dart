import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import '../../../core/localization/app_localizations.dart';
import '../../import_files/models/import_file_model.dart';
import '../models/operational_dashboard_report_models.dart';

/// PDF Generator for Operational Workspace Dashboard reports.
class OperationalDashboardPdfBuilder {
  static Future<void> printPdf({
    required BuildContext context,
    required List<ImportFileModel> shipments,
    required String filterSummary,
    required String username,
  }) async {
    final l = context.l10n;
    final isRtl = Localizations.localeOf(context).languageCode == 'ar';
    final doc = pw.Document();

    final cairoRegular = await PdfGoogleFonts.cairoRegular();
    final cairoBold = await PdfGoogleFonts.cairoBold();

    final totalCount = shipments.length;
    final now = DateTime.now();
    final nowFormatted =
        '${now.year}/${now.month.toString().padLeft(2, '0')}/${now.day.toString().padLeft(2, '0')} - ${now.hour.toString().padLeft(2, '0')}:${now.minute.toString().padLeft(2, '0')}';

    final rows = shipments.map((s) => OperationalDashboardReportRow.fromImportFile(s, l, isRtl)).toList();

    doc.addPage(
      pw.MultiPage(
        pageFormat: PdfPageFormat.a4.landscape,
        theme: pw.ThemeData.withFont(base: cairoRegular, bold: cairoBold),
        textDirection: isRtl ? pw.TextDirection.rtl : pw.TextDirection.ltr,
        margin: const pw.EdgeInsets.all(24),
        header: (pw.Context ctx) {
          return pw.Column(
            crossAxisAlignment: pw.CrossAxisAlignment.start,
            children: [
              pw.Row(
                mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                children: [
                  pw.Column(
                    crossAxisAlignment: pw.CrossAxisAlignment.start,
                    children: [
                      pw.Text(
                        l.operationalReportTitle,
                        style: pw.TextStyle(
                          font: cairoBold,
                          fontSize: 16,
                          color: PdfColors.blueGrey900,
                        ),
                      ),
                      pw.SizedBox(height: 2),
                      pw.Text(
                        l.operationalPdfSystemBranding,
                        style: pw.TextStyle(
                          font: cairoRegular,
                          fontSize: 8.5,
                          color: PdfColors.grey700,
                        ),
                      ),
                    ],
                  ),
                  pw.Container(
                    padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                    decoration: pw.BoxDecoration(
                      color: PdfColors.grey100,
                      borderRadius: pw.BorderRadius.circular(4),
                      border: pw.Border.all(color: PdfColors.grey300),
                    ),
                    child: pw.Text(
                      l.operationalPdfOfficialBadge,
                      style: pw.TextStyle(font: cairoBold, fontSize: 9, color: PdfColors.blue900),
                    ),
                  ),
                ],
              ),
              pw.SizedBox(height: 10),
              pw.Divider(color: PdfColors.grey400, thickness: 0.8),
              pw.SizedBox(height: 4),
              pw.Row(
                mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                children: [
                  pw.Text(
                    '${l.operationalReportGeneratedAt}: $nowFormatted',
                    style: pw.TextStyle(font: cairoRegular, fontSize: 8, color: PdfColors.grey700),
                  ),
                  if (username.isNotEmpty)
                    pw.Text(
                      '${l.operationalReportGeneratedBy}: $username',
                      style: pw.TextStyle(font: cairoRegular, fontSize: 8, color: PdfColors.grey700),
                    ),
                ],
              ),
              if (filterSummary.isNotEmpty) ...[
                pw.SizedBox(height: 4),
                pw.Container(
                  width: double.infinity,
                  padding: const pw.EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                  decoration: pw.BoxDecoration(
                    color: PdfColors.amber50,
                    borderRadius: pw.BorderRadius.circular(4),
                    border: pw.Border.all(color: PdfColors.amber200, width: 0.5),
                  ),
                  child: pw.Text(
                    '${l.operationalPdfFilterCriteria}$filterSummary',
                    style: pw.TextStyle(font: cairoRegular, fontSize: 8, color: PdfColors.brown800),
                  ),
                ),
              ],
              pw.SizedBox(height: 8),
            ],
          );
        },
        footer: (pw.Context ctx) {
          return pw.Column(
            children: [
              pw.Divider(color: PdfColors.grey300, thickness: 0.5),
              pw.SizedBox(height: 4),
              pw.Row(
                mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                children: [
                  pw.Text(
                    l.operationalPdfSystemBranding,
                    style: pw.TextStyle(font: cairoRegular, fontSize: 7, color: PdfColors.grey500),
                  ),
                  pw.Text(
                    l.operationalPdfPageOf(ctx.pageNumber, ctx.pagesCount),
                    style: pw.TextStyle(font: cairoRegular, fontSize: 8, color: PdfColors.grey700),
                  ),
                ],
              ),
            ],
          );
        },
        build: (pw.Context ctx) {
          return [
            // KPI Summary Block
            pw.Container(
              margin: const pw.EdgeInsets.only(bottom: 12),
              padding: const pw.EdgeInsets.all(10),
              decoration: pw.BoxDecoration(
                color: PdfColors.grey100,
                borderRadius: pw.BorderRadius.circular(6),
                border: pw.Border.all(color: PdfColors.grey300),
              ),
              child: pw.Row(
                mainAxisAlignment: pw.MainAxisAlignment.spaceAround,
                children: [
                  pw.Column(
                    children: [
                      pw.Text(l.matchingShipments, style: pw.TextStyle(font: cairoRegular, fontSize: 8)),
                      pw.Text('$totalCount ${l.shipmentCountUnit}', style: pw.TextStyle(font: cairoBold, fontSize: 11, color: PdfColors.blue900)),
                    ],
                  ),
                ],
              ),
            ),

            // Table of Shipments (Task D integrated: Human-readable names primary)
            pw.TableHelper.fromTextArray(
              headers: [
                l.operationalTsvHeaderShipmentName,
                l.operationalTsvHeaderImporter,
                l.operationalTsvHeaderSupplier,
                l.operationalTsvHeaderPriority,
                l.operationalTsvHeaderCurrentPhase,
                l.operationalTsvHeaderBroker,
                l.operationalTsvHeaderPoNumber,
                l.operationalTsvHeaderProgress,
                l.operationalTsvHeaderNextAction,
              ],
              data: rows.map((r) {
                return [
                  r.shipmentTitle,
                  r.companyName,
                  r.supplierName,
                  r.priority,
                  '${r.currentPhase}\n${r.operationalStep}',
                  r.brokerName,
                  r.poNumber,
                  '${r.progressPercent.toStringAsFixed(0)}%',
                  r.nextAction,
                ];
              }).toList(),
              headerStyle: pw.TextStyle(font: cairoBold, fontSize: 8, color: PdfColors.white),
              headerDecoration: const pw.BoxDecoration(color: PdfColor.fromInt(0xFF2C3E50)),
              headerHeight: 22,
              cellStyle: pw.TextStyle(font: cairoRegular, fontSize: 7.5),
              cellPadding: const pw.EdgeInsets.symmetric(horizontal: 5, vertical: 4),
              cellAlignment: isRtl ? pw.Alignment.centerRight : pw.Alignment.centerLeft,
              rowDecoration: const pw.BoxDecoration(
                border: pw.Border(bottom: pw.BorderSide(color: PdfColors.grey200, width: 0.5)),
              ),
              oddRowDecoration: const pw.BoxDecoration(
                color: PdfColor.fromInt(0xFFF9FAFB),
                border: pw.Border(bottom: pw.BorderSide(color: PdfColors.grey200, width: 0.5)),
              ),
            ),
          ];
        },
      ),
    );

    await Printing.layoutPdf(
      onLayout: (PdfPageFormat format) async => doc.save(),
      name: 'operational_workspace_report_${DateTime.now().millisecondsSinceEpoch}.pdf',
    );
  }
}

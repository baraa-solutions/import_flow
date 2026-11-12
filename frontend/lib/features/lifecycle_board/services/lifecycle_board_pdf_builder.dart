import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/services/display_name_resolver.dart';
import '../../import_files/models/import_file_model.dart';
import '../models/lifecycle_board_model.dart';

/// PDF builder for Lifecycle Board Kanban view.
class LifecycleBoardPdfBuilder {
  static Future<void> printOrSaveKanbanPdf({
    required BuildContext context,
    required List<ShipmentStageCardModel> shipments,
    required List<PhaseSummaryModel> phases,
    List<ImportFileModel>? allImportFiles,
    String? filterTitle,
  }) async {
    final l = context.l10n;
    final isAr = Directionality.of(context) == TextDirection.rtl;

    final pdf = pw.Document();
    final cairoRegular = await PdfGoogleFonts.cairoRegular();
    final cairoBold = await PdfGoogleFonts.cairoBold();

    pdf.addPage(
      pw.MultiPage(
        pageFormat: PdfPageFormat.a4.landscape,
        margin: const pw.EdgeInsets.all(20),
        theme: pw.ThemeData.withFont(base: cairoRegular, bold: cairoBold),
        build: (pw.Context pdfContext) => [
          pw.Directionality(
            textDirection: isAr ? pw.TextDirection.rtl : pw.TextDirection.ltr,
            child: pw.Column(
              crossAxisAlignment: pw.CrossAxisAlignment.start,
              children: [
                // Top Header Banner
                pw.Container(
                  padding: const pw.EdgeInsets.all(10),
                  decoration: pw.BoxDecoration(
                    color: PdfColor.fromHex('#2C3E50'),
                    borderRadius: const pw.BorderRadius.all(pw.Radius.circular(6)),
                  ),
                  child: pw.Row(
                    mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                    children: [
                      pw.Column(
                        crossAxisAlignment: pw.CrossAxisAlignment.start,
                        children: [
                          pw.Text(
                            l.lifecycleDossierHeader,
                            style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold),
                          ),
                          if (filterTitle != null && filterTitle.isNotEmpty)
                            pw.Text(
                              filterTitle,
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
                          l.shipmentsCountFormatted(shipments.length),
                          style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9),
                        ),
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 10),

                // Table
                pw.Table(
                  border: pw.TableBorder.all(color: PdfColors.grey300, width: 0.5),
                  columnWidths: {
                    0: const pw.FlexColumnWidth(1.4), // Shipment Name & Code
                    1: const pw.FlexColumnWidth(1.4), // Current Step
                    2: const pw.FlexColumnWidth(1.5), // Importer
                    3: const pw.FlexColumnWidth(1.5), // Supplier
                    4: const pw.FlexColumnWidth(1.0), // PO
                    5: const pw.FlexColumnWidth(1.1), // Mode & Incoterm
                    6: const pw.FlexColumnWidth(1.2), // Estimated Value
                    7: const pw.FlexColumnWidth(0.9), // Status
                    8: const pw.FlexColumnWidth(2.0), // Notes
                  },
                  children: [
                    // Header Row
                    pw.TableRow(
                      decoration: pw.BoxDecoration(color: PdfColor.fromHex('#ECF0F1')),
                      children: [
                        _pdfHeaderCell(l.operationalTsvHeaderShipmentName),
                        _pdfHeaderCell(l.lifecycleTsvHeaderCurrentStep),
                        _pdfHeaderCell(l.lifecycleTsvHeaderCompany),
                        _pdfHeaderCell(l.lifecycleTsvHeaderSupplier),
                        _pdfHeaderCell(l.lifecycleTsvHeaderPoNumber),
                        _pdfHeaderCell(l.lifecycleTsvHeaderShipmentMode),
                        _pdfHeaderCell(l.lifecycleTsvHeaderEstimatedCost),
                        _pdfHeaderCell(l.lifecycleTsvHeaderStatus),
                        _pdfHeaderCell(l.lifecycleTsvHeaderNotes),
                      ],
                    ),
                    // Data Rows
                    ...shipments.map((s) {
                      final shipmentName = DisplayNameResolver.resolveShipmentNameByCode(
                        s.importFileCode,
                        shipments: allImportFiles,
                        isArabic: isAr,
                      );
                      final curStep = DisplayNameResolver.resolveStepName(s.stepCode, isArabic: isAr);
                      final statusStr = s.status == 'On-Hold' ? l.onHoldStatusTag : s.status;

                      return pw.TableRow(
                        children: [
                          pw.Padding(
                            padding: const pw.EdgeInsets.symmetric(horizontal: 4, vertical: 4),
                            child: pw.Column(
                              crossAxisAlignment: pw.CrossAxisAlignment.start,
                              children: [
                                pw.Text(
                                  shipmentName,
                                  style: pw.TextStyle(
                                    fontSize: 7.5,
                                    fontWeight: pw.FontWeight.bold,
                                    color: PdfColor.fromHex('#2C3E50'),
                                  ),
                                ),
                                if (shipmentName != s.importFileCode)
                                  pw.Text(
                                    s.importFileCode,
                                    style: const pw.TextStyle(fontSize: 6, color: PdfColors.grey700),
                                  ),
                              ],
                            ),
                          ),
                          _pdfDataCell(curStep),
                          _pdfDataCell(s.companyName),
                          _pdfDataCell(s.supplierName),
                          _pdfDataCell(s.poNumber ?? '-'),
                          _pdfDataCell('${s.shipmentMode ?? "-"} | ${s.incotermCode ?? "-"}'),
                          _pdfDataCell('${s.estimatedCost != null ? s.estimatedCost!.toStringAsFixed(0) : "-"} ${s.estimatedCostCurrency ?? ""}'),
                          _pdfDataCell(statusStr, isAlert: s.status == 'On-Hold'),
                          _pdfDataCell(s.notes ?? '-'),
                        ],
                      );
                    }),
                  ],
                ),
                pw.SizedBox(height: 12),

                // Sign-off footer
                pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Text('Export Date: ${DateTime.now().toString().substring(0, 19)}', style: const pw.TextStyle(fontSize: 7, color: PdfColors.grey600)),
                    pw.Text('Sorour Logistics ERP Enterprise Edition', style: const pw.TextStyle(fontSize: 7, color: PdfColors.grey600)),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );

    final dateStr = DateTime.now().toIso8601String().split('T').first;
    await Printing.layoutPdf(
      onLayout: (format) async => pdf.save(),
      name: 'Lifecycle_Kanban_$dateStr.pdf',
    );
  }


  static pw.Widget _pdfHeaderCell(String text) {
    return pw.Padding(
      padding: const pw.EdgeInsets.symmetric(horizontal: 4, vertical: 5),
      child: pw.Text(
        text,
        style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#2C3E50')),
        textAlign: pw.TextAlign.center,
      ),
    );
  }

  static pw.Widget _pdfDataCell(String text, {bool isBold = false, bool isAlert = false}) {
    return pw.Padding(
      padding: const pw.EdgeInsets.symmetric(horizontal: 4, vertical: 4),
      child: pw.Text(
        text,
        style: pw.TextStyle(
          fontSize: 7.5,
          fontWeight: isBold ? pw.FontWeight.bold : pw.FontWeight.normal,
          color: isAlert ? PdfColor.fromHex('#C0392B') : PdfColor.fromHex('#2C3E50'),
        ),
      ),
    );
  }
}

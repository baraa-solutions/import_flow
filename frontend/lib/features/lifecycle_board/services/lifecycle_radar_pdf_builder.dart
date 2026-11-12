import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/services/display_name_resolver.dart';
import '../../import_files/models/import_file_model.dart';
import '../models/lifecycle_board_model.dart';

/// Dedicated PDF Builder for Live Logistics Tracking Radar.
class LifecycleRadarPdfBuilder {
  static Future<void> printOrSaveRadarPdf({
    required BuildContext context,
    required List<LiveLogisticsTrackingItemModel> items,
    List<ImportFileModel>? allImportFiles,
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
                            l.radarDossierHeader,
                            style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold),
                          ),
                          pw.Text(
                            'Sorour Logistics Live Logistics Tracking Radar',
                            style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 9),
                          ),
                        ],
                      ),
                      pw.Container(
                        padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                        decoration: pw.BoxDecoration(
                          color: PdfColor.fromHex('#E67E22'),
                          borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                        ),
                        child: pw.Text(
                          l.shipmentsCountFormatted(items.length),
                          style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9),
                        ),
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 10),

                // Radar Table
                pw.Table(
                  border: pw.TableBorder.all(color: PdfColors.grey300, width: 0.5),
                  columnWidths: {
                    0: const pw.FlexColumnWidth(1.6), // Shipment Name & Code
                    1: const pw.FlexColumnWidth(1.8), // Carrier & Vessel
                    2: const pw.FlexColumnWidth(2.0), // B/L & Route
                    3: const pw.FlexColumnWidth(1.6), // Arrival
                    4: const pw.FlexColumnWidth(1.8), // Demurrage
                    5: const pw.FlexColumnWidth(1.4), // Testing
                    6: const pw.FlexColumnWidth(1.0), // Readiness
                  },
                  children: [
                    // Header Row
                    pw.TableRow(
                      decoration: pw.BoxDecoration(color: PdfColor.fromHex('#ECF0F1')),
                      children: [
                        _pdfHeaderCell(l.operationalTsvHeaderShipmentName),
                        _pdfHeaderCell(l.radarTsvHeaderCarrierVessel),
                        _pdfHeaderCell(l.radarTsvHeaderBlRoute),
                        _pdfHeaderCell(l.radarTsvHeaderArrivalStatus),
                        _pdfHeaderCell(l.radarTsvHeaderDemurrageRisk),
                        _pdfHeaderCell(l.radarTsvHeaderTestingStatus),
                        _pdfHeaderCell(l.radarTsvHeaderDocReadiness),
                      ],
                    ),
                    // Data Rows
                    ...items.map((item) {
                      final shipmentName = DisplayNameResolver.resolveShipmentNameByCode(
                        item.importFileCode,
                        shipments: allImportFiles,
                        isArabic: isAr,
                      );
                      final carrierVessel = '${item.carrierName ?? l.colCarrierUnderPrep} (${item.vesselName ?? "-"})';
                      final blRoute = '${item.blNumber ?? l.colCarrierUnderPrep}\n${item.polName ?? "-"} -> ${item.podName ?? "-"}';
                      final arrivalStr = '${l.colEtaPrefix}: ${item.eta ?? "-"}\n${item.arrivalStatus}';
                      final demurrageStr = item.accumulatedDemurrageFx > 0
                          ? '${l.demurrageIncurredBadge}\n\$${item.accumulatedDemurrageFx.toStringAsFixed(0)}'
                          : (item.freeDaysRemaining != null ? l.freeDaysRemainingBadge(item.freeDaysRemaining) : '-');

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
                                pw.Text(
                                  '${item.importFileCode} (${item.shipmentMode}|${item.incotermCode})',
                                  style: const pw.TextStyle(fontSize: 6, color: PdfColors.grey700),
                                ),
                                pw.Text(
                                  item.companyName,
                                  style: const pw.TextStyle(fontSize: 6, color: PdfColors.grey600),
                                ),
                              ],
                            ),
                          ),
                          _pdfDataCell(carrierVessel),
                          _pdfDataCell(blRoute),
                          _pdfDataCell(arrivalStr),
                          _pdfDataCell(demurrageStr, isAlert: item.accumulatedDemurrageFx > 0),
                          _pdfDataCell(item.sampleTestStatus),
                          _pdfDataCell('${item.docReadinessPercent.toStringAsFixed(0)}%', isAlert: item.docReadinessPercent < 80),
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
      name: 'Logistics_Radar_$dateStr.pdf',
    );
  }

  // --- Helpers for PDF cells ---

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

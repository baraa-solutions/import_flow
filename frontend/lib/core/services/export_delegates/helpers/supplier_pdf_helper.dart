import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/features/suppliers/models/supplier_model.dart';

class SupplierPdfHelper {
  static Future<void> printOrSaveSupplierPdf(
    SupplierModel supplier, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final resolver = ExportLanguageResolver(lang: lang);
    final pdf = pw.Document();
    final theme = await resolver.getPdfTheme();

    final activeStatusLabel = supplier.isActive
        ? resolver.tr('active_record')
        : resolver.tr('inactive_record');

    final decreeStatus = supplier.registeredDecree43
        ? resolver.tr('decree_43_registered')
        : resolver.tr('decree_43_not_registered');

    final whiteListStatus = supplier.whiteListRegistered
        ? resolver.tr('white_list_registered')
        : resolver.tr('white_list_standard');

    final isoStatus =
        supplier.hasIso ? resolver.tr('has_iso') : resolver.tr('no_iso');

    pdf.addPage(
      pw.Page(
        pageFormat: PdfPageFormat.a4,
        theme: theme,
        build: (pw.Context context) {
          return pw.Directionality(
            textDirection: resolver.pdfTextDirection,
            child: pw.Column(
              crossAxisAlignment: resolver.pdfCrossAlignStart,
              children: [
                pw.Container(
                  padding: const pw.EdgeInsets.all(12),
                  decoration: pw.BoxDecoration(
                    color: PdfColor.fromHex('#0F386A'),
                    borderRadius:
                        const pw.BorderRadius.all(pw.Radius.circular(6)),
                  ),
                  child: pw.Row(
                    mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                    children: [
                      pw.Column(
                        crossAxisAlignment: resolver.pdfCrossAlignStart,
                        children: [
                          pw.Text(
                            resolver.tr('supplier_card_title'),
                            style: pw.TextStyle(
                              color: PdfColors.white,
                              fontSize: 13,
                              fontWeight: pw.FontWeight.bold,
                            ),
                          ),
                          pw.SizedBox(height: 2),
                          pw.Text(
                            resolver.tr('supplier_card_subtitle'),
                            style: const pw.TextStyle(
                              color: PdfColors.grey300,
                              fontSize: 9,
                            ),
                          ),
                        ],
                      ),
                      pw.Container(
                        padding: const pw.EdgeInsets.symmetric(
                          horizontal: 10,
                          vertical: 4,
                        ),
                        decoration: pw.BoxDecoration(
                          color: supplier.isActive
                              ? PdfColor.fromHex('#27AE60')
                              : PdfColor.fromHex('#C0392B'),
                          borderRadius:
                              const pw.BorderRadius.all(pw.Radius.circular(4)),
                        ),
                        child: pw.Text(
                          activeStatusLabel,
                          style: pw.TextStyle(
                            color: PdfColors.white,
                            fontWeight: pw.FontWeight.bold,
                            fontSize: 9,
                          ),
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
                    borderRadius:
                        const pw.BorderRadius.all(pw.Radius.circular(6)),
                  ),
                  child: pw.Column(
                    crossAxisAlignment: resolver.pdfCrossAlignStart,
                    children: [
                      pw.Row(
                        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                        children: [
                          pw.Text(
                            resolver.bidiIsolate(supplier.companyName),
                            style: pw.TextStyle(
                              fontWeight: pw.FontWeight.bold,
                              fontSize: 13,
                              color: PdfColor.fromHex('#0F386A'),
                            ),
                          ),
                          pw.Text(
                            '${resolver.tr('supplier_code')}: ${resolver.bidiIsolate(supplier.supplierCode)}',
                            style: pw.TextStyle(
                              fontWeight: pw.FontWeight.bold,
                              fontSize: 10,
                              color: PdfColor.fromHex('#7F8C8D'),
                            ),
                          ),
                        ],
                      ),
                      pw.SizedBox(height: 8),
                      pw.Row(
                        children: [
                          pw.Expanded(
                            child: pw.Text(
                              '${resolver.tr('supplier_country')}: ${resolver.bidiIsolate(supplier.foreignExporterCountry)} (${supplier.foreignExporterCountryCode.toUpperCase()})',
                              style: const pw.TextStyle(fontSize: 9),
                            ),
                          ),
                          pw.Expanded(
                            child: pw.Text(
                              '${resolver.tr('supplier_type')}: ${resolver.bidiIsolate(supplier.supplierType)}',
                              style: const pw.TextStyle(fontSize: 9),
                            ),
                          ),
                        ],
                      ),
                      pw.SizedBox(height: 4),
                      pw.Text(
                        '${resolver.tr('address')}: ${resolver.bidiIsolate(supplier.address)}',
                        style: const pw.TextStyle(fontSize: 9),
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 12),
                pw.Text(
                  resolver.tr('platforms_section_title'),
                  style: pw.TextStyle(
                    fontWeight: pw.FontWeight.bold,
                    fontSize: 10,
                    color: PdfColor.fromHex('#0F386A'),
                  ),
                ),
                pw.SizedBox(height: 6),
                pw.Table(
                  border: pw.TableBorder.all(color: PdfColors.grey300),
                  children: [
                    pw.TableRow(
                      decoration:
                          pw.BoxDecoration(color: PdfColor.fromHex('#E67E22')),
                      children: [
                        _sCell(resolver.tr('col_platform'),
                            bold: true, color: PdfColors.white),
                        _sCell(resolver.tr('col_value'),
                            bold: true, color: PdfColors.white),
                      ],
                    ),
                    pw.TableRow(
                      children: [
                        _sCell(resolver.tr('foreign_exporter_id')),
                        _sCell(resolver.bidiIsolate(supplier.foreignExporterId),
                            bold: true),
                      ],
                    ),
                    pw.TableRow(
                      children: [
                        _sCell(resolver.tr('cargox_id')),
                        _sCell(resolver
                            .bidiIsolate(supplier.cargoxPlatformId ?? '-')),
                      ],
                    ),
                    pw.TableRow(
                      children: [
                        _sCell(resolver.tr('compliance_and_trademarks_excel')),
                        _sCell('$decreeStatus | $whiteListStatus | $isoStatus'),
                      ],
                    ),
                  ],
                ),
                pw.SizedBox(height: 12),
                pw.Text(
                  resolver.tr('bank_section_title'),
                  style: pw.TextStyle(
                    fontWeight: pw.FontWeight.bold,
                    fontSize: 10,
                    color: PdfColor.fromHex('#0F386A'),
                  ),
                ),
                pw.SizedBox(height: 6),
                pw.Container(
                  padding: const pw.EdgeInsets.all(10),
                  decoration: pw.BoxDecoration(
                    color: PdfColor.fromHex('#F8F9F9'),
                    border: pw.Border.all(color: PdfColors.grey300),
                    borderRadius:
                        const pw.BorderRadius.all(pw.Radius.circular(4)),
                  ),
                  child: pw.Column(
                    crossAxisAlignment: resolver.pdfCrossAlignStart,
                    children: [
                      pw.Row(
                        children: [
                          pw.Expanded(
                            child: pw.Text(
                              '${resolver.tr('bank_name')}: ${resolver.bidiIsolate(supplier.bankName ?? "-")}',
                              style: const pw.TextStyle(fontSize: 9),
                            ),
                          ),
                          pw.Expanded(
                            child: pw.Text(
                              '${resolver.tr('swift_code')}: ${resolver.bidiIsolate(supplier.swiftCode ?? "-")}',
                              style: pw.TextStyle(
                                fontWeight: pw.FontWeight.bold,
                                fontSize: 9,
                                color: PdfColor.fromHex('#2980B9'),
                              ),
                            ),
                          ),
                        ],
                      ),
                      pw.SizedBox(height: 4),
                      pw.Row(
                        children: [
                          pw.Expanded(
                            child: pw.Text(
                              '${resolver.tr('account_number')}: ${resolver.bidiIsolate(supplier.accountNumber ?? "-")}',
                              style: const pw.TextStyle(fontSize: 9),
                            ),
                          ),
                          pw.Expanded(
                            child: pw.Text(
                              '${resolver.tr('iban')}: ${resolver.bidiIsolate(supplier.iban ?? "-")}',
                              style: const pw.TextStyle(fontSize: 9),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 12),
                pw.Row(
                  children: [
                    pw.Expanded(
                      child: pw.Text(
                        '${resolver.tr('phone')}: ${resolver.bidiIsolate(supplier.phone ?? "-")}',
                        style: const pw.TextStyle(fontSize: 9),
                      ),
                    ),
                    pw.Expanded(
                      child: pw.Text(
                        '${resolver.tr('email')}: ${resolver.bidiIsolate(supplier.email ?? "-")}',
                        style: const pw.TextStyle(fontSize: 9),
                      ),
                    ),
                  ],
                ),
                if (supplier.brands != null && supplier.brands!.isNotEmpty) ...[
                  pw.SizedBox(height: 4),
                  pw.Text(
                    '${resolver.tr('brands')}: ${resolver.bidiIsolate(supplier.brands)}',
                    style: const pw.TextStyle(fontSize: 9),
                  ),
                ],
                pw.Spacer(),
                pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Text(
                      '${resolver.tr('print_date')} ${resolver.formatDate(DateTime.now())}',
                      style: const pw.TextStyle(
                        fontSize: 8,
                        color: PdfColors.grey600,
                      ),
                    ),
                    pw.Text(
                      resolver.tr('erp_title'),
                      style: const pw.TextStyle(
                        fontSize: 8,
                        color: PdfColors.grey600,
                      ),
                    ),
                  ],
                ),
              ],
            ),
          );
        },
      ),
    );

    final printDocName = resolver.buildFileName(
      prefixKey: 'supplier_file_name_prefix',
      identifier: supplier.supplierCode,
      extension: 'pdf',
    );

    await Printing.layoutPdf(
      onLayout: (format) async => pdf.save(),
      name: printDocName,
    );
  }

  static pw.Widget _sCell(String text, {bool bold = false, PdfColor? color}) =>
      pw.Padding(
        padding: const pw.EdgeInsets.all(5),
        child: pw.Text(
          text,
          style: pw.TextStyle(
            color: color,
            fontWeight: bold ? pw.FontWeight.bold : pw.FontWeight.normal,
            fontSize: 9,
          ),
        ),
      );
}

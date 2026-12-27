import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/features/external_service_providers/models/partner_model.dart';

class PartnerPdfHelper {
  static Future<void> printOrSavePartnerPdf(
    PartnerModel partner, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final resolver = ExportLanguageResolver(lang: lang);
    final pdf = pw.Document();
    final theme = await resolver.getPdfTheme();

    final activeStatusLabel = partner.isActive
        ? resolver.tr('active_record')
        : resolver.tr('inactive_record');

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
                            resolver.tr('partner_card_title'),
                            style: pw.TextStyle(
                              color: PdfColors.white,
                              fontSize: 13,
                              fontWeight: pw.FontWeight.bold,
                            ),
                          ),
                          pw.SizedBox(height: 2),
                          pw.Text(
                            resolver.tr('partner_card_subtitle'),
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
                          color: partner.isActive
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
                  padding: const pw.EdgeInsets.all(10),
                  decoration: pw.BoxDecoration(
                    border: pw.Border.all(color: PdfColors.grey300),
                    borderRadius:
                        const pw.BorderRadius.all(pw.Radius.circular(4)),
                  ),
                  child: pw.Column(
                    crossAxisAlignment: resolver.pdfCrossAlignStart,
                    children: [
                      pw.Row(
                        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                        children: [
                          pw.Text(
                            resolver.bidiIsolate(partner.partnerName),
                            style: pw.TextStyle(
                              fontWeight: pw.FontWeight.bold,
                              fontSize: 13,
                              color: PdfColor.fromHex('#0F386A'),
                            ),
                          ),
                          pw.Text(
                            '${resolver.tr('partner_code')}: ${resolver.bidiIsolate(partner.partnerCode)}',
                            style: pw.TextStyle(
                              fontWeight: pw.FontWeight.bold,
                              fontSize: 10,
                              color: PdfColor.fromHex('#7F8C8D'),
                            ),
                          ),
                        ],
                      ),
                      pw.SizedBox(height: 6),
                      pw.Row(
                        children: [
                          pw.Expanded(
                            child: pw.Text(
                              '${resolver.tr('partner_type')}: ${resolver.bidiIsolate(partner.partnerType)}',
                              style: pw.TextStyle(
                                fontWeight: pw.FontWeight.bold,
                                color: PdfColor.fromHex('#2980B9'),
                                fontSize: 9,
                              ),
                            ),
                          ),
                          pw.Expanded(
                            child: pw.Text(
                              '${resolver.tr('country')}: ${resolver.bidiIsolate(partner.country)}',
                              style: const pw.TextStyle(fontSize: 9),
                            ),
                          ),
                        ],
                      ),
                      pw.SizedBox(height: 4),
                      pw.Text(
                        '${resolver.tr('address')}: ${resolver.bidiIsolate(partner.address ?? "-")}',
                        style: const pw.TextStyle(fontSize: 9),
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 12),
                pw.Text(
                  resolver.tr('licenses_section_title'),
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
                          pw.BoxDecoration(color: PdfColor.fromHex('#3498DB')),
                      children: [
                        _pCell(resolver.tr('col_platform'), bold: true, color: PdfColors.white),
                        _pCell(resolver.tr('col_value'), bold: true, color: PdfColors.white),
                      ],
                    ),
                    if (partner.swiftCode != null && partner.swiftCode!.isNotEmpty)
                      _kvRow(resolver.tr('swift_code'), resolver.bidiIsolate(partner.swiftCode!), boldVal: true),
                    if (partner.scacCode != null && partner.scacCode!.isNotEmpty)
                      _kvRow(resolver.tr('scac_code'), resolver.bidiIsolate(partner.scacCode!), boldVal: true),
                    if (partner.clearanceLicenseNumber != null && partner.clearanceLicenseNumber!.isNotEmpty)
                      _kvRow(resolver.tr('clearance_license'), resolver.bidiIsolate(partner.clearanceLicenseNumber!), boldVal: true),
                    _kvRow(
                      '${resolver.tr('commercial_register_num')} / ${resolver.tr('tax_id_num')}',
                      '${resolver.bidiIsolate(partner.commercialRegister ?? "-")} | ${resolver.bidiIsolate(partner.taxId ?? "-")}',
                    ),
                    _kvRow(
                      resolver.tr('payment_terms_title'),
                      '${resolver.bidiIsolate(partner.paymentType)} | ${partner.creditLimit} ${resolver.tr('currency_egp')}',
                    ),
                  ],
                ),
                pw.SizedBox(height: 12),
                pw.Container(
                  padding: const pw.EdgeInsets.all(10),
                  decoration: const pw.BoxDecoration(
                    color: PdfColors.grey100,
                    borderRadius: pw.BorderRadius.all(pw.Radius.circular(4)),
                  ),
                  child: pw.Column(
                    crossAxisAlignment: resolver.pdfCrossAlignStart,
                    children: [
                      pw.Text(
                        resolver.tr('contact_section_title'),
                        style: pw.TextStyle(
                          fontWeight: pw.FontWeight.bold,
                          fontSize: 9,
                        ),
                      ),
                      pw.SizedBox(height: 4),
                      pw.Row(
                        children: [
                          pw.Expanded(
                            child: pw.Text(
                              '${resolver.tr('contact_person')}: ${resolver.bidiIsolate(partner.contactPerson ?? "-")}',
                              style: const pw.TextStyle(fontSize: 9),
                            ),
                          ),
                          pw.Expanded(
                            child: pw.Text(
                              '${resolver.tr('phone')}: ${resolver.bidiIsolate(partner.phone ?? partner.mobile ?? "-")}',
                              style: const pw.TextStyle(fontSize: 9),
                            ),
                          ),
                        ],
                      ),
                      pw.SizedBox(height: 2),
                      pw.Row(
                        children: [
                          pw.Expanded(
                            child: pw.Text(
                              '${resolver.tr('email')}: ${resolver.bidiIsolate(partner.email ?? "-")}',
                              style: const pw.TextStyle(fontSize: 9),
                            ),
                          ),
                          pw.Expanded(
                            child: pw.Text(
                              '${resolver.tr('website')}: ${resolver.bidiIsolate(partner.website ?? "-")}',
                              style: const pw.TextStyle(fontSize: 9),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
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
      prefixKey: 'partner_file_name_prefix',
      identifier: partner.partnerCode,
      extension: 'pdf',
    );

    await Printing.layoutPdf(
      onLayout: (format) async => pdf.save(),
      name: printDocName,
    );
  }

  static pw.Widget _pCell(String text, {bool bold = false, PdfColor? color}) =>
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

  static pw.TableRow _kvRow(String k, String v, {bool boldVal = false}) =>
      pw.TableRow(
        children: [_pCell(k), _pCell(v, bold: boldVal)],
      );
}

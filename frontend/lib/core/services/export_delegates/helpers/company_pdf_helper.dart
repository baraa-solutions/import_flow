import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/export/export_translations.dart';
import 'package:frontend/features/import_companies/models/import_company_model.dart';

class CompanyPdfHelper {
  static Future<void> printOrSaveImporterPdf(
    ImportCompanyModel company, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final resolver = ExportLanguageResolver(lang: lang);
    final pdf = pw.Document();
    final theme = await resolver.getPdfTheme();

    final vatStatus = company.daysUntilVatExpiry > 0
        ? ExportTranslations.validityWithDays(
            company.daysUntilVatExpiry,
            lang: lang,
            feminine: true,
          )
        : ExportTranslations.expiredStatus(lang: lang, feminine: true);

    final regStatus = company.daysUntilRegExpiry > 0
        ? ExportTranslations.validityWithDays(
            company.daysUntilRegExpiry,
            lang: lang,
            feminine: false,
          )
        : ExportTranslations.expiredStatus(lang: lang, feminine: false);

    final impStatus = company.daysUntilImporterIdExpiry > 0
        ? ExportTranslations.validityWithDays(
            company.daysUntilImporterIdExpiry,
            lang: lang,
            feminine: true,
          )
        : ExportTranslations.expiredStatus(lang: lang, feminine: true);

    final activeStatusLabel = company.isActive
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
                            resolver.tr('importer_card_title'),
                            style: pw.TextStyle(
                              color: PdfColors.white,
                              fontSize: 13,
                              fontWeight: pw.FontWeight.bold,
                            ),
                          ),
                          pw.SizedBox(height: 2),
                          pw.Text(
                            resolver.tr('importer_card_subtitle'),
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
                          color: company.isActive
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
                      pw.Text(
                        company.importerName,
                        style: pw.TextStyle(
                          fontWeight: pw.FontWeight.bold,
                          fontSize: 13,
                          color: PdfColor.fromHex('#0F386A'),
                        ),
                      ),
                      pw.SizedBox(height: 8),
                      pw.Row(
                        children: [
                          pw.Expanded(
                            child: pw.Text(
                              '${resolver.tr('country')}: ${company.country.isNotEmpty ? company.country : resolver.tr('default_egypt')}',
                              style: const pw.TextStyle(fontSize: 10),
                            ),
                          ),
                          pw.Expanded(
                            child: pw.Text(
                              '${resolver.tr('address')}: ${resolver.bidiIsolate(company.address)}',
                              style: const pw.TextStyle(fontSize: 10),
                            ),
                          ),
                        ],
                      ),
                      if (company.phone != null || company.email != null) ...[
                        pw.SizedBox(height: 4),
                        pw.Row(
                          children: [
                            pw.Expanded(
                              child: pw.Text(
                                '${resolver.tr('phone')}: ${resolver.bidiIsolate(company.phone)}',
                                style: const pw.TextStyle(fontSize: 10),
                              ),
                            ),
                            pw.Expanded(
                              child: pw.Text(
                                '${resolver.tr('email')}: ${resolver.bidiIsolate(company.email)}',
                                style: const pw.TextStyle(fontSize: 10),
                              ),
                            ),
                          ],
                        ),
                      ],
                    ],
                  ),
                ),
                pw.SizedBox(height: 14),
                pw.Text(
                  resolver.tr('reg_section_title'),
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
                        _hCell(resolver.tr('col_document')),
                        _hCell(resolver.tr('col_reg_number')),
                        _hCell(resolver.tr('col_expiry_date')),
                        _hCell(resolver.tr('col_validity_status')),
                      ],
                    ),
                    _regRow(
                      label: resolver.tr('doc_importer_card'),
                      number: resolver.bidiIsolate(company.importerId),
                      expiry: resolver.formatDate(company.importerIdExpiry),
                      status: impStatus,
                      isValid: company.daysUntilImporterIdExpiry > 0,
                    ),
                    _regRow(
                      label: resolver.tr('doc_vat_card'),
                      number: resolver.bidiIsolate(company.vatId),
                      expiry: resolver.formatDate(company.vatIdExpiry),
                      status: vatStatus,
                      isValid: company.daysUntilVatExpiry > 0,
                    ),
                    _regRow(
                      label: resolver.tr('doc_commercial_register'),
                      number: resolver.bidiIsolate(company.registrationNumber),
                      expiry: resolver.formatDate(company.registrationExpiry),
                      status: regStatus,
                      isValid: company.daysUntilRegExpiry > 0,
                    ),
                  ],
                ),
                if (company.notes != null && company.notes!.isNotEmpty) ...[
                  pw.SizedBox(height: 12),
                  pw.Container(
                    padding: const pw.EdgeInsets.all(8),
                    decoration: const pw.BoxDecoration(
                      color: PdfColors.grey100,
                      borderRadius: pw.BorderRadius.all(pw.Radius.circular(4)),
                    ),
                    child: pw.Text(
                      '${resolver.tr('company_notes')} ${company.notes}',
                      style: const pw.TextStyle(fontSize: 9),
                    ),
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
      prefixKey: 'importer_file_name_prefix',
      identifier: company.importerId ?? '${company.companyId}',
      extension: 'pdf',
    );

    await Printing.layoutPdf(
      onLayout: (format) async => pdf.save(),
      name: printDocName,
    );
  }

  static pw.Widget _hCell(String text) => pw.Padding(
        padding: const pw.EdgeInsets.all(6),
        child: pw.Text(
          text,
          style: pw.TextStyle(
            color: PdfColors.white,
            fontWeight: pw.FontWeight.bold,
            fontSize: 9,
          ),
        ),
      );

  static pw.TableRow _regRow({
    required String label,
    required String number,
    required String expiry,
    required String status,
    required bool isValid,
  }) =>
      pw.TableRow(
        children: [
          pw.Padding(
            padding: const pw.EdgeInsets.all(6),
            child: pw.Text(label, style: const pw.TextStyle(fontSize: 9)),
          ),
          pw.Padding(
            padding: const pw.EdgeInsets.all(6),
            child: pw.Text(
              number,
              style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 9),
            ),
          ),
          pw.Padding(
            padding: const pw.EdgeInsets.all(6),
            child: pw.Text(expiry, style: const pw.TextStyle(fontSize: 9)),
          ),
          pw.Padding(
            padding: const pw.EdgeInsets.all(6),
            child: pw.Text(
              status,
              style: pw.TextStyle(
                fontSize: 9,
                color: isValid
                    ? PdfColor.fromHex('#27AE60')
                    : PdfColor.fromHex('#C0392B'),
                fontWeight: pw.FontWeight.bold,
              ),
            ),
          ),
        ],
      );
}

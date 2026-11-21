import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import 'package:frontend/core/services/file_save_helper.dart';

import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/export/export_translations.dart';

import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/import_companies/models/import_company_model.dart';

class CompanyExportDelegate {
  static String formatDateSafe(dynamic dt) => MasterDataExportService.formatDateSafe(dt);
  static String _formatDate(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  // ═══════════════════════════════════════════════════════════════════════════
  // 1. EGYPTIAN IMPORT COMPANIES (الشركات المستوردة)
  // ═══════════════════════════════════════════════════════════════════════════

  static Future<void> printOrSaveImporterPdf(
    ImportCompanyModel company, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final resolver = ExportLanguageResolver(lang: lang);
    final pdf = pw.Document();
    final theme = await resolver.getPdfTheme();

    final vatStatus = company.daysUntilVatExpiry > 0
        ? ExportTranslations.validityWithDays(company.daysUntilVatExpiry, lang: lang, feminine: true)
        : ExportTranslations.expiredStatus(lang: lang, feminine: true);

    final regStatus = company.daysUntilRegExpiry > 0
        ? ExportTranslations.validityWithDays(company.daysUntilRegExpiry, lang: lang, feminine: false)
        : ExportTranslations.expiredStatus(lang: lang, feminine: false);

    final impStatus = company.daysUntilImporterIdExpiry > 0
        ? ExportTranslations.validityWithDays(company.daysUntilImporterIdExpiry, lang: lang, feminine: true)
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
                        crossAxisAlignment: resolver.pdfCrossAlignStart,
                        children: [
                          pw.Text(
                            resolver.tr('importer_card_title'),
                            style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold),
                          ),
                          pw.SizedBox(height: 2),
                          pw.Text(
                            resolver.tr('importer_card_subtitle'),
                            style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 9),
                          ),
                        ],
                      ),
                      pw.Container(
                        padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                        decoration: pw.BoxDecoration(
                          color: company.isActive ? PdfColor.fromHex('#27AE60') : PdfColor.fromHex('#C0392B'),
                          borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                        ),
                        child: pw.Text(
                          activeStatusLabel,
                          style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9),
                        ),
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 14),

                // Main Details Card
                pw.Container(
                  padding: const pw.EdgeInsets.all(12),
                  decoration: pw.BoxDecoration(
                    border: pw.Border.all(color: PdfColors.grey300),
                    borderRadius: const pw.BorderRadius.all(pw.Radius.circular(6)),
                  ),
                  child: pw.Column(
                    crossAxisAlignment: resolver.pdfCrossAlignStart,
                    children: [
                      pw.Text(
                        company.importerName,
                        style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 13, color: PdfColor.fromHex('#0F386A')),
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

                // Registration & Expiry Table
                pw.Text(
                  resolver.tr('reg_section_title'),
                  style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 10, color: PdfColor.fromHex('#0F386A')),
                ),
                pw.SizedBox(height: 6),
                pw.Table(
                  border: pw.TableBorder.all(color: PdfColors.grey300),
                  children: [
                    pw.TableRow(
                      decoration: pw.BoxDecoration(color: PdfColor.fromHex('#3498DB')),
                      children: [
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(6),
                          child: pw.Text(
                            resolver.tr('col_document'),
                            style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9),
                          ),
                        ),
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(6),
                          child: pw.Text(
                            resolver.tr('col_reg_number'),
                            style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9),
                          ),
                        ),
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(6),
                          child: pw.Text(
                            resolver.tr('col_expiry_date'),
                            style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9),
                          ),
                        ),
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(6),
                          child: pw.Text(
                            resolver.tr('col_validity_status'),
                            style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9),
                          ),
                        ),
                      ],
                    ),
                    pw.TableRow(
                      children: [
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(6),
                          child: pw.Text(resolver.tr('doc_importer_card'), style: const pw.TextStyle(fontSize: 9)),
                        ),
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(6),
                          child: pw.Text(
                            resolver.bidiIsolate(company.importerId),
                            style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 9),
                          ),
                        ),
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(6),
                          child: pw.Text(resolver.formatDate(company.importerIdExpiry), style: const pw.TextStyle(fontSize: 9)),
                        ),
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(6),
                          child: pw.Text(
                            impStatus,
                            style: pw.TextStyle(
                              fontSize: 9,
                              color: company.daysUntilImporterIdExpiry > 0 ? PdfColor.fromHex('#27AE60') : PdfColor.fromHex('#C0392B'),
                              fontWeight: pw.FontWeight.bold,
                            ),
                          ),
                        ),
                      ],
                    ),
                    pw.TableRow(
                      children: [
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(6),
                          child: pw.Text(resolver.tr('doc_vat_card'), style: const pw.TextStyle(fontSize: 9)),
                        ),
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(6),
                          child: pw.Text(
                            resolver.bidiIsolate(company.vatId),
                            style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 9),
                          ),
                        ),
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(6),
                          child: pw.Text(resolver.formatDate(company.vatIdExpiry), style: const pw.TextStyle(fontSize: 9)),
                        ),
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(6),
                          child: pw.Text(
                            vatStatus,
                            style: pw.TextStyle(
                              fontSize: 9,
                              color: company.daysUntilVatExpiry > 0 ? PdfColor.fromHex('#27AE60') : PdfColor.fromHex('#C0392B'),
                              fontWeight: pw.FontWeight.bold,
                            ),
                          ),
                        ),
                      ],
                    ),
                    pw.TableRow(
                      children: [
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(6),
                          child: pw.Text(resolver.tr('doc_commercial_register'), style: const pw.TextStyle(fontSize: 9)),
                        ),
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(6),
                          child: pw.Text(
                            resolver.bidiIsolate(company.registrationNumber),
                            style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 9),
                          ),
                        ),
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(6),
                          child: pw.Text(resolver.formatDate(company.registrationExpiry), style: const pw.TextStyle(fontSize: 9)),
                        ),
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(6),
                          child: pw.Text(
                            regStatus,
                            style: pw.TextStyle(
                              fontSize: 9,
                              color: company.daysUntilRegExpiry > 0 ? PdfColor.fromHex('#27AE60') : PdfColor.fromHex('#C0392B'),
                              fontWeight: pw.FontWeight.bold,
                            ),
                          ),
                        ),
                      ],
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

                // Sign-off
                pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Text(
                      '${resolver.tr('print_date')} ${resolver.formatDate(DateTime.now())}',
                      style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600),
                    ),
                    pw.Text(
                      resolver.tr('erp_title'),
                      style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600),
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

  static Future<String?> exportImporterToExcel(
    BuildContext context,
    ImportCompanyModel company, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final resolver = ExportLanguageResolver(lang: lang);
    final buffer = StringBuffer();
    buffer.write('\uFEFF'); // UTF-8 BOM for Microsoft Excel

    buffer.writeln(ExportLanguageResolver.cleanExcelCell(resolver.tr('importer_card_title')));
    buffer.writeln('${resolver.tr('importer_name')},${ExportLanguageResolver.cleanExcelCell(company.importerName)}');
    buffer.writeln('${resolver.tr('active_status_label')},${company.isActive ? resolver.tr('active_short') : resolver.tr('inactive_short')}');
    buffer.writeln('${resolver.tr('country')},${ExportLanguageResolver.cleanExcelCell(company.country.isNotEmpty ? company.country : resolver.tr('default_egypt'))}');
    buffer.writeln('${resolver.tr('address')},${ExportLanguageResolver.cleanExcelCell(company.address)}');
    buffer.writeln('${resolver.tr('phone')},${ExportLanguageResolver.cleanExcelCell(company.phone ?? "-")}');
    buffer.writeln('${resolver.tr('mobile')},${ExportLanguageResolver.cleanExcelCell(company.mobileNumber ?? "-")}');
    buffer.writeln('${resolver.tr('fax')},${ExportLanguageResolver.cleanExcelCell(company.faxNumber ?? "-")}');
    buffer.writeln('${resolver.tr('email')},${ExportLanguageResolver.cleanExcelCell(company.primaryEmail ?? company.email ?? "-")}');
    buffer.writeln('${resolver.tr('secondary_email')},${ExportLanguageResolver.cleanExcelCell(company.secondaryEmail ?? "-")}');
    buffer.writeln('${resolver.tr('website')},${ExportLanguageResolver.cleanExcelCell(company.website ?? "-")}');
    buffer.writeln('${resolver.tr('nafeza_token')},${(company.nafezaToken != null && company.nafezaToken!.isNotEmpty) ? resolver.tr('token_configured') : resolver.tr('token_not_configured')}');
    buffer.writeln('');

    buffer.writeln(ExportLanguageResolver.cleanExcelCell(resolver.tr('reg_excel_section_title')));
    buffer.writeln('${resolver.tr('col_document_short')},${resolver.tr('col_reg_number')},${resolver.tr('col_expiry_date')},${resolver.tr('col_days_remaining')},${resolver.tr('col_status_short')}');
    buffer.writeln('${resolver.tr('doc_importer_card')},${ExportLanguageResolver.cleanExcelCell(company.importerId)},${resolver.formatDate(company.importerIdExpiry)},${company.daysUntilImporterIdExpiry},${ExportTranslations.shortValidity(company.daysUntilImporterIdExpiry > 0, lang: lang, feminine: true)}');
    buffer.writeln('${resolver.tr('doc_vat_card')},${ExportLanguageResolver.cleanExcelCell(company.vatId)},${resolver.formatDate(company.vatIdExpiry)},${company.daysUntilVatExpiry},${ExportTranslations.shortValidity(company.daysUntilVatExpiry > 0, lang: lang, feminine: true)}');
    buffer.writeln('${resolver.tr('doc_commercial_register')},${ExportLanguageResolver.cleanExcelCell(company.registrationNumber)},${resolver.formatDate(company.registrationExpiry)},${company.daysUntilRegExpiry},${ExportTranslations.shortValidity(company.daysUntilRegExpiry > 0, lang: lang, feminine: false)}');
    buffer.writeln('');

    buffer.writeln(ExportLanguageResolver.cleanExcelCell(resolver.tr('cert_excel_section_title')));
    buffer.writeln('${resolver.tr('cert_wipo')},${ExportTranslations.formatRegisteredStatus(hasRegistration: company.hasWipo, registrationNumber: company.wipoNumber, lang: lang)}');
    buffer.writeln('${resolver.tr('cert_euipo')},${ExportTranslations.formatRegisteredStatus(hasRegistration: company.hasEuipo, registrationNumber: company.euipoNumber, lang: lang)}');
    buffer.writeln('${resolver.tr('cert_global_brand')},${ExportTranslations.formatRegisteredStatus(hasRegistration: company.hasGlobalBrand, registrationNumber: company.globalBrandNumber, lang: lang)}');
    buffer.writeln('${resolver.tr('cert_iso9001')},${ExportTranslations.formatCertifiedStatus(hasCertificate: company.hasIso9001, certificateNumber: company.iso9001Number, lang: lang)}');

    if (company.notes != null && company.notes!.isNotEmpty) {
      buffer.writeln('');
      buffer.writeln('${resolver.tr('notes')},${ExportLanguageResolver.cleanExcelCell(company.notes)}');
    }

    final filename = resolver.buildDynamicFileName(
      companyOrEntityName: company.importerName.isNotEmpty
          ? company.importerName
          : (company.importerId ?? 'Company_${company.companyId}'),
      docType: resolver.isArabic ? 'ملف_الشركة' : 'Profile',
      extension: 'xlsx',
    );

    return FileSaveHelper.saveText(
      context: context,
      textContent: buffer.toString(),
      defaultFileName: filename,
      dialogTitle: resolver.tr('save_excel_file_dialog_title'),
      allowedExtensions: ['xlsx', 'csv'],
    );
  }

  static Future<String?> exportImporterToCsv(
    BuildContext context,
    ImportCompanyModel company, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final resolver = ExportLanguageResolver(lang: lang);
    final buffer = StringBuffer();
    buffer.write('\uFEFF'); // UTF-8 BOM for Microsoft Excel

    buffer.writeln(ExportLanguageResolver.cleanExcelCell(resolver.tr('importer_card_title')));
    buffer.writeln('${resolver.tr('importer_name')},${ExportLanguageResolver.cleanExcelCell(company.importerName)}');
    buffer.writeln('${resolver.tr('active_status_label')},${company.isActive ? resolver.tr('active_short') : resolver.tr('inactive_short')}');
    buffer.writeln('${resolver.tr('country')},${ExportLanguageResolver.cleanExcelCell(company.country.isNotEmpty ? company.country : resolver.tr('default_egypt'))}');
    buffer.writeln('${resolver.tr('address')},${ExportLanguageResolver.cleanExcelCell(company.address)}');
    buffer.writeln('${resolver.tr('phone')},${ExportLanguageResolver.cleanExcelCell(company.phone ?? "-")}');
    buffer.writeln('${resolver.tr('mobile')},${ExportLanguageResolver.cleanExcelCell(company.mobileNumber ?? "-")}');
    buffer.writeln('${resolver.tr('fax')},${ExportLanguageResolver.cleanExcelCell(company.faxNumber ?? "-")}');
    buffer.writeln('${resolver.tr('email')},${ExportLanguageResolver.cleanExcelCell(company.primaryEmail ?? company.email ?? "-")}');
    buffer.writeln('${resolver.tr('secondary_email')},${ExportLanguageResolver.cleanExcelCell(company.secondaryEmail ?? "-")}');
    buffer.writeln('${resolver.tr('website')},${ExportLanguageResolver.cleanExcelCell(company.website ?? "-")}');
    buffer.writeln('${resolver.tr('nafeza_token')},${(company.nafezaToken != null && company.nafezaToken!.isNotEmpty) ? resolver.tr('token_configured') : resolver.tr('token_not_configured')}');
    buffer.writeln('');

    buffer.writeln(ExportLanguageResolver.cleanExcelCell(resolver.tr('reg_excel_section_title')));
    buffer.writeln('${resolver.tr('col_document_short')},${resolver.tr('col_reg_number')},${resolver.tr('col_expiry_date')},${resolver.tr('col_days_remaining')},${resolver.tr('col_status_short')}');
    buffer.writeln('${resolver.tr('doc_importer_card')},${ExportLanguageResolver.cleanExcelCell(company.importerId)},${resolver.formatDate(company.importerIdExpiry)},${company.daysUntilImporterIdExpiry},${ExportTranslations.shortValidity(company.daysUntilImporterIdExpiry > 0, lang: lang, feminine: true)}');
    buffer.writeln('${resolver.tr('doc_vat_card')},${ExportLanguageResolver.cleanExcelCell(company.vatId)},${resolver.formatDate(company.vatIdExpiry)},${company.daysUntilVatExpiry},${ExportTranslations.shortValidity(company.daysUntilVatExpiry > 0, lang: lang, feminine: true)}');
    buffer.writeln('${resolver.tr('doc_commercial_register')},${ExportLanguageResolver.cleanExcelCell(company.registrationNumber)},${resolver.formatDate(company.registrationExpiry)},${company.daysUntilRegExpiry},${ExportTranslations.shortValidity(company.daysUntilRegExpiry > 0, lang: lang, feminine: false)}');
    buffer.writeln('');

    buffer.writeln(ExportLanguageResolver.cleanExcelCell(resolver.tr('cert_excel_section_title')));
    buffer.writeln('${resolver.tr('cert_wipo')},${ExportTranslations.formatRegisteredStatus(hasRegistration: company.hasWipo, registrationNumber: company.wipoNumber, lang: lang)}');
    buffer.writeln('${resolver.tr('cert_euipo')},${ExportTranslations.formatRegisteredStatus(hasRegistration: company.hasEuipo, registrationNumber: company.euipoNumber, lang: lang)}');
    buffer.writeln('${resolver.tr('cert_global_brand')},${ExportTranslations.formatRegisteredStatus(hasRegistration: company.hasGlobalBrand, registrationNumber: company.globalBrandNumber, lang: lang)}');
    buffer.writeln('${resolver.tr('cert_iso9001')},${ExportTranslations.formatCertifiedStatus(hasCertificate: company.hasIso9001, certificateNumber: company.iso9001Number, lang: lang)}');

    if (company.notes != null && company.notes!.isNotEmpty) {
      buffer.writeln('');
      buffer.writeln('${resolver.tr('notes')},${ExportLanguageResolver.cleanExcelCell(company.notes)}');
    }

    final filename = resolver.buildDynamicFileName(
      companyOrEntityName: company.importerName.isNotEmpty
          ? company.importerName
          : (company.importerId ?? 'Company_${company.companyId}'),
      docType: resolver.isArabic ? 'ملف_الشركة' : 'Profile',
      extension: 'csv',
    );

    return FileSaveHelper.saveText(
      context: context,
      textContent: buffer.toString(),
      defaultFileName: filename,
      dialogTitle: resolver.tr('save_csv_dialog_title'),
      allowedExtensions: ['csv'],
    );
  }

  static String generateImporterWhatsAppText(ImportCompanyModel comp, {bool isArabic = true}) {
    if (!isArabic) {
      return '''
*Sorour Logistics ERP — Importer Company Profile*
🏢 *Company Name:* ${comp.importerName}
📍 *Address:* ${comp.address}
🌍 *Country:* ${comp.country.isNotEmpty ? comp.country : "Egypt"}
📞 *Phone:* ${comp.phone ?? "-"} | *Mobile:* ${comp.mobileNumber ?? "-"}
📧 *Email:* ${comp.primaryEmail ?? comp.email ?? "-"} | *Secondary:* ${comp.secondaryEmail ?? "-"}
🌐 *Website:* ${comp.website ?? "-"}

*📋 Official Licenses & Registrations:*
• *Importer Card:* ${comp.importerId} (Expires: ${_formatDate(comp.importerIdExpiry)})
• *VAT / Tax ID:* ${comp.vatId} (Expires: ${_formatDate(comp.vatIdExpiry)})
• *Commercial Register:* ${comp.registrationNumber} (Expires: ${_formatDate(comp.registrationExpiry)})
• *Status:* ${comp.isActive ? "✅ Active" : "❌ Inactive"}

*🎖️ Trademark & Quality Certificates:*
• *WIPO Madrid:* ${comp.hasWipo ? (comp.wipoNumber ?? "Yes") : "No"} | *EUIPO:* ${comp.hasEuipo ? (comp.euipoNumber ?? "Yes") : "No"}
• *Global Brand:* ${comp.hasGlobalBrand ? (comp.globalBrandNumber ?? "Yes") : "No"} | *ISO 9001:* ${comp.hasIso9001 ? (comp.iso9001Number ?? "Yes") : "No"}
${comp.notes != null && comp.notes!.isNotEmpty ? "📝 *Notes:* ${comp.notes}\n" : ""}_Generated via Sorour Logistics ERP_
'''.trim();
    }
    return '''
*Sorour Logistics ERP — بطاقة الشركة المستوردة*
🏢 *اسم الشركة:* ${comp.importerName}
📍 *العنوان:* ${comp.address}
🇪🇬 *الدولة:* ${comp.country.isNotEmpty ? comp.country : "مصر"}
📞 *الهاتف:* ${comp.phone ?? "-"} | *المحمول:* ${comp.mobileNumber ?? "-"}
📧 *الإيميل:* ${comp.primaryEmail ?? comp.email ?? "-"} | *الإيميل الثانوي:* ${comp.secondaryEmail ?? "-"}
🌐 *الموقع الإلكتروني:* ${comp.website ?? "-"}

*📋 بيانات القيد والتراخيص:*
• *البطاقة الاستيرادية:* ${comp.importerId} (انتهاء: ${_formatDate(comp.importerIdExpiry)})
• *البطاقة الضريبية:* ${comp.vatId} (انتهاء: ${_formatDate(comp.vatIdExpiry)})
• *السجل التجاري:* ${comp.registrationNumber} (انتهاء: ${_formatDate(comp.registrationExpiry)})
• *الحالة:* ${comp.isActive ? "✅ نشط" : "❌ غير نشط"}

*🎖️ شهادات العلامات التجارية والجودة:*
• *WIPO Madrid:* ${comp.hasWipo ? (comp.wipoNumber ?? "مسجل") : "غير مسجل"} | *EUIPO:* ${comp.hasEuipo ? (comp.euipoNumber ?? "مسجل") : "غير مسجل"}
• *Global Brand:* ${comp.hasGlobalBrand ? (comp.globalBrandNumber ?? "مسجل") : "غير مسجل"} | *ISO 9001:* ${comp.hasIso9001 ? (comp.iso9001Number ?? "معتمد") : "غير معتمد"}
${comp.notes != null && comp.notes!.isNotEmpty ? "📝 *ملاحظات:* ${comp.notes}\n" : ""}_تم الإنشاء عبر Sorour Logistics ERP_
'''.trim();
  }

  static String generateImporterEmailSubject(ImportCompanyModel comp, {bool isArabic = true}) {
    return isArabic
        ? 'بيانات الشركة المستوردة [${comp.importerId}] - ${comp.importerName}'
        : 'Importer Company Profile [${comp.importerId}] - ${comp.importerName}';
  }

  static String generateImporterEmailBody(ImportCompanyModel comp, {bool isArabic = true}) {
    if (!isArabic) {
      return '''
Dear Partner,

Please find below the official registration and license profile for the importer company registered in our system:

- Company Name: ${comp.importerName}
- Country: ${comp.country.isNotEmpty ? comp.country : "Egypt"}
- Address: ${comp.address}
- Phone: ${comp.phone ?? "-"}
- Email: ${comp.email ?? "-"}

Official Registrations & Licenses:
- Importer Card ID: ${comp.importerId} (Expiry Date: ${_formatDate(comp.importerIdExpiry)})
- VAT / Tax ID: ${comp.vatId} (Expiry Date: ${_formatDate(comp.vatIdExpiry)})
- Commercial Register: ${comp.registrationNumber} (Expiry Date: ${_formatDate(comp.registrationExpiry)})
- Status: ${comp.isActive ? "Active" : "Inactive"}

${comp.notes != null && comp.notes!.isNotEmpty ? "Notes: ${comp.notes}\n" : ""}
Best regards,
Import Operations & Customs Clearance Team
Sorour Logistics ERP
'''.trim();
    }
    return '''
تحية طيبة وبعد،،،

مرفق لسيادتكم بيان ببيانات الشركة المستوردة والتراخيص الرقابية المسجلة على النظام:

- اسم الشركة: ${comp.importerName}
- الدولة: ${comp.country.isNotEmpty ? comp.country : "مصر"}
- العنوان: ${comp.address}
- الهاتف: ${comp.phone ?? "-"}
- البريد الإلكتروني: ${comp.email ?? "-"}

بيانات التسجيل والقيد:
- رقم البطاقة الاستيرادية: ${comp.importerId} (تاريخ الانتهاء: ${_formatDate(comp.importerIdExpiry)})
- رقم البطاقة الضريبية: ${comp.vatId} (تاريخ الانتهاء: ${_formatDate(comp.vatIdExpiry)})
- رقم السجل التجاري: ${comp.registrationNumber} (تاريخ الانتهاء: ${_formatDate(comp.registrationExpiry)})
- حالة السجل: ${comp.isActive ? "نشط ومفعّل" : "غير مفعّل"}

${comp.notes != null && comp.notes!.isNotEmpty ? "ملاحظات: ${comp.notes}\n" : ""}
شاكرين حسن تعاونكم،،،
فريق العمليات وإدارة الاستيراد
Sorour Logistics ERP
'''.trim();
  }

}

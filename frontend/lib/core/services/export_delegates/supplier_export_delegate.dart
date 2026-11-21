import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import 'package:frontend/core/services/file_save_helper.dart';

import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/export/export_translations.dart';

import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/suppliers/models/supplier_model.dart';

class SupplierExportDelegate {
  static String formatDateSafe(dynamic dt) => MasterDataExportService.formatDateSafe(dt);
  static String _formatDate(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  // ═══════════════════════════════════════════════════════════════════════════
  // 2. FOREIGN SUPPLIERS (الموردون الأجانب)
  // ═══════════════════════════════════════════════════════════════════════════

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

    final isoStatus = supplier.hasIso
        ? resolver.tr('has_iso')
        : resolver.tr('no_iso');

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
                            resolver.tr('supplier_card_title'),
                            style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold),
                          ),
                          pw.SizedBox(height: 2),
                          pw.Text(
                            resolver.tr('supplier_card_subtitle'),
                            style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 9),
                          ),
                        ],
                      ),
                      pw.Container(
                        padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                        decoration: pw.BoxDecoration(
                          color: supplier.isActive ? PdfColor.fromHex('#27AE60') : PdfColor.fromHex('#C0392B'),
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
                      pw.Row(
                        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                        children: [
                          pw.Text(
                            resolver.bidiIsolate(supplier.companyName),
                            style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 13, color: PdfColor.fromHex('#0F386A')),
                          ),
                          pw.Text(
                            '${resolver.tr('supplier_code')}: ${resolver.bidiIsolate(supplier.supplierCode)}',
                            style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 10, color: PdfColor.fromHex('#7F8C8D')),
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

                // Platforms & Registrations Table
                pw.Text(
                  resolver.tr('platforms_section_title'),
                  style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 10, color: PdfColor.fromHex('#0F386A')),
                ),
                pw.SizedBox(height: 6),
                pw.Table(
                  border: pw.TableBorder.all(color: PdfColors.grey300),
                  children: [
                    pw.TableRow(
                      decoration: pw.BoxDecoration(color: PdfColor.fromHex('#E67E22')),
                      children: [
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(5),
                          child: pw.Text(resolver.tr('col_platform'), style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9)),
                        ),
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(5),
                          child: pw.Text(resolver.tr('col_value'), style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9)),
                        ),
                      ],
                    ),
                    pw.TableRow(
                      children: [
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(5),
                          child: pw.Text(resolver.tr('foreign_exporter_id'), style: const pw.TextStyle(fontSize: 9)),
                        ),
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(5),
                          child: pw.Text(resolver.bidiIsolate(supplier.foreignExporterId), style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 9)),
                        ),
                      ],
                    ),
                    pw.TableRow(
                      children: [
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(5),
                          child: pw.Text(resolver.tr('cargox_id'), style: const pw.TextStyle(fontSize: 9)),
                        ),
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(5),
                          child: pw.Text(resolver.bidiIsolate(supplier.cargoxPlatformId ?? '-'), style: const pw.TextStyle(fontSize: 9)),
                        ),
                      ],
                    ),
                    pw.TableRow(
                      children: [
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(5),
                          child: pw.Text(resolver.tr('compliance_and_trademarks_excel'), style: const pw.TextStyle(fontSize: 9)),
                        ),
                        pw.Padding(
                          padding: const pw.EdgeInsets.all(5),
                          child: pw.Text('$decreeStatus | $whiteListStatus | $isoStatus', style: const pw.TextStyle(fontSize: 9)),
                        ),
                      ],
                    ),
                  ],
                ),
                pw.SizedBox(height: 12),

                // Bank Details
                pw.Text(
                  resolver.tr('bank_section_title'),
                  style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 10, color: PdfColor.fromHex('#0F386A')),
                ),
                pw.SizedBox(height: 6),
                pw.Container(
                  padding: const pw.EdgeInsets.all(10),
                  decoration: pw.BoxDecoration(
                    color: PdfColor.fromHex('#F8F9F9'),
                    border: pw.Border.all(color: PdfColors.grey300),
                    borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                  ),
                  child: pw.Column(
                    crossAxisAlignment: resolver.pdfCrossAlignStart,
                    children: [
                      pw.Row(
                        children: [
                          pw.Expanded(
                            child: pw.Text('${resolver.tr('bank_name')}: ${resolver.bidiIsolate(supplier.bankName ?? "-")}', style: const pw.TextStyle(fontSize: 9)),
                          ),
                          pw.Expanded(
                            child: pw.Text('${resolver.tr('swift_code')}: ${resolver.bidiIsolate(supplier.swiftCode ?? "-")}', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 9, color: PdfColor.fromHex('#2980B9'))),
                          ),
                        ],
                      ),
                      pw.SizedBox(height: 4),
                      pw.Row(
                        children: [
                          pw.Expanded(
                            child: pw.Text('${resolver.tr('account_number')}: ${resolver.bidiIsolate(supplier.accountNumber ?? "-")}', style: const pw.TextStyle(fontSize: 9)),
                          ),
                          pw.Expanded(
                            child: pw.Text('${resolver.tr('iban')}: ${resolver.bidiIsolate(supplier.iban ?? "-")}', style: const pw.TextStyle(fontSize: 9)),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 12),

                // Contact & Brands
                pw.Row(
                  children: [
                    pw.Expanded(child: pw.Text('${resolver.tr('phone')}: ${resolver.bidiIsolate(supplier.phone ?? "-")}', style: const pw.TextStyle(fontSize: 9))),
                    pw.Expanded(child: pw.Text('${resolver.tr('email')}: ${resolver.bidiIsolate(supplier.email ?? "-")}', style: const pw.TextStyle(fontSize: 9))),
                  ],
                ),
                if (supplier.brands != null && supplier.brands!.isNotEmpty) ...[
                  pw.SizedBox(height: 4),
                  pw.Text('${resolver.tr('brands')}: ${resolver.bidiIsolate(supplier.brands)}', style: const pw.TextStyle(fontSize: 9)),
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
      prefixKey: 'supplier_file_name_prefix',
      identifier: supplier.supplierCode,
      extension: 'pdf',
    );

    await Printing.layoutPdf(
      onLayout: (format) async => pdf.save(),
      name: printDocName,
    );
  }

  static String _buildSupplierCsvContent(
    SupplierModel supplier,
    ExportLanguageResolver resolver,
    ExportLanguage lang,
  ) {
    final buffer = StringBuffer();
    buffer.write('\uFEFF');

    buffer.writeln(ExportLanguageResolver.cleanExcelCell(resolver.tr('supplier_card_title')));
    buffer.writeln('${resolver.tr('supplier_code')},${ExportLanguageResolver.cleanExcelCell(supplier.supplierCode)}');
    buffer.writeln('${resolver.tr('supplier_company_name')},${ExportLanguageResolver.cleanExcelCell(supplier.companyName)}');
    buffer.writeln('${resolver.tr('supplier_country')},${ExportLanguageResolver.cleanExcelCell(supplier.foreignExporterCountry)}');
    buffer.writeln('${resolver.tr('country_code')},${ExportLanguageResolver.cleanExcelCell(supplier.foreignExporterCountryCode)}');
    buffer.writeln('${resolver.tr('supplier_type')},${ExportLanguageResolver.cleanExcelCell(supplier.supplierType)}');
    buffer.writeln('${resolver.tr('registration_type')},${ExportLanguageResolver.cleanExcelCell(supplier.registrationType)}');
    buffer.writeln('${resolver.tr('foreign_exporter_id')},${ExportLanguageResolver.cleanExcelCell(supplier.foreignExporterId)}');
    buffer.writeln('${resolver.tr('cargox_id')},${ExportLanguageResolver.cleanExcelCell(supplier.cargoxPlatformId ?? "-")}');
    buffer.writeln('${resolver.tr('active_status_label')},${supplier.isActive ? resolver.tr('active_short') : resolver.tr('inactive_short')}');
    buffer.writeln('${resolver.tr('address')},${ExportLanguageResolver.cleanExcelCell(supplier.address)}');
    buffer.writeln('${resolver.tr('phone')},${ExportLanguageResolver.cleanExcelCell(supplier.phone ?? "-")}');
    buffer.writeln('${resolver.tr('mobile')},${ExportLanguageResolver.cleanExcelCell(supplier.mobile ?? "-")}');
    buffer.writeln('${resolver.tr('fax')},${ExportLanguageResolver.cleanExcelCell(supplier.fax ?? "-")}');
    buffer.writeln('${resolver.tr('email')},${ExportLanguageResolver.cleanExcelCell(supplier.email ?? "-")}');
    buffer.writeln('${resolver.tr('secondary_email')},${ExportLanguageResolver.cleanExcelCell(supplier.secondaryEmail ?? "-")}');
    buffer.writeln('${resolver.tr('website')},${ExportLanguageResolver.cleanExcelCell(supplier.website ?? "-")}');
    buffer.writeln('');

    buffer.writeln(ExportLanguageResolver.cleanExcelCell(resolver.tr('bank_excel_section_title')));
    buffer.writeln('${resolver.tr('bank_name')},${ExportLanguageResolver.cleanExcelCell(supplier.bankName ?? "-")}');
    buffer.writeln('${resolver.tr('swift_code')},${ExportLanguageResolver.cleanExcelCell(supplier.swiftCode ?? "-")}');
    buffer.writeln('${resolver.tr('account_number')},${ExportLanguageResolver.cleanExcelCell(supplier.accountNumber ?? "-")}');
    buffer.writeln('${resolver.tr('iban')},${ExportLanguageResolver.cleanExcelCell(supplier.iban ?? "-")}');
    buffer.writeln('');

    buffer.writeln(ExportLanguageResolver.cleanExcelCell(resolver.tr('compliance_and_trademarks_excel')));
    buffer.writeln('${resolver.tr('iso_status')},${supplier.hasIso ? resolver.tr('yes') : resolver.tr('no')}');
    buffer.writeln('${resolver.tr('decree_43')},${supplier.registeredDecree43 ? resolver.tr('yes') : resolver.tr('no')}');
    buffer.writeln('${resolver.tr('white_list')},${supplier.whiteListRegistered ? resolver.tr('yes') : resolver.tr('no')}');
    buffer.writeln('${resolver.tr('brands')},${ExportLanguageResolver.cleanExcelCell(supplier.brands ?? "-")}');
    buffer.writeln('${resolver.tr('cert_wipo')},${ExportTranslations.formatRegisteredStatus(hasRegistration: supplier.hasWipo, registrationNumber: supplier.wipoNumber, lang: lang)}');
    buffer.writeln('${resolver.tr('cert_euipo')},${ExportTranslations.formatRegisteredStatus(hasRegistration: supplier.hasEuipo, registrationNumber: supplier.euipoNumber, lang: lang)}');
    buffer.writeln('${resolver.tr('cert_global_brand')},${ExportTranslations.formatRegisteredStatus(hasRegistration: supplier.hasGlobalBrand, registrationNumber: supplier.globalBrandNumber, lang: lang)}');
    buffer.writeln('${resolver.tr('cert_iso9001')},${ExportTranslations.formatCertifiedStatus(hasCertificate: supplier.hasIso9001, certificateNumber: supplier.iso9001Number, lang: lang)}');

    if (supplier.notes != null && supplier.notes!.isNotEmpty) {
      buffer.writeln('');
      buffer.writeln('${resolver.tr('notes')},${ExportLanguageResolver.cleanExcelCell(supplier.notes)}');
    }

    return buffer.toString();
  }

  static Future<String?> exportSupplierToExcel(
    BuildContext context,
    SupplierModel supplier, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final resolver = ExportLanguageResolver(lang: lang);
    final text = _buildSupplierCsvContent(supplier, resolver, lang);
    final filename = resolver.buildDynamicFileName(
      companyOrEntityName: supplier.companyName.isNotEmpty ? supplier.companyName : supplier.supplierCode,
      docType: resolver.isArabic ? 'ملف_المورد' : 'Profile',
      extension: 'xlsx',
    );

    return FileSaveHelper.saveText(
      context: context,
      textContent: text,
      defaultFileName: filename,
      dialogTitle: resolver.tr('save_excel_file_dialog_title'),
      allowedExtensions: ['xlsx', 'csv'],
    );
  }

  static Future<String?> exportSupplierToCsv(
    BuildContext context,
    SupplierModel supplier, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final resolver = ExportLanguageResolver(lang: lang);
    final text = _buildSupplierCsvContent(supplier, resolver, lang);
    final filename = resolver.buildDynamicFileName(
      companyOrEntityName: supplier.companyName.isNotEmpty ? supplier.companyName : supplier.supplierCode,
      docType: resolver.isArabic ? 'ملف_المورد' : 'Profile',
      extension: 'csv',
    );

    return FileSaveHelper.saveText(
      context: context,
      textContent: text,
      defaultFileName: filename,
      dialogTitle: resolver.tr('save_csv_dialog_title'),
      allowedExtensions: ['csv'],
    );
  }

  static String generateSupplierWhatsAppText(SupplierModel sup, {bool isArabic = true}) {
    if (!isArabic) {
      return '''
*Sorour Logistics ERP — Foreign Supplier Profile*
🏢 *Supplier Code:* ${sup.supplierCode}
🌐 *Company Name:* ${sup.companyName}
🌍 *Country:* ${sup.foreignExporterCountry} (${sup.foreignExporterCountryCode.toUpperCase()})
🔖 *Type:* ${sup.supplierType} (${sup.registrationType})
🆔 *Foreign Exporter ID:* ${sup.foreignExporterId}
${sup.cargoxPlatformId != null && sup.cargoxPlatformId!.isNotEmpty ? "📦 *CargoX ID:* ${sup.cargoxPlatformId}\n" : ""}*🏦 Banking & Transfer Details:*
• *Bank:* ${sup.bankName ?? "-"}
• *SWIFT:* ${sup.swiftCode ?? "-"}
• *Account / IBAN:* ${sup.iban ?? sup.accountNumber ?? "-"}

*📞 Contact:*
• *Phone:* ${sup.phone ?? "-"} | *Mobile:* ${sup.mobile ?? "-"}
• *Email:* ${sup.email ?? "-"} | *Secondary:* ${sup.secondaryEmail ?? "-"}
${sup.website != null && sup.website!.isNotEmpty ? "🌐 *Website:* ${sup.website}\n" : ""}${sup.brands != null && sup.brands!.isNotEmpty ? "🏷️ *Brands:* ${sup.brands}\n" : ""}
*🎖️ Trademark & Quality Certificates:*
• *WIPO Madrid:* ${sup.hasWipo ? (sup.wipoNumber ?? "Yes") : "No"} | *EUIPO:* ${sup.hasEuipo ? (sup.euipoNumber ?? "Yes") : "No"}
• *Global Brand:* ${sup.hasGlobalBrand ? (sup.globalBrandNumber ?? "Yes") : "No"} | *ISO 9001:* ${sup.hasIso9001 ? (sup.iso9001Number ?? "Yes") : "No"}
_Generated via Sorour Logistics ERP_
'''.trim();
    }
    return '''
*Sorour Logistics ERP — بطاقة المورد الأجنبي*
🏢 *كود المورد:* ${sup.supplierCode}
🌐 *اسم الشركة:* ${sup.companyName}
🌍 *الدولة:* ${sup.foreignExporterCountry} (${sup.foreignExporterCountryCode.toUpperCase()})
🔖 *النوع:* ${sup.supplierType} (${sup.registrationType})
🆔 *معرف المصدر (نافذة):* ${sup.foreignExporterId}
${sup.cargoxPlatformId != null && sup.cargoxPlatformId!.isNotEmpty ? "📦 *CargoX ID:* ${sup.cargoxPlatformId}\n" : ""}*🏦 بيانات البنك والتحويل:*
• *البنك:* ${sup.bankName ?? "-"}
• *SWIFT:* ${sup.swiftCode ?? "-"}
• *Account / IBAN:* ${sup.iban ?? sup.accountNumber ?? "-"}

*📞 التواصل:*
• *الهاتف:* ${sup.phone ?? "-"} | *المحمول:* ${sup.mobile ?? "-"}
• *الإيميل:* ${sup.email ?? "-"} | *الإيميل الثانوي:* ${sup.secondaryEmail ?? "-"}
${sup.website != null && sup.website!.isNotEmpty ? "🌐 *الموقع:* ${sup.website}\n" : ""}${sup.brands != null && sup.brands!.isNotEmpty ? "🏷️ *البراندات:* ${sup.brands}\n" : ""}
*🎖️ شهادات العلامات التجارية والجودة:*
• *WIPO Madrid:* ${sup.hasWipo ? (sup.wipoNumber ?? "مسجل") : "غير مسجل"} | *EUIPO:* ${sup.hasEuipo ? (sup.euipoNumber ?? "مسجل") : "غير مسجل"}
• *Global Brand:* ${sup.hasGlobalBrand ? (sup.globalBrandNumber ?? "مسجل") : "غير مسجل"} | *ISO 9001:* ${sup.hasIso9001 ? (sup.iso9001Number ?? "معتمد") : "غير معتمد"}
_تم الإنشاء عبر Sorour Logistics ERP_
'''.trim();
  }

  static String generateSupplierEmailSubject(SupplierModel sup, {bool isArabic = true}) {
    return isArabic
        ? 'بيانات المورد الأجنبي [${sup.supplierCode}] - ${sup.companyName}'
        : 'Foreign Supplier Profile [${sup.supplierCode}] - ${sup.companyName}';
  }

  static String generateSupplierEmailBody(SupplierModel sup, {bool isArabic = true}) {
    if (!isArabic) {
      return '''
Dear Partner,

Please find below the foreign exporter profile and banking details registered in our system:

- Supplier Code: ${sup.supplierCode}
- Company Name: ${sup.companyName}
- Country: ${sup.foreignExporterCountry} (${sup.foreignExporterCountryCode.toUpperCase()})
- Supplier Type: ${sup.supplierType} (${sup.registrationType})
- Address: ${sup.address}

Nafeza & CargoX Registration:
- Foreign Exporter ID: ${sup.foreignExporterId}
- CargoX ID: ${sup.cargoxPlatformId ?? "Not Registered"}
- Decree 43: ${sup.registeredDecree43 ? "Yes" : "No"} | White List: ${sup.whiteListRegistered ? "Yes" : "No"} | ISO: ${sup.hasIso ? "Yes" : "No"}

Banking & Remittance Details:
- Bank Name: ${sup.bankName ?? "-"}
- SWIFT Code: ${sup.swiftCode ?? "-"}
- Account Number: ${sup.accountNumber ?? "-"}
- IBAN: ${sup.iban ?? "-"}

Contact Information:
- Phone: ${sup.phone ?? sup.mobile ?? "-"}
- Email: ${sup.email ?? "-"}
- Website: ${sup.website ?? "-"}

${sup.notes != null && sup.notes!.isNotEmpty ? "Notes: ${sup.notes}\n" : ""}
Best regards,
Import Operations & Procurement Team
Sorour Logistics ERP
'''.trim();
    }
    return '''
تحية طيبة وبعد،،،

مرفق لسيادتكم بطاقة تعريف وبيانات المورد الأجنبي المسجلة على النظام:

- كود المورد: ${sup.supplierCode}
- اسم الشركة: ${sup.companyName}
- الدولة: ${sup.foreignExporterCountry} (${sup.foreignExporterCountryCode})
- نوع المورد: ${sup.supplierType} (${sup.registrationType})
- العنوان: ${sup.address}

بيانات نافذة وكارجو إكس:
- Foreign Exporter ID: ${sup.foreignExporterId}
- CargoX ID: ${sup.cargoxPlatformId ?? "غير مسجل"}

بيانات البنك والتحويلات المالية:
- اسم البنك: ${sup.bankName ?? "-"}
- كود السويفت (SWIFT): ${sup.swiftCode ?? "-"}
- رقم الحساب / IBAN: ${sup.iban ?? sup.accountNumber ?? "-"}

بيانات الاتصال:
- الهاتف: ${sup.phone ?? sup.mobile ?? "-"}
- البريد الإلكتروني: ${sup.email ?? "-"}
- الموقع الإلكتروني: ${sup.website ?? "-"}

${sup.notes != null && sup.notes!.isNotEmpty ? "ملاحظات: ${sup.notes}\n" : ""}
شاكرين حسن تعاونكم،،،
فريق العمليات وإدارة الاستيراد
Sorour Logistics ERP
'''.trim();
  }

}

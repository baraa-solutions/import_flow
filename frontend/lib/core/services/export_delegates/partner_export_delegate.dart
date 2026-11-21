import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import 'package:frontend/core/services/file_save_helper.dart';

import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/export/export_translations.dart';

import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/external_service_providers/models/partner_model.dart';

class PartnerExportDelegate {
  static String formatDateSafe(dynamic dt) => MasterDataExportService.formatDateSafe(dt);
  static String _formatDate(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  // ═══════════════════════════════════════════════════════════════════════════
  // 3. PARTNERS & SERVICE PROVIDERS & BANKS (الشركاء والبنوك ومقدمو الخدمات)
  // ═══════════════════════════════════════════════════════════════════════════

  static String _buildPartnerCsvContent(
    PartnerModel partner,
    ExportLanguageResolver resolver,
    ExportLanguage lang,
  ) {
    final buffer = StringBuffer();
    buffer.write('\uFEFF');

    buffer.writeln(ExportLanguageResolver.cleanExcelCell(resolver.tr('partner_card_title')));
    buffer.writeln('${resolver.tr('partner_code')},${ExportLanguageResolver.cleanExcelCell(partner.partnerCode)}');
    buffer.writeln('${resolver.tr('partner_name')},${ExportLanguageResolver.cleanExcelCell(partner.partnerName)}');
    buffer.writeln('${resolver.tr('partner_type')},${ExportLanguageResolver.cleanExcelCell(partner.partnerType)}');
    buffer.writeln('${resolver.tr('country')},${ExportLanguageResolver.cleanExcelCell(partner.country)}');
    buffer.writeln('${resolver.tr('active_status_label')},${partner.isActive ? resolver.tr('active_short') : resolver.tr('inactive_short')}');
    buffer.writeln('${resolver.tr('rating')},${partner.rating} / 5.0');
    buffer.writeln('');

    buffer.writeln(ExportLanguageResolver.cleanExcelCell(resolver.tr('licenses_excel_section_title')));
    buffer.writeln('${resolver.tr('swift_code')},${ExportLanguageResolver.cleanExcelCell(partner.swiftCode ?? "-")}');
    buffer.writeln('${resolver.tr('scac_code')},${ExportLanguageResolver.cleanExcelCell(partner.scacCode ?? "-")}');
    buffer.writeln('${resolver.tr('clearance_license')},${ExportLanguageResolver.cleanExcelCell(partner.clearanceLicenseNumber ?? "-")}');
    buffer.writeln('${resolver.tr('authorized_ports')},${ExportLanguageResolver.cleanExcelCell(partner.authorizedPorts ?? "-")}');
    buffer.writeln('${resolver.tr('default_free_days')},${partner.defaultFreeDays ?? "-"}');
    buffer.writeln('${resolver.tr('fiata_id')},${ExportLanguageResolver.cleanExcelCell(partner.fiataId ?? "-")}');
    buffer.writeln('${resolver.tr('shipping_modes')},${ExportLanguageResolver.cleanExcelCell(partner.shippingModes ?? "-")}');
    buffer.writeln('${resolver.tr('supported_currencies')},${ExportLanguageResolver.cleanExcelCell(partner.supportedCurrencies ?? "-")}');
    buffer.writeln('${resolver.tr('transport_license')},${ExportLanguageResolver.cleanExcelCell(partner.transportLicenseNumber ?? "-")}');
    buffer.writeln('${resolver.tr('fleet_types')},${ExportLanguageResolver.cleanExcelCell(partner.fleetTypes ?? "-")}');
    buffer.writeln('${resolver.tr('coverage_areas')},${ExportLanguageResolver.cleanExcelCell(partner.coverageAreas ?? "-")}');
    buffer.writeln('${resolver.tr('insurance_license')},${ExportLanguageResolver.cleanExcelCell(partner.insuranceLicenseNumber ?? "-")}');
    buffer.writeln('${resolver.tr('insurance_coverages')},${ExportLanguageResolver.cleanExcelCell(partner.insuranceCoverageTypes ?? "-")}');
    buffer.writeln('${resolver.tr('inspection_accreditation')},${ExportLanguageResolver.cleanExcelCell(partner.inspectionAccreditationNumber ?? "-")}');
    buffer.writeln('${resolver.tr('inspection_scope')},${ExportLanguageResolver.cleanExcelCell(partner.inspectionScope ?? "-")}');
    buffer.writeln('${resolver.tr('commercial_register_num')},${ExportLanguageResolver.cleanExcelCell(partner.commercialRegister ?? "-")}');
    buffer.writeln('${resolver.tr('tax_id_num')},${ExportLanguageResolver.cleanExcelCell(partner.taxId ?? "-")}');
    buffer.writeln('');

    buffer.writeln(ExportLanguageResolver.cleanExcelCell(resolver.tr('payment_terms_section')));
    buffer.writeln('${resolver.tr('payment_type')},${ExportLanguageResolver.cleanExcelCell(partner.paymentType)}');
    buffer.writeln('${resolver.tr('credit_limit')},${partner.creditLimit} ${resolver.tr('currency_egp')}');
    buffer.writeln('${resolver.tr('bank_code')},${ExportLanguageResolver.cleanExcelCell(partner.bankCode ?? "-")}');
    buffer.writeln('${resolver.tr('branch_name')},${ExportLanguageResolver.cleanExcelCell(partner.branchName ?? "-")}');
    buffer.writeln('');

    buffer.writeln(ExportLanguageResolver.cleanExcelCell(resolver.tr('contact_excel_section')));
    buffer.writeln('${resolver.tr('contact_person')},${ExportLanguageResolver.cleanExcelCell(partner.contactPerson ?? "-")}');
    buffer.writeln('${resolver.tr('phone')},${ExportLanguageResolver.cleanExcelCell(partner.phone ?? partner.mobile ?? "-")}');
    buffer.writeln('${resolver.tr('email')},${ExportLanguageResolver.cleanExcelCell(partner.email ?? "-")}');
    buffer.writeln('${resolver.tr('website')},${ExportLanguageResolver.cleanExcelCell(partner.website ?? "-")}');
    buffer.writeln('${resolver.tr('address')},${ExportLanguageResolver.cleanExcelCell(partner.address ?? "-")}');

    if (partner.notes != null && partner.notes!.isNotEmpty) {
      buffer.writeln('');
      buffer.writeln('${resolver.tr('notes')},${ExportLanguageResolver.cleanExcelCell(partner.notes)}');
    }

    return buffer.toString();
  }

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
                            resolver.tr('partner_card_title'),
                            style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold),
                          ),
                          pw.SizedBox(height: 2),
                          pw.Text(
                            resolver.tr('partner_card_subtitle'),
                            style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 9),
                          ),
                        ],
                      ),
                      pw.Container(
                        padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                        decoration: pw.BoxDecoration(
                          color: partner.isActive ? PdfColor.fromHex('#27AE60') : PdfColor.fromHex('#C0392B'),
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

                // Main Info
                pw.Container(
                  padding: const pw.EdgeInsets.all(10),
                  decoration: pw.BoxDecoration(
                    border: pw.Border.all(color: PdfColors.grey300),
                    borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                  ),
                  child: pw.Column(
                    crossAxisAlignment: resolver.pdfCrossAlignStart,
                    children: [
                      pw.Row(
                        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                        children: [
                          pw.Text(
                            resolver.bidiIsolate(partner.partnerName),
                            style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 13, color: PdfColor.fromHex('#0F386A')),
                          ),
                          pw.Text(
                            '${resolver.tr('partner_code')}: ${resolver.bidiIsolate(partner.partnerCode)}',
                            style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 10, color: PdfColor.fromHex('#7F8C8D')),
                          ),
                        ],
                      ),
                      pw.SizedBox(height: 6),
                      pw.Row(
                        children: [
                          pw.Expanded(
                            child: pw.Text('${resolver.tr('partner_type')}: ${resolver.bidiIsolate(partner.partnerType)}', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#2980B9'), fontSize: 9)),
                          ),
                          pw.Expanded(
                            child: pw.Text('${resolver.tr('country')}: ${resolver.bidiIsolate(partner.country)}', style: const pw.TextStyle(fontSize: 9)),
                          ),
                        ],
                      ),
                      pw.SizedBox(height: 4),
                      pw.Text('${resolver.tr('address')}: ${resolver.bidiIsolate(partner.address ?? "-")}', style: const pw.TextStyle(fontSize: 9)),
                    ],
                  ),
                ),
                pw.SizedBox(height: 12),

                // Professional Identifiers
                pw.Text(
                  resolver.tr('licenses_section_title'),
                  style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 10, color: PdfColor.fromHex('#0F386A')),
                ),
                pw.SizedBox(height: 6),
                pw.Table(
                  border: pw.TableBorder.all(color: PdfColors.grey300),
                  children: [
                    pw.TableRow(
                      decoration: pw.BoxDecoration(color: PdfColor.fromHex('#3498DB')),
                      children: [
                        pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text(resolver.tr('col_platform'), style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9))),
                        pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text(resolver.tr('col_value'), style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9))),
                      ],
                    ),
                    if (partner.swiftCode != null && partner.swiftCode!.isNotEmpty)
                      pw.TableRow(
                        children: [
                          pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text(resolver.tr('swift_code'), style: const pw.TextStyle(fontSize: 9))),
                          pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text(resolver.bidiIsolate(partner.swiftCode!), style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 9))),
                        ],
                      ),
                    if (partner.scacCode != null && partner.scacCode!.isNotEmpty)
                      pw.TableRow(
                        children: [
                          pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text(resolver.tr('scac_code'), style: const pw.TextStyle(fontSize: 9))),
                          pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text(resolver.bidiIsolate(partner.scacCode!), style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 9))),
                        ],
                      ),
                    if (partner.clearanceLicenseNumber != null && partner.clearanceLicenseNumber!.isNotEmpty)
                      pw.TableRow(
                        children: [
                          pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text(resolver.tr('clearance_license'), style: const pw.TextStyle(fontSize: 9))),
                          pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text(resolver.bidiIsolate(partner.clearanceLicenseNumber!), style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 9))),
                        ],
                      ),
                    pw.TableRow(
                      children: [
                        pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text('${resolver.tr('commercial_register_num')} / ${resolver.tr('tax_id_num')}', style: const pw.TextStyle(fontSize: 9))),
                        pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text('${resolver.bidiIsolate(partner.commercialRegister ?? "-")} | ${resolver.bidiIsolate(partner.taxId ?? "-")}', style: const pw.TextStyle(fontSize: 9))),
                      ],
                    ),
                    pw.TableRow(
                      children: [
                        pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text(resolver.tr('payment_terms_title'), style: const pw.TextStyle(fontSize: 9))),
                        pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text('${resolver.bidiIsolate(partner.paymentType)} | ${partner.creditLimit} ${resolver.tr('currency_egp')}', style: const pw.TextStyle(fontSize: 9))),
                      ],
                    ),
                  ],
                ),
                pw.SizedBox(height: 12),

                // Contact Details
                pw.Container(
                  padding: const pw.EdgeInsets.all(10),
                  decoration: const pw.BoxDecoration(
                    color: PdfColors.grey100,
                    borderRadius: pw.BorderRadius.all(pw.Radius.circular(4)),
                  ),
                  child: pw.Column(
                    crossAxisAlignment: resolver.pdfCrossAlignStart,
                    children: [
                      pw.Text(resolver.tr('contact_section_title'), style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 9)),
                      pw.SizedBox(height: 4),
                      pw.Row(
                        children: [
                          pw.Expanded(child: pw.Text('${resolver.tr('contact_person')}: ${resolver.bidiIsolate(partner.contactPerson ?? "-")}', style: const pw.TextStyle(fontSize: 9))),
                          pw.Expanded(child: pw.Text('${resolver.tr('phone')}: ${resolver.bidiIsolate(partner.phone ?? partner.mobile ?? "-")}', style: const pw.TextStyle(fontSize: 9))),
                        ],
                      ),
                      pw.SizedBox(height: 2),
                      pw.Row(
                        children: [
                          pw.Expanded(child: pw.Text('${resolver.tr('email')}: ${resolver.bidiIsolate(partner.email ?? "-")}', style: const pw.TextStyle(fontSize: 9))),
                          pw.Expanded(child: pw.Text('${resolver.tr('website')}: ${resolver.bidiIsolate(partner.website ?? "-")}', style: const pw.TextStyle(fontSize: 9))),
                        ],
                      ),
                    ],
                  ),
                ),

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
      prefixKey: 'partner_file_name_prefix',
      identifier: partner.partnerCode,
      extension: 'pdf',
    );

    await Printing.layoutPdf(
      onLayout: (format) async => pdf.save(),
      name: printDocName,
    );
  }

  static Future<String?> exportPartnerToExcel(
    BuildContext context,
    PartnerModel partner, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final resolver = ExportLanguageResolver(lang: lang);
    final text = _buildPartnerCsvContent(partner, resolver, lang);
    final filename = resolver.buildDynamicFileName(
      companyOrEntityName: partner.partnerName.isNotEmpty ? partner.partnerName : partner.partnerCode,
      docType: resolver.isArabic ? 'ملف_الشريك' : 'Profile',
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

  static Future<String?> exportPartnerToCsv(
    BuildContext context,
    PartnerModel partner, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final resolver = ExportLanguageResolver(lang: lang);
    final text = _buildPartnerCsvContent(partner, resolver, lang);
    final filename = resolver.buildDynamicFileName(
      companyOrEntityName: partner.partnerName.isNotEmpty ? partner.partnerName : partner.partnerCode,
      docType: resolver.isArabic ? 'ملف_الشريك' : 'Profile',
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

  static String generatePartnerWhatsAppText(PartnerModel p, {bool isArabic = true}) {
    if (!isArabic) {
      return '''
*Sorour Logistics ERP — Partner & Service Provider Profile*
🤝 *Partner Code:* ${p.partnerCode}
🏢 *Partner Name:* ${p.partnerName}
📋 *Classification:* ${p.partnerType}
🌍 *Country:* ${p.country}
${p.swiftCode != null && p.swiftCode!.isNotEmpty ? "🏦 *SWIFT:* ${p.swiftCode}\n" : ""}${p.scacCode != null && p.scacCode!.isNotEmpty ? "🚢 *SCAC Code:* ${p.scacCode}\n" : ""}${p.clearanceLicenseNumber != null && p.clearanceLicenseNumber!.isNotEmpty ? "📜 *Clearance License:* ${p.clearanceLicenseNumber}\n" : ""}${p.defaultFreeDays != null ? "⏳ *Default Free Days:* ${p.defaultFreeDays} days\n" : ""}*📞 Contact Details:*
• *Contact Person:* ${p.contactPerson ?? "-"}
• *Phone:* ${p.phone ?? p.mobile ?? "-"}
• *Email:* ${p.email ?? "-"}
• *Payment Terms:* ${p.paymentType} (Limit: ${p.creditLimit} EGP)
• *Status:* ${p.isActive ? "✅ Active" : "❌ Inactive"}
_Generated via Sorour Logistics ERP_
'''.trim();
    }
    return '''
*Sorour Logistics ERP — بطاقة الشريك ومقدم الخدمات*
🤝 *كود الشريك:* ${p.partnerCode}
🏢 *اسم الشريك:* ${p.partnerName}
📋 *التصنيف:* ${p.partnerType}
🌍 *الدولة:* ${p.country}
${p.swiftCode != null && p.swiftCode!.isNotEmpty ? "🏦 *السويفت:* ${p.swiftCode}\n" : ""}${p.scacCode != null && p.scacCode!.isNotEmpty ? "🚢 *كود الناقل:* ${p.scacCode}\n" : ""}${p.clearanceLicenseNumber != null && p.clearanceLicenseNumber!.isNotEmpty ? "📜 *رخصة التخليص:* ${p.clearanceLicenseNumber}\n" : ""}${p.defaultFreeDays != null ? "⏳ *أيام السماح الافتراضية:* ${p.defaultFreeDays} يوم\n" : ""}*📞 بيانات التواصل:*
• *المسؤول:* ${p.contactPerson ?? "-"}
• *الهاتف:* ${p.phone ?? p.mobile ?? "-"}
• *الإيميل:* ${p.email ?? "-"}
• *نوع السداد:* ${p.paymentType} (الحد: ${p.creditLimit} ج.م)
• *الحالة:* ${p.isActive ? "✅ نشط" : "❌ غير نشط"}
_تم الإنشاء عبر Sorour Logistics ERP_
'''.trim();
  }

  static String generatePartnerEmailSubject(PartnerModel p, {bool isArabic = true}) {
    return isArabic
        ? 'بيانات الشريك أو البنك [${p.partnerCode}] - ${p.partnerName}'
        : 'Partner & Service Provider Profile [${p.partnerCode}] - ${p.partnerName}';
  }

  static String generatePartnerEmailBody(PartnerModel p, {bool isArabic = true}) {
    if (!isArabic) {
      return '''
Dear Partner,

Please find below the official service provider profile registered in our system:

- Partner Code: ${p.partnerCode}
- Partner Name: ${p.partnerName}
- Category / Type: ${p.partnerType}
- Country: ${p.country}
- Address: ${p.address ?? "-"}

Codes & Regulatory Licenses:
- SWIFT Code: ${p.swiftCode ?? "-"}
- SCAC Carrier Code: ${p.scacCode ?? "-"}
- Clearance License: ${p.clearanceLicenseNumber ?? "-"}
- Default Free Days: ${p.defaultFreeDays ?? "-"}
- Commercial Register: ${p.commercialRegister ?? "-"}
- Tax ID: ${p.taxId ?? "-"}

Contact & Financial Terms:
- Contact Person: ${p.contactPerson ?? "-"}
- Phone: ${p.phone ?? p.mobile ?? "-"}
- Email: ${p.email ?? "-"}
- Payment Type: ${p.paymentType} (Credit Limit: ${p.creditLimit} EGP)

${p.notes != null && p.notes!.isNotEmpty ? "Notes: ${p.notes}\n" : ""}
Best regards,
Import Operations & Procurement Team
Sorour Logistics ERP
'''.trim();
    }
    return '''
تحية طيبة وبعد،،،

مرفق لسيادتكم بطاقة تعريف وبيانات الشريك ومقدم الخدمة المسجل على النظام:

- كود الشريك: ${p.partnerCode}
- اسم الشريك: ${p.partnerName}
- التصنيف: ${p.partnerType}
- الدولة: ${p.country}
- العنوان: ${p.address ?? "-"}

الأكواد والتراخيص:
- كود السويفت: ${p.swiftCode ?? "-"}
- كود الخط الملاحي: ${p.scacCode ?? "-"}
- ترخيص التخليص: ${p.clearanceLicenseNumber ?? "-"}
- أيام السماح الافتراضية: ${p.defaultFreeDays ?? "-"}
- السجل التجاري: ${p.commercialRegister ?? "-"}
- البطاقة الضريبية: ${p.taxId ?? "-"}

بيانات التواصل والائتمان:
- مسؤول الحساب: ${p.contactPerson ?? "-"}
- الهاتف: ${p.phone ?? p.mobile ?? "-"}
- البريد الإلكتروني: ${p.email ?? "-"}
- نوع السداد: ${p.paymentType} (الحد الائتماني: ${p.creditLimit} ج.م)

${p.notes != null && p.notes!.isNotEmpty ? "ملاحظات: ${p.notes}\n" : ""}
شاكرين حسن تعاونكم،،،
فريق العمليات وإدارة الاستيراد
Sorour Logistics ERP
'''.trim();
  }

}

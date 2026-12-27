import 'package:flutter/material.dart';

import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/export/export_translations.dart';
import 'package:frontend/core/services/file_save_helper.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/core/services/xlsx_workbook_builder.dart';
import 'package:frontend/features/import_companies/models/import_company_model.dart';

import 'helpers/company_message_helper.dart';
import 'helpers/company_pdf_helper.dart';

class CompanyExportDelegate {
  static String formatDateSafe(dynamic dt) =>
      MasterDataExportService.formatDateSafe(dt);

  static Future<void> printOrSaveImporterPdf(
    ImportCompanyModel company, {
    ExportLanguage lang = ExportLanguage.ar,
  }) =>
      CompanyPdfHelper.printOrSaveImporterPdf(company, lang: lang);

  /// Builds real OOXML `.xlsx` bytes for an importer company profile.
  static List<int> buildImporterXlsxBytes(
    ImportCompanyModel company, {
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    final isAr = resolver.isArabic;

    final rows = <List<dynamic>>[
      [resolver.tr('importer_name'), company.importerName],
      [
        resolver.tr('active_status_label'),
        company.isActive
            ? resolver.tr('active_short')
            : resolver.tr('inactive_short'),
      ],
      [
        resolver.tr('country'),
        company.country.isNotEmpty
            ? company.country
            : resolver.tr('default_egypt'),
      ],
      [resolver.tr('address'), company.address],
      [resolver.tr('phone'), company.phone ?? '-'],
      [resolver.tr('mobile'), company.mobileNumber ?? '-'],
      [resolver.tr('fax'), company.faxNumber ?? '-'],
      [resolver.tr('email'), company.primaryEmail ?? company.email ?? '-'],
      [resolver.tr('secondary_email'), company.secondaryEmail ?? '-'],
      [resolver.tr('website'), company.website ?? '-'],
      [
        resolver.tr('nafeza_token'),
        (company.nafezaToken != null && company.nafezaToken!.isNotEmpty)
            ? resolver.tr('token_configured')
            : resolver.tr('token_not_configured'),
      ],
      if (company.notes != null && company.notes!.isNotEmpty)
        [resolver.tr('notes'), company.notes],
    ];

    final registrationsSection = XlsxWorkbookSection(
      title: resolver.tr('reg_excel_section_title'),
      headers: [
        resolver.tr('col_document_short'),
        resolver.tr('col_reg_number'),
        resolver.tr('col_expiry_date'),
        resolver.tr('col_days_remaining'),
        resolver.tr('col_status_short'),
      ],
      rows: [
        [
          resolver.tr('doc_importer_card'),
          company.importerId ?? '-',
          resolver.formatDate(company.importerIdExpiry),
          company.daysUntilImporterIdExpiry,
          ExportTranslations.shortValidity(
            company.daysUntilImporterIdExpiry > 0,
            lang: lang,
            feminine: true,
          ),
        ],
        [
          resolver.tr('doc_vat_card'),
          company.vatId ?? '-',
          resolver.formatDate(company.vatIdExpiry),
          company.daysUntilVatExpiry,
          ExportTranslations.shortValidity(
            company.daysUntilVatExpiry > 0,
            lang: lang,
            feminine: true,
          ),
        ],
        [
          resolver.tr('doc_commercial_register'),
          company.registrationNumber ?? '-',
          resolver.formatDate(company.registrationExpiry),
          company.daysUntilRegExpiry,
          ExportTranslations.shortValidity(
            company.daysUntilRegExpiry > 0,
            lang: lang,
            feminine: false,
          ),
        ],
      ],
    );

    final certsSection = XlsxWorkbookSection(
      title: resolver.tr('cert_excel_section_title'),
      headers: isAr ? const ['الشهادة', 'الحالة'] : const ['Certificate', 'Status'],
      rows: [
        [
          resolver.tr('cert_wipo'),
          ExportTranslations.formatRegisteredStatus(
            hasRegistration: company.hasWipo,
            registrationNumber: company.wipoNumber,
            lang: lang,
          ),
        ],
        [
          resolver.tr('cert_euipo'),
          ExportTranslations.formatRegisteredStatus(
            hasRegistration: company.hasEuipo,
            registrationNumber: company.euipoNumber,
            lang: lang,
          ),
        ],
        [
          resolver.tr('cert_global_brand'),
          ExportTranslations.formatRegisteredStatus(
            hasRegistration: company.hasGlobalBrand,
            registrationNumber: company.globalBrandNumber,
            lang: lang,
          ),
        ],
        [
          resolver.tr('cert_iso9001'),
          ExportTranslations.formatCertifiedStatus(
            hasCertificate: company.hasIso9001,
            certificateNumber: company.iso9001Number,
            lang: lang,
          ),
        ],
      ],
    );

    return XlsxWorkbookBuilder.build(
      headers: isAr ? const ['البيان', 'القيمة'] : const ['Field', 'Value'],
      rows: rows,
      additionalSections: [registrationsSection, certsSection],
      sheetName: isAr ? 'بيانات الشركة' : 'Company Profile',
      rightToLeft: isAr,
    );
  }

  /// Builds CSV text without any leading BOM (`FileSaveHelper` adds single BOM).
  static String buildImporterCsv(
    ImportCompanyModel company, {
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    final buffer = StringBuffer();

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

    return buffer.toString();
  }

  static Future<String?> exportImporterToExcel(
    BuildContext context,
    ImportCompanyModel company, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final resolver = ExportLanguageResolver(lang: lang);
    final xlsxBytes = buildImporterXlsxBytes(company, lang: lang);
    final filename = resolver.buildDynamicFileName(
      companyOrEntityName: company.importerName.isNotEmpty
          ? company.importerName
          : (company.importerId ?? 'Company_${company.companyId}'),
      docType: resolver.isArabic ? 'ملف_الشركة' : 'Profile',
      extension: 'xlsx',
    );

    return FileSaveHelper.exportAndSaveFile(
      context: context,
      bytes: xlsxBytes,
      defaultFileName: filename,
      extension: 'xlsx',
      allowedExtensions: const ['xlsx'],
      customDialogTitle: resolver.tr('save_excel_file_dialog_title'),
    );
  }

  static Future<String?> exportImporterToCsv(
    BuildContext context,
    ImportCompanyModel company, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final resolver = ExportLanguageResolver(lang: lang);
    final csvText = buildImporterCsv(company, lang: lang);
    final filename = resolver.buildDynamicFileName(
      companyOrEntityName: company.importerName.isNotEmpty
          ? company.importerName
          : (company.importerId ?? 'Company_${company.companyId}'),
      docType: resolver.isArabic ? 'ملف_الشركة' : 'Profile',
      extension: 'csv',
    );

    return FileSaveHelper.exportAndSaveFile(
      context: context,
      textContent: csvText,
      defaultFileName: filename,
      extension: 'csv',
      allowedExtensions: const ['csv'],
      addUtf8Bom: true,
      customDialogTitle: resolver.tr('save_csv_dialog_title'),
    );
  }

  static String generateImporterWhatsAppText(
    ImportCompanyModel comp, {
    bool isArabic = true,
  }) =>
      CompanyMessageHelper.generateImporterWhatsAppText(comp, isArabic: isArabic);

  static String generateImporterEmailSubject(
    ImportCompanyModel comp, {
    bool isArabic = true,
  }) =>
      CompanyMessageHelper.generateImporterEmailSubject(comp, isArabic: isArabic);

  static String generateImporterEmailBody(
    ImportCompanyModel comp, {
    bool isArabic = true,
  }) =>
      CompanyMessageHelper.generateImporterEmailBody(comp, isArabic: isArabic);
}

import 'package:flutter/material.dart';

import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/export/export_translations.dart';
import 'package:frontend/core/services/file_save_helper.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/core/services/xlsx_workbook_builder.dart';
import 'package:frontend/features/suppliers/models/supplier_model.dart';

import 'helpers/supplier_message_helper.dart';
import 'helpers/supplier_pdf_helper.dart';

class SupplierExportDelegate {
  static String formatDateSafe(dynamic dt) =>
      MasterDataExportService.formatDateSafe(dt);

  static Future<void> printOrSaveSupplierPdf(
    SupplierModel supplier, {
    ExportLanguage lang = ExportLanguage.ar,
  }) =>
      SupplierPdfHelper.printOrSaveSupplierPdf(supplier, lang: lang);

  /// Builds real OOXML `.xlsx` bytes for a foreign supplier profile.
  static List<int> buildSupplierXlsxBytes(
    SupplierModel supplier, {
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    final isAr = resolver.isArabic;
    final fieldHeaders =
        isAr ? const ['البيان', 'القيمة'] : const ['Field', 'Value'];

    final mainRows = <List<dynamic>>[
      [resolver.tr('supplier_code'), supplier.supplierCode],
      [resolver.tr('supplier_company_name'), supplier.companyName],
      [resolver.tr('supplier_country'), supplier.foreignExporterCountry],
      [resolver.tr('country_code'), supplier.foreignExporterCountryCode],
      [resolver.tr('supplier_type'), supplier.supplierType],
      [resolver.tr('registration_type'), supplier.registrationType],
      [resolver.tr('foreign_exporter_id'), supplier.foreignExporterId],
      [resolver.tr('cargox_id'), supplier.cargoxPlatformId ?? '-'],
      [
        resolver.tr('active_status_label'),
        supplier.isActive
            ? resolver.tr('active_short')
            : resolver.tr('inactive_short'),
      ],
      [resolver.tr('address'), supplier.address],
      [resolver.tr('phone'), supplier.phone ?? '-'],
      [resolver.tr('mobile'), supplier.mobile ?? '-'],
      [resolver.tr('fax'), supplier.fax ?? '-'],
      [resolver.tr('email'), supplier.email ?? '-'],
      [resolver.tr('secondary_email'), supplier.secondaryEmail ?? '-'],
      [resolver.tr('website'), supplier.website ?? '-'],
      if (supplier.notes != null && supplier.notes!.isNotEmpty)
        [resolver.tr('notes'), supplier.notes],
    ];

    final bankSection = XlsxWorkbookSection(
      title: resolver.tr('bank_excel_section_title'),
      headers: fieldHeaders,
      rows: [
        [resolver.tr('bank_name'), supplier.bankName ?? '-'],
        [resolver.tr('swift_code'), supplier.swiftCode ?? '-'],
        [resolver.tr('account_number'), supplier.accountNumber ?? '-'],
        [resolver.tr('iban'), supplier.iban ?? '-'],
      ],
    );

    final complianceSection = XlsxWorkbookSection(
      title: resolver.tr('compliance_and_trademarks_excel'),
      headers: fieldHeaders,
      rows: [
        [
          resolver.tr('iso_status'),
          supplier.hasIso ? resolver.tr('yes') : resolver.tr('no'),
        ],
        [
          resolver.tr('decree_43'),
          supplier.registeredDecree43 ? resolver.tr('yes') : resolver.tr('no'),
        ],
        [
          resolver.tr('white_list'),
          supplier.whiteListRegistered ? resolver.tr('yes') : resolver.tr('no'),
        ],
        [resolver.tr('brands'), supplier.brands ?? '-'],
        [
          resolver.tr('cert_wipo'),
          ExportTranslations.formatRegisteredStatus(
            hasRegistration: supplier.hasWipo,
            registrationNumber: supplier.wipoNumber,
            lang: lang,
          ),
        ],
        [
          resolver.tr('cert_euipo'),
          ExportTranslations.formatRegisteredStatus(
            hasRegistration: supplier.hasEuipo,
            registrationNumber: supplier.euipoNumber,
            lang: lang,
          ),
        ],
        [
          resolver.tr('cert_global_brand'),
          ExportTranslations.formatRegisteredStatus(
            hasRegistration: supplier.hasGlobalBrand,
            registrationNumber: supplier.globalBrandNumber,
            lang: lang,
          ),
        ],
        [
          resolver.tr('cert_iso9001'),
          ExportTranslations.formatCertifiedStatus(
            hasCertificate: supplier.hasIso9001,
            certificateNumber: supplier.iso9001Number,
            lang: lang,
          ),
        ],
      ],
    );

    return XlsxWorkbookBuilder.build(
      headers: fieldHeaders,
      rows: mainRows,
      additionalSections: [bankSection, complianceSection],
      sheetName: isAr ? 'بيانات المورد' : 'Supplier Profile',
      rightToLeft: isAr,
    );
  }

  /// Builds CSV text without any leading BOM (`FileSaveHelper` adds single BOM).
  static String buildSupplierCsv(
    SupplierModel supplier, {
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    final buffer = StringBuffer();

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
    final xlsxBytes = buildSupplierXlsxBytes(supplier, lang: lang);
    final filename = resolver.buildDynamicFileName(
      companyOrEntityName: supplier.companyName.isNotEmpty
          ? supplier.companyName
          : supplier.supplierCode,
      docType: resolver.isArabic ? 'ملف_المورد' : 'Profile',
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

  static Future<String?> exportSupplierToCsv(
    BuildContext context,
    SupplierModel supplier, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final resolver = ExportLanguageResolver(lang: lang);
    final text = buildSupplierCsv(supplier, lang: lang);
    final filename = resolver.buildDynamicFileName(
      companyOrEntityName: supplier.companyName.isNotEmpty
          ? supplier.companyName
          : supplier.supplierCode,
      docType: resolver.isArabic ? 'ملف_المورد' : 'Profile',
      extension: 'csv',
    );

    return FileSaveHelper.exportAndSaveFile(
      context: context,
      textContent: text,
      defaultFileName: filename,
      extension: 'csv',
      allowedExtensions: const ['csv'],
      addUtf8Bom: true,
      customDialogTitle: resolver.tr('save_csv_dialog_title'),
    );
  }

  static String generateSupplierWhatsAppText(
    SupplierModel sup, {
    bool isArabic = true,
  }) =>
      SupplierMessageHelper.generateSupplierWhatsAppText(sup, isArabic: isArabic);

  static String generateSupplierEmailSubject(
    SupplierModel sup, {
    bool isArabic = true,
  }) =>
      SupplierMessageHelper.generateSupplierEmailSubject(sup, isArabic: isArabic);

  static String generateSupplierEmailBody(
    SupplierModel sup, {
    bool isArabic = true,
  }) =>
      SupplierMessageHelper.generateSupplierEmailBody(sup, isArabic: isArabic);
}

import 'package:flutter/material.dart';

import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/file_save_helper.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/core/services/xlsx_workbook_builder.dart';
import 'package:frontend/features/external_service_providers/models/partner_model.dart';

import 'helpers/partner_message_helper.dart';
import 'helpers/partner_pdf_helper.dart';

class PartnerExportDelegate {
  static String formatDateSafe(dynamic dt) =>
      MasterDataExportService.formatDateSafe(dt);

  static Future<void> printOrSavePartnerPdf(
    PartnerModel partner, {
    ExportLanguage lang = ExportLanguage.ar,
  }) =>
      PartnerPdfHelper.printOrSavePartnerPdf(partner, lang: lang);

  /// Builds real OOXML `.xlsx` bytes for a partner profile.
  static List<int> buildPartnerXlsxBytes(
    PartnerModel partner, {
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    final isAr = resolver.isArabic;

    final mainRows = <List<dynamic>>[
      [resolver.tr('partner_code'), partner.partnerCode],
      [resolver.tr('partner_name'), partner.partnerName],
      [resolver.tr('partner_type'), partner.partnerType],
      [resolver.tr('country'), partner.country],
      [
        resolver.tr('active_status_label'),
        partner.isActive
            ? resolver.tr('active_short')
            : resolver.tr('inactive_short'),
      ],
      [resolver.tr('rating'), '${partner.rating} / 5.0'],
      if (partner.notes != null && partner.notes!.isNotEmpty)
        [resolver.tr('notes'), partner.notes],
    ];

    final fieldHeaders =
        isAr ? const ['البيان', 'القيمة'] : const ['Field', 'Value'];

    final licensesSection = XlsxWorkbookSection(
      title: resolver.tr('licenses_excel_section_title'),
      headers: fieldHeaders,
      rows: [
        [resolver.tr('swift_code'), partner.swiftCode ?? '-'],
        [resolver.tr('scac_code'), partner.scacCode ?? '-'],
        [resolver.tr('clearance_license'), partner.clearanceLicenseNumber ?? '-'],
        [resolver.tr('authorized_ports'), partner.authorizedPorts ?? '-'],
        [resolver.tr('default_free_days'), partner.defaultFreeDays ?? '-'],
        [resolver.tr('fiata_id'), partner.fiataId ?? '-'],
        [resolver.tr('shipping_modes'), partner.shippingModes ?? '-'],
        [resolver.tr('supported_currencies'), partner.supportedCurrencies ?? '-'],
        [resolver.tr('transport_license'), partner.transportLicenseNumber ?? '-'],
        [resolver.tr('fleet_types'), partner.fleetTypes ?? '-'],
        [resolver.tr('coverage_areas'), partner.coverageAreas ?? '-'],
        [resolver.tr('insurance_license'), partner.insuranceLicenseNumber ?? '-'],
        [resolver.tr('insurance_coverages'), partner.insuranceCoverageTypes ?? '-'],
        [resolver.tr('inspection_accreditation'), partner.inspectionAccreditationNumber ?? '-'],
        [resolver.tr('inspection_scope'), partner.inspectionScope ?? '-'],
        [resolver.tr('commercial_register_num'), partner.commercialRegister ?? '-'],
        [resolver.tr('tax_id_num'), partner.taxId ?? '-'],
      ],
    );

    final paymentSection = XlsxWorkbookSection(
      title: resolver.tr('payment_terms_section'),
      headers: fieldHeaders,
      rows: [
        [resolver.tr('payment_type'), partner.paymentType],
        [
          resolver.tr('credit_limit'),
          '${partner.creditLimit} ${resolver.tr('currency_egp')}',
        ],
        [resolver.tr('bank_code'), partner.bankCode ?? '-'],
        [resolver.tr('branch_name'), partner.branchName ?? '-'],
      ],
    );

    final contactSection = XlsxWorkbookSection(
      title: resolver.tr('contact_excel_section'),
      headers: fieldHeaders,
      rows: [
        [resolver.tr('contact_person'), partner.contactPerson ?? '-'],
        [resolver.tr('phone'), partner.phone ?? partner.mobile ?? '-'],
        [resolver.tr('email'), partner.email ?? '-'],
        [resolver.tr('website'), partner.website ?? '-'],
        [resolver.tr('address'), partner.address ?? '-'],
      ],
    );

    return XlsxWorkbookBuilder.build(
      headers: fieldHeaders,
      rows: mainRows,
      additionalSections: [licensesSection, paymentSection, contactSection],
      sheetName: isAr ? 'بيانات الشريك' : 'Partner Profile',
      rightToLeft: isAr,
    );
  }

  /// Builds CSV text without any leading BOM (`FileSaveHelper` adds single BOM).
  static String buildPartnerCsv(
    PartnerModel partner, {
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    final buffer = StringBuffer();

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

  static Future<String?> exportPartnerToExcel(
    BuildContext context,
    PartnerModel partner, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final resolver = ExportLanguageResolver(lang: lang);
    final xlsxBytes = buildPartnerXlsxBytes(partner, lang: lang);
    final filename = resolver.buildDynamicFileName(
      companyOrEntityName: partner.partnerName.isNotEmpty
          ? partner.partnerName
          : partner.partnerCode,
      docType: resolver.isArabic ? 'ملف_الشريك' : 'Profile',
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

  static Future<String?> exportPartnerToCsv(
    BuildContext context,
    PartnerModel partner, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final resolver = ExportLanguageResolver(lang: lang);
    final text = buildPartnerCsv(partner, lang: lang);
    final filename = resolver.buildDynamicFileName(
      companyOrEntityName: partner.partnerName.isNotEmpty
          ? partner.partnerName
          : partner.partnerCode,
      docType: resolver.isArabic ? 'ملف_الشريك' : 'Profile',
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

  static String generatePartnerWhatsAppText(
    PartnerModel p, {
    bool isArabic = true,
  }) =>
      PartnerMessageHelper.generatePartnerWhatsAppText(p, isArabic: isArabic);

  static String generatePartnerEmailSubject(
    PartnerModel p, {
    bool isArabic = true,
  }) =>
      PartnerMessageHelper.generatePartnerEmailSubject(p, isArabic: isArabic);

  static String generatePartnerEmailBody(
    PartnerModel p, {
    bool isArabic = true,
  }) =>
      PartnerMessageHelper.generatePartnerEmailBody(p, isArabic: isArabic);
}

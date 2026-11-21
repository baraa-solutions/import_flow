import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import 'package:frontend/core/services/file_save_helper.dart';

import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/export/export_translations.dart';

import 'package:frontend/features/import_companies/models/import_company_model.dart';
import 'package:frontend/features/suppliers/models/supplier_model.dart';
import 'package:frontend/features/external_service_providers/models/partner_model.dart';
import 'package:frontend/features/incoterms/models/incoterm_model.dart';
import 'package:frontend/features/customs_tariff/models/customs_tariff_model.dart';
import 'package:frontend/features/transport_locations/models/transport_location_model.dart';
import 'package:frontend/features/currencies/models/currency_model.dart';
import 'package:frontend/features/audit_logs/models/audit_log_model.dart';
import 'package:frontend/features/smart_tasks/models/smart_task_model.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/shipment_updates/models/shipment_update_model.dart';
import 'package:frontend/features/import_requirements/models/import_requirement_model.dart';
import 'package:frontend/features/demurrage_detention/models/demurrage_model.dart';

export 'export_delegates/company_export_delegate.dart';
export 'export_delegates/supplier_export_delegate.dart';
export 'export_delegates/partner_export_delegate.dart';
export 'export_delegates/incoterm_export_delegate.dart';
export 'export_delegates/tariff_export_delegate.dart';
export 'export_delegates/location_export_delegate.dart';
export 'export_delegates/currency_export_delegate.dart';
export 'export_delegates/audit_log_export_delegate.dart';
export 'export_delegates/smart_task_export_delegate.dart';
export 'export_delegates/dynamic_report_export_delegate.dart';
export 'export_delegates/shipment_updates_export_delegate.dart';
export 'export_delegates/import_requirements_export_delegate.dart';
export 'export_delegates/demurrage_export_delegate.dart';

import 'export_delegates/company_export_delegate.dart';
import 'export_delegates/supplier_export_delegate.dart';
import 'export_delegates/partner_export_delegate.dart';
import 'export_delegates/incoterm_export_delegate.dart';
import 'export_delegates/tariff_export_delegate.dart';
import 'export_delegates/location_export_delegate.dart';
import 'export_delegates/currency_export_delegate.dart';
import 'export_delegates/audit_log_export_delegate.dart';
import 'export_delegates/smart_task_export_delegate.dart';
import 'export_delegates/dynamic_report_export_delegate.dart';
import 'export_delegates/shipment_updates_export_delegate.dart';
import 'export_delegates/import_requirements_export_delegate.dart';
import 'export_delegates/demurrage_export_delegate.dart';

class MasterDataExportService {
  /// Standardized safe date formatting for export documents (YYYY-MM-DD).
  static String formatDateSafe(dynamic dt) {
    if (dt == null) return '-';
    if (dt is DateTime) {
      final y = dt.year.toString().padLeft(4, '0');
      final m = dt.month.toString().padLeft(2, '0');
      final d = dt.day.toString().padLeft(2, '0');
      return '$y-$m-$d';
    }
    final str = dt.toString().trim();
    if (str.isEmpty || str == 'null' || str == '-') return '-';
    final parsed = DateTime.tryParse(str);
    if (parsed != null) {
      final y = parsed.year.toString().padLeft(4, '0');
      final m = parsed.month.toString().padLeft(2, '0');
      final d = parsed.day.toString().padLeft(2, '0');
      return '$y-$m-$d';
    }
    if (str.length >= 10 && RegExp(r'^\d{4}-\d{2}-\d{2}').hasMatch(str)) {
      return str.substring(0, 10);
    }
    return str;
  }

  static String _formatDate(dynamic dt) => formatDateSafe(dt);

  // ═══════════════════════════════════════════════════════════════════════════
  // // 1. EGYPTIAN IMPORT COMPANIES (الشركات المستوردة)
  // ═══════════════════════════════════════════════════════════════════════════
  static Future<void> printOrSaveImporterPdf(ImportCompanyModel company, { ExportLanguage lang = ExportLanguage.ar, }) =>
      CompanyExportDelegate.printOrSaveImporterPdf(company, lang: lang);
  static Future<String?> exportImporterToExcel(BuildContext context, ImportCompanyModel company, { ExportLanguage lang = ExportLanguage.ar, }) =>
      CompanyExportDelegate.exportImporterToExcel(context, company, lang: lang);
  static Future<String?> exportImporterToCsv(BuildContext context, ImportCompanyModel company, { ExportLanguage lang = ExportLanguage.ar, }) =>
      CompanyExportDelegate.exportImporterToCsv(context, company, lang: lang);
  static String generateImporterWhatsAppText(ImportCompanyModel comp, {bool isArabic = true}) =>
      CompanyExportDelegate.generateImporterWhatsAppText(comp, isArabic: isArabic);
  static String generateImporterEmailSubject(ImportCompanyModel comp, {bool isArabic = true}) =>
      CompanyExportDelegate.generateImporterEmailSubject(comp, isArabic: isArabic);
  static String generateImporterEmailBody(ImportCompanyModel comp, {bool isArabic = true}) =>
      CompanyExportDelegate.generateImporterEmailBody(comp, isArabic: isArabic);

  // ═══════════════════════════════════════════════════════════════════════════
  // // 2. FOREIGN SUPPLIERS (الموردون الأجانب)
  // ═══════════════════════════════════════════════════════════════════════════
  static Future<void> printOrSaveSupplierPdf(SupplierModel supplier, { ExportLanguage lang = ExportLanguage.ar, }) =>
      SupplierExportDelegate.printOrSaveSupplierPdf(supplier, lang: lang);
  static Future<String?> exportSupplierToExcel(BuildContext context, SupplierModel supplier, { ExportLanguage lang = ExportLanguage.ar, }) =>
      SupplierExportDelegate.exportSupplierToExcel(context, supplier, lang: lang);
  static Future<String?> exportSupplierToCsv(BuildContext context, SupplierModel supplier, { ExportLanguage lang = ExportLanguage.ar, }) =>
      SupplierExportDelegate.exportSupplierToCsv(context, supplier, lang: lang);
  static String generateSupplierWhatsAppText(SupplierModel sup, {bool isArabic = true}) =>
      SupplierExportDelegate.generateSupplierWhatsAppText(sup, isArabic: isArabic);
  static String generateSupplierEmailSubject(SupplierModel sup, {bool isArabic = true}) =>
      SupplierExportDelegate.generateSupplierEmailSubject(sup, isArabic: isArabic);
  static String generateSupplierEmailBody(SupplierModel sup, {bool isArabic = true}) =>
      SupplierExportDelegate.generateSupplierEmailBody(sup, isArabic: isArabic);

  // ═══════════════════════════════════════════════════════════════════════════
  // // 3. PARTNERS & SERVICE PROVIDERS & BANKS (الشركاء والبنوك ومقدمو الخدمات)
  // ═══════════════════════════════════════════════════════════════════════════
  static Future<void> printOrSavePartnerPdf(PartnerModel partner, { ExportLanguage lang = ExportLanguage.ar, }) =>
      PartnerExportDelegate.printOrSavePartnerPdf(partner, lang: lang);
  static Future<String?> exportPartnerToExcel(BuildContext context, PartnerModel partner, { ExportLanguage lang = ExportLanguage.ar, }) =>
      PartnerExportDelegate.exportPartnerToExcel(context, partner, lang: lang);
  static Future<String?> exportPartnerToCsv(BuildContext context, PartnerModel partner, { ExportLanguage lang = ExportLanguage.ar, }) =>
      PartnerExportDelegate.exportPartnerToCsv(context, partner, lang: lang);
  static String generatePartnerWhatsAppText(PartnerModel p, {bool isArabic = true}) =>
      PartnerExportDelegate.generatePartnerWhatsAppText(p, isArabic: isArabic);
  static String generatePartnerEmailSubject(PartnerModel p, {bool isArabic = true}) =>
      PartnerExportDelegate.generatePartnerEmailSubject(p, isArabic: isArabic);
  static String generatePartnerEmailBody(PartnerModel p, {bool isArabic = true}) =>
      PartnerExportDelegate.generatePartnerEmailBody(p, isArabic: isArabic);

  // ═══════════════════════════════════════════════════════════════════════════
  // // 4. INCOTERMS RULES & RESPONSIBILITY MATRIX (MD-006)
  // ═══════════════════════════════════════════════════════════════════════════
  static Future<void> printOrSaveIncotermPdf(IncotermModel incoterm, List<IncotermResponsibilityModel> responsibilities,) =>
      IncotermExportDelegate.printOrSaveIncotermPdf(incoterm, responsibilities);
  static Future<String?> exportIncotermToExcel(BuildContext context, IncotermModel incoterm, List<IncotermResponsibilityModel> responsibilities,) =>
      IncotermExportDelegate.exportIncotermToExcel(context, incoterm, responsibilities);
  static String generateIncotermWhatsAppText(IncotermModel incoterm, List<IncotermResponsibilityModel> responsibilities,) =>
      IncotermExportDelegate.generateIncotermWhatsAppText(incoterm, responsibilities);
  static String generateIncotermEmailSubject(IncotermModel incoterm) =>
      IncotermExportDelegate.generateIncotermEmailSubject(incoterm);
  static String generateIncotermEmailBody(IncotermModel incoterm, List<IncotermResponsibilityModel> responsibilities,) =>
      IncotermExportDelegate.generateIncotermEmailBody(incoterm, responsibilities);

  // ═══════════════════════════════════════════════════════════════════════════
  // // 5. CUSTOMS TARIFF SCHEDULE & HS CODES (MD-008)
  // ═══════════════════════════════════════════════════════════════════════════
  static Future<void> printOrSaveTariffPdf(CustomsTariffModel tariff, List<Map<String, dynamic>> agreements,) =>
      TariffExportDelegate.printOrSaveTariffPdf(tariff, agreements);
  static Future<String?> exportTariffsToExcel(BuildContext context, List<CustomsTariffModel> tariffs,) =>
      TariffExportDelegate.exportTariffsToExcel(context, tariffs);
  static String generateTariffWhatsAppText(CustomsTariffModel tariff, List<Map<String, dynamic>> agreements,) =>
      TariffExportDelegate.generateTariffWhatsAppText(tariff, agreements);
  static String generateTariffEmailSubject(CustomsTariffModel tariff) =>
      TariffExportDelegate.generateTariffEmailSubject(tariff);
  static String generateTariffEmailBody(CustomsTariffModel tariff, List<Map<String, dynamic>> agreements,) =>
      TariffExportDelegate.generateTariffEmailBody(tariff, agreements);

  // ═══════════════════════════════════════════════════════════════════════════
  // // 6. PORTS & TRANSPORT LOCATIONS (الموانئ والمنافذ الجمركية)
  // ═══════════════════════════════════════════════════════════════════════════
  static Future<void> printOrSaveLocationPdf(TransportLocationModel location) =>
      LocationExportDelegate.printOrSaveLocationPdf(location);
  static Future<String?> exportLocationsToExcel(BuildContext context, List<TransportLocationModel> locations,) =>
      LocationExportDelegate.exportLocationsToExcel(context, locations);
  static String generateLocationWhatsAppText(TransportLocationModel location) =>
      LocationExportDelegate.generateLocationWhatsAppText(location);
  static String generateLocationEmailSubject(TransportLocationModel location) =>
      LocationExportDelegate.generateLocationEmailSubject(location);
  static String generateLocationEmailBody(TransportLocationModel location) =>
      LocationExportDelegate.generateLocationEmailBody(location);

  // ═══════════════════════════════════════════════════════════════════════════
  // // 7. CURRENCIES & EXCHANGE RATES (العملات وأسعار الصرف)
  // ═══════════════════════════════════════════════════════════════════════════
  static Future<void> printOrSaveCurrencyPdf(CurrencyModel currency) =>
      CurrencyExportDelegate.printOrSaveCurrencyPdf(currency);
  static Future<String?> exportCurrenciesToExcel(BuildContext context, List<CurrencyModel> currencies,) =>
      CurrencyExportDelegate.exportCurrenciesToExcel(context, currencies);
  static String generateCurrencyWhatsAppText(CurrencyModel currency) =>
      CurrencyExportDelegate.generateCurrencyWhatsAppText(currency);
  static String generateCurrencyEmailSubject(CurrencyModel currency) =>
      CurrencyExportDelegate.generateCurrencyEmailSubject(currency);
  static String generateCurrencyEmailBody(CurrencyModel currency) =>
      CurrencyExportDelegate.generateCurrencyEmailBody(currency);

  // ═══════════════════════════════════════════════════════════════════════════
  // // 8. AUDIT LOGS & OPERATIONAL HISTORY (سجلات التدقيق وتتبع العمليات)
  // ═══════════════════════════════════════════════════════════════════════════
  static Future<void> printOrSaveAuditLogPdf(AuditLogModel log) =>
      AuditLogExportDelegate.printOrSaveAuditLogPdf(log);
  static Future<void> printOrSaveAuditLogsListPdf(List<AuditLogModel> logs, { String title = 'سجل تتبع العمليات وتدقيق النظام', }) =>
      AuditLogExportDelegate.printOrSaveAuditLogsListPdf(logs, title: title);
  static Future<String?> exportAuditLogsToExcel(BuildContext context, List<AuditLogModel> logs,) =>
      AuditLogExportDelegate.exportAuditLogsToExcel(context, logs);
  static String generateAuditLogWhatsAppText(AuditLogModel log) =>
      AuditLogExportDelegate.generateAuditLogWhatsAppText(log);
  static String generateAuditLogEmailSubject(AuditLogModel log) =>
      AuditLogExportDelegate.generateAuditLogEmailSubject(log);
  static String generateAuditLogEmailBody(AuditLogModel log) =>
      AuditLogExportDelegate.generateAuditLogEmailBody(log);

  // ═══════════════════════════════════════════════════════════════════════════
  // // 9. SMART TASKS & PRIORITY REMINDERS (المهام الذكية ومحرك التذكيرات)
  // ═══════════════════════════════════════════════════════════════════════════
  static Future<void> printOrSaveSmartTaskPdf(SmartTaskModel task) =>
      SmartTaskExportDelegate.printOrSaveSmartTaskPdf(task);
  static Future<void> printOrSaveSmartTasksListPdf(List<SmartTaskModel> tasks, { String title = 'تقرير قائمة المهام الذكية والتذكيرات التشغيلية', }) =>
      SmartTaskExportDelegate.printOrSaveSmartTasksListPdf(tasks, title: title);
  static Future<String?> exportSmartTasksToExcel(BuildContext context, List<SmartTaskModel> tasks,) =>
      SmartTaskExportDelegate.exportSmartTasksToExcel(context, tasks);
  static String generateSmartTaskWhatsAppText(SmartTaskModel task) =>
      SmartTaskExportDelegate.generateSmartTaskWhatsAppText(task);
  static String generateSmartTaskEmailSubject(SmartTaskModel task) =>
      SmartTaskExportDelegate.generateSmartTaskEmailSubject(task);
  static String generateSmartTaskEmailBody(SmartTaskModel task) =>
      SmartTaskExportDelegate.generateSmartTaskEmailBody(task);

  // ═══════════════════════════════════════════════════════════════════════════
  // // 10. DYNAMIC REPORT BUILDER (التقارير الديناميكية والمخصصة)
  // ═══════════════════════════════════════════════════════════════════════════
  static Future<void> exportDynamicReportToExcel({ required BuildContext context, required List<ImportFileModel> files, required List<String> visibleColumnIds, required Map<String, String> columnLabels, required String Function(ImportFileModel, String) cellValueGetter, required String templateTitle, required String timestamp, String? dialogTitle, String? fileNamePrefix, }) =>
      DynamicReportExportDelegate.exportDynamicReportToExcel(context: context, files: files, visibleColumnIds: visibleColumnIds, columnLabels: columnLabels, cellValueGetter: cellValueGetter, templateTitle: templateTitle, timestamp: timestamp, dialogTitle: dialogTitle, fileNamePrefix: fileNamePrefix);
  static Future<void> printOrSaveDynamicReportPdf({ required BuildContext context, required List<ImportFileModel> files, required List<String> visibleColumnIds, required Map<String, String> columnLabels, required String Function(ImportFileModel, String) cellValueGetter, required String templateTitle, required String timestamp, required bool isAr, String? reportTitle, String? confidentialText, String? dialogTitle, String? fileNamePrefix, }) =>
      DynamicReportExportDelegate.printOrSaveDynamicReportPdf(context: context, files: files, visibleColumnIds: visibleColumnIds, columnLabels: columnLabels, cellValueGetter: cellValueGetter, templateTitle: templateTitle, timestamp: timestamp, isAr: isAr, reportTitle: reportTitle, confidentialText: confidentialText, dialogTitle: dialogTitle, fileNamePrefix: fileNamePrefix);

  // ═══════════════════════════════════════════════════════════════════════════
  // // 11. OPERATIONAL & DAILY SHIPMENT UPDATES (سجلات التحديث اليومي ومتابعة الشحنات)
  // ═══════════════════════════════════════════════════════════════════════════
  static Future<void> exportShipmentUpdatesToExcel(BuildContext context, List<ShipmentUpdateLogModel> logs, { String? shipmentCode, bool isAr = true, }) =>
      ShipmentUpdatesExportDelegate.exportShipmentUpdatesToExcel(context, logs, shipmentCode: shipmentCode, isAr: isAr);
  static Future<void> printOrSaveShipmentUpdatesListPdf(BuildContext context, List<ShipmentUpdateLogModel> logs, { String? shipmentCode, bool isAr = true, }) =>
      ShipmentUpdatesExportDelegate.printOrSaveShipmentUpdatesListPdf(context, logs, shipmentCode: shipmentCode, isAr: isAr);
  static Future<void> printOrSaveShipmentUpdateSlipPdf(ShipmentUpdateLogModel log, {bool isAr = true}) =>
      ShipmentUpdatesExportDelegate.printOrSaveShipmentUpdateSlipPdf(log, isAr: isAr);

  // ═══════════════════════════════════════════════════════════════════════════
  // // 12. IMPORT REQUIREMENTS & REGULATORY ENGINE (تقييم متطلبات الاستيراد)
  // ═══════════════════════════════════════════════════════════════════════════
  static Future<String?> exportImportRequirementsToExcel(BuildContext context, List<ImportRequirementModel> reqs, {bool isAr = true}) =>
      ImportRequirementsExportDelegate.exportImportRequirementsToExcel(context, reqs, isAr: isAr);
  static Future<void> printOrSaveImportRequirementsListPdf(BuildContext context, List<ImportRequirementModel> reqs, {bool isAr = true}) =>
      ImportRequirementsExportDelegate.printOrSaveImportRequirementsListPdf(context, reqs, isAr: isAr);
  static Future<void> printOrSaveImportRequirementSlipPdf(BuildContext context, ImportRequirementModel req, {bool isAr = true}) =>
      ImportRequirementsExportDelegate.printOrSaveImportRequirementSlipPdf(context, req, isAr: isAr);
  static String generateImportRequirementWhatsAppText(ImportRequirementModel req, {bool isAr = true}) =>
      ImportRequirementsExportDelegate.generateImportRequirementWhatsAppText(req, isAr: isAr);
  static String generateImportRequirementEmailSubject(ImportRequirementModel req, {bool isAr = true}) =>
      ImportRequirementsExportDelegate.generateImportRequirementEmailSubject(req, isAr: isAr);
  static String generateImportRequirementEmailBody(ImportRequirementModel req, {bool isAr = true}) =>
      ImportRequirementsExportDelegate.generateImportRequirementEmailBody(req, isAr: isAr);

  // ═══════════════════════════════════════════════════════════════════════════
  // // 13. DEMURRAGE, DETENTION & PORT STORAGE (غرامات الحاويات وأرضيات الموانئ)
  // ═══════════════════════════════════════════════════════════════════════════
  static Future<void> exportDemurrageTrackingsToExcel(BuildContext context, List<DemurrageTrackingModel> trackings, { bool isAr = true, }) =>
      DemurrageExportDelegate.exportDemurrageTrackingsToExcel(context, trackings, isAr: isAr);
  static Future<void> printOrSaveDemurrageTrackingsListPdf(BuildContext context, List<DemurrageTrackingModel> trackings, { bool isAr = true, }) =>
      DemurrageExportDelegate.printOrSaveDemurrageTrackingsListPdf(context, trackings, isAr: isAr);
  static Future<void> printOrSaveDemurrageTrackingSlipPdf(BuildContext context, DemurrageTrackingModel tracking, { bool isAr = true, }) =>
      DemurrageExportDelegate.printOrSaveDemurrageTrackingSlipPdf(context, tracking, isAr: isAr);
  static String generateDemurrageTrackingWhatsAppText(DemurrageTrackingModel tracking, {bool isAr = true}) =>
      DemurrageExportDelegate.generateDemurrageTrackingWhatsAppText(tracking, isAr: isAr);
  static String generateDemurrageTrackingEmailSubject(DemurrageTrackingModel tracking, {bool isAr = true}) =>
      DemurrageExportDelegate.generateDemurrageTrackingEmailSubject(tracking, isAr: isAr);
  static String generateDemurrageTrackingEmailBody(DemurrageTrackingModel tracking, {bool isAr = true}) =>
      DemurrageExportDelegate.generateDemurrageTrackingEmailBody(tracking, isAr: isAr);
  static Future<void> exportDemurragePoliciesToExcel(BuildContext context, List<DemurragePolicyModel> policies, { bool isAr = true, }) =>
      DemurrageExportDelegate.exportDemurragePoliciesToExcel(context, policies, isAr: isAr);
}

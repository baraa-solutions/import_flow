import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/audit_logs/models/audit_log_model.dart';
import 'package:frontend/features/currencies/models/currency_model.dart';
import 'package:frontend/features/customs_tariff/models/customs_tariff_model.dart';
import 'package:frontend/features/demurrage_detention/models/demurrage_model.dart';
import 'package:frontend/features/import_requirements/models/import_requirement_model.dart';
import 'package:frontend/features/incoterms/models/incoterm_model.dart';
import 'package:frontend/features/smart_tasks/models/smart_task_model.dart';
import 'package:frontend/features/transport_locations/models/transport_location_model.dart';

void main() {
  String todayIso() => const ExportLanguageResolver().formatDate(DateTime.now());
  final illegalFileChars = RegExp(r'[\\/:*?"<>|]');

  void expectDynamicFileName(
    String fileName, {
    required String expectedEntity,
    required String expectedExt,
    required String dateStr,
  }) {
    expect(fileName, startsWith('${expectedEntity}_'));
    expect(fileName, endsWith('_$dateStr.$expectedExt'));
    expect(illegalFileChars.hasMatch(fileName), isFalse, reason: fileName);
    expect(fileName.contains(RegExp(r'\s')), isFalse, reason: fileName);
  }

  group('ExportLanguageResolver.buildDynamicFileName', () {
    test('sanitizes invalid chars, whitespace, leading dot, and formats YYYY-MM-DD', () {
      final dateStr = todayIso();
      const arResolver = ExportLanguageResolver(lang: ExportLanguage.ar);
      const enResolver = ExportLanguageResolver(lang: ExportLanguage.en);

      expect(
        enResolver.buildDynamicFileName(
          companyOrEntityName: 'Archi Brands / Co: Ltd',
          docType: 'Annual Profile',
          extension: '.xlsx',
        ),
        'Archi_Brands___Co__Ltd_Annual_Profile_$dateStr.xlsx',
      );
      expect(
        arResolver.buildDynamicFileName(
          companyOrEntityName: '   ',
          docType: '',
          extension: 'csv',
        ),
        'الشركة_تقرير_$dateStr.csv',
      );
      expect(
        enResolver.buildDynamicFileName(
          companyOrEntityName: '',
          docType: '',
          extension: 'pdf',
        ),
        'Company_Report_$dateStr.pdf',
      );
    });
  });

  group('Standardized YYYY-MM-DD date formatting', () {
    test('formatDateSafe normalizes DateTime and ISO timestamps across delegates', () {
      final sampleDate = DateTime(2026, 3, 7, 14, 30, 5);
      expect(MasterDataExportService.formatDateSafe(sampleDate), '2026-03-07');
      expect(MasterDataExportService.formatDateSafe('2026-12-25T18:45:00Z'), '2026-12-25');
      expect(MasterDataExportService.formatDateSafe('2026-01-09 08:15:22'), '2026-01-09');
      expect(MasterDataExportService.formatDateSafe(null), '-');
      expect(MasterDataExportService.formatDateSafe('   '), '-');
      expect(MasterDataExportService.formatDateSafe('-'), '-');

      expect(CompanyExportDelegate.formatDateSafe(sampleDate), '2026-03-07');
      expect(PartnerExportDelegate.formatDateSafe(sampleDate), '2026-03-07');
      expect(SupplierExportDelegate.formatDateSafe(sampleDate), '2026-03-07');
      expect(AuditLogExportDelegate.formatDateSafe(sampleDate), '2026-03-07');
      expect(CurrencyExportDelegate.formatDateSafe(sampleDate), '2026-03-07');
      expect(DemurrageExportDelegate.formatDateSafe(sampleDate), '2026-03-07');
      expect(ImportRequirementsExportDelegate.formatDateSafe(sampleDate), '2026-03-07');
      expect(IncotermExportDelegate.formatDateSafe(sampleDate), '2026-03-07');
      expect(LocationExportDelegate.formatDateSafe(sampleDate), '2026-03-07');
      expect(SmartTaskExportDelegate.formatDateSafe(sampleDate), '2026-03-07');
      expect(TariffExportDelegate.formatDateSafe(sampleDate), '2026-03-07');
    });
  });

  group('Export delegates dynamic filename unification (TASK-EXPORT-001)', () {
    final now = DateTime(2026, 12, 26);

    test('AuditLogExportDelegate uses dynamic entity/docType/YYYY-MM-DD names', () {
      final dateStr = todayIso();
      final log = AuditLogModel(
        logId: 42,
        entityType: 'ImportFile',
        entityId: 7,
        entityCode: 'IMP-2026-0007',
        action: 'UPDATE',
        performedAt: now,
        performedBy: 'admin',
      );
      expectDynamicFileName(
        AuditLogExportDelegate.buildAuditLogsExportFileName(extension: 'csv', lang: ExportLanguage.ar),
        expectedEntity: 'Sorour_Logistics',
        expectedExt: 'csv',
        dateStr: dateStr,
      );
      expectDynamicFileName(
        AuditLogExportDelegate.buildAuditLogsExportFileName(extension: 'pdf', lang: ExportLanguage.en),
        expectedEntity: 'Sorour_Logistics',
        expectedExt: 'pdf',
        dateStr: dateStr,
      );
      expectDynamicFileName(
        AuditLogExportDelegate.buildAuditLogPdfFileName(log, lang: ExportLanguage.en),
        expectedEntity: 'IMP-2026-0007',
        expectedExt: 'pdf',
        dateStr: dateStr,
      );
    });

    test('CurrencyExportDelegate uses dynamic currency/docType/YYYY-MM-DD names', () {
      final dateStr = todayIso();
      final currency = CurrencyModel(
        currencyCode: 'USD',
        currencyName: 'US Dollar',
        currencySymbol: r'$',
      );
      expectDynamicFileName(
        CurrencyExportDelegate.buildCurrenciesExportFileName(lang: ExportLanguage.ar),
        expectedEntity: 'Sorour_Logistics',
        expectedExt: 'csv',
        dateStr: dateStr,
      );
      expectDynamicFileName(
        CurrencyExportDelegate.buildCurrencyPdfFileName(currency, lang: ExportLanguage.en),
        expectedEntity: 'USD',
        expectedExt: 'pdf',
        dateStr: dateStr,
      );
    });

    test('DemurrageExportDelegate uses dynamic names for trackings, slips, and policies', () {
      final dateStr = todayIso();
      final tracking = DemurrageTrackingModel(
        trackingId: 1,
        trackingCode: 'DEM-001',
        carrierName: 'MSC',
        billOfLadingNo: 'BL-999',
        portName: 'Alexandria',
        dischargeDate: '2026-12-01T09:00:00Z',
        containers: const [],
        totalDemurrageFx: 0,
        totalDetentionFx: 0,
        totalStorageEgp: 0,
        currency: 'USD',
        totalCostEgp: 0,
        status: 'Active',
        isPushedToSettlement: false,
        isActive: true,
      );
      expectDynamicFileName(
        DemurrageExportDelegate.buildTrackingsExportFileName(extension: 'csv', isAr: true),
        expectedEntity: 'Sorour_Logistics',
        expectedExt: 'csv',
        dateStr: dateStr,
      );
      expectDynamicFileName(
        DemurrageExportDelegate.buildTrackingsExportFileName(extension: 'pdf', isAr: false),
        expectedEntity: 'Sorour_Logistics',
        expectedExt: 'pdf',
        dateStr: dateStr,
      );
      expectDynamicFileName(
        DemurrageExportDelegate.buildTrackingSlipPdfFileName(tracking, isAr: false),
        expectedEntity: 'DEM-001',
        expectedExt: 'pdf',
        dateStr: dateStr,
      );
      expectDynamicFileName(
        DemurrageExportDelegate.buildPoliciesExportFileName(isAr: false),
        expectedEntity: 'Sorour_Logistics',
        expectedExt: 'csv',
        dateStr: dateStr,
      );
      expect(
        DemurrageExportDelegate.generateDemurrageTrackingWhatsAppText(tracking, isAr: false),
        contains('2026-12-01'),
      );
    });

    test('ImportRequirementsExportDelegate uses dynamic names for list, registry PDF, and slip PDF', () {
      final dateStr = todayIso();
      final req = ImportRequirementModel(
        assessmentCode: 'REQ-2026-01',
        importFileCode: 'IMP-2026-0009',
        shipmentValueUsd: 50000,
        decree43Applicable: false,
        whiteListRequired: false,
        cooRequired: false,
        cooStatus: 'Not Required',
        inspectionRequired: false,
        inspectionStatus: 'Not Required',
        importPermitRequired: false,
        permitStatus: 'Not Required',
        msdsRequired: false,
        msdsStatus: 'Not Required',
        halalCertRequired: false,
        halalCertStatus: 'Not Required',
        overallStatus: 'Ready',
        riskLevel: 'Low',
        assessedBy: 'qa',
        isActive: true,
        createdAt: now,
        updatedAt: now,
      );
      expectDynamicFileName(
        ImportRequirementsExportDelegate.buildRequirementsExportFileName(isAr: true),
        expectedEntity: 'Sorour_Logistics',
        expectedExt: 'csv',
        dateStr: dateStr,
      );
      expectDynamicFileName(
        ImportRequirementsExportDelegate.buildRequirementsRegistryPdfFileName(isAr: false),
        expectedEntity: 'Sorour_Logistics',
        expectedExt: 'pdf',
        dateStr: dateStr,
      );
      expectDynamicFileName(
        ImportRequirementsExportDelegate.buildRequirementSlipPdfFileName(req, isAr: false),
        expectedEntity: 'IMP-2026-0009',
        expectedExt: 'pdf',
        dateStr: dateStr,
      );
    });

    test('IncotermExportDelegate uses dynamic incoterm/docType/YYYY-MM-DD names', () {
      final dateStr = todayIso();
      final incoterm = IncotermModel(
        incotermId: 1,
        incotermCode: 'FOB',
        incotermName: 'Free On Board',
        version: '2020',
        isActive: true,
        createdAt: now,
        updatedAt: now,
      );
      expectDynamicFileName(
        IncotermExportDelegate.buildIncotermExportFileName(incoterm, extension: 'csv', lang: ExportLanguage.ar),
        expectedEntity: 'FOB',
        expectedExt: 'csv',
        dateStr: dateStr,
      );
      expectDynamicFileName(
        IncotermExportDelegate.buildIncotermExportFileName(incoterm, extension: 'pdf', lang: ExportLanguage.en),
        expectedEntity: 'FOB',
        expectedExt: 'pdf',
        dateStr: dateStr,
      );
    });

    test('LocationExportDelegate uses dynamic UN/LOCODE and list names', () {
      final dateStr = todayIso();
      final location = TransportLocationModel(
        unLocode: 'EGALY',
        locationName: 'Alexandria Port',
        locationType: 'Sea Port',
        country: 'Egypt',
        city: 'Alexandria',
      );
      expectDynamicFileName(
        LocationExportDelegate.buildLocationsExportFileName(lang: ExportLanguage.ar),
        expectedEntity: 'Sorour_Logistics',
        expectedExt: 'csv',
        dateStr: dateStr,
      );
      expectDynamicFileName(
        LocationExportDelegate.buildLocationPdfFileName(location, lang: ExportLanguage.en),
        expectedEntity: 'EGALY',
        expectedExt: 'pdf',
        dateStr: dateStr,
      );
    });

    test('SmartTaskExportDelegate uses dynamic taskCode/list names and YYYY-MM-DD due dates', () {
      final dateStr = todayIso();
      final task = SmartTaskModel(
        taskId: 5,
        taskCode: 'TSK-005',
        title: 'Confirm BL',
        taskType: 'Manual To-Do',
        assignedUser: 'ops',
        priority: 'High',
        reminderType: 'Document',
        dueDate: '2026-12-30T10:00:00Z',
        status: 'Pending',
        isAutoClosed: false,
        isActive: true,
        createdAt: '2026-12-26T08:00:00Z',
        createdBy: 'admin',
      );
      expectDynamicFileName(
        SmartTaskExportDelegate.buildSmartTasksExportFileName(extension: 'csv', lang: ExportLanguage.ar),
        expectedEntity: 'Sorour_Logistics',
        expectedExt: 'csv',
        dateStr: dateStr,
      );
      expectDynamicFileName(
        SmartTaskExportDelegate.buildSmartTasksExportFileName(extension: 'pdf', lang: ExportLanguage.en),
        expectedEntity: 'Sorour_Logistics',
        expectedExt: 'pdf',
        dateStr: dateStr,
      );
      expectDynamicFileName(
        SmartTaskExportDelegate.buildSmartTaskPdfFileName(task, lang: ExportLanguage.en),
        expectedEntity: 'TSK-005',
        expectedExt: 'pdf',
        dateStr: dateStr,
      );
      expect(
        SmartTaskExportDelegate.generateSmartTaskWhatsAppText(task),
        contains('2026-12-30'),
      );
      expect(
        SmartTaskExportDelegate.generateSmartTaskWhatsAppText(task),
        isNot(contains('T10:00:00Z')),
      );
    });

    test('TariffExportDelegate uses sanitized HS code and list names', () {
      final dateStr = todayIso();
      final tariff = CustomsTariffModel(
        tariffId: 9,
        hsCode: '3901.10.00',
        hsDescription: 'Polyethylene',
        customsDutyRate: 5.0,
        vatRate: 14.0,
        scheduleTaxRate: 0.0,
        developmentFeeRate: 0.0,
        importFeeRate: 0.0,
        requiresCoo: false,
        requiresInspection: false,
        requiresAcid: true,
        effectiveFrom: now,
        isActive: true,
        createdAt: now,
        updatedAt: now,
      );
      expectDynamicFileName(
        TariffExportDelegate.buildTariffsExportFileName(lang: ExportLanguage.ar),
        expectedEntity: 'Sorour_Logistics',
        expectedExt: 'csv',
        dateStr: dateStr,
      );
      expectDynamicFileName(
        TariffExportDelegate.buildTariffPdfFileName(tariff, lang: ExportLanguage.en),
        expectedEntity: '3901_10_00',
        expectedExt: 'pdf',
        dateStr: dateStr,
      );
    });
  });
}

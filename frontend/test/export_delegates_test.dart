import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/import_companies/models/import_company_model.dart';
import 'package:frontend/features/suppliers/models/supplier_model.dart';
import 'package:frontend/features/external_service_providers/models/partner_model.dart';

void main() {
  group('WP-3.1: Export Delegates Direct & Facade Characterization Tests', () {
    final sampleCompany = ImportCompanyModel(
      companyId: 1,
      importerName: 'Al-Amal Import & Export Co.',
      address: '10th of Ramadan City, Cairo',
      country: 'Egypt',
      importerId: 'IMP-123456',
      importerIdExpiry: DateTime(2027, 12, 31),
      vatId: 'TAX-789-456-123',
      vatIdExpiry: DateTime(2027, 12, 31),
      registrationNumber: 'CR-998877',
      registrationExpiry: DateTime(2027, 12, 31),
      phone: '+201001234567',
      email: 'info@alamal.eg',
      notes: 'Leading importer of ceramic goods',
      isActive: true,
    );

    final sampleSupplier = SupplierModel(
      supplierId: 10,
      supplierCode: 'SUP-000010',
      companyName: 'Foshan Ceramics Ltd',
      supplierType: 'Manufacturer',
      registrationType: 'Factory Registration',
      foreignExporterId: 'FE-CN-9988',
      cargoxPlatformId: 'CX-9988-ABC',
      foreignExporterCountry: 'China',
      foreignExporterCountryCode: 'CN',
      address: 'Industrial Park, Foshan, Guangdong',
      phone: '+86 757 8888 9999',
      email: 'sales@foshanceramics.cn',
      bankName: 'Bank of China',
      swiftCode: 'BKCHCNBJ',
      accountNumber: '6228480011223344',
      iban: 'CN99BKCH6228480011223344',
      brands: 'FOSHAN PRIME, CERAMIC PRO',
      notes: 'Top tier Chinese ceramic factory',
      isActive: true,
      hasIso: true,
      registeredDecree43: true,
      whiteListRegistered: true,
    );

    final samplePartner = PartnerModel(
      providerId: 25,
      partnerCode: 'PRT-000025',
      partnerName: 'Maersk Line Egypt',
      partnerType: 'Shipping Line, Logistics',
      country: 'Egypt',
      scacCode: 'MAEU',
      swiftCode: 'MAERUS33',
      contactPerson: 'Eng. Tamer Adel',
      phone: '+201223344556',
      email: 'egypt@maersk.com',
      address: 'Port Said Port Logistics Zone',
      paymentType: 'Credit',
      creditLimit: 500000.0,
      rating: 4.8,
      isActive: true,
    );

    test('CompanyExportDelegate matches MasterDataExportService outputs identically', () {
      final directWa = CompanyExportDelegate.generateImporterWhatsAppText(sampleCompany);
      final facadeWa = MasterDataExportService.generateImporterWhatsAppText(sampleCompany);
      expect(directWa, equals(facadeWa));
      expect(facadeWa, contains('Al-Amal Import & Export Co.'));
      expect(facadeWa, contains('IMP-123456'));

      final directSubj = CompanyExportDelegate.generateImporterEmailSubject(sampleCompany);
      final facadeSubj = MasterDataExportService.generateImporterEmailSubject(sampleCompany);
      expect(directSubj, equals(facadeSubj));

      final directBody = CompanyExportDelegate.generateImporterEmailBody(sampleCompany);
      final facadeBody = MasterDataExportService.generateImporterEmailBody(sampleCompany);
      expect(directBody, equals(facadeBody));
    });

    test('SupplierExportDelegate matches MasterDataExportService outputs identically', () {
      final directWa = SupplierExportDelegate.generateSupplierWhatsAppText(sampleSupplier);
      final facadeWa = MasterDataExportService.generateSupplierWhatsAppText(sampleSupplier);
      expect(directWa, equals(facadeWa));
      expect(directWa, contains('SUP-000010'));
      expect(directWa, contains('CX-9988-ABC'));

      final directSubj = SupplierExportDelegate.generateSupplierEmailSubject(sampleSupplier);
      final facadeSubj = MasterDataExportService.generateSupplierEmailSubject(sampleSupplier);
      expect(directSubj, equals(facadeSubj));

      final directBody = SupplierExportDelegate.generateSupplierEmailBody(sampleSupplier);
      final facadeBody = MasterDataExportService.generateSupplierEmailBody(sampleSupplier);
      expect(directBody, equals(facadeBody));
    });

    test('PartnerExportDelegate matches MasterDataExportService outputs identically', () {
      final directWa = PartnerExportDelegate.generatePartnerWhatsAppText(samplePartner);
      final facadeWa = MasterDataExportService.generatePartnerWhatsAppText(samplePartner);
      expect(directWa, equals(facadeWa));
      expect(directWa, contains('MAEU'));

      final directSubj = PartnerExportDelegate.generatePartnerEmailSubject(samplePartner);
      final facadeSubj = MasterDataExportService.generatePartnerEmailSubject(samplePartner);
      expect(directSubj, equals(facadeSubj));

      final directBody = PartnerExportDelegate.generatePartnerEmailBody(samplePartner);
      final facadeBody = MasterDataExportService.generatePartnerEmailBody(samplePartner);
      expect(directBody, equals(facadeBody));
    });
  });
}

import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/features/import_companies/models/import_company_model.dart';
import 'package:frontend/features/suppliers/models/supplier_model.dart';

void main() {
  test('SupplierModel.toJson sends explicit null for cleared expiry dates', () {
    final model = SupplierModel(
      supplierId: 1,
      supplierCode: 'SUP-001',
      companyName: 'Test Supplier',
      supplierType: 'Manufacturer',
      registrationType: 'Factory',
      foreignExporterId: 'EXP-001',
      foreignExporterCountry: 'Germany',
      foreignExporterCountryCode: 'DE',
      address: 'Berlin',
      registeredDecree43: true,
      decree43Expiry: null,
      whiteListRegistered: true,
      whiteListExpiry: null,
      hasIso: true,
      isoExpiry: null,
      hasIso9001: true,
      iso9001Expiry: null,
    );

    final json = model.toJson();
    expect(json.containsKey('decree_43_expiry'), isTrue);
    expect(json['decree_43_expiry'], isNull);
    expect(json.containsKey('white_list_expiry'), isTrue);
    expect(json['white_list_expiry'], isNull);
    expect(json.containsKey('iso_expiry'), isTrue);
    expect(json['iso_expiry'], isNull);
    expect(json.containsKey('iso_9001_expiry'), isTrue);
    expect(json['iso_9001_expiry'], isNull);
  });

  test('ImportCompanyModel toJson and toLegacyJson send explicit null for cleared expiry dates', () {
    final model = ImportCompanyModel(
      companyId: 1,
      importerName: 'Test Importer',
      address: 'Cairo',
      country: 'Egypt',
      registeredDecree43: true,
      decree43Expiry: null,
      whiteListRegistered: true,
      whiteListExpiry: null,
      hasIso: true,
      isoExpiry: null,
      hasIso9001: true,
      iso9001Expiry: null,
    );

    final json = model.toJson();
    expect(json.containsKey('decree_43_expiry'), isTrue);
    expect(json['decree_43_expiry'], isNull);
    expect(json.containsKey('white_list_expiry'), isTrue);
    expect(json['white_list_expiry'], isNull);
    expect(json.containsKey('iso_expiry'), isTrue);
    expect(json['iso_expiry'], isNull);

    final legacyJson = model.certifications.toLegacyJson();
    expect(legacyJson.containsKey('decree_43_expiry'), isTrue);
    expect(legacyJson['decree_43_expiry'], isNull);
    expect(legacyJson.containsKey('white_list_expiry'), isTrue);
    expect(legacyJson['white_list_expiry'], isNull);
    expect(legacyJson.containsKey('iso_expiry'), isTrue);
    expect(legacyJson['iso_expiry'], isNull);
  });
}

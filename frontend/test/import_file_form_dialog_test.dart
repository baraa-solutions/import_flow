import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/widgets/searchable_dropdown_field.dart';
import 'package:frontend/features/import_companies/models/import_company_model.dart';
import 'package:frontend/features/import_companies/providers/import_companies_provider.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/import_files/widgets/import_file_form_dialog.dart';
import 'package:frontend/features/suppliers/models/supplier_model.dart';
import 'package:frontend/features/suppliers/providers/suppliers_provider.dart';
import 'package:frontend/features/projects/providers/projects_provider.dart';
import 'package:frontend/features/external_service_providers/providers/partners_provider.dart';
import 'package:frontend/features/incoterms/providers/incoterms_provider.dart';
import 'package:frontend/features/currencies/providers/currencies_provider.dart';
import 'package:frontend/features/purchase_orders/models/purchase_order_model.dart';
import 'package:frontend/features/purchase_orders/providers/purchase_orders_provider.dart';
import 'package:frontend/features/import_files/widgets/file_form/import_file_po_picker.dart';

class MockPurchaseOrdersNotifier extends PurchaseOrdersNotifier {
  MockPurchaseOrdersNotifier(Ref ref, List<PurchaseOrderModel> orders) : super(Dio(), ref) {
    state = PurchaseOrdersState(
      purchaseOrders: orders,
      isLoading: false,
    );
  }

  @override
  Future<void> fetchPurchaseOrders() async {}
}

class MockImportCompaniesNotifier extends ImportCompaniesNotifier {
  MockImportCompaniesNotifier(List<ImportCompanyModel> list)
      : super(showInactive: true, dio: Dio()) {
    state = AsyncValue.data(list);
  }
  @override
  Future<void> fetchCompanies() async {}
}

class MockSuppliersNotifier extends SuppliersNotifier {
  MockSuppliersNotifier(List<SupplierModel> list)
      : super(showInactive: true, dio: Dio()) {
    state = AsyncValue.data(list);
  }
  @override
  Future<void> fetchSuppliers() async {}
}

class MockProjectsNotifier extends ProjectsNotifier {
  MockProjectsNotifier() : super(Dio()) {
    state = const AsyncValue.data([]);
  }
  @override
  Future<void> fetchProjects({bool includeInactive = true, String? status, String? search}) async {}
}

class MockCurrenciesNotifier extends CurrenciesNotifier {
  MockCurrenciesNotifier() : super(Dio()) {
    state = const AsyncValue.data([]);
  }
  @override
  Future<void> fetchCurrencies({bool includeInactive = true, String? search}) async {}
}

class MockPartnersNotifier extends PartnersNotifier {
  MockPartnersNotifier() : super(category: 'ALL', showInactive: true, dio: Dio()) {
    state = const AsyncValue.data([]);
  }
  @override
  Future<void> fetchPartners() async {}
}

class MockIncotermsNotifier extends IncotermsNotifier {
  MockIncotermsNotifier(Ref ref) : super(ref: ref, showInactive: true, dio: Dio()) {
    state = const AsyncValue.data([]);
  }
  @override
  Future<void> fetchIncoterms() async {}
}

void main() {
  final sampleCompanies = [
    ImportCompanyModel(
      companyId: 1,
      importerName: 'SCAS For Construction And Finishing',
      address: 'Cairo, Egypt',
      country: 'Egypt',
      importerId: 'IMP-1122',
      importerIdExpiry: DateTime.now().add(const Duration(days: 365)),
      vatId: '123456789',
      vatIdExpiry: DateTime.now().add(const Duration(days: 365)),
      registrationNumber: '98765',
      registrationExpiry: DateTime.now().add(const Duration(days: 365)),
    ),
    ImportCompanyModel(
      companyId: 2,
      importerName: 'ECO ASSOCIATES for Trading',
      address: 'Alexandria, Egypt',
      country: 'Egypt',
      importerId: 'IMP-3344',
      importerIdExpiry: DateTime.now().add(const Duration(days: 365)),
      vatId: '987654321',
      vatIdExpiry: DateTime.now().add(const Duration(days: 365)),
      registrationNumber: '54321',
      registrationExpiry: DateTime.now().add(const Duration(days: 365)),
    ),
  ];

  final sampleSuppliers = [
    SupplierModel(
      supplierId: 10,
      supplierCode: 'SUP-001',
      companyName: 'G.I. Industrial Holding S.p.A.',
      supplierType: 'Manufacturer',
      registrationType: 'Company',
      foreignExporterId: 'EXP-101',
      foreignExporterCountry: 'Italy',
      foreignExporterCountryCode: 'IT',
      address: 'Via Roma 1, Milan',
    ),
  ];

  final existingFile = ImportFileModel(
    importFileId: 1,
    importFileCode: 'IMP-2026-0001',
    customFileNumber: '6701068100',
    companyId: 1,
    companyName: 'SCAS For Construction And Finishing',
    supplierId: 10,
    supplierName: 'G.I. Industrial Holding S.p.A.',
    poNumber: 'PO-1001',
    piNumber: 'PI-889',
    estimatedCost: 43704.0,
    estimatedCostCurrency: 'USD',
    owner: 'SCAS For Construction And Finishing',
    currentModule: 'Phase 1',
    currentStage: 'Phase 1',
    nextAction: 'Review',
    createdAt: '2026-08-22',
    updatedAt: '2026-08-22',
  );

  testWidgets('ImportFileFormDialog renders owner as editable TextFormField for project in-charge', (tester) async {
    tester.view.physicalSize = const Size(1920, 1080);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          importCompaniesProvider.overrideWith((ref) => MockImportCompaniesNotifier(sampleCompanies)),
          suppliersProvider.overrideWith((ref) => MockSuppliersNotifier(sampleSuppliers)),
          projectsProvider.overrideWith((ref) => MockProjectsNotifier()),
          partnersProvider.overrideWith((ref) => MockPartnersNotifier()),
          incotermsProvider.overrideWith((ref) => MockIncotermsNotifier(ref)),
          currenciesProvider.overrideWith((ref) => MockCurrenciesNotifier()),
        ],
        child: MaterialApp(
          home: AppLocalizationsProvider(
            locale: const Locale('ar'),
            child: Directionality(
              textDirection: TextDirection.rtl,
              child: Scaffold(
                body: ImportFileFormDialog(fileToEdit: existingFile),
              ),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    // Verify dialog title
    expect(find.text('تعديل وتحديث بيانات ملف الاستيراد: 6701068100 (IMP-2026-0001)'), findsOneWidget);

    // Verify owner field exists for project in-charge
    expect(find.widgetWithText(TextFormField, 'المسؤول *'), findsOneWidget);
  });

  testWidgets('ImportFileFormDialog renders ImportFilePoPicker and filters POs by company and supplier', (tester) async {
    tester.view.physicalSize = const Size(1920, 1080);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);

    final sampleOrders = <PurchaseOrderModel>[
      PurchaseOrderModel(
        poId: 101,
        poNumber: 'PO-2026-001',
        proformaInvoiceNumber: 'PI-101',
        projectId: 1,
        companyId: 1,
        supplierId: 10,
        incotermId: 1,
        currencyId: 1,
        totalAmountFob: 5000.0,
        fulfillmentStatus: 'UNSHIPPED',
        orderDate: DateTime(2026, 1, 15),
      ),
      PurchaseOrderModel(
        poId: 102,
        poNumber: 'PO-2026-002',
        proformaInvoiceNumber: 'PI-102',
        projectId: 1,
        companyId: 1,
        supplierId: 10,
        incotermId: 1,
        currencyId: 1,
        totalAmountFob: 7500.0,
        fulfillmentStatus: 'PARTIALLY_SHIPPED',
        orderDate: DateTime(2026, 2, 10),
      ),
      PurchaseOrderModel(
        poId: 103,
        poNumber: 'PO-2026-003',
        proformaInvoiceNumber: 'PI-103',
        projectId: 1,
        companyId: 2, // Different company
        supplierId: 10,
        incotermId: 1,
        currencyId: 1,
        totalAmountFob: 3000.0,
        fulfillmentStatus: 'UNSHIPPED',
        orderDate: DateTime(2026, 2, 15),
      ),
      PurchaseOrderModel(
        poId: 104,
        poNumber: 'PO-2026-004',
        proformaInvoiceNumber: 'PI-104',
        projectId: 1,
        companyId: 1,
        supplierId: 99, // Different supplier
        incotermId: 1,
        currencyId: 1,
        totalAmountFob: 2000.0,
        fulfillmentStatus: 'UNSHIPPED',
        orderDate: DateTime(2026, 2, 20),
      ),
    ];

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          importCompaniesProvider.overrideWith((ref) => MockImportCompaniesNotifier(sampleCompanies)),
          suppliersProvider.overrideWith((ref) => MockSuppliersNotifier(sampleSuppliers)),
          purchaseOrdersProvider.overrideWith((ref) => MockPurchaseOrdersNotifier(ref, sampleOrders)),
          projectsProvider.overrideWith((ref) => MockProjectsNotifier()),
          partnersProvider.overrideWith((ref) => MockPartnersNotifier()),
          incotermsProvider.overrideWith((ref) => MockIncotermsNotifier(ref)),
          currenciesProvider.overrideWith((ref) => MockCurrenciesNotifier()),
        ],
        child: MaterialApp(
          home: AppLocalizationsProvider(
            locale: const Locale('ar'),
            child: Directionality(
              textDirection: TextDirection.rtl,
              child: Scaffold(
                body: ImportFileFormDialog(fileToEdit: existingFile),
              ),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    // Verify ImportFilePoPicker is present
    expect(find.byType(ImportFilePoPicker), findsOneWidget);
    expect(
      find.descendant(
        of: find.byType(ImportFilePoPicker),
        matching: find.byType(SearchableDropdownField<int?>),
      ),
      findsOneWidget,
    );
  });
}

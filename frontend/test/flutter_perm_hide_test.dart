import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/helpers/master_data_action_helper.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/locale_provider.dart';
import 'package:frontend/core/widgets/paged_data_table/list_query.dart';
import 'package:frontend/core/widgets/paged_data_table/paged_list_notifier.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/features/auth/providers/current_permissions_provider.dart';
import 'package:frontend/features/certifications/models/unified_certificate_model.dart';
import 'package:frontend/features/certifications/providers/certificates_center_provider.dart';
import 'package:frontend/features/certifications/screens/certificates_center_screen.dart';
import 'package:frontend/features/currencies/models/currency_model.dart';
import 'package:frontend/features/currencies/providers/currencies_provider.dart';
import 'package:frontend/features/currencies/screens/currencies_screen.dart';
import 'package:frontend/features/currencies/widgets/currency_rate_history_dialog.dart';
import 'package:frontend/features/customs_tariff/models/customs_tariff_model.dart';
import 'package:frontend/features/customs_tariff/providers/customs_tariff_provider.dart';
import 'package:frontend/features/customs_tariff/screens/customs_tariff_screen.dart';
import 'package:frontend/features/customs_tariff/widgets/nafeza_details_dialog.dart';
import 'package:frontend/features/external_service_providers/models/partner_model.dart';
import 'package:frontend/features/external_service_providers/providers/partners_provider.dart';
import 'package:frontend/features/external_service_providers/screens/partners_screen.dart';
import 'package:frontend/features/external_service_providers/widgets/partner_details/partner_actions_toolbar.dart';
import 'package:frontend/features/financial_settlement/models/financial_settlement_model.dart';
import 'package:frontend/features/financial_settlement/providers/financial_settlement_provider.dart';
import 'package:frontend/features/financial_settlement/screens/odoo_journal_entry_dialog.dart';
import 'package:frontend/features/import_companies/models/import_company_model.dart';
import 'package:frontend/features/import_companies/providers/import_companies_provider.dart';
import 'package:frontend/features/import_companies/screens/import_companies_screen.dart';
import 'package:frontend/features/incoterms/models/incoterm_model.dart';
import 'package:frontend/features/incoterms/providers/incoterms_provider.dart';
import 'package:frontend/features/incoterms/screens/incoterms_screen.dart';
import 'package:frontend/features/incoterms/widgets/cost_items_tab.dart';
import 'package:frontend/features/incoterms/widgets/incoterm_edit_dialog.dart';
import 'package:frontend/features/master_items/models/master_item_model.dart';
import 'package:frontend/features/master_items/providers/master_items_provider.dart';
import 'package:frontend/features/master_items/screens/master_items_screen.dart';
import 'package:frontend/features/projects/models/project_model.dart';
import 'package:frontend/features/projects/providers/projects_provider.dart';
import 'package:frontend/features/projects/screens/projects_screen.dart';
import 'package:frontend/features/suppliers/models/supplier_ledger_model.dart';
import 'package:frontend/features/suppliers/models/supplier_model.dart';
import 'package:frontend/features/suppliers/providers/supplier_ledger_provider.dart';
import 'package:frontend/features/suppliers/providers/suppliers_provider.dart';
import 'package:frontend/features/suppliers/screens/suppliers_screen.dart';
import 'package:frontend/features/suppliers/widgets/supplier_credit_tab.dart';
import 'package:frontend/features/suppliers/widgets/supplier_ledger_dialog.dart';
import 'package:frontend/features/transport_locations/models/transport_location_model.dart';
import 'package:frontend/features/transport_locations/providers/transport_locations_provider.dart';
import 'package:frontend/features/transport_locations/screens/transport_locations_screen.dart';
import 'package:frontend/features/transport_locations/widgets/screen/transport_locations_table_columns.dart';

class _FakeLocaleNotifier extends LocaleNotifier {
  _FakeLocaleNotifier(Locale initial) {
    state = initial;
  }
}

class _FakeSuppliersNotifier extends StateNotifier<AsyncValue<List<SupplierModel>>>
    implements SuppliersNotifier {
  _FakeSuppliersNotifier(List<SupplierModel> data) : super(AsyncValue.data(data));

  @override
  Future<void> fetchSuppliers({bool? includeInactive}) async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeImportCompaniesNotifier extends StateNotifier<AsyncValue<List<ImportCompanyModel>>>
    implements ImportCompaniesNotifier {
  _FakeImportCompaniesNotifier(List<ImportCompanyModel> data) : super(AsyncValue.data(data));

  @override
  Future<void> fetchCompanies({bool? includeInactive}) async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeCurrenciesNotifier extends StateNotifier<AsyncValue<List<CurrencyModel>>>
    implements CurrenciesNotifier {
  final CurrencyModel? historyCurrency;
  _FakeCurrenciesNotifier(List<CurrencyModel> data, {this.historyCurrency})
      : super(AsyncValue.data(data));

  @override
  Future<void> fetchCurrencies({bool includeInactive = true, String? search}) async {}

  @override
  Future<CurrencyModel?> fetchCurrencyHistory(int currencyId) async => historyCurrency;

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeIncotermsNotifier extends StateNotifier<AsyncValue<List<IncotermModel>>>
    implements IncotermsNotifier {
  _FakeIncotermsNotifier(List<IncotermModel> data) : super(AsyncValue.data(data));

  @override
  Future<void> fetchIncoterms() async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeCostItemsNotifier extends StateNotifier<AsyncValue<List<CostItemModel>>>
    implements CostItemsNotifier {
  _FakeCostItemsNotifier(List<CostItemModel> data) : super(AsyncValue.data(data));

  @override
  Future<void> fetchCostItems() async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeMatrixNotifier extends StateNotifier<AsyncValue<List<IncotermResponsibilityModel>>>
    implements ResponsibilityMatrixNotifier {
  _FakeMatrixNotifier(List<IncotermResponsibilityModel> data) : super(AsyncValue.data(data));

  @override
  Future<void> fetchAll() async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakePartnersNotifier extends StateNotifier<AsyncValue<List<PartnerModel>>>
    implements PartnersNotifier {
  _FakePartnersNotifier(List<PartnerModel> data) : super(AsyncValue.data(data));

  @override
  Future<void> fetchPartners({String? category, bool? includeInactive}) async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeAllPartnersNotifier extends StateNotifier<AsyncValue<List<PartnerModel>>>
    implements AllPartnersNotifier {
  _FakeAllPartnersNotifier(List<PartnerModel> data) : super(AsyncValue.data(data));

  @override
  Future<void> fetchPartners({bool? includeInactive}) async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeProjectsNotifier extends StateNotifier<AsyncValue<List<ProjectModel>>>
    implements ProjectsNotifier {
  _FakeProjectsNotifier(List<ProjectModel> data) : super(AsyncValue.data(data));

  @override
  Future<void> fetchProjects({
    int? companyId,
    String? status,
    String? search,
    bool includeInactive = true,
  }) async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeMasterItemsNotifier extends MasterItemsNotifier {
  final List<MasterItemModel> _items;
  _FakeMasterItemsNotifier(this._items);

  @override
  Future<MasterItemsState> build() async =>
      MasterItemsState(items: _items, total: _items.length);

  @override
  Future<void> refresh() async {}
}

class _FakeCertificatesCenterNotifier
    extends StateNotifier<AsyncValue<UnifiedCertificatesCenterModel>>
    implements CertificatesCenterNotifier {
  _FakeCertificatesCenterNotifier(UnifiedCertificatesCenterModel data)
      : super(AsyncValue.data(data));

  @override
  Future<void> fetchCenter({
    String? certificateType,
    String? expiryStatus,
    String? search,
  }) async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeCustomsTariffNotifier extends StateNotifier<AsyncValue<List<CustomsTariffModel>>>
    implements CustomsTariffNotifier {
  _FakeCustomsTariffNotifier(List<CustomsTariffModel> data) : super(AsyncValue.data(data));

  @override
  Future<void> fetchTariffs() async {}

  @override
  Future<List<Map<String, dynamic>>> fetchAgreements(String hsCode) async => const [];

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeSupplierLedgerActions implements SupplierLedgerActions {
  @override
  void invalidateSupplier(int supplierId) {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

DefaultPagedListNotifier<TransportLocationModel> _makeTransportPagedNotifier(
  List<TransportLocationModel> items,
) {
  final notifier = DefaultPagedListNotifier<TransportLocationModel>(
    ClientPagedSource<TransportLocationModel>.fromList(
      items,
      searchMatcher: (loc, query) =>
          loc.locationName.toLowerCase().contains(query.toLowerCase()),
    ),
    initialQuery: const ListQuery(page: 1, pageSize: 50, includeInactive: true),
  );
  notifier.load();
  return notifier;
}

class _FakeFinancialSettlementNotifier
    extends StateNotifier<AsyncValue<List<LandedCostSettlementModel>>>
    implements FinancialSettlementNotifier {
  final OdooJournalEntryModel _entry;
  _FakeFinancialSettlementNotifier(this._entry) : super(const AsyncValue.data([]));

  @override
  Future<void> fetchSettlements({
    bool includeInactive = false,
    int? importFileId,
    String? status,
    String? search,
    int? skip,
    int? limit,
  }) async {}

  @override
  Future<OdooJournalEntryModel> fetchOdooJournalEntry(int settlementId) async => _entry;

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

Widget _wrap({
  required Widget child,
  required PermissionSet perms,
  List<Override> overrides = const [],
  Locale locale = const Locale('en'),
}) {
  return ProviderScope(
    key: UniqueKey(),
    overrides: [
      currentPermissionsProvider.overrideWith((ref) async => perms),
      localeProvider.overrideWith((ref) => _FakeLocaleNotifier(locale)),
      ...overrides,
    ],
    child: MaterialApp(
      locale: locale,
      supportedLocales: AppLocales.supportedLocales,
      localizationsDelegates: AppLocales.localizationsDelegates,
      theme: AppTheme.lightTheme,
      home: AppLocalizationsProvider(
        locale: locale,
        child: Directionality(
          textDirection: locale.languageCode == 'ar' ? TextDirection.rtl : TextDirection.ltr,
          child: child,
        ),
      ),
    ),
  );
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  final now = DateTime(2026, 12, 29);

  setUp(() {
    // Default desktop viewport size applied per test below.
  });

  void configureViewport(WidgetTester tester) {
    tester.view.physicalSize = const Size(1600, 1000);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
  }

  group('FLUTTER-PERM-HIDE: Master Data & Odoo RBAC UI gating', () {
    testWidgets('SuppliersScreen gates add, AI extract, edit, and delete by RBAC',
        (tester) async {
      configureViewport(tester);
      final sampleSupplier = SupplierModel(
        supplierId: 1,
        supplierCode: 'SUP-001',
        companyName: 'Acme Exports GmbH',
        supplierType: 'Manufacturer',
        registrationType: 'Company Registration Number',
        foreignExporterId: 'DE-123',
        foreignExporterCountry: 'Germany',
        foreignExporterCountryCode: 'DE',
        address: 'Berlin',
        isActive: true,
      );

      final baseOverrides = [
        suppliersProvider.overrideWith((ref) => _FakeSuppliersNotifier([sampleSupplier])),
      ];

      // 1. View only -> no create/AI/edit/delete
      await tester.pumpWidget(
        _wrap(
          child: const SuppliersScreen(),
          perms: const PermissionSet({'master_data.view'}),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('Acme Exports GmbH'), findsOneWidget);
      expect(find.byIcon(Icons.add), findsNothing);
      expect(find.byIcon(Icons.auto_awesome_rounded), findsNothing);
      expect(find.byIcon(Icons.edit), findsNothing);
      expect(find.byIcon(Icons.delete_outline), findsNothing);
      expect(find.byIcon(Icons.visibility), findsOneWidget);

      // 2. LOGISTICS_OPERATOR (view + create only) -> add + AI shown, edit + delete hidden
      await tester.pumpWidget(
        _wrap(
          child: const SuppliersScreen(),
          perms: const PermissionSet({'master_data.view', 'master_data.create'}),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add), findsOneWidget);
      expect(find.byIcon(Icons.auto_awesome_rounded), findsOneWidget);
      expect(find.byIcon(Icons.edit), findsNothing);
      expect(find.byIcon(Icons.delete_outline), findsNothing);

      // 3. Full permissions -> all visible
      await tester.pumpWidget(
        _wrap(
          child: const SuppliersScreen(),
          perms: const PermissionSet({
            'master_data.view',
            'master_data.create',
            'master_data.edit',
            'master_data.delete',
          }),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add), findsOneWidget);
      expect(find.byIcon(Icons.auto_awesome_rounded), findsOneWidget);
      expect(find.byIcon(Icons.edit), findsOneWidget);
      expect(find.byIcon(Icons.delete_outline), findsOneWidget);
    });

    testWidgets('ImportCompaniesScreen gates add, AI extract, edit, and delete by RBAC',
        (tester) async {
      configureViewport(tester);
      final sampleCompany = ImportCompanyModel(
        companyId: 1,
        importerName: 'Nile Import SAE',
        address: 'Cairo',
        country: 'Egypt',
        isActive: true,
      );
      final baseOverrides = [
        importCompaniesProvider
            .overrideWith((ref) => _FakeImportCompaniesNotifier([sampleCompany])),
      ];

      await tester.pumpWidget(
        _wrap(
          child: const ImportCompaniesScreen(),
          perms: const PermissionSet({'master_data.view'}),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add_business), findsNothing);
      expect(find.byIcon(Icons.auto_awesome_rounded), findsNothing);
      expect(find.byIcon(Icons.edit), findsNothing);
      expect(find.byIcon(Icons.delete_outline), findsNothing);

      await tester.pumpWidget(
        _wrap(
          child: const ImportCompaniesScreen(),
          perms: const PermissionSet({
            'master_data.view',
            'master_data.create',
            'master_data.edit',
            'master_data.delete',
          }),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add_business), findsOneWidget);
      expect(find.byIcon(Icons.auto_awesome_rounded), findsOneWidget);
      expect(find.byIcon(Icons.edit), findsOneWidget);
      expect(find.byIcon(Icons.delete_outline), findsOneWidget);
    });

    testWidgets('CurrenciesScreen gates add, CBE sync/import/update, edit, and delete by RBAC',
        (tester) async {
      configureViewport(tester);
      final sampleCurrency = CurrencyModel(
        currencyId: 2,
        currencyCode: 'USD',
        currencyName: 'US Dollar',
        currencySymbol: r'$',
        isBaseCurrency: false,
        latestCommercialRate: 49.0,
        latestCustomsRate: 49.0,
        isActive: true,
      );
      final baseOverrides = [
        currenciesProvider.overrideWith((ref) => _FakeCurrenciesNotifier([sampleCurrency])),
      ];

      await tester.pumpWidget(
        _wrap(
          child: const CurrenciesScreen(),
          perms: const PermissionSet({'master_data.view'}),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add), findsNothing);
      expect(find.byIcon(Icons.account_balance), findsNothing);
      expect(find.byIcon(Icons.upload_file), findsNothing);
      expect(find.byIcon(Icons.rate_review), findsNothing);
      expect(find.byIcon(Icons.edit), findsNothing);
      expect(find.byIcon(Icons.delete_outline), findsNothing);

      await tester.pumpWidget(
        _wrap(
          child: const CurrenciesScreen(),
          perms: const PermissionSet({
            'master_data.view',
            'master_data.create',
            'master_data.edit',
            'master_data.delete',
          }),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add), findsOneWidget);
      expect(find.byIcon(Icons.account_balance), findsOneWidget);
      expect(find.byIcon(Icons.upload_file), findsOneWidget);
      expect(find.byIcon(Icons.rate_review), findsOneWidget);
      expect(find.byIcon(Icons.edit), findsOneWidget);
      expect(find.byIcon(Icons.delete_outline), findsOneWidget);
    });

    testWidgets('TransportLocationsScreen gates add button and attaches edit/delete permissions',
        (tester) async {
      configureViewport(tester);
      final loc = TransportLocationModel(
        locationId: 1,
        unLocode: 'EGALY',
        locationName: 'Alexandria Port',
        locationType: 'Sea Port',
        country: 'Egypt',
        city: 'Alexandria',
        isActive: true,
      );
      final baseOverrides = [
        transportLocationsPagedProvider
            .overrideWith((ref) => _makeTransportPagedNotifier([loc])),
      ];

      await tester.pumpWidget(
        _wrap(
          child: const TransportLocationsScreen(),
          perms: const PermissionSet({'master_data.view'}),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add_location_alt), findsNothing);

      await tester.pumpWidget(
        _wrap(
          child: const TransportLocationsScreen(),
          perms: const PermissionSet({
            'master_data.view',
            'master_data.create',
            'master_data.edit',
            'master_data.delete',
          }),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add_location_alt), findsNWidgets(2));

      // Verify declared RowAction permissions match backend router
      final element = tester.element(find.byType(TransportLocationsScreen));
      final container = ProviderScope.containerOf(element);
      await tester.pumpWidget(
        _wrap(
          perms: const PermissionSet({'master_data.view'}),
          overrides: baseOverrides,
          child: Consumer(
            builder: (context, ref, _) {
              final actions = TransportLocationsTableColumns.buildRowActions(
                context,
                ref,
                loc,
                (_) {},
              );
              expect(actions.first.permission, 'master_data.edit');
              expect(actions.last.permission, 'master_data.delete');
              return const SizedBox.shrink();
            },
          ),
        ),
      );
      expect(container, isNotNull);
    });

    testWidgets('IncotermsScreen gates Add Incoterm by master_data.edit and Add Cost Item by master_data.create',
        (tester) async {
      configureViewport(tester);
      final incoterm = IncotermModel(
        incotermId: 1,
        incotermCode: 'FOB',
        incotermName: 'Free on Board',
        version: '2020',
        isActive: true,
        createdAt: now,
        updatedAt: now,
      );
      final baseOverrides = [
        incotermsProvider.overrideWith((ref) => _FakeIncotermsNotifier([incoterm])),
        costItemsProvider.overrideWith((ref) => _FakeCostItemsNotifier(const [])),
        responsibilityMatrixProvider.overrideWith((ref) => _FakeMatrixNotifier(const [])),
      ];

      // create-only user: NO Add Incoterm on tab 0, no edit/delete icons
      await tester.pumpWidget(
        _wrap(
          child: const IncotermsScreen(),
          perms: const PermissionSet({'master_data.view', 'master_data.create'}),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add), findsNothing);
      expect(find.byIcon(Icons.edit), findsNothing);
      expect(find.byIcon(Icons.delete_outline), findsNothing);

      // edit + delete user: Add Incoterm + edit + delete visible
      await tester.pumpWidget(
        _wrap(
          child: const IncotermsScreen(),
          perms: const PermissionSet({
            'master_data.view',
            'master_data.edit',
            'master_data.delete',
          }),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add), findsOneWidget);
      expect(find.byIcon(Icons.edit), findsOneWidget);
      expect(find.byIcon(Icons.delete_outline), findsOneWidget);
    });

    testWidgets('PartnersScreen gates add, AI extract, edit, and delete by RBAC',
        (tester) async {
      configureViewport(tester);
      final partner = PartnerModel(
        providerId: 1,
        partnerCode: 'ESP-1',
        partnerName: 'Maersk Line',
        partnerType: 'Shipping Line',
        country: 'Denmark',
        isActive: true,
      );
      final baseOverrides = [
        partnersProvider.overrideWith((ref) => _FakePartnersNotifier([partner])),
        allPartnersProvider.overrideWith((ref) => _FakeAllPartnersNotifier([partner])),
      ];

      await tester.pumpWidget(
        _wrap(
          child: const PartnersScreen(),
          perms: const PermissionSet({'master_data.view'}),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add), findsNothing);
      expect(find.byIcon(Icons.auto_awesome_rounded), findsNothing);
      expect(find.byIcon(Icons.edit), findsNothing);
      expect(find.byIcon(Icons.delete_outline), findsNothing);

      await tester.pumpWidget(
        _wrap(
          child: const PartnersScreen(),
          perms: const PermissionSet({
            'master_data.view',
            'master_data.create',
            'master_data.edit',
            'master_data.delete',
          }),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add), findsOneWidget);
      expect(find.byIcon(Icons.auto_awesome_rounded), findsOneWidget);
      expect(find.byIcon(Icons.edit), findsOneWidget);
      expect(find.byIcon(Icons.delete_outline), findsOneWidget);
    });

    testWidgets('ProjectsScreen gates create, edit, and delete by RBAC', (tester) async {
      configureViewport(tester);
      final project = ProjectModel(
        projectId: 1,
        projectCode: 'PRJ-001',
        projectName: 'Expansion 2026',
        projectOwner: 'Ahmed',
        companyId: 1,
        supplierId: 1,
        incotermId: 1,
        isActive: true,
      );
      final baseOverrides = [
        projectsProvider.overrideWith((ref) => _FakeProjectsNotifier([project])),
        importCompaniesProvider.overrideWith((ref) => _FakeImportCompaniesNotifier(const [])),
        suppliersProvider.overrideWith((ref) => _FakeSuppliersNotifier(const [])),
        incotermsProvider.overrideWith((ref) => _FakeIncotermsNotifier(const [])),
      ];

      await tester.pumpWidget(
        _wrap(
          child: const ProjectsScreen(),
          perms: const PermissionSet({'master_data.view'}),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add), findsNothing);
      expect(find.byIcon(Icons.edit), findsNothing);
      expect(find.byIcon(Icons.delete_outline), findsNothing);

      await tester.pumpWidget(
        _wrap(
          child: const ProjectsScreen(),
          perms: const PermissionSet({
            'master_data.view',
            'master_data.create',
            'master_data.edit',
            'master_data.delete',
          }),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add), findsOneWidget);
      expect(find.byIcon(Icons.edit), findsOneWidget);
      expect(find.byIcon(Icons.delete_outline), findsOneWidget);
    });

    testWidgets('MasterItemsScreen gates add, edit, and delete by RBAC', (tester) async {
      configureViewport(tester);
      const item = MasterItemModel(
        itemId: 1,
        itemCode: 'ITM-001',
        descriptionAr: 'صنف اختبار',
        descriptionEn: 'Test Item',
        defaultUom: 'PCS',
        defaultPkgType: 'Carton',
        cbmPerUnit: 0.1,
        grossWeightKg: 1.0,
        netWeightKg: 0.9,
        isActive: true,
      );
      final baseOverrides = [
        masterItemsProvider.overrideWith(() => _FakeMasterItemsNotifier([item])),
      ];

      await tester.pumpWidget(
        _wrap(
          child: const MasterItemsScreen(),
          perms: const PermissionSet({'master_data.view'}),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add), findsNothing);
      expect(find.byIcon(Icons.edit), findsNothing);
      expect(find.byIcon(Icons.delete_outline), findsNothing);

      await tester.pumpWidget(
        _wrap(
          child: const MasterItemsScreen(),
          perms: const PermissionSet({
            'master_data.view',
            'master_data.create',
            'master_data.edit',
            'master_data.delete',
          }),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add), findsOneWidget);
      expect(find.byIcon(Icons.edit), findsOneWidget);
      expect(find.byIcon(Icons.delete_outline), findsOneWidget);
    });

    testWidgets('CertificatesCenterScreen gates add, expiry check, edit, and delete by RBAC',
        (tester) async {
      configureViewport(tester);
      const center = UnifiedCertificatesCenterModel(
        summary: UnifiedCertificatesSummaryModel(
          totalCount: 1,
          validCount: 1,
          expiringSoonCount: 0,
          expiredCount: 0,
        ),
        items: [
          UnifiedCertificateItemModel(
            uid: 'rec:1',
            sourceTable: 'certificate_records',
            sourceId: 1,
            recordId: 1,
            certificateType: 'ILAC',
            certificateNumber: 'ILAC-1',
            title: 'ILAC Cert',
            holderType: 'COMPANY',
            holderName: 'Nile Import SAE',
            expiryStatus: 'VALID',
            isEditable: true,
          ),
        ],
      );
      final baseOverrides = [
        certificatesCenterProvider
            .overrideWith((ref) => _FakeCertificatesCenterNotifier(center)),
      ];

      await tester.pumpWidget(
        _wrap(
          child: const CertificatesCenterScreen(),
          perms: const PermissionSet({'master_data.view'}),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add), findsNothing);
      expect(find.byIcon(Icons.notifications_active_outlined), findsNothing);
      expect(find.byIcon(Icons.edit), findsNothing);
      expect(find.byIcon(Icons.delete_outline), findsNothing);

      await tester.pumpWidget(
        _wrap(
          child: const CertificatesCenterScreen(),
          perms: const PermissionSet({
            'master_data.view',
            'master_data.create',
            'master_data.edit',
            'master_data.delete',
          }),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add), findsOneWidget);
      expect(find.byIcon(Icons.notifications_active_outlined), findsOneWidget);
      expect(find.byIcon(Icons.edit), findsOneWidget);
      expect(find.byIcon(Icons.delete_outline), findsOneWidget);
    });

    testWidgets('CustomsTariffScreen gates mutations by customs_tariff.edit (not master_data.*)',
        (tester) async {
      configureViewport(tester);
      // Pre-existing Ahem test-font width overflow in customs_tariff_table.dart:265,369
      // (fixed 140px columns); keep this test scoped to RBAC button visibility.
      final previousOnError = FlutterError.onError;
      FlutterError.onError = (details) {
        final msg = details.exceptionAsString();
        final isKnownTableOverflow =
            msg.contains('A RenderFlex overflowed') &&
            details.toString().contains('customs_tariff_table.dart');
        if (!isKnownTableOverflow) {
          previousOnError?.call(details);
        }
      };
      addTearDown(() => FlutterError.onError = previousOnError);

      final tariff = CustomsTariffModel(
        tariffId: 1,
        hsCode: '7601.10.00',
        hsDescription: 'Aluminum',
        customsDutyRate: 5.0,
        vatRate: 14.0,
        scheduleTaxRate: 0.0,
        developmentFeeRate: 0.0,
        importFeeRate: 0.0,
        requiresCoo: false,
        requiresInspection: false,
        requiresAcid: true,
        effectiveFrom: DateTime(2025, 1, 1),
        isActive: true,
        createdAt: DateTime(2025, 1, 1),
        updatedAt: DateTime(2025, 1, 1),
      );
      final baseOverrides = [
        customsTariffProvider.overrideWith((ref) => _FakeCustomsTariffNotifier([tariff])),
      ];

      // Has master_data.* but NOT customs_tariff.edit -> all mutation buttons hidden
      await tester.pumpWidget(
        _wrap(
          child: const CustomsTariffScreen(),
          perms: const PermissionSet({
            'customs_tariff.view',
            'master_data.create',
            'master_data.edit',
            'master_data.delete',
          }),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add), findsNothing);
      expect(find.byIcon(Icons.auto_fix_high), findsNothing);
      expect(find.byIcon(Icons.edit), findsNothing);
      expect(find.byIcon(Icons.delete_outline), findsNothing);
      expect(find.byIcon(Icons.calculate), findsOneWidget);

      // Has customs_tariff.edit -> all mutation buttons visible
      await tester.pumpWidget(
        _wrap(
          child: const CustomsTariffScreen(),
          perms: const PermissionSet({'customs_tariff.view', 'customs_tariff.edit'}),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.add), findsOneWidget);
      expect(find.byIcon(Icons.auto_fix_high), findsOneWidget);
      expect(find.byIcon(Icons.edit), findsOneWidget);
      expect(find.byIcon(Icons.delete_outline), findsOneWidget);
    });

    testWidgets('OdooJournalEntryDialog gates CSV/Excel exports by reports.export',
        (tester) async {
      configureViewport(tester);
      final entry = OdooJournalEntryModel(
        settlementId: 1,
        settlementCode: 'SET-001',
        importFileCode: 'IMP-001',
        companyName: 'Nile Import SAE',
        supplierName: 'Acme Exports',
        entryDate: '2026-12-29',
        journalName: 'Imports',
        reference: 'REF-001',
        totalDebit: 100.0,
        totalCredit: 100.0,
        isBalanced: true,
        lines: [
          OdooJournalLineItemModel(
            accountCode: '1100',
            accountName: 'Inventory',
            partnerName: 'Acme Exports',
            label: 'Goods',
            debit: 100.0,
          ),
          OdooJournalLineItemModel(
            accountCode: '2100',
            accountName: 'Payables',
            partnerName: 'Acme Exports',
            label: 'Goods',
            credit: 100.0,
          ),
        ],
      );
      final baseOverrides = [
        financialSettlementProvider
            .overrideWith((ref) => _FakeFinancialSettlementNotifier(entry)),
      ];

      // Without reports.export -> CSV & Excel hidden, Copy TSV stays visible
      await tester.pumpWidget(
        _wrap(
          child: const Scaffold(
            body: OdooJournalEntryDialog(settlementId: 1, settlementCode: 'SET-001'),
          ),
          perms: const PermissionSet({'financial_settlement.view'}),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.file_download), findsNothing);
      expect(find.byIcon(Icons.table_view), findsNothing);
      expect(find.byIcon(Icons.copy_rounded), findsOneWidget);

      // With reports.export -> CSV & Excel visible
      await tester.pumpWidget(
        _wrap(
          child: const Scaffold(
            body: OdooJournalEntryDialog(settlementId: 1, settlementCode: 'SET-001'),
          ),
          perms: const PermissionSet({'financial_settlement.view', 'reports.export'}),
          overrides: baseOverrides,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.file_download), findsOneWidget);
      expect(find.byIcon(Icons.table_view), findsOneWidget);
      expect(find.byIcon(Icons.copy_rounded), findsOneWidget);
    });

    testWidgets('MasterDataActionHelper omits import_excel when includeImport is false',
        (tester) async {
      await tester.pumpWidget(
        _wrap(
          perms: const PermissionSet({'master_data.view'}),
          child: Builder(
            builder: (context) {
              final withoutImport = MasterDataActionHelper.buildStandardMoreActionItems(
                context: context,
                includeImport: false,
              );
              final withImport = MasterDataActionHelper.buildStandardMoreActionItems(
                context: context,
                includeImport: true,
              );
              final withoutExports = MasterDataActionHelper.buildStandardMoreActionItems(
                context: context,
                includeExports: false,
              );
              final valuesWithout = withoutImport
                  .whereType<PopupMenuItem<String>>()
                  .map((e) => e.value)
                  .toList();
              final valuesWith = withImport
                  .whereType<PopupMenuItem<String>>()
                  .map((e) => e.value)
                  .toList();
              final valuesWithoutExports = withoutExports
                  .whereType<PopupMenuItem<String>>()
                  .map((e) => e.value)
                  .toList();
              expect(valuesWithout, isNot(contains('import_excel')));
              expect(valuesWith, contains('import_excel'));
              expect(valuesWithoutExports, isNot(contains('export_csv')));
              expect(valuesWithoutExports, isNot(contains('export_excel')));
              expect(valuesWithoutExports, isNot(contains('export_pdf')));
              return const SizedBox.shrink();
            },
          ),
        ),
      );
    });

    testWidgets('CurrenciesScreen More menu requires both master_data.edit and customs_tariff.edit for sync_customs',
        (tester) async {
      configureViewport(tester);
      // Pre-existing Ahem test-font width overflow inside PopupMenuItem rows on CurrenciesScreen.
      final previousOnError = FlutterError.onError;
      FlutterError.onError = (details) {
        final msg = details.exceptionAsString();
        final isKnownPopupOverflow =
            msg.contains('A RenderFlex overflowed') &&
            details.toDiagnosticsNode().toStringDeep().contains('ListTileTheme');
        if (!isKnownPopupOverflow) {
          previousOnError?.call(details);
        }
      };
      addTearDown(() => FlutterError.onError = previousOnError);
      final sampleCurrency = CurrencyModel(
        currencyId: 2,
        currencyCode: 'USD',
        currencyName: 'US Dollar',
        currencySymbol: r'$',
        isBaseCurrency: false,
        latestCommercialRate: 49.0,
        latestCustomsRate: 49.0,
        isActive: true,
      );
      final baseOverrides = [
        currenciesProvider.overrideWith((ref) => _FakeCurrenciesNotifier([sampleCurrency])),
      ];

      Future<List<String?>> openMoreMenuValues(PermissionSet perms) async {
        await tester.pumpWidget(
          _wrap(
            child: const CurrenciesScreen(),
            perms: perms,
            overrides: baseOverrides,
          ),
        );
        await tester.pumpAndSettle();
        final menuButton = find.byType(PopupMenuButton<String>);
        expect(menuButton, findsOneWidget);
        await tester.tap(menuButton);
        await tester.pumpAndSettle();
        final values = tester
            .widgetList<PopupMenuItem<String>>(find.byType(PopupMenuItem<String>))
            .map((w) => w.value)
            .toList();
        return values;
      }

      // Only master_data.edit -> sync_customs hidden
      final onlyMasterEdit = await openMoreMenuValues(
        const PermissionSet({'master_data.view', 'master_data.edit'}),
      );
      expect(onlyMasterEdit, isNot(contains('sync_customs')));

      // Only customs_tariff.edit -> sync_customs hidden
      final onlyTariffEdit = await openMoreMenuValues(
        const PermissionSet({'master_data.view', 'customs_tariff.edit'}),
      );
      expect(onlyTariffEdit, isNot(contains('sync_customs')));

      // Both master_data.edit and customs_tariff.edit -> sync_customs visible
      final both = await openMoreMenuValues(
        const PermissionSet({'master_data.view', 'master_data.edit', 'customs_tariff.edit'}),
      );
      expect(both, contains('sync_customs'));
    });

    testWidgets('ProjectsActionsBar gates export items on reports.view', (tester) async {
      configureViewport(tester);
      final project = ProjectModel(
        projectId: 1,
        projectCode: 'PRJ-001',
        projectName: 'Expansion 2026',
        projectOwner: 'Ahmed',
        companyId: 1,
        supplierId: 1,
        incotermId: 1,
        isActive: true,
      );
      final baseOverrides = [
        projectsProvider.overrideWith((ref) => _FakeProjectsNotifier([project])),
        importCompaniesProvider.overrideWith((ref) => _FakeImportCompaniesNotifier(const [])),
        suppliersProvider.overrideWith((ref) => _FakeSuppliersNotifier(const [])),
        incotermsProvider.overrideWith((ref) => _FakeIncotermsNotifier(const [])),
      ];

      Future<List<String?>> openMoreMenuValues(PermissionSet perms) async {
        await tester.pumpWidget(
          _wrap(
            child: const ProjectsScreen(),
            perms: perms,
            overrides: baseOverrides,
          ),
        );
        await tester.pumpAndSettle();
        final menuButton = find.byType(PopupMenuButton<String>);
        expect(menuButton, findsOneWidget);
        await tester.tap(menuButton);
        await tester.pumpAndSettle();
        return tester
            .widgetList<PopupMenuItem<String>>(find.byType(PopupMenuItem<String>))
            .map((w) => w.value)
            .toList();
      }

      final withoutReports = await openMoreMenuValues(
        const PermissionSet({'master_data.view', 'master_data.edit'}),
      );
      expect(withoutReports, isNot(contains('export_csv')));
      expect(withoutReports, isNot(contains('export_excel')));
      expect(withoutReports, isNot(contains('export_pdf')));

      final withReports = await openMoreMenuValues(
        const PermissionSet({'master_data.view', 'reports.view'}),
      );
      expect(withReports, contains('export_csv'));
      expect(withReports, contains('export_excel'));
      expect(withReports, contains('export_pdf'));
    });

    testWidgets('NafezaDetailsDialog gates verify, add agreement, and edit buttons on customs_tariff.edit',
        (tester) async {
      configureViewport(tester);
      final tariff = CustomsTariffModel(
        tariffId: 1,
        hsCode: '7601.10.00',
        hsDescription: 'Aluminum',
        customsDutyRate: 5.0,
        vatRate: 14.0,
        scheduleTaxRate: 0.0,
        developmentFeeRate: 0.0,
        importFeeRate: 0.0,
        requiresCoo: false,
        requiresInspection: false,
        requiresAcid: true,
        effectiveFrom: DateTime(2025, 1, 1),
        isActive: true,
        createdAt: DateTime(2025, 1, 1),
        updatedAt: DateTime(2025, 1, 1),
      );
      final baseOverrides = [
        customsTariffProvider.overrideWith((ref) => _FakeCustomsTariffNotifier([tariff])),
      ];

      Future<void> openDialog(PermissionSet perms) async {
        await tester.pumpWidget(
          _wrap(
            perms: perms,
            overrides: baseOverrides,
            child: Scaffold(
              body: Consumer(
                builder: (context, ref, _) => ElevatedButton(
                  onPressed: () => showNafezaDetailsDialog(context, ref, tariff),
                  child: const Text('Open Nafeza'),
                ),
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        await tester.tap(find.text('Open Nafeza'));
        await tester.pumpAndSettle();
      }

      await openDialog(const PermissionSet({'customs_tariff.view', 'master_data.edit'}));
      expect(find.byIcon(Icons.verified), findsNothing);
      expect(find.byIcon(Icons.handshake_outlined), findsNothing);
      expect(find.byIcon(Icons.edit), findsNothing);

      await openDialog(const PermissionSet({'customs_tariff.view', 'customs_tariff.edit'}));
      expect(find.byIcon(Icons.verified), findsOneWidget);
      expect(find.byIcon(Icons.handshake_outlined), findsOneWidget);
      expect(find.byIcon(Icons.edit), findsOneWidget);
    });

    testWidgets('CurrencyRateHistoryDialog gates record rate buttons on master_data.edit',
        (tester) async {
      configureViewport(tester);
      // Pre-existing Ahem test-font width overflow inside CurrencyRateHistoryDialog's fixed 850px layout.
      final previousOnError = FlutterError.onError;
      FlutterError.onError = (details) {
        final msg = details.exceptionAsString();
        final isKnownDialogOverflow =
            msg.contains('A RenderFlex overflowed') &&
            details.toString().contains('currency_rate_history_dialog.dart');
        if (!isKnownDialogOverflow) {
          previousOnError?.call(details);
        }
      };
      addTearDown(() => FlutterError.onError = previousOnError);
      final currency = CurrencyModel(
        currencyId: 2,
        currencyCode: 'USD',
        currencyName: 'US Dollar',
        currencySymbol: r'$',
        isBaseCurrency: false,
        latestCommercialRate: 49.0,
        latestCustomsRate: 49.0,
        exchangeRates: const [],
        isActive: true,
      );
      final baseOverrides = [
        currenciesProvider.overrideWith(
          (ref) => _FakeCurrenciesNotifier([currency], historyCurrency: currency),
        ),
      ];

      Future<void> openDialog(PermissionSet perms) async {
        await tester.pumpWidget(
          _wrap(
            perms: perms,
            overrides: baseOverrides,
            child: Scaffold(
              body: Consumer(
                builder: (context, ref, _) => ElevatedButton(
                  onPressed: () => CurrencyRateHistoryDialog.show(context, ref, currency),
                  child: const Text('Open History'),
                ),
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        await tester.tap(find.text('Open History'));
        await tester.pumpAndSettle();
      }

      await openDialog(const PermissionSet({'master_data.view'}));
      final l10n = AppLocalizations.of(tester.element(find.byType(Scaffold)));
      expect(find.text(l10n.recordNewExchangeRateBtn), findsNothing);
      expect(find.text(l10n.recordFirstExchangeRateBtn), findsNothing);

      await openDialog(const PermissionSet({'master_data.view', 'master_data.edit'}));
      final l10nEdit = AppLocalizations.of(tester.element(find.byType(Scaffold)));
      expect(find.text(l10nEdit.recordNewExchangeRateBtn), findsOneWidget);
      expect(find.text(l10nEdit.recordFirstExchangeRateBtn), findsOneWidget);
    });

    testWidgets('IncotermEditDialog hides Save and sets fields readOnly without master_data.edit or in view mode',
        (tester) async {
      configureViewport(tester);
      final incoterm = IncotermModel(
        incotermId: 1,
        incotermCode: 'FOB',
        incotermName: 'Free on Board',
        version: '2020',
        isActive: true,
        createdAt: now,
        updatedAt: now,
      );
      final baseOverrides = [
        incotermsProvider.overrideWith((ref) => _FakeIncotermsNotifier([incoterm])),
        responsibilityMatrixProvider.overrideWith((ref) => _FakeMatrixNotifier(const [])),
      ];

      // View-only user -> no Save, fields readOnly
      await tester.pumpWidget(
        _wrap(
          perms: const PermissionSet({'master_data.view'}),
          overrides: baseOverrides,
          child: IncotermEditDialog(incoterm: incoterm),
        ),
      );
      await tester.pumpAndSettle();
      final l10nView = AppLocalizations.of(tester.element(find.byType(IncotermEditDialog)));
      expect(find.text(l10nView.save), findsNothing);
      expect(
        tester.widgetList<EditableText>(find.byType(EditableText)).every((e) => e.readOnly),
        isTrue,
      );

      // Edit user opening via readOnly: true -> still no Save, fields readOnly
      await tester.pumpWidget(
        _wrap(
          perms: const PermissionSet({'master_data.view', 'master_data.edit'}),
          overrides: baseOverrides,
          child: IncotermEditDialog(incoterm: incoterm, readOnly: true),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text(l10nView.save), findsNothing);
      expect(
        tester.widgetList<EditableText>(find.byType(EditableText)).every((e) => e.readOnly),
        isTrue,
      );

      // Edit user opening in edit mode -> Save visible, fields editable
      await tester.pumpWidget(
        _wrap(
          perms: const PermissionSet({'master_data.view', 'master_data.edit'}),
          overrides: baseOverrides,
          child: IncotermEditDialog(incoterm: incoterm),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text(l10nView.save), findsOneWidget);
      expect(
        tester.widgetList<EditableText>(find.byType(EditableText)).every((e) => !e.readOnly),
        isTrue,
      );
    });

    testWidgets('CostItemsTab.showCostItemDialog gates Save on permission and readOnly flag',
        (tester) async {
      configureViewport(tester);
      final item = CostItemModel(
        costItemId: 1,
        costItemCode: 'FRT',
        costItemName: 'Ocean Freight',
        costCategory: 'Freight',
        isActive: true,
        createdAt: now,
        updatedAt: now,
      );
      final baseOverrides = [
        costItemsProvider.overrideWith((ref) => _FakeCostItemsNotifier([item])),
      ];

      Future<void> openDialog({
        required PermissionSet perms,
        CostItemModel? target,
        bool readOnly = false,
      }) async {
        await tester.pumpWidget(
          _wrap(
            perms: perms,
            overrides: baseOverrides,
            child: Scaffold(
              body: Consumer(
                builder: (context, ref, _) => ElevatedButton(
                  onPressed: () => CostItemsTab.showCostItemDialog(
                    context,
                    ref,
                    item: target,
                    readOnly: readOnly,
                  ),
                  child: const Text('Open CostItem'),
                ),
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        await tester.tap(find.text('Open CostItem'));
        await tester.pumpAndSettle();
      }

      // Edit existing without master_data.edit -> Save hidden
      await openDialog(
        perms: const PermissionSet({'master_data.view', 'master_data.create'}),
        target: item,
      );
      final l10n = AppLocalizations.of(tester.element(find.byType(Scaffold)));
      expect(find.text(l10n.save), findsNothing);

      // Edit existing with master_data.edit but readOnly: true -> Save hidden
      await openDialog(
        perms: const PermissionSet({'master_data.view', 'master_data.edit'}),
        target: item,
        readOnly: true,
      );
      expect(find.text(l10n.save), findsNothing);

      // Edit existing with master_data.edit and readOnly: false -> Save visible
      await openDialog(
        perms: const PermissionSet({'master_data.view', 'master_data.edit'}),
        target: item,
      );
      expect(find.text(l10n.save), findsOneWidget);

      // Create new without master_data.create -> Add hidden
      await openDialog(
        perms: const PermissionSet({'master_data.view', 'master_data.edit'}),
        target: null,
      );
      expect(find.text(l10n.addCostItemBtn), findsNothing);

      // Create new with master_data.create -> Add visible
      await openDialog(
        perms: const PermissionSet({'master_data.view', 'master_data.create'}),
        target: null,
      );
      expect(find.text(l10n.addCostItemBtn), findsOneWidget);
    });

    testWidgets('SupplierCreditTab gates Save on trade_finance.manage', (tester) async {
      configureViewport(tester);
      const status = SupplierCreditStatus(
        supplierId: 1,
        credit: SupplierCreditCheck(
          hasLimit: true,
          currency: 'USD',
          policy: 'BLOCK',
          limitAmount: 10000,
          utilizationAmount: 2000,
        ),
      );
      final baseOverrides = [
        supplierCreditStatusProvider(1).overrideWith((ref) async => status),
        currenciesProvider.overrideWith((ref) => _FakeCurrenciesNotifier(const [])),
        supplierLedgerActionsProvider.overrideWithValue(_FakeSupplierLedgerActions()),
      ];

      await tester.pumpWidget(
        _wrap(
          perms: const PermissionSet({'trade_finance.view'}),
          overrides: baseOverrides,
          child: const Scaffold(body: SupplierCreditTab(supplierId: 1)),
        ),
      );
      await tester.pumpAndSettle();
      final l10n = AppLocalizations.of(tester.element(find.byType(SupplierCreditTab)));
      expect(find.text(l10n.supplierCreditSave), findsNothing);

      await tester.pumpWidget(
        _wrap(
          perms: const PermissionSet({'trade_finance.view', 'trade_finance.manage'}),
          overrides: baseOverrides,
          child: const Scaffold(body: SupplierCreditTab(supplierId: 1)),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text(l10n.supplierCreditSave), findsOneWidget);
    });

    testWidgets('SupplierLedgerDialog gates Sync button on trade_finance.manage', (tester) async {
      configureViewport(tester);
      const statement = SupplierStatement(
        supplierId: 1,
        supplierCode: 'SUP-001',
        companyName: 'Acme Exports GmbH',
      );
      final baseOverrides = [
        supplierStatementProvider((supplierId: 1, currency: null))
            .overrideWith((ref) async => statement),
        supplierLedgerActionsProvider.overrideWithValue(_FakeSupplierLedgerActions()),
      ];

      await tester.pumpWidget(
        _wrap(
          perms: const PermissionSet({'trade_finance.view'}),
          overrides: baseOverrides,
          child: const SupplierLedgerDialog(supplierId: 1, supplierName: 'Acme Exports GmbH'),
        ),
      );
      await tester.pumpAndSettle();
      final l10n = AppLocalizations.of(tester.element(find.byType(SupplierLedgerDialog)));
      expect(find.text(l10n.supplierLedgerRefresh), findsNothing);

      await tester.pumpWidget(
        _wrap(
          perms: const PermissionSet({'trade_finance.view', 'trade_finance.manage'}),
          overrides: baseOverrides,
          child: const SupplierLedgerDialog(supplierId: 1, supplierName: 'Acme Exports GmbH'),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text(l10n.supplierLedgerRefresh), findsOneWidget);
    });

    testWidgets('PartnerActionsToolbar gates Statement of Account on trade_finance.view',
        (tester) async {
      configureViewport(tester);
      final partner = PartnerModel(
        providerId: 1,
        partnerCode: 'ESP-1',
        partnerName: 'Maersk Line',
        partnerType: 'Shipping Line',
        country: 'Denmark',
        isActive: true,
      );

      await tester.pumpWidget(
        _wrap(
          perms: const PermissionSet({'master_data.view'}),
          child: Scaffold(
            body: PartnerActionsToolbar(partner: partner, onClose: () {}),
          ),
        ),
      );
      await tester.pumpAndSettle();
      final l10n = AppLocalizations.of(tester.element(find.byType(PartnerActionsToolbar)));
      expect(find.text(l10n.partnerStatementShortcutBtn), findsNothing);

      await tester.pumpWidget(
        _wrap(
          perms: const PermissionSet({'master_data.view', 'trade_finance.view'}),
          child: Scaffold(
            body: PartnerActionsToolbar(partner: partner, onClose: () {}),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text(l10n.partnerStatementShortcutBtn), findsOneWidget);
    });
  });
}

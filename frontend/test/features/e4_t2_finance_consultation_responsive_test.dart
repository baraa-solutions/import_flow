import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/locale_provider.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/core/theme/density_provider.dart';
import 'package:frontend/core/widgets/enterprise_data_table/enterprise_data_table.dart';
import 'package:frontend/features/currencies/models/currency_model.dart';
import 'package:frontend/features/currencies/providers/currencies_provider.dart';
import 'package:frontend/features/currencies/screens/currencies_screen.dart';
import 'package:frontend/features/customs_clearance_quotations/models/customs_clearance_quotation_model.dart';
import 'package:frontend/features/customs_consultation/models/customs_consultation_model.dart';
import 'package:frontend/features/customs_consultation/providers/customs_consultation_provider.dart';
import 'package:frontend/features/customs_consultation/screens/customs_consultation_screen.dart';
import 'package:frontend/features/customs_consultation/widgets/broker_price_lists/clearance_expense_catalog_view.dart';
import 'package:frontend/features/customs_consultation/widgets/comparison/broker_quote_data_table.dart';
import 'package:frontend/features/customs_consultation/widgets/saved_consultations/consultations_data_table.dart';
import 'package:frontend/features/customs_tariff/models/customs_tariff_model.dart';
import 'package:frontend/features/customs_tariff/providers/customs_tariff_provider.dart';
import 'package:frontend/features/external_service_providers/models/partner_model.dart';
import 'package:frontend/features/external_service_providers/providers/partners_provider.dart';
import 'package:frontend/features/financial_approval/models/financial_approval_model.dart';
import 'package:frontend/features/financial_approval/providers/financial_approval_provider.dart';
import 'package:frontend/features/financial_approval/screens/financial_approval_screen.dart';
import 'package:frontend/features/financial_approval/screens/swift_reconciliation_screen.dart';
import 'package:frontend/features/financial_approval/widgets/tabs/payment_requests_registry_tab.dart';
import 'package:frontend/features/financial_settlement/models/actual_landed_cost_model.dart';
import 'package:frontend/features/financial_settlement/models/estimated_landed_cost_model.dart';
import 'package:frontend/features/financial_settlement/models/financial_settlement_model.dart';
import 'package:frontend/features/financial_settlement/models/invoices_aggregation_model.dart';
import 'package:frontend/features/financial_settlement/providers/financial_settlement_provider.dart';
import 'package:frontend/features/financial_settlement/screens/financial_settlement_screen.dart';
import 'package:frontend/features/financial_settlement/screens/landed_cost_comparison_screen.dart';
import 'package:frontend/features/financial_settlement/screens/odoo_journal_entry_dialog.dart';
import 'package:frontend/features/financial_settlement/widgets/actual/actual_landed_cost_tables.dart';
import 'package:frontend/features/financial_settlement/widgets/estimated/est_landed_cost_tables.dart';
import 'package:frontend/features/financial_settlement/widgets/final_settlement_invoices_dialog.dart';
import 'package:frontend/features/financial_settlement/widgets/landed_cost/landed_cost_breakdown_tables.dart';
import 'package:frontend/features/financial_settlement/widgets/settlement_registry_card.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/import_files/providers/import_files_provider.dart';
import 'package:frontend/features/projects/models/project_model.dart';
import 'package:frontend/features/projects/providers/projects_provider.dart';
import 'package:frontend/features/purchase_orders/providers/purchase_orders_provider.dart';
import 'package:frontend/features/shipping_scenarios/providers/shipping_scenarios_provider.dart';
import 'package:frontend/features/suppliers/models/supplier_model.dart';
import 'package:frontend/features/suppliers/providers/suppliers_provider.dart';
import 'package:frontend/features/trade_finance/models/trade_finance_model.dart';
import 'package:frontend/features/trade_finance/providers/trade_finance_provider.dart';
import 'package:frontend/features/trade_finance/screens/trade_finance_screen.dart';

class _TestLocaleNotifier extends LocaleNotifier {
  _TestLocaleNotifier(Locale initial) : super() {
    setLocale(initial);
  }
}

class _TestDensityNotifier extends DisplayDensityNotifier {
  _TestDensityNotifier(DisplayDensityMode initial) : super() {
    state = initial;
  }

  @override
  Future<void> setDensity(DisplayDensityMode mode) async {
    state = mode;
  }
}

class _FakeCurrenciesNotifier extends StateNotifier<AsyncValue<List<CurrencyModel>>>
    implements CurrenciesNotifier {
  _FakeCurrenciesNotifier(List<CurrencyModel> data) : super(AsyncValue.data(data));

  @override
  Future<void> fetchCurrencies({bool includeInactive = true, String? search}) async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeImportFilesNotifier extends StateNotifier<AsyncValue<List<ImportFileModel>>>
    implements ImportFilesNotifier {
  _FakeImportFilesNotifier(List<ImportFileModel> data) : super(AsyncValue.data(data));

  @override
  Future<void> fetchImportFiles({
    bool includeInactive = false,
    String? search,
    int? companyId,
    int? supplierId,
    String? status,
    String? owner,
  }) async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakePurchaseOrdersNotifier extends StateNotifier<PurchaseOrdersState>
    implements PurchaseOrdersNotifier {
  _FakePurchaseOrdersNotifier() : super(PurchaseOrdersState());

  @override
  Future<void> fetchPurchaseOrders() async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeTariffNotifier extends StateNotifier<AsyncValue<List<CustomsTariffModel>>>
    implements CustomsTariffNotifier {
  _FakeTariffNotifier() : super(const AsyncValue.data([]));

  @override
  Future<void> fetchTariffs() async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeShippingScenariosNotifier extends StateNotifier<ShippingScenariosState>
    implements ShippingScenariosNotifier {
  _FakeShippingScenariosNotifier() : super(ShippingScenariosState());

  @override
  Future<void> fetchSessions() async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakePartnersNotifier extends StateNotifier<AsyncValue<List<PartnerModel>>>
    implements PartnersNotifier {
  _FakePartnersNotifier() : super(const AsyncValue.data([]));

  @override
  Future<void> fetchPartners({bool includeInactive = false, String? partnerType, String? search}) async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeProjectsNotifier extends StateNotifier<AsyncValue<List<ProjectModel>>>
    implements ProjectsNotifier {
  _FakeProjectsNotifier() : super(const AsyncValue.data([]));

  @override
  Future<void> fetchProjects({bool includeInactive = true, String? status, String? search}) async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeClearanceExpenseTypesNotifier
    extends StateNotifier<AsyncValue<List<ClearanceExpenseTypeModel>>>
    implements ClearanceExpenseTypesNotifier {
  _FakeClearanceExpenseTypesNotifier(List<ClearanceExpenseTypeModel> data)
      : super(AsyncValue.data(data));

  @override
  Future<void> fetchExpenseTypes({
    bool includeInactive = false,
    String? category,
    String? search,
  }) async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeBrokerPriceListsNotifier extends StateNotifier<AsyncValue<List<BrokerPriceListModel>>>
    implements BrokerPriceListsNotifier {
  _FakeBrokerPriceListsNotifier() : super(const AsyncValue.data([]));

  @override
  Future<void> fetchPriceLists({
    bool includeInactive = false,
    int? brokerId,
    String? search,
  }) async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeCustomsConsultationsNotifier
    extends StateNotifier<AsyncValue<List<CustomsConsultationModel>>>
    implements CustomsConsultationNotifier {
  _FakeCustomsConsultationsNotifier(List<CustomsConsultationModel> data)
      : super(AsyncValue.data(data));

  @override
  Future<void> fetchConsultations({
    bool includeInactive = false,
    String? search,
    int? brokerId,
    int? poId,
    int? projectId,
    String? status,
  }) async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeSuppliersNotifier extends StateNotifier<AsyncValue<List<SupplierModel>>>
    implements SuppliersNotifier {
  _FakeSuppliersNotifier() : super(const AsyncValue.data([]));

  @override
  Future<void> fetchSuppliers({bool includeInactive = false, String? search, int? skip, int? limit}) async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakePaymentRequestsNotifier extends StateNotifier<AsyncValue<List<PaymentRequestModel>>>
    implements PaymentRequestsNotifier {
  _FakePaymentRequestsNotifier(List<PaymentRequestModel> data) : super(AsyncValue.data(data));

  @override
  Future<void> fetchPaymentRequests({
    bool includeInactive = false,
    String? search,
    int? poId,
    int? supplierId,
    String? status,
  }) async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeImportBudgetsNotifier extends StateNotifier<AsyncValue<List<ImportBudgetModel>>>
    implements ImportBudgetsNotifier {
  _FakeImportBudgetsNotifier() : super(const AsyncValue.data([]));

  @override
  Future<void> fetchImportBudgets({
    bool includeInactive = false,
    String? search,
    int? poId,
    String? budgetStatus,
  }) async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeFinancialSettlementNotifier
    extends StateNotifier<AsyncValue<List<LandedCostSettlementModel>>>
    implements FinancialSettlementNotifier {
  final OdooJournalEntryModel? _journal;
  final InvoicesAggregationResponseModel? _invoicesAgg;

  _FakeFinancialSettlementNotifier(
    List<LandedCostSettlementModel> data, {
    OdooJournalEntryModel? journal,
    InvoicesAggregationResponseModel? invoicesAgg,
  })  : _journal = journal,
        _invoicesAgg = invoicesAgg,
        super(AsyncValue.data(data));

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
  Future<OdooJournalEntryModel> fetchOdooJournalEntry(int settlementId) async =>
      _journal!;

  @override
  Future<InvoicesAggregationResponseModel> fetchInvoicesAggregation(int importFileId) async =>
      _invoicesAgg!;

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

List<Override> _baseOverrides({
  DisplayDensityMode density = DisplayDensityMode.comfortable,
  List<CurrencyModel> currencies = const [],
  List<ClearanceExpenseTypeModel> expenseTypes = const [],
  List<CustomsConsultationModel> consultations = const [],
  List<PaymentRequestModel> payments = const [],
  List<LandedCostSettlementModel> settlements = const [],
  OdooJournalEntryModel? journal,
  InvoicesAggregationResponseModel? invoicesAgg,
  List<FinanceInstrument> instruments = const [],
}) {
  return [
    localeProvider.overrideWith((_) => _TestLocaleNotifier(AppLocales.arabic)),
    displayDensityProvider.overrideWith((_) => _TestDensityNotifier(density)),
    currenciesProvider.overrideWith((_) => _FakeCurrenciesNotifier(currencies)),
    importFilesProvider.overrideWith((_) => _FakeImportFilesNotifier(const [])),
    purchaseOrdersProvider.overrideWith((_) => _FakePurchaseOrdersNotifier()),
    customsTariffProvider.overrideWith((_) => _FakeTariffNotifier()),
    shippingScenariosProvider.overrideWith((_) => _FakeShippingScenariosNotifier()),
    partnersProvider.overrideWith((_) => _FakePartnersNotifier()),
    projectsProvider.overrideWith((_) => _FakeProjectsNotifier()),
    clearanceExpenseTypesProvider.overrideWith((_) => _FakeClearanceExpenseTypesNotifier(expenseTypes)),
    brokerPriceListsProvider.overrideWith((_) => _FakeBrokerPriceListsNotifier()),
    customsConsultationsProvider.overrideWith((_) => _FakeCustomsConsultationsNotifier(consultations)),
    suppliersProvider.overrideWith((_) => _FakeSuppliersNotifier()),
    paymentRequestsProvider.overrideWith((_) => _FakePaymentRequestsNotifier(payments)),
    importBudgetsProvider.overrideWith((_) => _FakeImportBudgetsNotifier()),
    financialSettlementProvider.overrideWith(
      (_) => _FakeFinancialSettlementNotifier(
        settlements,
        journal: journal,
        invoicesAgg: invoicesAgg,
      ),
    ),
    tradeFinanceInstrumentsProvider.overrideWith((ref) async => instruments),
  ];
}

Widget _wrapApp({
  required ProviderContainer container,
  required Widget child,
}) {
  return UncontrolledProviderScope(
    container: container,
    child: AppLocalizationsProvider(
      locale: AppLocales.arabic,
      child: MaterialApp(
        debugShowCheckedModeBanner: false,
        theme: AppTheme.lightTheme,
        locale: AppLocales.arabic,
        supportedLocales: AppLocales.supportedLocales,
        localizationsDelegates: AppLocales.localizationsDelegates,
        home: Directionality(
          textDirection: TextDirection.rtl,
          child: Material(child: child),
        ),
      ),
    ),
  );
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  final sampleCurrency = CurrencyModel(
    currencyId: 2,
    currencyCode: 'USD',
    currencyName: 'US Dollar',
    currencySymbol: r'$',
    isBaseCurrency: false,
    latestCommercialRate: 48.5,
    latestCustomsRate: 48.25,
    isActive: true,
  );

  final sampleExpenseType = ClearanceExpenseTypeModel(
    expenseId: 1,
    expenseCode: 'EXP-001',
    nameAr: 'رسوم أرضيات وحراسة ميناء الإسكندرية',
    nameEn: 'Alexandria Port Demurrage and Handling Fee',
    category: 'PORT_FEES',
    defaultUnit: 'PER_CONTAINER',
    defaultCurrency: 'EGP',
  );

  final sampleConsultation = CustomsConsultationModel(
    consultationId: 1,
    consultationCode: 'CONS-2026-001',
    title: 'استشارة جمركية لقطع غيار خطوط الإنتاج',
    importFileId: 10,
    importFileCode: 'IMP-2026-010',
    brokerId: 5,
    brokerName: 'شركة النيل للتخليص الجمركي',
    brokerContactPerson: 'أحمد محمود',
    overallStatus: 'Pending Review',
    hasBlockingIssues: true,
    blockingIssuesCount: 2,
    readinessPercentage: 65.0,
    estimatedDutiesEgp: 125000.0,
    totalDocumentsCount: 4,
    approvedDocumentsCount: 2,
    createdAt: '2026-01-01',
    updatedAt: '2026-01-02',
  );

  final samplePayment = PaymentRequestModel(
    paymentId: 1,
    paymentCode: 'PAY-2026-001',
    title: 'دفعة مقدمة للمورد الخارجي',
    importFileId: 10,
    importFileCode: 'IMP-2026-010',
    supplierName: 'Shenzhen Precision Machinery Co.',
    paymentType: 'TT',
    requestedAmount: 25000.0,
    currencyCode: 'USD',
    exchangeRate: 48.5,
    requestedAmountEgp: 1212500.0,
    dueDate: '2026-02-01',
    requestDate: '2026-01-15',
    status: 'Approved',
    bankName: 'CIB Egypt',
    swiftCode: 'CIBEEGCX',
    swiftReferenceNo: 'SWF-998877',
    swiftVarianceStatus: 'Matched',
    swiftProcessingDays: 2,
    createdAt: '2026-01-15',
    updatedAt: '2026-01-16',
  );

  final sampleSettlement = LandedCostSettlementModel(
    settlementId: 1,
    settlementCode: 'SET-2026-001',
    importFileId: 10,
    totalFobEgp: 500000.0,
    totalExpensesEgp: 125000.0,
    totalLandedCostEgp: 625000.0,
    averageMarkupFactor: 1.25,
    status: 'Approved',
    accountantName: 'محمد علي',
    expenseInvoices: [
      ExpenseInvoiceModel(
        invoiceNo: 'INV-001',
        category: 'Freight',
        providerName: 'Maersk Line',
        currency: 'USD',
        amountFx: 1500.0,
        exchangeRate: 48.5,
        amountEgp: 72750.0,
        allocationRule: 'Value-Based',
      ),
    ],
    itemLandedCosts: [
      ItemLandedCostModel(
        itemCode: 'ITM-01',
        itemName: 'محرك كهربائي صناعي',
        qty: 10,
        grossWeightKg: 500,
        cbm: 2.5,
        fobUnitEgp: 50000.0,
        allocatedFreightEgp: 7275.0,
        allocatedCustomsEgp: 3000.0,
        allocatedClearanceEgp: 1500.0,
        allocatedTransportEgp: 725.0,
        unitLandedCostEgp: 62500.0,
        markupFactor: 1.25,
      ),
    ],
    createdAt: '2026-01-20',
    updatedAt: '2026-01-20',
  );

  final sampleJournal = OdooJournalEntryModel(
    settlementId: 1,
    settlementCode: 'SET-2026-001',
    importFileCode: 'IMP-2026-010',
    companyName: 'سرور للاستيراد واللوجستيات',
    supplierName: 'Shenzhen Machinery',
    projectName: 'خط إنتاج 1',
    entryDate: '2026-01-20',
    journalName: 'Miscellaneous Operations',
    reference: 'REF-001',
    totalDebit: 625000.0,
    totalCredit: 625000.0,
    isBalanced: true,
    lines: [
      OdooJournalLineItemModel(
        accountCode: '110401',
        accountName: 'مخزون البضائع بالطريق',
        partnerName: 'Shenzhen Machinery',
        label: 'قيمة البضاعة المستوردة',
        debit: 625000.0,
        credit: 0.0,
        currency: 'USD',
        amountCurrency: 12886.60,
        costCategory: 'Goods',
      ),
    ],
  );

  final sampleInvoicesAgg = InvoicesAggregationResponseModel(
    importFileId: 10,
    importFileCode: 'IMP-2026-010',
    supplierName: 'Shenzhen Machinery',
    financialSettlementStatus: 'PENDING',
    totalInvoicesCount: 1,
    totalAmountEgp: 72750.0,
    totalPaidEgp: 72750.0,
    totalRemainingEgp: 0.0,
    settlementReadinessPercent: 100.0,
    invoices: [
      AggregatedInvoiceItemModel(
        invoiceNo: 'INV-001',
        partyType: 'SHIPPING_LINE',
        partyTypeAr: 'خط ملاحي',
        partyName: 'Maersk Line',
        category: 'FREIGHT',
        categoryAr: 'نولون شحن بحري',
        currency: 'USD',
        amountFc: 1500.0,
        amountEgp: 72750.0,
        paidAmountEgp: 72750.0,
        remainingAmountEgp: 0.0,
        paymentStatus: 'PAID',
        paymentReference: 'REF-PAY-001',
        sourceModule: 'LogisticsInvoices',
      ),
    ],
    partiesSummary: const [],
  );

  const sampleInstrument = FinanceInstrument(
    id: 1,
    instrumentType: 'LC',
    instrumentNumber: 'LC-2026-8811',
    importFileId: 10,
    issuingBank: 'البنك التجاري الدولي CIB',
    advisingBank: 'HSBC Hong Kong',
    currency: 'USD',
    amount: 50000.0,
    issueDate: '2026-01-05',
    expiryDate: '2026-06-05',
    shipmentDeadline: '2026-05-01',
    presentationPeriodDays: 21,
    paymentTerms: 'Sight L/C 100% against compliant shipping documents',
    status: 'ISSUED',
    tolerancePercentage: 5.0,
    charges: [
      BankCharge(
        id: 1,
        financeInstrumentId: 1,
        chargeType: 'ISSUANCE_COMMISSION',
        currency: 'USD',
        amount: 250.0,
        amountEgp: 12125.0,
        debitDate: '2026-01-06',
        swiftReference: 'SWF-CHG-01',
      ),
    ],
    fxRecords: [
      FxVarianceRecord(
        id: 1,
        financeInstrumentId: 1,
        foreignCurrency: 'USD',
        originalAmount: 50000.0,
        bookingDate: '2026-01-05',
        bookingRate: 48.50,
        bookingTotalEgp: 2425000.0,
        settlementDate: '2026-02-05',
        settlementRate: 48.75,
        settlementTotalEgp: 2437500.0,
        hedgingContractRef: 'HDG-001',
        varianceAmountEgp: 12500.0,
        varianceNature: 'UNFAVORABLE_LOSS',
      ),
    ],
  );

  group('E4-T2 Responsive & Density Verification (1024x600 & 1366x768)', () {
    testWidgets('ClearanceExpenseCatalogView renders without overflow and respects displayDensityProvider', (tester) async {
      for (final size in const [Size(1024, 600), Size(1366, 768)]) {
        tester.view.physicalSize = size;
        tester.view.devicePixelRatio = 1.0;
        addTearDown(tester.view.resetPhysicalSize);

        final container = ProviderContainer(
          overrides: _baseOverrides(expenseTypes: [sampleExpenseType]),
        );
        addTearDown(container.dispose);

        await tester.pumpWidget(
          _wrapApp(
            container: container,
            child: SizedBox(
              width: size.width - 260,
              height: size.height - 80,
              child: const ClearanceExpenseCatalogView(),
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull, reason: 'No overflow at $size');

        // Verify DataTable responds to density changes
        await container.read(displayDensityProvider.notifier).setDensity(DisplayDensityMode.ultraCompact);
        await tester.pumpAndSettle();
        final dt = tester.widget<DataTable>(find.byType(DataTable));
        expect(dt.dataRowMinHeight, DisplayDensityMode.ultraCompact.tableRowHeight);

        await tester.pumpWidget(const SizedBox.shrink());
        await tester.pump();
      }
    });

    testWidgets('RecalculationVarianceComparisonCard renders cleanly and reacts to displayDensityProvider', (tester) async {
      final recalc = CustomsRecalculationResponseModel(
        importFileId: 10,
        importFileCode: 'IMP-2026-010',
        finalInvoiceNumber: 'FINV-001',
        sourceDescription: 'Final Commercial Invoice',
        exchangeRate: 48.5,
        estimateDate: '2026-01-15',
        preliminaryFobEgp: 480000.0,
        finalFobEgp: 485000.0,
        fobVarianceEgp: 5000.0,
        preliminaryCifEgp: 500000.0,
        finalCifEgp: 510000.0,
        cifVarianceEgp: 10000.0,
        preliminaryDutyEgp: 25000.0,
        finalDutyEgp: 25500.0,
        dutyVarianceEgp: 500.0,
        preliminaryTotalTaxesEgp: 95000.0,
        finalTotalTaxesEgp: 97000.0,
        totalTaxesVarianceEgp: 2000.0,
        comparisonLines: [
          LineVarianceComparisonModel(
            itemName: 'Industrial Pump Assembly',
            hsCode: '84137010',
            countryOfOrigin: 'DE',
            preliminaryQty: 10,
            finalQty: 10,
            preliminaryUnitPrice: 1000,
            finalUnitPrice: 1010,
            finalFobEgp: 485000,
            finalCifEgp: 510000,
            dutyRatePct: 5,
            finalDutyEgp: 25500,
            vatRatePct: 14,
            finalVatEgp: 71500,
            finalTotalTaxesEgp: 97000,
            totalTaxesVarianceEgp: 2000,
          ),
        ],
      );

      for (final size in const [Size(1024, 600), Size(1366, 768)]) {
        tester.view.physicalSize = size;
        tester.view.devicePixelRatio = 1.0;
        addTearDown(tester.view.resetPhysicalSize);

        final container = ProviderContainer(overrides: _baseOverrides());
        addTearDown(container.dispose);

        await tester.pumpWidget(
          _wrapApp(
            container: container,
            child: SingleChildScrollView(
              child: RecalculationVarianceComparisonCard(
                recalculationResult: recalc,
                onApplyNewFees: () {},
                onClose: () {},
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull, reason: 'No overflow at $size');

        await container.read(displayDensityProvider.notifier).setDensity(DisplayDensityMode.ultraCompact);
        await tester.pumpAndSettle();
        final dt = tester.widget<DataTable>(find.byType(DataTable));
        expect(dt.dataRowMinHeight, DisplayDensityMode.ultraCompact.tableRowHeight);

        await tester.pumpWidget(const SizedBox.shrink());
        await tester.pump();
      }
    });

    testWidgets('CustomsConsultation table widgets react to displayDensityProvider and render cleanly', (tester) async {
      final calcRow = CustomsItemCalcRow(
        hsCode: '84137010',
        description: 'Centrifugal Pump',
        qty: 5,
        unit: 'PCS',
        foreignPrice: 500,
        fobEgp: 121250,
        freightEgp: 5000,
        insuranceEgp: 1000,
        cifEgp: 127250,
        dutyRate: 5,
        baseDutyRate: 5,
        dutyAmountEgp: 6362.5,
        vatRate: 14,
        vatBaseEgp: 133612.5,
        vatAmountEgp: 18705.75,
        scheduleTaxRate: 0,
        scheduleTaxAmountEgp: 0,
        developmentFeeRate: 0,
        developmentFeeAmountEgp: 0,
        customsServiceFeeRate: 0,
        customsServiceFeeAmountEgp: 0,
        totalTaxesAndDutiesEgp: 25068.25,
        requiresCoo: true,
        requiresInspection: false,
        requiresAcid: true,
        status: 'CALCULATED',
      );

      final quote = CustomsClearanceQuotationItemModel(
        quotationId: 1,
        providerId: 1,
        providerName: 'شركة النيل للتخليص',
        licenseNumber: 'LIC-01',
        clearanceFee: 2500,
        inlandTransportFee: 1800,
        inspectionFee: 400,
        portExpenses: 1200,
        miscellaneousFee: 100,
        totalCost: 6000,
        currency: 'EGP',
        estimatedTurnaroundDays: 2,
        isAwarded: false,
      );

      for (final size in const [Size(1024, 600), Size(1366, 768)]) {
        tester.view.physicalSize = size;
        tester.view.devicePixelRatio = 1.0;
        addTearDown(tester.view.resetPhysicalSize);

        final container = ProviderContainer(overrides: _baseOverrides());
        addTearDown(container.dispose);

        await tester.pumpWidget(
          _wrapApp(
            container: container,
            child: SingleChildScrollView(
              child: Column(
                children: [
                  BrokerQuoteDataTable(quotes: [quote]),
                  ConsultationCalcItemsTable(
                    calcLines: [calcRow],
                    customsCurrency: 'USD',
                    groupByHsCode: false,
                    onGroupByHsCodeChanged: (_) {},
                    hasInvoicesWithoutPoLines: false,
                    onSyncHsRequirementsToChecklist: () {},
                  ),
                  DutiesCalcResultsTable(
                    calcLines: [calcRow],
                    groupByHsCode: false,
                    onGroupByHsCodeChanged: (_) {},
                    hasInvoicesWithoutPoLines: false,
                    customsCurrency: 'USD',
                  ),
                  ConsultationsDataTable(
                    sessions: [sampleConsultation],
                    importFiles: const [],
                    isDark: false,
                    isArabic: true,
                    onViewDetails: (_, __) {},
                    onEdit: (_) {},
                    onClone: (_) {},
                    onDeleteOrRestore: (_) {},
                  ),
                ],
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull, reason: 'No overflow at $size');

        await container.read(displayDensityProvider.notifier).setDensity(DisplayDensityMode.ultraCompact);
        await tester.pumpAndSettle();
        for (final dt in tester.widgetList<DataTable>(find.byType(DataTable))) {
          expect(dt.dataRowMinHeight, DisplayDensityMode.ultraCompact.tableRowHeight);
        }

        await tester.pumpWidget(const SizedBox.shrink());
        await tester.pump();
      }
    });

    testWidgets('FinancialApproval screens & tables render cleanly at 1024x600 & 1366x768 and react to density', (tester) async {
      for (final size in const [Size(1024, 600), Size(1366, 768)]) {
        tester.view.physicalSize = size;
        tester.view.devicePixelRatio = 1.0;
        addTearDown(tester.view.resetPhysicalSize);

        final container = ProviderContainer(
          overrides: _baseOverrides(payments: [samplePayment]),
        );
        addTearDown(container.dispose);

        await tester.pumpWidget(
          _wrapApp(
            container: container,
            child: const SwiftReconciliationScreen(),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull, reason: 'SwiftReconciliationScreen overflow at $size');

        await container.read(displayDensityProvider.notifier).setDensity(DisplayDensityMode.ultraCompact);
        await tester.pumpAndSettle();
        final swiftTable = tester.widget<EnterpriseDataTable<PaymentRequestModel>>(
          find.byType(EnterpriseDataTable<PaymentRequestModel>),
        );
        expect(swiftTable.rowHeight, DisplayDensityMode.ultraCompact.tableRowHeight);

        await tester.pumpWidget(
          _wrapApp(
            container: container,
            child: PaymentRequestsRegistryTab(onEditPayment: (_) {}),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull, reason: 'PaymentRequestsRegistryTab overflow at $size');

        final payTable = tester.widget<EnterpriseDataTable<PaymentRequestModel>>(
          find.byType(EnterpriseDataTable<PaymentRequestModel>),
        );
        expect(payTable.rowHeight, DisplayDensityMode.ultraCompact.tableRowHeight);

        await tester.pumpWidget(const SizedBox.shrink());
        await tester.pump();
      }
    });

    testWidgets('FinancialSettlement dialogs, cards & tables render cleanly at 1024x600 & 1366x768 and react to density', (tester) async {
      for (final size in const [Size(1024, 600), Size(1366, 768)]) {
        tester.view.physicalSize = size;
        tester.view.devicePixelRatio = 1.0;
        addTearDown(tester.view.resetPhysicalSize);

        final container = ProviderContainer(
          overrides: _baseOverrides(
            settlements: [sampleSettlement],
            journal: sampleJournal,
            invoicesAgg: sampleInvoicesAgg,
          ),
        );
        addTearDown(container.dispose);

        // 1. SettlementRegistryCard + OdooJournalEntryDialog
        await tester.pumpWidget(
          _wrapApp(
            container: container,
            child: SingleChildScrollView(
              child: SettlementRegistryCard(
                record: sampleSettlement,
                importFileTitle: 'شحنة قطع غيار',
                onOpenJournal: () {},
                onCopyBreakdown: () {},
                onCopyRow: () {},
                onClone: () {},
                onOpenInvoices: () {},
                onOpenActualCost: () {},
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        await container.read(displayDensityProvider.notifier).setDensity(DisplayDensityMode.ultraCompact);
        await tester.pumpAndSettle();
        for (final dt in tester.widgetList<DataTable>(find.byType(DataTable))) {
          expect(dt.dataRowMinHeight, DisplayDensityMode.ultraCompact.tableRowHeight);
        }

        // 2. OdooJournalEntryDialog
        await tester.pumpWidget(
          _wrapApp(
            container: container,
            child: const OdooJournalEntryDialog(
              settlementId: 1,
              settlementCode: 'SET-2026-001',
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull, reason: 'OdooJournalEntryDialog overflow at $size');
        final journalDt = tester.widget<DataTable>(find.byType(DataTable));
        expect(journalDt.dataRowMinHeight, DisplayDensityMode.ultraCompact.tableRowHeight);

        // 3. FinalSettlementInvoicesDialog + FinalSettlementInvoicesTable
        await tester.pumpWidget(
          _wrapApp(
            container: container,
            child: const FinalSettlementInvoicesDialog(
              importFileId: 10,
              importFileCode: 'IMP-2026-010',
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull, reason: 'FinalSettlementInvoicesDialog overflow at $size');
        final invDt = tester.widget<DataTable>(find.byType(DataTable));
        expect(invDt.dataRowMinHeight, DisplayDensityMode.ultraCompact.tableRowHeight);

        // 4. LandedCostExpenseTable + LandedCostItemTable
        await tester.pumpWidget(
          _wrapApp(
            container: container,
            child: const SingleChildScrollView(
              child: Column(
                children: [
                  LandedCostExpenseTable(expenses: [
                    {'category': 'freight', 'provider_name': 'Maersk', 'currency': 'USD', 'amount_fx': 1000, 'exchange_rate': 48.5, 'amount_egp': 48500},
                  ]),
                  LandedCostItemTable(items: [
                    {'item_code': 'ITM-1', 'item_name': 'Pump', 'qty': 10, 'fob_unit_egp': 5000, 'unit_landed_cost_egp': 6000, 'markup_factor': 1.2},
                  ]),
                ],
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        for (final et in tester.widgetList<EnterpriseDataTable<Map<String, dynamic>>>(
          find.byType(EnterpriseDataTable<Map<String, dynamic>>),
        )) {
          expect(et.rowHeight, DisplayDensityMode.ultraCompact.tableRowHeight);
        }

        await tester.pumpWidget(const SizedBox.shrink());
        await tester.pump();
      }
    });

    testWidgets('ActualLandedCostTables & EstLandedCostTables react to density and render cleanly', (tester) async {
      final actualCalc = ActualLandedCostCalculationResponseModel(
        importFileId: 10,
        importFileCode: 'IMP-2026-010',
        financialSettlementStatus: 'PENDING',
        currency: 'USD',
        fxRate: 48.5,
        allocationPreference: 'Value-Based',
        totalFobEgp: 485000,
        totalActualExpensesEgp: 100000,
        actualTotalLandedCostEgp: 585000,
        actualMarkupFactor: 1.21,
        varianceStatus: 'FAVORABLE',
        varianceStatusAr: 'وفر',
        categoriesBreakdown: [
          ActualLandedCostCategoryBreakdownModel(
            category: 'Freight',
            categoryAr: 'الشحن البحري',
            estimatedAmountEgp: 50000,
            actualAmountEgp: 48500,
            varianceEgp: -1500,
            variancePct: -3.0,
            varianceStatus: 'FAVORABLE',
            invoicesCount: 1,
            sourceNote: 'Maersk INV-1',
          ),
        ],
        itemsBreakdown: [
          ActualLandedCostItemLineModel(
            poItemId: 1,
            itemCode: 'ITM-1',
            itemNameAr: 'محرك',
            hsCode: '84137010',
            quantity: 10,
            unitOfMeasure: 'PCS',
            fobUnitPriceFc: 1000,
            fobTotalFc: 10000,
            currency: 'USD',
            fobTotalEgp: 485000,
            grossWeightKg: 500,
            cbm: 2.5,
            allocatedFreightEgp: 48500,
            allocatedInsuranceEgp: 5000,
            allocatedCustomsDutiesEgp: 25000,
            allocatedTaxesFeesEgp: 15000,
            allocatedClearanceBrokerageEgp: 3000,
            allocatedPortHandlingEgp: 2000,
            allocatedInlandTransportEgp: 1500,
            allocatedOtherExpensesEgp: 0,
            totalActualLandedCostEgp: 585000,
            actualUnitLandedCostEgp: 58500,
            estimatedUnitLandedCostEgp: 60000,
            unitCostVariancePct: -2.5,
            varianceStatus: 'FAVORABLE',
            markupFactor: 1.21,
          ),
        ],
        summaryNotes: 'OK',
      );

      final estSim = EstimatedLandedCostSimulationModel(
        importFileId: 10,
        importFileCode: 'IMP-2026-010',
        currency: 'USD',
        exchangeRate: 48.5,
        incoterm: 'FOB',
        totalFobFc: 10000,
        totalFobEgp: 485000,
        totalFreightEgp: 48500,
        totalInsuranceEgp: 5000,
        totalCustomsAndTaxesEgp: 90000,
        totalClearanceAndPortEgp: 10000,
        totalInlandTransportEgp: 5000,
        totalOtherExpensesEgp: 0,
        totalExpensesEgp: 158500,
        totalLandedCostEgp: 643500,
        totalLandedCostFc: 13268,
        averageMarkupFactor: 1.33,
        averageMarkupPercent: 32.7,
        executiveSummaryAr: 'ملخص',
        expensesBreakdown: [
          EstimatedLandedCostExpenseItemModel(
            category: 'Freight',
            description: 'Sea Freight',
            amountEgp: 48500,
            amountFc: 1000,
            currency: 'USD',
            source: 'Scenario',
            allocationRule: 'Value-Based',
          ),
        ],
        itemsBreakdown: [
          EstimatedLandedCostItemModel(
            lineNo: 1,
            itemCode: 'ITM-1',
            itemName: 'Pump',
            hsCode: '84137010',
            qty: 10,
            unitPriceFc: 1000,
            fobTotalFc: 10000,
            fobUnitEgp: 48500,
            fobTotalEgp: 485000,
            allocatedCustomsDutyEgp: 25000,
            allocatedVatEgp: 65000,
            allocatedFreightEgp: 48500,
            allocatedClearanceAndPortEgp: 10000,
            allocatedInlandTransportEgp: 5000,
            totalLandedCostEgp: 643500,
            unitLandedCostEgp: 64350,
            unitLandedCostFc: 1326.8,
            markupFactor: 1.33,
            markupPercent: 32.7,
          ),
        ],
      );

      for (final size in const [Size(1024, 600), Size(1366, 768)]) {
        tester.view.physicalSize = size;
        tester.view.devicePixelRatio = 1.0;
        addTearDown(tester.view.resetPhysicalSize);

        final container = ProviderContainer(
          overrides: _baseOverrides(density: DisplayDensityMode.ultraCompact),
        );
        addTearDown(container.dispose);

        await tester.pumpWidget(
          _wrapApp(
            container: container,
            child: Builder(
              builder: (context) {
                return Column(
                  children: [
                    Expanded(
                      child: ActualLandedCostTables.buildCategoriesVarianceTab(
                        context,
                        actualCalc,
                      ),
                    ),
                    Expanded(
                      child: EstLandedCostTables.buildItemsTable(
                        context,
                        estSim,
                      ),
                    ),
                  ],
                );
              },
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        for (final dt in tester.widgetList<DataTable>(find.byType(DataTable))) {
          expect(dt.dataRowMinHeight, DisplayDensityMode.ultraCompact.tableRowHeight);
        }

        await tester.pumpWidget(const SizedBox.shrink());
        await tester.pump();
      }
    });

    testWidgets('CurrenciesScreen & CurrenciesExchangeRateTable render cleanly and react to density', (tester) async {
      for (final size in const [Size(1024, 600), Size(1366, 768)]) {
        tester.view.physicalSize = size;
        tester.view.devicePixelRatio = 1.0;
        addTearDown(tester.view.resetPhysicalSize);

        final container = ProviderContainer(
          overrides: _baseOverrides(currencies: [sampleCurrency]),
        );
        addTearDown(container.dispose);

        await tester.pumpWidget(
          _wrapApp(container: container, child: const CurrenciesScreen()),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        await container.read(displayDensityProvider.notifier).setDensity(DisplayDensityMode.ultraCompact);
        await tester.pumpAndSettle();
        final table = tester.widget<EnterpriseDataTable<CurrencyModel>>(
          find.byType(EnterpriseDataTable<CurrencyModel>),
        );
        expect(table.rowHeight, DisplayDensityMode.ultraCompact.tableRowHeight);

        await tester.pumpWidget(const SizedBox.shrink());
        await tester.pump();
      }
    });

    testWidgets('TradeFinanceScreen all 3 tabs render cleanly at 1024x600 & 1366x768 and react to density', (tester) async {
      for (final size in const [Size(1024, 600), Size(1366, 768)]) {
        tester.view.physicalSize = size;
        tester.view.devicePixelRatio = 1.0;
        addTearDown(tester.view.resetPhysicalSize);

        for (final tabIdx in const [0, 1, 2]) {
          final container = ProviderContainer(
            overrides: [
              ..._baseOverrides(instruments: [sampleInstrument]),
              selectedTradeFinanceTabProvider.overrideWith((ref) => tabIdx),
            ],
          );
          addTearDown(container.dispose);

          await tester.pumpWidget(
            _wrapApp(container: container, child: const TradeFinanceScreen()),
          );
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull, reason: 'TradeFinance tab $tabIdx overflow at $size');

          await container.read(displayDensityProvider.notifier).setDensity(DisplayDensityMode.ultraCompact);
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);

          await tester.pumpWidget(const SizedBox.shrink());
          await tester.pump();
        }
      }
    });

    testWidgets('All 5 screens render cleanly at 1024x600 & 1366x768', (tester) async {
      for (final size in const [Size(1024, 600), Size(1366, 768)]) {
        tester.view.physicalSize = size;
        tester.view.devicePixelRatio = 1.0;
        addTearDown(tester.view.resetPhysicalSize);

        final container = ProviderContainer(
          overrides: _baseOverrides(
            currencies: [sampleCurrency],
            consultations: [sampleConsultation],
            payments: [samplePayment],
            settlements: [sampleSettlement],
            instruments: [sampleInstrument],
          ),
        );
        addTearDown(container.dispose);

        for (final screen in const <Widget>[
          CustomsConsultationScreen(initialIndex: 1),
          FinancialApprovalScreen(initialIndex: 3),
          FinancialSettlementScreen(initialSubTab: 0),
          LandedCostComparisonScreen(),
        ]) {
          await tester.pumpWidget(_wrapApp(container: container, child: screen));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull, reason: '${screen.runtimeType} failed at $size');
        }

        await tester.pumpWidget(const SizedBox.shrink());
        await tester.pump();
      }
    });
  });
}
